-- =============================================================================
-- FreshCart analytics: star schema (MySQL 8.0)
-- Grain
--   fact_order_items : one row per product in an order        (33,819,106 rows)
--   fact_orders      : one row per order that has products     (3,346,083 rows)
--   dim_customers    : one row per customer (with segment)     (206,209 rows)
--   dim_products / dim_aisles / dim_departments : catalogue
--   dim_day_hour     : one row per weekly slot, Day 0-6 x hour 0-23 (168 rows)
--   product_pairs    : market-basket output from src/basket.py
--
-- The file has two parts. src/02_load_mysql.py runs PART 1, bulk-loads the
-- data, then runs PART 2. Foreign keys and secondary indexes are added AFTER
-- the bulk load because building an index once is much faster than updating
-- it for each of 33.8M inserted rows. Running the whole file before loading
-- also works, only more slowly.
-- Booleans are TINYINT(1) (0/1), MySQL's standard boolean type.
-- =============================================================================

-- ============================ PART 1: tables ==================================
DROP VIEW IF EXISTS v_kpis, v_segment_summary, v_day_hour_heatmap, v_department_summary,
    v_aisle_summary, v_top_products, v_product_pairs, v_customer_summary, v_segment_slot,
    v_product_segment, v_recommendation_evidence;
DROP TABLE IF EXISTS product_pairs, fact_order_items, fact_orders, dim_customers,
    dim_products, dim_aisles, dim_departments, dim_day_hour;

CREATE TABLE dim_departments (
    department_id       TINYINT UNSIGNED NOT NULL,
    department          VARCHAR(50)  NOT NULL,          -- raw name (e.g. 'missing')
    department_label    VARCHAR(50)  NOT NULL,          -- display name ('Unknown' for missing)
    is_missing_category TINYINT(1)   NOT NULL,
    PRIMARY KEY (department_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_aisles (
    aisle_id            SMALLINT UNSIGNED NOT NULL,
    aisle               VARCHAR(60)  NOT NULL,
    aisle_label         VARCHAR(60)  NOT NULL,
    is_missing_category TINYINT(1)   NOT NULL,
    PRIMARY KEY (aisle_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_products (
    product_id               INT UNSIGNED NOT NULL,
    product_name             VARCHAR(200) NOT NULL,
    aisle_id                 SMALLINT UNSIGNED NOT NULL,
    department_id            TINYINT UNSIGNED NOT NULL,
    times_ordered            INT UNSIGNED NOT NULL,     -- item rows (prior + train)
    unique_customers         INT UNSIGNED NOT NULL,
    reorder_rate             DECIMAL(7,6) NULL,         -- NULL for the 3 never-ordered products
    repeat_customer_share    DECIMAL(7,6) NULL,         -- share of its buyers who bought it 2+ times
    avg_add_to_cart_position DECIMAL(7,3) NULL,
    is_missing_category      TINYINT(1)   NOT NULL,
    is_habit_product         TINYINT(1)   NOT NULL,   -- top quartile volume AND repeat share (src/01b_features.py)
    PRIMARY KEY (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_customers (
    user_id                    INT UNSIGNED NOT NULL,
    total_orders               SMALLINT UNSIGNED NOT NULL,   -- orders with products
    total_items                INT UNSIGNED NOT NULL,
    avg_basket_size            DECIMAL(7,3) NOT NULL,
    median_basket_size         DECIMAL(6,1) NOT NULL,
    avg_days_between_orders    DECIMAL(6,3) NOT NULL,        -- 30 = 30+, so a lower bound
    median_days_between_orders DECIMAL(4,1) NOT NULL,
    share_gaps_capped          DECIMAL(7,6) NOT NULL,
    weekend_order_share        DECIMAL(7,6) NOT NULL,        -- Day 0/1 = weekend (assumption)
    reorder_ratio              DECIMAL(7,6) NOT NULL,        -- over non-first orders
    favourite_department       VARCHAR(50)  NOT NULL,
    preferred_time_of_day      VARCHAR(20)  NOT NULL,
    segment                    VARCHAR(30)  NOT NULL,
    segment_sort               TINYINT UNSIGNED NOT NULL,
    PRIMARY KEY (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_day_hour (
    slot_id           SMALLINT UNSIGNED NOT NULL,   -- order_dow * 100 + hour (e.g. 110 = Day 1, 10:00)
    order_dow         TINYINT UNSIGNED NOT NULL,
    day_label         VARCHAR(10) NOT NULL,         -- 'Day 0'...'Day 6' (mapping unpublished)
    order_hour_of_day TINYINT UNSIGNED NOT NULL,
    hour_label        CHAR(5)     NOT NULL,
    time_of_day       VARCHAR(20) NOT NULL,
    is_weekend        TINYINT(1)  NOT NULL,
    orders            INT UNSIGNED NOT NULL,
    share_of_orders   DECIMAL(9,8) NOT NULL,
    slot_rank         SMALLINT UNSIGNED NOT NULL,
    is_peak           TINYINT(1)  NOT NULL,         -- busiest 10% of the 168 slots
    PRIMARY KEY (slot_id),
    UNIQUE KEY uq_day_hour (order_dow, order_hour_of_day)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fact_orders (
    order_id               INT UNSIGNED NOT NULL,
    user_id                INT UNSIGNED NOT NULL,
    slot_id                SMALLINT UNSIGNED NOT NULL,
    eval_set               VARCHAR(5)  NOT NULL,     -- prior / train (test orders excluded)
    order_number           TINYINT UNSIGNED NOT NULL,
    order_dow              TINYINT UNSIGNED NOT NULL,
    order_hour_of_day      TINYINT UNSIGNED NOT NULL,
    time_of_day            VARCHAR(20) NOT NULL,
    is_weekend             TINYINT(1)  NOT NULL,
    days_since_prior_order TINYINT UNSIGNED NULL,    -- NULL = first order; 30 = 30 or more
    gap_capped             TINYINT(1)  NOT NULL,
    is_first_order         TINYINT(1)  NOT NULL,
    basket_size            SMALLINT UNSIGNED NOT NULL,
    reordered_items        SMALLINT UNSIGNED NOT NULL,
    reorder_share          DECIMAL(7,6) NOT NULL,
    basket_outlier_iqr     TINYINT(1)  NOT NULL,
    basket_outlier_z3      TINYINT(1)  NOT NULL,
    PRIMARY KEY (order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fact_order_items (
    order_id          INT UNSIGNED NOT NULL,
    product_id        INT UNSIGNED NOT NULL,
    add_to_cart_order SMALLINT UNSIGNED NOT NULL,
    reordered         TINYINT(1) NOT NULL,
    -- Composite PK: a product appears once per order (verified: 0 duplicates).
    -- order_id first, so "all items of an order" is a clustered range read.
    PRIMARY KEY (order_id, product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE product_pairs (
    pair_rank            INT UNSIGNED NOT NULL,     -- rank by lift among all pairs
    product_a_id         INT UNSIGNED NOT NULL,
    product_b_id         INT UNSIGNED NOT NULL,
    orders_together      INT UNSIGNED NOT NULL,
    orders_a             INT UNSIGNED NOT NULL,
    orders_b             INT UNSIGNED NOT NULL,
    support              DOUBLE NOT NULL,
    confidence_a_to_b    DOUBLE NOT NULL,
    confidence_b_to_a    DOUBLE NOT NULL,
    lift                 DOUBLE NOT NULL,
    name_jaccard         DOUBLE NOT NULL,
    name_overlap         DOUBLE NOT NULL,
    same_aisle           TINYINT(1) NOT NULL,
    is_trivial           TINYINT(1) NOT NULL,
    is_cross_department  TINYINT(1) NOT NULL,
    pair_type            VARCHAR(30) NOT NULL,
    PRIMARY KEY (pair_rank)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @@POST_LOAD@@
-- ===================== PART 2: foreign keys and indexes =======================
-- Foreign keys document the star schema and guard future loads.
ALTER TABLE dim_products
    ADD CONSTRAINT fk_products_aisle      FOREIGN KEY (aisle_id)      REFERENCES dim_aisles (aisle_id),
    ADD CONSTRAINT fk_products_department FOREIGN KEY (department_id) REFERENCES dim_departments (department_id);

ALTER TABLE fact_orders
    ADD CONSTRAINT fk_orders_customer FOREIGN KEY (user_id) REFERENCES dim_customers (user_id),
    ADD CONSTRAINT fk_orders_slot     FOREIGN KEY (slot_id) REFERENCES dim_day_hour (slot_id),
    -- Filter / group-by columns used by the analysis queries and views.
    ADD INDEX ix_orders_user_number (user_id, order_number),   -- LAG over a customer's orders
    ADD INDEX ix_orders_dow_hour (order_dow, order_hour_of_day);

ALTER TABLE fact_order_items
    ADD CONSTRAINT fk_items_order   FOREIGN KEY (order_id)   REFERENCES fact_orders (order_id),
    ADD CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    -- Covering index: product-level aggregates read only this index, not the table.
    ADD INDEX ix_items_product (product_id, reordered, add_to_cart_order);

ALTER TABLE product_pairs
    ADD CONSTRAINT fk_pairs_a FOREIGN KEY (product_a_id) REFERENCES dim_products (product_id),
    ADD CONSTRAINT fk_pairs_b FOREIGN KEY (product_b_id) REFERENCES dim_products (product_id),
    ADD INDEX ix_pairs_type_lift (pair_type, lift);

ALTER TABLE dim_customers ADD INDEX ix_customers_segment (segment);
ALTER TABLE dim_products  ADD INDEX ix_products_department (department_id, times_ordered);
