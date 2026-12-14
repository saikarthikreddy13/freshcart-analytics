# Data Quality Report — FreshCart (Instacart 2017 data)

Generated automatically by `src/01_clean.py`; every number below comes from that run (raw values in `outputs/clean_stats.json`).

## 1. Checks, findings and actions

| # | Table | Check | Finding | Action taken | Reason |
|---|---|---|---|---|---|
| 1 | orders | Duplicate order_id / duplicate rows | 0 duplicate order_ids, 0 duplicate rows, 0 duplicate (user_id, order_number) | None needed | Keys are unique, so order_id is a valid primary key. |
| 2 | orders | order_number sequence per customer | 0 customers with gaps; every customer has 4-100 orders (median 10) | None needed | Sequences are complete, so order_number can be trusted for 'nth order' analysis. |
| 3 | orders | Value ranges | order_dow [0, 6], hour [0, 23], days_since_prior [0.0, 30.0]; 0 non-integer day values | Stored dow/hour as int8 and days as float (NaN allowed) | All values are inside their valid ranges. |
| 4 | orders | Quirk 1: eval_set = 'test' orders | 75,000 test orders (2.19% of orders), 0 of them have products. Each is the customer's last order (0 holdout orders are not last). 75,000 customers have a test order, 131,209 a train order, 0 both. | Excluded from fact_orders and all basket/KPI analysis; kept only in the raw file | A test order has no items, so it has no basket, departments or reorders. Keeping it would make 'Orders' disagree between pages (orders with items vs all orders). |
| 5 | orders | Quirk 2: null days_since_prior_order | 206,209 nulls (6.03%); 0 nulls outside first orders, 0 first orders with a value | Kept as NULL; added is_first_order flag; gaps are averaged over non-first orders only | A first order has no previous order, so the null is structural. Filling it with 0 or a mean would invent a gap. |
| 6 | orders | Quirk 3: days_since_prior_order capped at 30 | 369,323 orders sit exactly at 30 (10.80% of all orders, 11.49% of non-first orders); counts at 27-30: {27: 22013, 28: 26777, 29: 19191, 30: 369323} | Kept 30 but treat it as '30 or more'; added gap_capped flag; prefer medians; averages are reported as lower bounds | The spike at exactly 30 (vs. its neighbours) shows a cap. True gaps above 30 are unknown, so the mean gap is understated and we cannot measure true churn (customers who stopped ordering). |
| 7 | orders | Quirk 4: customers are a 4-100 order sample | 206,209 customers, min 4 and max 100 orders each; zero one-time customers | Segments built on frequency/gap/basket among repeat customers, not 'new vs repeat' | There are no one-time buyers, so retention rates look better than a full population would. Findings describe engaged customers. |
| 8 | orders | Quirk 6: unpublished order_dow mapping | Orders by day: {0: 600905, 1: 587478, 2: 467260, 3: 436972, 4: 426339, 5: 453368, 6: 448761}. Days 0 and 1 are clearly the two busiest days. | Days labelled 'Day 0'-'Day 6'. is_weekend = Day 0 or Day 1 (ASSUMPTION, stated everywhere) | Grocery demand typically peaks at the weekend, and Days 0-1 are the two highest-volume days. We never claim 0 = Sunday as fact. |
| 9 | order_products | Duplicate (order_id, product_id) | prior: 0, train: 0 | None needed | Each product appears once per order, so (order_id, product_id) is a valid composite key. |
| 10 | order_products | Orphan keys | Orphan order_ids: prior 0, train 0. Orphan product_ids: prior 0, train 0. Items whose order has a different eval_set: prior 0, train 0 | None needed; foreign keys enforced in MySQL | Referential integrity holds, so every join is lossless. |
| 11 | order_products | Value ranges and cart sequence | reordered values prior [0, 1], train [0, 1]; add_to_cart_order 1-145; 0 orders whose cart positions are not exactly 1..n | Stored reordered as int8, add_to_cart_order as int16 | Values are valid; the int16 type is needed because positions exceed 127. |
| 12 | order_products | Logical consistency | 0 prior/train orders have no items; 0 items in first orders are flagged as reorders | None needed | The reordered flag is consistent with order history. |
| 13 | products | Nulls, duplicate names, orphan aisle/department | 0 null names; 100 case-insensitive duplicate names; 0 orphan aisle_ids; 0 orphan department_ids; 1 name(s) with a broken character (U+FFFD) in the source file | Trimmed whitespace; kept duplicate names (product_id is the key); left the broken character as-is | Duplicate names are separate catalogue entries with their own ids; one unreadable character does not affect any metric. |
| 14 | products | Quirk 5: 'missing' aisle and department | 1,258 products in department 'missing' and 1,258 in aisle 'missing' (1258 in both). They account for 77,396 items (0.23% of all items). | Kept (real purchases); relabelled as 'Unknown' with is_missing_category flag; excluded from department/aisle rankings and from 'favourite department' | Dropping them would understate basket size and reorders, but ranking an 'Unknown' department would mislead category owners. |
| 15 | products | Products never ordered | 3 of 49,688 products never appear in an order | Kept in dim_products with times_ordered = 0 and reorder_rate NULL | A dimension should list the full catalogue; NULL avoids a fake 0% reorder rate. |
| 16 | fact_orders | Outliers: basket size | Q1=5, Q3=14, IQR upper fence=27.5: 110,280 orders above it (3.30%); |z|>3: 50,573 orders; range 1-145 items | Flagged (basket_outlier_iqr, basket_outlier_z3), not deleted; medians reported next to means | Large baskets are plausible (stock-up shops) and are real demand; deleting them would understate volume. |
| 17 | fact_orders | Outliers: days between orders | Q1=4, Q3=15, IQR upper fence=31.5; 0 values above it (the cap at 30 keeps every value inside the fence) | No flag needed beyond gap_capped | Because of the cap the tail is cut off; the cap, not outliers, is the real limitation. |

## 2. Row reconciliation (raw → clean)

| Table | Raw rows | Clean rows | Difference | Explanation |
|---|---:|---:|---:|---|
| orders → fact_orders | 3,421,083 | 3,346,083 | 75,000 | the 75,000 test orders (no products) were excluded; nothing else removed |
| order_products prior + train → fact_order_items | 33,819,106 | 33,819,106 | 0 | prior and train combined; no duplicates or orphans |
| products → dim_products | 49,688 | 49,688 | 0 | all products kept, including never-ordered and 'missing' |
| customers (distinct user_id) → dim_customers | 206,209 | 206,209 | 0 | every customer has at least 3 orders with items |
| aisles / departments | 134 / 21 | 134 / 21 | 0 | 'missing' relabelled 'Unknown', not dropped |

## 3. Engineered features

| Level | Feature | Definition |
|---|---|---|
| Order | basket_size | number of products in the order |
| Order | reorder_share | reordered items ÷ basket_size (always 0 for a first order) |
| Order | time_of_day | `np.select`: Early Morning 05-08, Morning 09-11, Afternoon 12-16, Evening 17-20, Night 21-04 |
| Order | is_weekend | Day 0 or Day 1 (**assumption**, see check on quirk 6) |
| Order | is_first_order, gap_capped | order_number = 1; days_since_prior_order = 30 (means 30+) |
| Order | basket_outlier_iqr, basket_outlier_z3 | above Q3 + 1.5·IQR; \|z\| > 3 |
| Customer | total_orders, total_items, avg/median_basket_size | over orders with items |
| Customer | avg/median_days_between_orders | over non-first orders; 30 = 30+, so averages are lower bounds |
| Customer | reorder_ratio | reordered items ÷ items, over non-first orders only (first orders cannot contain reorders) |
| Customer | favourite_department | department with most items, excluding 'missing'; ties → lowest department_id |
| Customer | preferred_time_of_day | most frequent time_of_day bucket; ties → earliest bucket |
| Product | times_ordered, unique_customers | item rows; distinct customers who bought it |
| Product | reorder_rate | reordered items ÷ times_ordered |
| Product | repeat_customer_share | share of its customers who bought it 2+ times (habit strength) |
| Product | avg_add_to_cart_position | mean add_to_cart_order |

## 4. Table profiles (raw data)

### orders — 3,421,083 rows × 7 columns
Duplicate rows: 0 · duplicate keys ['order_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| order_id | int32 | 0 | 3,421,083 | 1 | 3,421,083 |
| user_id | int32 | 0 | 206,209 | 1 | 206,209 |
| eval_set | category | 0 | 3 | - | - |
| order_number | int8 | 0 | 100 | 1 | 100 |
| order_dow | int8 | 0 | 7 | 0 | 6 |
| order_hour_of_day | int8 | 0 | 24 | 0 | 23 |
| days_since_prior_order | float32 | 206,209 | 31 | 0 | 30 |

### products — 49,688 rows × 4 columns
Duplicate rows: 0 · duplicate keys ['product_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| product_id | int32 | 0 | 49,688 | 1 | 49,688 |
| product_name | string | 0 | 49,688 | - | - |
| aisle_id | int16 | 0 | 134 | 1 | 134 |
| department_id | int8 | 0 | 21 | 1 | 21 |

### aisles — 134 rows × 2 columns
Duplicate rows: 0 · duplicate keys ['aisle_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| aisle_id | int16 | 0 | 134 | 1 | 134 |
| aisle | string | 0 | 134 | - | - |

### departments — 21 rows × 2 columns
Duplicate rows: 0 · duplicate keys ['department_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| department_id | int8 | 0 | 21 | 1 | 21 |
| department | string | 0 | 21 | - | - |

### order_products__prior — 32,434,489 rows × 4 columns
Duplicate rows: 0 · duplicate keys ['order_id', 'product_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| order_id | int32 | 0 | 3,214,874 | 2 | 3,421,083 |
| product_id | int32 | 0 | 49,677 | 1 | 49,688 |
| add_to_cart_order | int16 | 0 | 145 | 1 | 145 |
| reordered | int8 | 0 | 2 | 0 | 1 |

### order_products__train — 1,384,617 rows × 4 columns
Duplicate rows: 0 · duplicate keys ['order_id', 'product_id']: 0

| column | dtype | nulls | unique | min | max |
|---|---|---:|---:|---:|---:|
| order_id | int32 | 0 | 131,209 | 1 | 3,421,070 |
| product_id | int32 | 0 | 39,123 | 1 | 49,688 |
| add_to_cart_order | int16 | 0 | 80 | 1 | 80 |
| reordered | int8 | 0 | 2 | 0 | 1 |
