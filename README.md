# FreshCart — Customer & Basket Analytics

**Analysed 3.35M orders and 33.8M basket items from 206K customers to show a quick-commerce grocer how to grow repeat orders and basket size.** End-to-end project: Python (pandas, NumPy, SciPy) cleaning → MySQL star schema and 20 SQL business queries → analysis notebook → Power BI storytelling dashboard.

![Champions are 15% of customers but place 43% of orders](images/analysis/q1_segments_share.png)

---

## 1. Business problem

**FreshCart** is a quick-commerce grocery delivery company (in the style of Blinkit, Zepto or Swiggy Instamart). Leadership asked one question:

> *"Help us understand our customers, and tell us what to do next to increase repeat orders and basket size."*

| # | Stakeholder | Question |
|---|---|---|
| Q1 | Growth | Who are our customers? Which segments exist and how do they behave differently? |
| Q2 | Operations | When do customers order? Which day/hour slots need the most delivery capacity? |
| Q3 | Category | What do customers buy? Which departments, aisles and products drive volume? |
| Q4 | Growth | What do customers reorder? Which products build habits and bring people back? |
| Q5 | Category / Marketing | What is bought together? Which product pairs should be bundled or cross-sold? |
| Q6 | CEO | What should we do next? Concrete, prioritised, data-backed recommendations. |

## 2. Executive summary: the answer first

**Repeat orders are driven by habits that form in a customer's first few orders, and a small loyal core already places most orders. FreshCart should (1) build habits in orders 2–5, (2) win back customers whose gap between orders is stretching, and (3) staff the weekend\* peaks while (4) filling small baskets with proven product pairs.**

1. **A loyal core carries the business.** Champions are **15%** of customers but place **43%** of orders; with Loyal Regulars, **37%** of customers place **70%** of orders. Occasional and At-Risk customers are **51%** of customers but only **23.5%** of orders: that gap is the repeat-order opportunity.
2. **Habits form fast.** Reorders are **27%** of the basket on a customer's 2nd order, **50%** by the 5th and **63%** by the 10th. **5,446 habit products** (11% of the range) carry **68%** of all items.
3. **Demand is concentrated in time.** **17 peak slots** (10% of the week) carry **24%** of orders, all on Day 0 and Day 1 between 09:00 and 18:00. The busiest slot (Day 1, 10:00) has 54,719 orders.
4. **Baskets are small and leave room to grow.** The median basket is **8 items** (mean 10.1) and **31%** of orders have 5 items or fewer.
5. **Proven pairs exist for bundles.** Original Potato Chips + French Onion Dip are bought together **129×** more often than chance; hot dog buns + beef franks **69×**; tortilla chips + salsa **49–65×**.

\*Weekend = Day 0 and Day 1 is an assumption (see section 12).

## 3. Dataset and credit

* **Source:** [Instacart Online Grocery Shopping Dataset 2017](https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis), Kaggle `psparks/instacart-market-basket-analysis`, released by Instacart under a **CC0** (public domain) licence. All credit for the data goes to **Instacart**.
* **FreshCart is fictional:** the company, its stakeholders and its questions are a framing for a portfolio project. Nothing here describes Instacart's real business.
* **Files (all row counts verified):** `orders.csv` 3,421,083 · `order_products__prior.csv` 32,434,489 · `order_products__train.csv` 1,384,617 · `products.csv` 49,688 · `aisles.csv` 134 · `departments.csv` 21.
* There are **no prices, revenue or calendar dates**, so value is measured in orders, items, customers and reorders.

## 4. Architecture

```mermaid
flowchart LR
    A[Raw CSVs<br/>6 files, 37.3M rows] -->|src/01_clean.py<br/>pandas + NumPy, chunked| B[Clean Parquet<br/>facts + dimensions]
    B -->|src/01b_features.py<br/>segments, peak slots,<br/>habit flag, sparse Xᵀ·X pairs| B
    B -->|src/02_load_mysql.py<br/>LOAD DATA LOCAL INFILE| C[(MySQL 8 star schema<br/>sql/01_schema.sql)]
    C -->|sql/02_analysis.sql<br/>20 business queries| D[SQL results<br/>outputs/sql_analysis_results.md]
    C -->|sql/03_views.sql| E[Power BI views]
    E -->|src/03_export_powerbi.py| F[data/powerbi/*.csv]
    B -->|notebooks/analysis.ipynb| G[Charts + metrics<br/>images/analysis]
    G -->|recommendations.csv| F
    F --> H[Power BI .pbip<br/>TMDL model + 6 pages]
```

## 5. Data cleaning & quality

All checks and cleaning steps are in `src/01_clean.py`, which also writes a detailed report to `outputs/data_quality_report.md` when it runs.

| Issue | Rows affected | Action | Reason |
|---|---:|---|---|
| `eval_set = 'test'` orders have no products (competition holdout) | 75,000 orders (2.19%) | Excluded from fact tables and KPIs | No basket, departments or reorders exist for them; keeping them would make "orders" inconsistent across pages |
| `days_since_prior_order` null | 206,209 (exactly the first orders) | Kept as NULL + `is_first_order` flag | Structural: a first order has no previous order. Imputing would invent gaps |
| `days_since_prior_order` capped at 30 | 369,323 orders (10.80% of all, 11.49% of non-first) | Kept, read as "30 or more", `gap_capped` flag, medians preferred | The spike at 30 vs 19,191 at 29 shows a cap; true long gaps and churn cannot be measured |
| Sample of customers with 4–100 orders | all 206,209 customers | Segments built among repeat customers | No one-time buyers exist, so loyalty looks stronger than in a full population |
| "missing" aisle and department | 1,258 products, 77,396 items (0.23%) | Kept, relabelled "Unknown", excluded from rankings | Real purchases, but an "Unknown" department would mislead category owners |
| `order_dow` mapping unpublished | all orders | Labelled Day 0–6; weekend = Day 0/1 as a stated assumption | Day 0 (600,905) and Day 1 (587,478) are clearly the busiest days |
| Duplicates, orphan keys, out-of-range values | 0 found in every table | None needed; FKs enforced in MySQL | Verified, including cart positions being exactly 1..n in every order |
| Basket-size outliers (IQR fence 27.5 items) | 110,280 orders (3.30%) | Flagged, not deleted | Large stock-up baskets are real demand |
| Never-ordered products | 3 products | Kept with NULL reorder rate | A full catalogue avoids a fake 0% rate |

**Reconciliation:** 3,421,083 raw orders − 75,000 test orders = **3,346,083** clean orders; 32,434,489 + 1,384,617 item rows = **33,819,106** clean items (nothing else removed). MySQL row counts and orphan checks are reconciled after load (`outputs/mysql_load_reconciliation.md`).

## 6. Data model

```mermaid
erDiagram
    dim_customers ||--o{ fact_orders : places
    dim_day_hour ||--o{ fact_orders : "falls in slot"
    fact_orders ||--|{ fact_order_items : contains
    dim_products ||--o{ fact_order_items : "appears as"
    dim_aisles ||--o{ dim_products : groups
    dim_departments ||--o{ dim_products : groups
    dim_products ||--o{ product_pairs : "product a / b"

    fact_orders {
        int order_id PK
        int user_id FK
        smallint slot_id FK
        tinyint order_number
        tinyint days_since_prior_order "NULL = first order, 30 = 30+"
        smallint basket_size
        smallint reordered_items
        varchar time_of_day
        bool is_weekend "Day 0/1 assumption"
    }
    fact_order_items {
        int order_id PK
        int product_id PK
        smallint add_to_cart_order
        bool reordered
    }
    dim_customers {
        int user_id PK
        varchar segment
        smallint total_orders
        decimal avg_basket_size
        decimal median_days_between_orders
        decimal reorder_ratio
    }
    dim_products {
        int product_id PK
        varchar product_name
        int times_ordered
        decimal reorder_rate
        decimal repeat_customer_share
        bool is_habit_product
    }
    dim_day_hour {
        smallint slot_id PK
        varchar day_label
        tinyint order_hour_of_day
        bool is_peak
    }
    product_pairs {
        int pair_rank PK
        int product_a_id FK
        int product_b_id FK
        double support
        double confidence_a_to_b
        double lift
        varchar pair_type
    }
```

## 7. Analysis highlights

### Q1: Who are our customers?
Five explainable segments, with thresholds from customer quantiles (`np.quantile`), applied in order with `np.select`:

| Segment | Rule (first match wins) | Customers | Share of customers | Share of orders | Median gap (days) | Avg basket |
|---|---|---:|---:|---:|---:|---:|
| Champions | orders ≥ 20 (P75) and median gap ≤ 7 days (P25) | 31,041 | 15.1% | 43.4% | 6 | 10.0 |
| Loyal Regulars | orders ≥ 10 (P50) and gap ≤ 13 days (P50) | 45,742 | 22.2% | 26.7% | 9 | 10.4 |
| Stock-Up Shoppers | gap > 13 days and basket ≥ 13 items (P75) | 25,275 | 12.3% | 6.5% | 22 | 18.1 |
| Occasional | everyone else | 63,920 | 31.0% | 15.7% | 14 | 8.2 |
| At-Risk / Infrequent | gap ≥ 22 days (P75) | 40,231 | 19.5% | 7.8% | 30 (cap) | 6.9 |

### Q2: When do customers order?
![17 peak slots carry 24% of orders](images/analysis/q2_day_hour_heatmap.png)
Day 0 and Day 1 take 34.7% of weekly orders (vs 28.6% if all days were equal), and 57.4% of orders land between 10:00 and 16:59. A weekend\* day peaks at 1.4× the orders of a weekday. Weekend\* baskets are slightly bigger (10.68 vs 9.80 items; Mann-Whitney p < 1e-300), but the effect size is tiny (rank-biserial 0.076): days change *how many* orders arrive, not basket size.

### Q3: What do customers buy?
![9% of products drive 80% of items](images/analysis/q3_pareto.png)
Produce is 29.2% of items and Dairy & Eggs 16.7%; Fresh Fruits and Fresh Vegetables alone are 21.8%. Just **4,559 products (9.2%)** drive 80% of item volume, and the top 100 products are 23.1%. Median basket: 8 items (p90: 20).

### Q4: What do customers reorder?
![Reorders jump from 27% of the basket on order 2 to 63% by order 10](images/analysis/q4_reorder_by_order_number.png)
59.0% of all items are reorders. Dairy & Eggs (67%), Beverages (65%) and Produce (65%) are the habit engine; Personal Care (32%) and Pantry (35%) grow through discovery. The first item added to the cart is a reorder 68% of the time vs 48% at position 20. A product's volume and its reorder rate are strongly linked (Spearman ρ = 0.58).

### Q5: What is bought together?
![Chips + French onion dip are bought together 129x more than chance](images/analysis/q5_top_pairs.png)
Method: sparse order × product matrix for the top 2,000 products (65.9% of items), co-occurrence = **Xᵀ·X**, minimum support of 500 orders, ranked by lift. 283 near-duplicate variants (e.g. two flavours of one yogurt) are removed with a name-similarity rule. Of the remaining pairs, 21,092 are cross-department complements and 10,736 are same-department variety pairs.

## 8. Recommendations

| # | Action | Evidence | Target | Expected impact (scenario) | KPI |
|---|---|---|---|---|---|
| 1 | "Buy again" habit journey for orders 2–5 | Reorders rise from 27% (order 2) to 63% (order 10) of the basket; 5,446 habit products carry 68% of items | Customers on orders 2–5; Occasional segment | +1 order from each Occasional customer = +63,920 orders (+1.9%) | Share of customers reaching order 5; reorder rate on orders 2–5 |
| 2 | Win-back when a customer's gap passes 22 days | At-Risk / Infrequent: 20% of customers, 8% of orders; 58% of their gaps hit the 30+ cap | At-Risk / Infrequent segment | +1 order from each = +40,231 orders (+1.2%) | Median days between orders; share of gaps at 30+ |
| 3 | Weekend\* late-morning capacity plan | 17 peak slots (10% of the week) carry 24% of orders, all Day 0/1 09:00–18:00 | Operations | Protects on-time delivery for a quarter of weekly orders | On-time % in peak slots; rider utilisation |
| 4 | Cross-department "complete the meal" bundles at checkout | Chips + French onion dip lift 129; 31% of baskets have ≤ 5 items | Small baskets; top complement pairs | +1 item on every ≤ 5-item basket = +1,040,538 items (+3.1%) | Avg basket size; bundle attach rate |
| 5 | Protect the Champions: never-out-of-stock list + loyalty perks | Champions: 15% of customers, 43% of orders; 4,559 products drive 80% of items | Champions + Loyal Regulars; Pareto product list | Defends the 70% of orders from the top two segments | Champion retention; stock-out rate on the Pareto list |

Impacts are transparent arithmetic on this data, not revenue forecasts (there are no prices). Each move should be A/B tested.

## 9. Dashboard

Power BI Project: `powerbi/FreshCart.pbip` (TMDL semantic model, a `_Measures` table with display folders and dynamic title measures).

Six story pages, one question each: the header asks it, the main visual's title answers it (DAX title measures, so the answer updates with the segment slicer). Screenshots below are from Power BI Desktop after a full refresh.

**1. Executive Summary.** The answer first: four KPIs, who places the orders, and the top 3 moves.
![Executive summary page](images/dashboard/01_executive_summary.png)

**2. Who are our customers?** Segment share of customers vs share of orders, how each segment behaves, and how long each waits between orders.
![Customers page](images/dashboard/02_customers.png)

**3. When do customers order?** Day × hour heatmap of orders with the peak-slot KPIs.
![Timing page](images/dashboard/03_timing.png)

**4. What do they buy and reorder?** Department share of items, reorder rate by department and the habit-product list (right-click a department to drill through to Department Detail).
![Products page](images/dashboard/04_products.png)

**5. What goes together?** Cross-department complements and same-department variety pairs, ranked by lift.
![Pairs page](images/dashboard/05_pairs.png)

**6. What should we do next?** Five ranked actions, each with its expected impact, target and KPI.
![Recommendations page](images/dashboard/06_recommendations.png)

## 10. How to run (Windows, PowerShell)

Prerequisites: Python 3.12, MySQL 8 (local service), Power BI Desktop. About 8 GB RAM is enough.

```powershell
# 1. Environment
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# 2. Data: put the 6 Instacart CSVs in data\raw\ (Kaggle: psparks/instacart-market-basket-analysis)
# 3. Credentials: copy .env.example to .env and fill in MYSQL_USER / MYSQL_PASSWORD (.env is git-ignored)

# 4. Pipeline, in this order
.venv\Scripts\python src\01_clean.py               # audit, clean, features, DQ report (~35 s)
.venv\Scripts\python src\01b_features.py           # segments, peaks, habit flag, pairs (~1 min)
.venv\Scripts\python src\02_load_mysql.py          # schema, bulk load, reconcile, views (~15 min)
.venv\Scripts\python src\04_run_analysis_sql.py    # run the 20 SQL queries, save results
.venv\Scripts\python src\03_export_powerbi.py      # views -> data\powerbi\*.csv
```
Then:

1. Open `notebooks\analysis.ipynb` in VS Code, pick the `.venv` kernel and click **Run All** (~3 min). It saves the charts and `recommendations.csv`.
2. Open `powerbi\FreshCart.pbip` in Power BI Desktop. Set the data path once: **Transform data → Edit parameters → DataFolder** = the full path of your `data\powerbi\` folder (keep the trailing `\`). Then click **Refresh**.

> Note for Windows with **Smart App Control**: it blocks some brand-new binary wheels. That is why `requirements.txt` pins `pandas<3`.

## 11. Repository structure

```
freshcart-analytics/
├── data/raw/  data/clean/  data/powerbi/ (all ignored; rebuilt by the scripts)
├── src/        01_clean.py, 01b_features.py, basket.py, 02_load_mysql.py,
│               03_export_powerbi.py, 04_run_analysis_sql.py, utils.py
├── sql/        01_schema.sql, 02_analysis.sql, 03_views.sql
├── notebooks/  analysis.ipynb
├── powerbi/    FreshCart.pbip, FreshCart.SemanticModel/, FreshCart.Report/
├── outputs/    sql_analysis_results.md (the scripts also write their check reports here; those are git-ignored)
├── images/     analysis/ (notebook charts), dashboard/ (screenshots)
└── README.md, requirements.txt, .env.example
```

## 12. Assumptions, decisions and limitations

**Decisions**
* **Test orders excluded** (75,000): they have no products, so they cannot have a basket, departments or reorders.
* **Prior + train combined** into one item fact: train orders are simply each customer's most recent order, so they are real purchases.
* **Reorder rate** = reordered items ÷ all items. The customer **reorder ratio** excludes first orders, which cannot contain reorders by definition.
* **Peak slots** = the busiest 10% of the 168 weekly day × hour slots (orders ≥ the 90th percentile).
* **Habit products** = top quartile on volume (≥ 282 orders) *and* on repeat-customer share (≥ 38.7% of buyers bought it twice or more), excluding "Unknown".
* **Market basket** limited to the top 2,000 products (65.9% of items) for memory; minimum support of 500 orders. Near-duplicates are pairs whose names have Jaccard similarity ≥ 0.5 or an overlap coefficient ≥ 0.75.
* **Favourite department** ties go to the lowest department_id; "Unknown" is never a favourite.
* **Outliers are flagged, never deleted**; medians are reported next to means.
* **Power BI CSV exports are not committed** (`data/powerbi/`, about 34 MB including one row per customer). They are intermediates: run the pipeline through `src/03_export_powerbi.py` (and the notebook, for `recommendations.csv`), then open the `.pbip` and click Refresh.
* **Power BI reads CSV exports, not MySQL directly**, so the report opens without a database server.

**Limitations (read before acting on the numbers)**
* **Sample, not population:** every customer has 4–100 orders, so one-time buyers are absent and loyalty is overstated relative to a full customer base.
* **No revenue or prices:** a high-volume product may be low-margin, so impact is expressed in orders and items only.
* **Gaps capped at 30 days:** average gaps are lower bounds, and true churn cannot be measured.
* **Unknown weekday mapping:** "weekend = Day 0/1" rests only on volume; no calendar dates exist, so seasonality cannot be studied.
* **Correlation, not causation:** high lift shows co-purchase, not that a bundle *causes* extra purchases. Each recommendation needs an A/B test.
* **Snapshot data (2017):** behaviour may differ in today's quick-commerce market.

## 13. Tech stack and skills demonstrated

| Area | What was done |
|---|---|
| **Python: pandas, NumPy** | Chunked reading of 33.8M rows into pre-sized typed arrays; vectorized joins through lookup arrays; `np.bincount` group-bys; `np.select` rule engines; IQR and z-score outlier flags |
| **SciPy** | `scipy.sparse` order × product matrix and Xᵀ·X co-occurrence; Mann-Whitney U and Spearman tests with effect sizes |
| **SQL (MySQL 8)** | Star schema with PKs, FKs and covering indexes; bulk `LOAD DATA`; 20 queries using JOINs, GROUP BY/HAVING, CASE, subqueries, chained CTEs, ROW_NUMBER, RANK, DENSE_RANK, NTILE, LAG, LEAD, running totals, % of total, moving averages; reporting views |
| **Data quality** | Profiling, orphan/duplicate/range checks, documented quirks, raw-to-clean reconciliation |
| **Visualization** | Insight-titled charts with one highlight colour (matplotlib/seaborn) |
| **Power BI** | PBIP project, TMDL semantic model, star relationships, DAX measures (DIVIDE, CALCULATE, ALL, TOPN, CONCATENATEX), dynamic titles, synced slicers, drill-through |
| **Storytelling** | SCQA and Pyramid Principle: answer first, then evidence, then measurable actions |
