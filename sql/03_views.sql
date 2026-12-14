-- =============================================================================
-- FreshCart: summary views that feed Power BI (exported by src/03_export_powerbi.py)
--
-- Design rule: Power BI gets small, additive summary tables instead of the
-- 33.8M-row item fact. Counts and sums (not pre-computed ratios) are exported,
-- so DAX can recompute any ratio correctly under any slicer selection.
-- Conventions: reorder rate = reordered items / all items; day labels are
-- 'Day 0'-'Day 6' (official mapping unpublished; Day 0/1 assumed weekend).
-- =============================================================================

-- One-row headline KPIs (used to cross-check the Power BI cards and the README).
CREATE OR REPLACE VIEW v_kpis AS
SELECT
    (SELECT COUNT(*) FROM dim_customers)                                   AS customers,
    COUNT(*)                                                               AS orders,
    SUM(o.basket_size)                                                     AS items,
    SUM(o.basket_size) / COUNT(*)                                          AS avg_basket_size,
    SUM(o.reordered_items) / SUM(o.basket_size)                            AS reorder_rate,
    AVG(o.days_since_prior_order)                                          AS avg_days_between_orders,  -- lower bound (cap at 30)
    SUM(CASE WHEN d.is_peak = 1 THEN 1 ELSE 0 END) / COUNT(*)              AS share_orders_peak_slots,
    SUM(CASE WHEN o.is_weekend = 1 THEN 1 ELSE 0 END) / COUNT(*)           AS share_orders_weekend
FROM fact_orders o
JOIN dim_day_hour d ON d.slot_id = o.slot_id;

-- Segment profile: size, share of customers vs share of orders, behaviour.
CREATE OR REPLACE VIEW v_segment_summary AS
WITH seg_orders AS (
    SELECT c.segment,
           COUNT(*)                                                       AS orders,
           SUM(o.basket_size)                                             AS items,
           SUM(o.reordered_items)                                         AS reordered_items,
           SUM(CASE WHEN o.is_first_order = 0 THEN o.basket_size END)     AS nonfirst_items,
           SUM(CASE WHEN o.is_first_order = 0 THEN o.reordered_items END) AS nonfirst_reordered_items,
           SUM(CASE WHEN o.is_weekend = 1 THEN 1 ELSE 0 END)              AS weekend_orders
    FROM fact_orders o
    JOIN dim_customers c ON c.user_id = o.user_id
    GROUP BY c.segment
), seg_customers AS (
    SELECT segment, MIN(segment_sort) AS segment_sort, COUNT(*) AS customers,
           AVG(median_days_between_orders) AS avg_median_gap_days,
           AVG(share_gaps_capped)          AS avg_share_gaps_capped
    FROM dim_customers
    GROUP BY segment
)
SELECT sc.segment, sc.segment_sort, sc.customers,
       sc.customers / SUM(sc.customers) OVER ()                AS share_of_customers,
       so.orders,
       so.orders / SUM(so.orders) OVER ()                      AS share_of_orders,
       so.items,
       so.items / SUM(so.items) OVER ()                        AS share_of_items,
       so.orders / sc.customers                                AS orders_per_customer,
       so.items / so.orders                                    AS avg_basket_size,
       so.reordered_items / so.items                           AS reorder_rate,
       so.nonfirst_reordered_items / so.nonfirst_items         AS reorder_rate_after_first,
       so.weekend_orders / so.orders                           AS weekend_share,
       sc.avg_median_gap_days, sc.avg_share_gaps_capped
FROM seg_customers sc
JOIN seg_orders so ON so.segment = sc.segment;

-- Main Power BI fact: segment x weekly slot, additive counts only.
CREATE OR REPLACE VIEW v_segment_slot AS
SELECT c.segment,
       o.slot_id,
       COUNT(*)                                                       AS orders,
       SUM(o.basket_size)                                             AS items,
       SUM(o.reordered_items)                                         AS reordered_items,
       SUM(o.is_first_order)                                          AS first_orders,
       SUM(o.days_since_prior_order)                                  AS gap_days_sum,     -- NULLs (first orders) ignored
       COUNT(o.days_since_prior_order)                                AS gap_count,
       SUM(o.gap_capped)                                              AS capped_gaps
FROM fact_orders o
JOIN dim_customers c ON c.user_id = o.user_id
GROUP BY c.segment, o.slot_id;

-- Day x hour heatmap with rank and running cumulative share of orders.
CREATE OR REPLACE VIEW v_day_hour_heatmap AS
SELECT d.slot_id, d.order_dow, d.day_label, d.order_hour_of_day, d.hour_label, d.time_of_day,
       d.is_weekend, d.orders, d.share_of_orders, d.slot_rank, d.is_peak,
       SUM(d.share_of_orders) OVER (ORDER BY d.slot_rank)       AS cumulative_share_by_rank
FROM dim_day_hour d;

-- Department summary (the 'missing' department is kept but flagged so
-- visuals can filter it out of rankings).
CREATE OR REPLACE VIEW v_department_summary AS
SELECT d.department_id, d.department_label, d.is_missing_category,
       COUNT(*)                                                   AS products,
       SUM(p.times_ordered)                                       AS items,
       SUM(p.times_ordered) / SUM(SUM(p.times_ordered)) OVER ()  AS share_of_items,
       SUM(p.reorder_rate * p.times_ordered) / SUM(p.times_ordered) AS reorder_rate,
       RANK() OVER (ORDER BY SUM(p.times_ordered) DESC)          AS volume_rank
FROM dim_products p
JOIN dim_departments d ON d.department_id = p.department_id
WHERE p.times_ordered > 0
GROUP BY d.department_id, d.department_label, d.is_missing_category;

CREATE OR REPLACE VIEW v_aisle_summary AS
SELECT a.aisle_id, a.aisle_label, d.department_label, a.is_missing_category,
       SUM(p.times_ordered)                                        AS items,
       SUM(p.times_ordered) / SUM(SUM(p.times_ordered)) OVER ()   AS share_of_items,
       SUM(p.reorder_rate * p.times_ordered) / SUM(p.times_ordered) AS reorder_rate,
       RANK() OVER (ORDER BY SUM(p.times_ordered) DESC)           AS volume_rank
FROM dim_products p
JOIN dim_aisles a      ON a.aisle_id = p.aisle_id
JOIN dim_departments d ON d.department_id = p.department_id
WHERE p.times_ordered > 0
GROUP BY a.aisle_id, a.aisle_label, d.department_label, a.is_missing_category;

-- Product dimension for Power BI: every ordered product with labels, ranks
-- and the 'habit product' flag (top-quartile volume AND top-quartile repeat
-- buying, computed once in src/01b_features.py so every tool agrees).
-- NTILE quartiles are kept as descriptive columns for filtering.
CREATE OR REPLACE VIEW v_top_products AS
WITH ranked AS (
    SELECT p.product_id, p.product_name, p.aisle_id, a.aisle_label, p.department_id, d.department_label,
           p.is_missing_category, p.times_ordered, p.unique_customers, p.reorder_rate,
           p.repeat_customer_share, p.avg_add_to_cart_position, p.is_habit_product,
           NTILE(4) OVER (ORDER BY p.times_ordered)                AS volume_quartile,
           NTILE(4) OVER (ORDER BY p.repeat_customer_share)        AS repeat_quartile,
           ROW_NUMBER() OVER (ORDER BY p.times_ordered DESC)       AS overall_rank,
           ROW_NUMBER() OVER (PARTITION BY p.department_id ORDER BY p.times_ordered DESC) AS rank_in_department
    FROM dim_products p
    JOIN dim_aisles a      ON a.aisle_id = p.aisle_id
    JOIN dim_departments d ON d.department_id = p.department_id
    WHERE p.times_ordered > 0
)
SELECT r.* FROM ranked r;

-- Product x segment fact (lets the segment slicer filter product/department visuals).
CREATE OR REPLACE VIEW v_product_segment AS
SELECT i.product_id, c.segment,
       COUNT(*)          AS items,
       SUM(i.reordered)  AS reordered_items
FROM fact_order_items i
JOIN fact_orders o   ON o.order_id = i.order_id
JOIN dim_customers c ON c.user_id = o.user_id
GROUP BY i.product_id, c.segment;

-- Product pairs with names, excluding near-duplicate variants; rank inside each pair type.
CREATE OR REPLACE VIEW v_product_pairs AS
SELECT pp.pair_type,
       DENSE_RANK() OVER (PARTITION BY pp.pair_type ORDER BY pp.lift DESC) AS rank_in_type,
       pa.product_name AS product_a, aa.aisle_label AS aisle_a, da.department_label AS department_a,
       pb.product_name AS product_b, ab.aisle_label AS aisle_b, db.department_label AS department_b,
       pp.orders_together, pp.support, pp.confidence_a_to_b, pp.confidence_b_to_a, pp.lift,
       pp.is_cross_department
FROM product_pairs pp
JOIN dim_products pa    ON pa.product_id = pp.product_a_id
JOIN dim_products pb    ON pb.product_id = pp.product_b_id
JOIN dim_aisles aa      ON aa.aisle_id = pa.aisle_id
JOIN dim_aisles ab      ON ab.aisle_id = pb.aisle_id
JOIN dim_departments da ON da.department_id = pa.department_id
JOIN dim_departments db ON db.department_id = pb.department_id
WHERE pp.is_trivial = 0;

-- Customer-level table for distributions and the segment slicer.
CREATE OR REPLACE VIEW v_customer_summary AS
SELECT c.user_id, c.segment, c.segment_sort, c.total_orders, c.total_items, c.avg_basket_size,
       c.median_days_between_orders, c.avg_days_between_orders, c.reorder_ratio,
       c.weekend_order_share, c.favourite_department, c.preferred_time_of_day,
       NTILE(10) OVER (ORDER BY c.total_orders DESC, c.user_id) AS order_decile
FROM dim_customers c;
