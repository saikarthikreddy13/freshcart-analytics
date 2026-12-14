| Table | Parquet rows | MySQL rows | Match |
|---|---:|---:|---|
| dim_departments | 21 | 21 | OK |
| dim_aisles | 134 | 134 | OK |
| dim_products | 49,688 | 49,688 | OK |
| dim_customers | 206,209 | 206,209 | OK |
| dim_day_hour | 168 | 168 | OK |
| product_pairs | 32,111 | 32,111 | OK |
| fact_orders | 3,346,083 | 3,346,083 | OK |
| fact_order_items | 33,819,106 | 33,819,106 | OK |

| Integrity check | Result |
|---|---:|
| items without order | 0 |
| items without product | 0 |
| orders without customer | 0 |
| orders without slot | 0 |
| products without aisle/department | 0 |
| items: SUM(basket_size) - COUNT(items) | 0 |
