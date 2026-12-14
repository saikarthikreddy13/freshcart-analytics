# PROGRESS — FreshCart Customer & Basket Analytics

Resume from the first phase that is not marked ✅.

## Phase 0 — Setup and data verification ✅ (2026-12-14)

**Done**
- Created the folder structure from the brief (Section 8) at `Desktop\freshcart-analytics`.
- Copied the six Instacart CSVs from `Downloads\archive` into `data/raw/` (originals left in place).
- Created `.venv` (Python 3.12) and `requirements.txt`. Versions are pinned below the newest majors (pandas < 3) because Windows Smart App Control on this laptop blocks DLLs from brand-new wheels.
- Created `.gitignore` (`.env`, `.venv/`, `data/raw/`, `data/clean/`, `*.parquet`, caches, checkpoints).
- Created `.env.example` and a local `.env` for the **local MySQL80 Windows service (localhost:3306, user root)**, which is the server the user asked for, not the Docker MySQL on 3307.
- Added `src/utils.py` (paths, dtypes, row counter, engine built from `.env`) and `src/00_verify_raw.py`.

**Row-count verification** (`python src/00_verify_raw.py`, header excluded)

| File | Expected | Actual | Status |
|---|---:|---:|---|
| orders.csv | 3,421,083 | 3,421,083 | OK |
| order_products__prior.csv | 32,434,489 | 32,434,489 | OK |
| order_products__train.csv | 1,384,617 | 1,384,617 | OK |
| products.csv | 49,688 | 49,688 | OK |
| aisles.csv | 134 | 134 | OK |
| departments.csv | 21 | 21 | OK |

**Issues / open items**
- Resolved: the MySQL root password was added to `.env` (git-ignored, never printed).
- Smart App Control blocked SQLAlchemy 2.1's Cython DLL → pinned `sqlalchemy<2.1` (2.0.59 works).

## Phase 1 — Data audit and cleaning ✅
**Done:** `src/01_clean.py` (audit, cleaning, order/customer/product features, `data_quality_report.md`, `outputs/clean_stats.json`) and `src/01b_features.py` (segments, day × hour slots with peak flag, habit-product flag, market-basket pairs).
**Key outputs:** `data/clean/*.parquet`: fact_orders 3,346,083 · fact_order_items 33,819,106 · dim_customers 206,209 · dim_products 49,688 · dim_day_hour 168 · product_pairs 32,111.
**Acceptance:** all six quirks quantified in the report; reconciliation asserts pass (only difference: the 75,000 test orders with no products).
**Issues:** the 'Cross-aisle' pair rule still let brand variants through (almond-milk yogurts, GoGo Squeez). It was replaced by a name-similarity rule (Jaccard ≥ 0.5 or overlap ≥ 0.75) plus department-based pair types. The habit flag is computed once in 01b so notebook, SQL and Power BI agree.

## Phase 2 — SQL layer ✅
**Done:** `sql/01_schema.sql` (star schema; FKs and indexes added after the bulk load), `src/02_load_mysql.py` (LOAD DATA LOCAL INFILE into the local MySQL80 service, `local_infile` restored afterwards), `sql/03_views.sql` (10 reporting views), `sql/02_analysis.sql` (20 queries, each with a "Result (from actual run)" comment), `src/04_run_analysis_sql.py`, `src/03_export_powerbi.py`.
**Acceptance:** all 8 tables match the Parquet row counts and all 6 integrity checks return 0 (`outputs/mysql_load_reconciliation.md`). All 20 queries ran without error (`outputs/sql_analysis_results.md`, `outputs/sql_results/`).
**Issues:** DECIMAL rounding raises Note-level warnings during LOAD DATA; the loader ignores Notes and fails on Warning/Error.

## Phase 3 — Analysis notebook ✅
`notebooks/build_notebook.py` generates `analysis.ipynb`; `notebooks/run_notebook.py` executes it (nbconvert's DLL is blocked by Smart App Control, so nbclient is used directly). Runs top to bottom with 0 errors; 11 charts in `images/analysis/`; metrics in `outputs/notebook_metrics.json`; `data/powerbi/recommendations.csv`.

## Phase 4 — Power BI ✅
**Done:** `src/05_build_powerbi.py` generates `powerbi/FreshCart.pbip` (TMDL model: 8 tables + `_Measures`, 5 relationships, 32 measures including 9 dynamic-title measures; report: 6 pages + hidden Department Detail drill-through page, nav buttons, synced Segment slicer). `powerbi/theme.json`, `POWERBI_BUILD_GUIDE.md`.
**Acceptance:** the project opens in Power BI Desktop 2.160 without model errors; a full refresh loads every table; DAX checks match the Python/SQL numbers (orders 3,346,083; items 33,819,106; reorder rate 59.0%; peak-slot share 24.4%; weekend share 34.7%; 5,446 habit products carrying 68.0% of items; Champions 43.4% of orders). All six pages were opened in Desktop and checked visually.
**Issues fixed during checks:** tables showed only one column ("active" flag), invisible button text, cards abbreviated to 206K, clipped headings, visual headers covering the nav buttons, blank heatmap (FillRule literals), cut-off table columns, meaningless Total rows on the pairs tables.
**Left to the user:** apply the theme file, confirm Sync slicers and the drill-through in the UI. Dashboard screenshots (redesigned layout) are in `images/dashboard/` and embedded in the README.

## Phase 5 — Documentation ✅
`README.md` (13 sections, Assumptions & Decisions log), `INTERVIEW_NOTES.md`, `RESUME_BULLETS.md`, `data_quality_report.md`, `POWERBI_BUILD_GUIDE.md`.
