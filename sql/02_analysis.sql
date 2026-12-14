-- =============================================================================
-- FreshCart: 20 business queries (MySQL 8.0), grouped by leadership question.
-- Run all of them with:  .venv\Scripts\python src\04_run_analysis_sql.py
-- (full outputs are saved to outputs/sql_results/ and outputs/sql_analysis_results.md)
-- Conventions: reorder rate = reordered items / all items. Days are 'Day 0'-'Day 6'
-- (official mapping unpublished; Day 0 and Day 1 are assumed to be the weekend).
-- days_since_prior_order is capped at 30, so 30 means "30 or more".
-- Techniques used: multi-table JOINs, GROUP BY/HAVING, CASE, subqueries, CTEs
-- (incl. chained), ROW_NUMBER, RANK, DENSE_RANK, NTILE, LAG, LEAD,
-- SUM() OVER (running totals, % of total) and moving averages.
-- =============================================================================

-- =========================== Q1  WHO ARE OUR CUSTOMERS? =======================

-- Q1.1 Business question: How big is the business in this data?
-- Why it matters: Every later number is read against these totals.
-- Result (from actual run): 206,209 customers; 3,346,083 orders; 33,819,106 items; avg basket 10.11; reorder rate 0.5901 (59.0% of items are reorders).
SELECT COUNT(DISTINCT user_id)                         AS customers,
       COUNT(*)                                        AS orders,
       SUM(basket_size)                                AS items,
       ROUND(AVG(basket_size), 2)                      AS avg_basket_size,
       ROUND(SUM(reordered_items) / SUM(basket_size), 4) AS reorder_rate
FROM fact_orders;

-- Q1.2 Business question: What share of customers vs share of orders does each segment hold?
-- Why it matters: Shows which small groups carry the business and which large groups under-order.
-- Result (from actual run): Champions 15.1% of customers / 43.4% of orders; Loyal Regulars 22.2% / 26.7%; Stock-Up Shoppers 12.3% / 6.5% (basket 18.06);
--   Occasional 31.0% / 15.7%; At-Risk / Infrequent 19.5% / 7.8% (basket 6.90).
SELECT c.segment,
       COUNT(DISTINCT c.user_id)                                                       AS customers,
       ROUND(100 * COUNT(DISTINCT c.user_id) / SUM(COUNT(DISTINCT c.user_id)) OVER (), 1) AS pct_customers,
       COUNT(*)                                                                        AS orders,
       ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                                AS pct_orders,
       ROUND(AVG(o.basket_size), 2)                                                    AS avg_basket_size
FROM fact_orders o
JOIN dim_customers c ON c.user_id = o.user_id
GROUP BY c.segment
ORDER BY MIN(c.segment_sort);

-- Q1.3 Business question: How concentrated are orders across customer deciles?
-- Why it matters: If the top 10% of customers place a large share of orders, protecting them is priority one.
-- Result (from actual run): Decile 1 (37-100 orders each) places 35.2% of all orders; deciles 1-2 together 53.3%; the bottom 50% of customers only 18.3% (cum 81.7% after decile 5).
WITH cust AS (
    SELECT user_id, total_orders,
           NTILE(10) OVER (ORDER BY total_orders DESC, user_id) AS decile   -- decile 1 = most orders
    FROM dim_customers
)
SELECT decile,
       COUNT(*)                                                               AS customers,
       MIN(total_orders)                                                      AS min_orders,
       MAX(total_orders)                                                      AS max_orders,
       SUM(total_orders)                                                      AS orders,
       ROUND(100 * SUM(total_orders) / SUM(SUM(total_orders)) OVER (), 1)     AS pct_orders,
       ROUND(100 * SUM(SUM(total_orders)) OVER (ORDER BY decile)
                 / SUM(SUM(total_orders)) OVER (), 1)                          AS cum_pct_orders
FROM cust
GROUP BY decile
ORDER BY decile;

-- Q1.4 Business question: How does each segment behave compared with the average customer?
-- Why it matters: Turns segment labels into concrete behaviour (rhythm, basket, loyalty) we can target.
-- Result (from actual run): Champions: 2.88x the average customer's orders, avg median gap 5.4 days; Stock-Up Shoppers: basket index 1.81 (18.1 items);
--   At-Risk / Infrequent: 0.40x orders, 27.9-day gap, basket index 0.69, reorder ratio 0.384 vs 0.691 for Champions.
WITH overall AS (           -- subquery-style CTE with the customer-level averages
    SELECT AVG(total_orders) AS avg_orders, AVG(avg_basket_size) AS avg_basket,
           AVG(median_days_between_orders) AS avg_gap, AVG(reorder_ratio) AS avg_reorder
    FROM dim_customers
)
SELECT c.segment,
       ROUND(AVG(c.total_orders), 1)                              AS avg_orders,
       ROUND(AVG(c.median_days_between_orders), 1)                AS avg_median_gap_days,
       ROUND(AVG(c.avg_basket_size), 1)                           AS avg_basket,
       ROUND(AVG(c.reorder_ratio), 3)                             AS avg_reorder_ratio,
       ROUND(AVG(c.total_orders) / MAX(ov.avg_orders), 2)         AS orders_index_vs_avg,
       ROUND(AVG(c.avg_basket_size) / MAX(ov.avg_basket), 2)      AS basket_index_vs_avg
FROM dim_customers c
CROSS JOIN overall ov
GROUP BY c.segment
ORDER BY MIN(c.segment_sort);

-- =========================== Q2  WHEN DO CUSTOMERS ORDER? =====================

-- Q2.1 Business question: What % of orders arrives in each hour, and by when is half the day's demand in?
-- Why it matters: The running cumulative % tells Operations when to have riders on shift.
-- Result (from actual run): Busiest hour 10:00 (8.44% of orders); half of all orders are in by 13:00-13:59 (cumulative 51.1%); only 2.7% arrive before 07:00.
WITH h AS (
    SELECT order_hour_of_day AS hr, COUNT(*) AS orders
    FROM fact_orders
    GROUP BY order_hour_of_day
)
SELECT hr,
       orders,
       ROUND(100 * orders / SUM(orders) OVER (), 2)                                          AS pct_orders,
       ROUND(100 * SUM(orders) OVER (ORDER BY hr ROWS UNBOUNDED PRECEDING) / SUM(orders) OVER (), 1) AS cum_pct_orders
FROM h
ORDER BY hr;

-- Q2.2 Business question: Which 10 day-hour slots are the busiest?
-- Why it matters: These slots need the most delivery capacity (riders, pickers, dark-store staff).
-- Result (from actual run): All top 10 slots are on Day 0 / Day 1 (weekend*). #1 Day 1 10:00 with 54,719 orders (1.64%); #2 Day 0 14:00 (53,077).
WITH slots AS (
    SELECT order_dow, order_hour_of_day, COUNT(*) AS orders
    FROM fact_orders
    GROUP BY order_dow, order_hour_of_day
), ranked AS (
    SELECT order_dow, order_hour_of_day, orders,
           RANK() OVER (ORDER BY orders DESC)                AS slot_rank,
           ROUND(100 * orders / SUM(orders) OVER (), 2)      AS pct_orders
    FROM slots
)
SELECT CONCAT('Day ', order_dow)                              AS day_label,
       CONCAT(LPAD(order_hour_of_day, 2, '0'), ':00')         AS hour_label,
       CASE WHEN order_dow IN (0, 1) THEN 'Weekend*' ELSE 'Weekday' END AS day_type,
       orders, pct_orders, slot_rank
FROM ranked
WHERE slot_rank <= 10
ORDER BY slot_rank;

-- Q2.3 Business question: Do segments shop at different times of day and week?
-- Why it matters: Targeted pushes should land when each segment actually shops.
-- Result (from actual run): Segments keep similar clocks: afternoon is 39.5-43.4% of orders for every segment; Champions are the most morning-heavy
--   (10.3% early morning + 25.7% morning) and Stock-Up Shoppers the most weekend-heavy (39.6% on Day 0/1).
SELECT c.segment,
       COUNT(*) AS orders,
       ROUND(100 * SUM(CASE WHEN o.time_of_day = 'Early Morning' THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_early_morning,
       ROUND(100 * SUM(CASE WHEN o.time_of_day = 'Morning'       THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_morning,
       ROUND(100 * SUM(CASE WHEN o.time_of_day = 'Afternoon'     THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_afternoon,
       ROUND(100 * SUM(CASE WHEN o.time_of_day = 'Evening'       THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_evening,
       ROUND(100 * SUM(CASE WHEN o.time_of_day = 'Night'         THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_night,
       ROUND(100 * AVG(o.is_weekend), 1)                                                           AS pct_weekend
FROM fact_orders o
JOIN dim_customers c ON c.user_id = o.user_id
GROUP BY c.segment
ORDER BY MIN(c.segment_sort);

-- Q2.4 Business question: How does the hourly demand curve differ between weekend and weekday days?
-- Why it matters: A 3-hour moving average smooths noise so shift plans follow the real curve.
-- Result (from actual run): Per day, the weekend* curve peaks at 10:00 with 50,982 orders vs the weekday peak of 36,101 (10:00); the 3-hour moving average
--   stays above 34,000 on weekdays from 10:00 to 15:00.
WITH h AS (
    SELECT is_weekend, order_hour_of_day AS hr,
           COUNT(*) / CASE WHEN is_weekend = 1 THEN 2 ELSE 5 END AS orders_per_day   -- 2 weekend days, 5 weekdays
    FROM fact_orders
    GROUP BY is_weekend, order_hour_of_day
)
SELECT CASE WHEN is_weekend = 1 THEN 'Weekend* (Day 0-1)' ELSE 'Weekday (Day 2-6)' END AS day_type,
       hr,
       ROUND(orders_per_day)                                                       AS orders_per_day,
       ROUND(AVG(orders_per_day) OVER (PARTITION BY is_weekend ORDER BY hr
                                       ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING))  AS moving_avg_3h
FROM h
ORDER BY day_type, hr;

-- =========================== Q3  WHAT DO CUSTOMERS BUY? =======================

-- Q3.1 Business question: Which departments carry at least 1% of all items, and how much each?
-- Why it matters: Category teams should focus on the departments that move volume.
-- Result (from actual run): 15 departments carry >= 1% of items. Produce 9,888,378 items (29.9% of these departments), Dairy Eggs 5,631,067 (17.0%), Snacks 9.1%.
SELECT d.department_label,
       COUNT(*)                                                           AS products,
       SUM(p.times_ordered)                                               AS items,
       ROUND(100 * SUM(p.times_ordered) / SUM(SUM(p.times_ordered)) OVER (), 1) AS pct_items_of_listed
FROM dim_products p
JOIN dim_departments d ON d.department_id = p.department_id
WHERE d.is_missing_category = 0
GROUP BY d.department_label
HAVING SUM(p.times_ordered) >= 0.01 * (SELECT SUM(times_ordered) FROM dim_products)   -- subquery threshold
ORDER BY items DESC;

-- Q3.2 Business question: How few products drive 80% of all items sold (Pareto)?
-- Why it matters: Availability of this short list matters more than breadth of the long tail.
-- Result (from actual run): 4,559 of 49,685 products sold (9.2%) drive 80% of all items.
WITH sold AS (                                    -- CTE 1: products that sold at least once
    SELECT product_id, times_ordered FROM dim_products WHERE times_ordered > 0
), running AS (                                   -- CTE 2 (chained): running total, largest first
    SELECT product_id, times_ordered,
           ROW_NUMBER() OVER (ORDER BY times_ordered DESC, product_id)          AS rn,
           SUM(times_ordered) OVER (ORDER BY times_ordered DESC, product_id)    AS cum_items,
           SUM(times_ordered) OVER ()                                           AS total_items,
           COUNT(*) OVER ()                                                     AS total_products
    FROM sold
)
SELECT MIN(rn)                                   AS products_for_80pct_items,
       MAX(total_products)                       AS products_sold,
       ROUND(100 * MIN(rn) / MAX(total_products), 1) AS pct_of_products
FROM running
WHERE cum_items >= 0.8 * total_items;

-- Q3.3 Business question: How big are baskets?
-- Why it matters: Basket-size bands show where a "add 1-2 items" nudge has the most room.
-- Result (from actual run): 45.0% of orders have 7 items or fewer (17.1% have 1-3); 70.9% have 12 or fewer; only 9.5% exceed 20 items.
WITH b AS (
    SELECT CASE WHEN basket_size <= 3  THEN '01-03'
                WHEN basket_size <= 7  THEN '04-07'
                WHEN basket_size <= 12 THEN '08-12'
                WHEN basket_size <= 20 THEN '13-20'
                WHEN basket_size <= 30 THEN '21-30'
                ELSE '31+' END AS basket_band,
           COUNT(*) AS orders
    FROM fact_orders
    GROUP BY basket_band
)
SELECT basket_band, orders,
       ROUND(100 * orders / SUM(orders) OVER (), 1)                         AS pct_orders,
       ROUND(100 * SUM(orders) OVER (ORDER BY basket_band) / SUM(orders) OVER (), 1) AS cum_pct_orders
FROM b
ORDER BY basket_band;

-- =========================== Q4  WHAT DO CUSTOMERS REORDER? ===================

-- Q4.1 Business question: Which departments have the highest reorder rate (min. 100,000 items)?
-- Why it matters: High-reorder departments are the habit engine; low ones need discovery tactics.
-- Result (from actual run): Dairy Eggs 0.670, Beverages 0.654, Produce 0.651 lead; Pantry 0.347 and Personal Care 0.322 trail (18 departments pass the 100,000-item filter).
SELECT d.department_label,
       COUNT(*)                               AS items,
       SUM(i.reordered)                       AS reordered_items,
       ROUND(SUM(i.reordered) / COUNT(*), 3)  AS reorder_rate
FROM fact_order_items i
JOIN dim_products p    ON p.product_id = i.product_id
JOIN dim_departments d ON d.department_id = p.department_id
GROUP BY d.department_label
HAVING COUNT(*) >= 100000
ORDER BY reorder_rate DESC;

-- Q4.2 Business question: What are the top 3 products per department by reorder rate (min. 5,000 orders)?
-- Why it matters: These are the habit anchors to feature in "buy again" and subscriptions per category.
-- Result (from actual run): 51 rows from 18 departments (Bulk, International and Personal Care have only 2 products with 5,000+ orders). Highest: Dairy Eggs 'Whole Organic Omega 3 Milk' 0.860; Beverages sparkling waters ~0.81;
--   Bakery 'Organic Honey Sweet Whole Wheat Bread' 0.803. Milk, water and bread are the habit anchors per category.
WITH ranked AS (
    SELECT d.department_label, p.product_name, p.times_ordered, p.reorder_rate,
           ROW_NUMBER() OVER (PARTITION BY p.department_id ORDER BY p.reorder_rate DESC, p.times_ordered DESC) AS rn
    FROM dim_products p
    JOIN dim_departments d ON d.department_id = p.department_id
    WHERE p.times_ordered >= 5000 AND d.is_missing_category = 0
)
SELECT department_label, rn AS rank_in_department, product_name, times_ordered,
       ROUND(reorder_rate, 3) AS reorder_rate
FROM ranked
WHERE rn <= 3
ORDER BY department_label, rn;

-- Q4.3 Business question: How does the share of reordered items change as customers place more orders?
-- Why it matters: Shows how fast habits form, i.e. which order number to protect.
-- Result (from actual run): Reorder rate 0.000 on order 1 (by definition), 0.272 on order 2, 0.386 on order 3, 0.588 on orders 6-10 and 0.830 on orders 51-100;
--   basket size stays flat (9.69-10.32). Loyalty grows the share of repeat items, not the basket.
SELECT CASE WHEN order_number = 1   THEN '001'
            WHEN order_number = 2   THEN '002'
            WHEN order_number = 3   THEN '003'
            WHEN order_number <= 5  THEN '004-005'
            WHEN order_number <= 10 THEN '006-010'
            WHEN order_number <= 20 THEN '011-020'
            WHEN order_number <= 50 THEN '021-050'
            ELSE '051-100' END                            AS order_number_band,
       COUNT(*)                                           AS orders,
       ROUND(SUM(reordered_items) / SUM(basket_size), 3)  AS reorder_rate,
       ROUND(AVG(basket_size), 2)                         AS avg_basket
FROM fact_orders
GROUP BY order_number_band
ORDER BY order_number_band;

-- Q4.4 Business question: Do customers' gaps between orders shorten or lengthen over time (LAG)?
-- Why it matters: A shrinking gap means a habit is forming; a growing gap is an early churn signal.
-- Result (from actual run): Average gap falls from 15.3 days (orders 2-3) to 6.5 days (orders 21+) and the share of 30+ gaps from 23.0% to 1.7%.
--   Within a customer, gaps shorten (42-44%) about as often as they lengthen (43-46%): the trend is mostly frequent customers
--   reaching high order numbers, so a lengthening gap is a customer-level warning sign worth tracking.
WITH g AS (
    SELECT user_id, order_number,
           days_since_prior_order                                                         AS gap,
           LAG(days_since_prior_order) OVER (PARTITION BY user_id ORDER BY order_number)  AS prev_gap
    FROM fact_orders
    WHERE order_number >= 2                  -- first orders have no gap
)
SELECT CASE WHEN order_number <= 3  THEN '02-03'
            WHEN order_number <= 5  THEN '04-05'
            WHEN order_number <= 10 THEN '06-10'
            WHEN order_number <= 20 THEN '11-20'
            ELSE '21+' END                                                AS order_number_band,
       COUNT(*)                                                           AS orders,
       ROUND(AVG(gap), 1)                                                 AS avg_gap_days,
       ROUND(100 * AVG(gap = 30), 1)                                      AS pct_gap_30plus,
       ROUND(100 * AVG(CASE WHEN prev_gap IS NOT NULL THEN gap < prev_gap END), 1) AS pct_shorter_than_previous,
       ROUND(100 * AVG(CASE WHEN prev_gap IS NOT NULL THEN gap > prev_gap END), 1) AS pct_longer_than_previous
FROM g
GROUP BY order_number_band
ORDER BY order_number_band;

-- Q4.5 Business question: Are items added to the cart first more likely to be reorders?
-- Why it matters: Early cart positions reveal "autopilot" staples; later positions are discovery.
-- Result (from actual run): Reorder rate 0.679 at cart position 1 and 0.677 at position 2, falling to 0.516 at positions 11-20 and 0.452 at 21+.
SELECT CASE WHEN add_to_cart_order = 1  THEN '01'
            WHEN add_to_cart_order = 2  THEN '02'
            WHEN add_to_cart_order <= 5 THEN '03-05'
            WHEN add_to_cart_order <= 10 THEN '06-10'
            WHEN add_to_cart_order <= 20 THEN '11-20'
            ELSE '21+' END                         AS cart_position_band,
       COUNT(*)                                    AS items,
       ROUND(SUM(reordered) / COUNT(*), 3)         AS reorder_rate
FROM fact_order_items
GROUP BY cart_position_band
ORDER BY cart_position_band;

-- Q4.6 Business question: Which high-volume products have the strongest repeat buying (habit products)?
-- Why it matters: Habit products bring customers back; they belong in "buy again", subscriptions and never out of stock.
-- Result (from actual run): 5,446 habit products carry 68.0% of all items. Top by volume: Banana (491,291 orders, 75.1% of buyers repeat), Bag of Organic Bananas,
--   Organic Strawberries, Organic Baby Spinach, Organic Hass Avocado; Organic Whole Milk is the top non-produce habit product.
-- is_habit_product = top quartile on volume AND on repeat-customer share (src/01b_features.py).
WITH habit AS (
    SELECT p.product_name, d.department_label, p.times_ordered, p.repeat_customer_share, p.reorder_rate
    FROM dim_products p
    JOIN dim_departments d ON d.department_id = p.department_id
    WHERE p.is_habit_product = 1
), totals AS (
    SELECT COUNT(*) AS habit_products,
           SUM(times_ordered) / (SELECT SUM(times_ordered) FROM dim_products) AS habit_share_of_items
    FROM habit
)
SELECT DENSE_RANK() OVER (ORDER BY h.times_ordered DESC) AS volume_rank,
       h.product_name, h.department_label, h.times_ordered,
       ROUND(h.repeat_customer_share, 3) AS repeat_customer_share,
       ROUND(h.reorder_rate, 3)          AS reorder_rate,
       t.habit_products, ROUND(t.habit_share_of_items, 3) AS habit_share_of_items
FROM habit h
CROSS JOIN totals t
ORDER BY volume_rank
LIMIT 10;

-- =========================== Q5  WHAT IS BOUGHT TOGETHER? =====================

-- Q5.1 Business question: Which cross-department product pairs are bought together far more than chance?
-- Why it matters: High-lift complements are the best bundle and "frequently bought together" candidates.
-- Result (from actual run): Original Potato Chips + French Onion Dip lift 129.3 (566 orders); Hot Dog Buns + Beef Franks 69.0 (988); tortilla chips + salsa 43.6-65.2;
--   Roasted Pine Nut Hummus + Pita Chips 46.3 (1,545 orders); Eggo Waffles + Original Syrup 45.3.
SELECT pa.product_name AS product_a, da.department_label AS department_a,
       pb.product_name AS product_b, db.department_label AS department_b,
       pp.orders_together,
       ROUND(pp.lift, 1)              AS lift,
       ROUND(pp.confidence_a_to_b, 3) AS confidence_a_to_b,
       ROUND(pp.confidence_b_to_a, 3) AS confidence_b_to_a
FROM product_pairs pp
JOIN dim_products pa ON pa.product_id = pp.product_a_id
JOIN dim_products pb ON pb.product_id = pp.product_b_id
JOIN dim_departments da ON da.department_id = pa.department_id
JOIN dim_departments db ON db.department_id = pb.department_id
WHERE pp.pair_type = 'Cross-department complement'
ORDER BY pp.lift DESC
LIMIT 10;

-- Q5.2 Business question: For our 5 best-selling products, what is the most likely add-on?
-- Why it matters: The highest-confidence partner of a best-seller is the easiest cross-sell to ship.
-- Result (from actual run): Every best-seller's top add-on is another fresh staple with low lift (1.44-2.48): e.g. Organic Hass Avocado -> Bag of Organic Bananas,
--   confidence 0.293. Good for 'customers also buy', not for bundles.
WITH both_dirs AS (                    -- pairs are stored once (a<b); unfold both directions
    SELECT product_a_id AS src, product_b_id AS dst, orders_together, confidence_a_to_b AS confidence, lift
    FROM product_pairs WHERE is_trivial = 0
    UNION ALL
    SELECT product_b_id, product_a_id, orders_together, confidence_b_to_a, lift
    FROM product_pairs WHERE is_trivial = 0
), top5 AS (
    SELECT product_id, product_name, times_ordered
    FROM dim_products ORDER BY times_ordered DESC LIMIT 5
), ranked AS (
    SELECT t.product_name AS best_seller, t.times_ordered, b.dst, b.orders_together, b.confidence, b.lift,
           ROW_NUMBER() OVER (PARTITION BY b.src ORDER BY b.confidence DESC) AS rn
    FROM both_dirs b
    JOIN top5 t ON t.product_id = b.src
)
SELECT r.best_seller, p.product_name AS most_likely_add_on, r.orders_together,
       ROUND(r.confidence, 3) AS confidence, ROUND(r.lift, 2) AS lift
FROM ranked r
JOIN dim_products p ON p.product_id = r.dst
WHERE r.rn = 1
ORDER BY r.times_ordered DESC;

-- =========================== Q6  WHAT SHOULD WE DO NEXT? ======================

-- Q6.1 Business question: Which segments show a "slowing down" signal in their most recent order (LEAD)?
-- Why it matters: Customers whose latest gap hit the 30+ cap are the win-back target list.
-- Result (from actual run): Latest gap at the 30+ cap: At-Risk / Infrequent 62.6% (25,167 customers), Stock-Up Shoppers 44.5% (11,255), Occasional 22.1% (14,152),
--   Loyal Regulars 15.4% (7,032), Champions 5.7% (1,778). 59,384 customers in total form the win-back list.
WITH o AS (
    SELECT user_id, order_number, days_since_prior_order AS gap,
           LEAD(order_number) OVER (PARTITION BY user_id ORDER BY order_number) AS next_order
    FROM fact_orders
)
SELECT c.segment,
       COUNT(*)                         AS customers,
       ROUND(AVG(o.gap), 1)             AS avg_latest_gap_days,
       SUM(o.gap = 30)                  AS customers_latest_gap_30plus,
       ROUND(100 * AVG(o.gap = 30), 1)  AS pct_latest_gap_30plus
FROM o
JOIN dim_customers c ON c.user_id = o.user_id
WHERE o.next_order IS NULL               -- LEAD is NULL only on a customer's latest order
GROUP BY c.segment
ORDER BY MIN(c.segment_sort);
