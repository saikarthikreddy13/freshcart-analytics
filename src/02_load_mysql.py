"""Phase 2: create the star schema in MySQL and bulk-load the cleaned data.

Run after 01_clean.py and 01b_features.py:
    .venv\\Scripts\\python src\\02_load_mysql.py      (~10-20 min, mostly fact_order_items)

Steps
 1. Create the database if needed, run PART 1 of sql/01_schema.sql (tables).
 2. Write each table to a temporary CSV and load it with LOAD DATA LOCAL INFILE,
    which is 10-50x faster than INSERT statements for millions of rows.
 3. Run PART 2 of the schema (foreign keys + indexes) once the data is in.
 4. Reconcile: row counts in MySQL vs the Parquet files, plus orphan-key checks.
 5. Create the Power BI views (sql/03_views.sql).
"""
import shutil
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from utils import CLEAN, ROOT, get_connection, split_sql

T0 = time.time()
TMP = CLEAN / "_load"          # inside data/clean/, so it is git-ignored
TMP.mkdir(parents=True, exist_ok=True)


def log(msg):
    print(f"[{time.time() - T0:7.1f}s] {msg}", flush=True)


def run_script(cur, sql_text):
    for stmt in split_sql(sql_text):
        cur.execute(stmt)


def to_csv(df: pd.DataFrame, name: str):
    """Write a DataFrame as CSV for LOAD DATA.

    Booleans become 0/1, NULLs become the bare word NULL (which LOAD DATA
    reads as SQL NULL), and lines end with '\\n' (pandas would use '\\r\\n'
    on Windows, which MySQL would keep as part of the last column).
    """
    df = df.copy()
    for c in df.columns:
        # is_bool_dtype covers both numpy bool and pandas' nullable "boolean"
        # (comparisons on pandas string columns return the nullable type).
        if pd.api.types.is_bool_dtype(df[c]):
            df[c] = df[c].astype("Int8")
    path = TMP / f"{name}.csv"
    df.to_csv(path, index=False, na_rep="NULL", lineterminator="\n")
    return path, list(df.columns)


def load_csv(cur, path, table, columns):
    cur.execute(
        f"LOAD DATA LOCAL INFILE '{path.as_posix()}' INTO TABLE {table} CHARACTER SET utf8mb4 "
        "FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' ESCAPED BY '' "
        "LINES TERMINATED BY '\\n' IGNORE 1 LINES "
        f"({', '.join(columns)})")
    cur.execute("SHOW WARNINGS LIMIT 50")
    # Level 'Note' 1265 = a long decimal rounded to the column's DECIMAL scale
    # (e.g. reorder_rate to 6 places), which is intended. Anything at level
    # Warning/Error (bad value, truncated text) stops the load.
    warnings = [w for w in cur.fetchall() if w[0] != "Note"][:5]
    if warnings:
        raise RuntimeError(f"Warnings while loading {table}: {warnings}")


schema_text = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
part1, part2 = schema_text.split("-- @@POST_LOAD@@")

# 1. Database + tables ---------------------------------------------------------
with get_connection(database=False) as c0:
    c0.cursor().execute("CREATE DATABASE IF NOT EXISTS freshcart "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")

conn = get_connection(local_infile=True)
cur = conn.cursor()
cur.execute("SELECT @@GLOBAL.local_infile")
original_local_infile = cur.fetchone()[0]
try:
    # The server ships with local_infile OFF. Turn it on only for this load;
    # the finally-block puts the original value back.
    cur.execute("SET GLOBAL local_infile = 1")
    # Session-only speed settings for a bulk load: skip FK and unique checks
    # (integrity was verified in Phase 1 and is re-checked below) and keep
    # this load out of the binary log so it does not write GBs of binlog.
    cur.execute("SET SESSION foreign_key_checks = 0")
    cur.execute("SET SESSION unique_checks = 0")
    cur.execute("SET SESSION sql_log_bin = 0")
    log("Creating tables (schema part 1)")
    run_script(cur, part1)

    # 2. Dimensions -------------------------------------------------------------
    deps = pd.read_parquet(CLEAN / "dim_departments.parquet")
    ais = pd.read_parquet(CLEAN / "dim_aisles.parquet")
    prods = pd.read_parquet(CLEAN / "dim_products.parquet")
    cust = pd.read_parquet(CLEAN / "dim_customers.parquet")
    slots = pd.read_parquet(CLEAN / "dim_day_hour.parquet")
    pairs = pd.read_parquet(CLEAN / "product_pairs.parquet")

    dims = {
        "dim_departments": deps[["department_id", "department", "department_label", "is_missing_category"]],
        "dim_aisles": ais[["aisle_id", "aisle", "aisle_label", "is_missing_category"]],
        "dim_products": prods[["product_id", "product_name", "aisle_id", "department_id", "times_ordered",
                               "unique_customers", "reorder_rate", "repeat_customer_share",
                               "avg_add_to_cart_position", "is_missing_category", "is_habit_product"]],
        "dim_customers": cust[["user_id", "total_orders", "total_items", "avg_basket_size", "median_basket_size",
                               "avg_days_between_orders", "median_days_between_orders", "share_gaps_capped",
                               "weekend_order_share", "reorder_ratio", "favourite_department",
                               "preferred_time_of_day", "segment", "segment_sort"]],
        "dim_day_hour": slots,
        "product_pairs": pairs[["pair_rank", "product_a_id", "product_b_id", "orders_together", "orders_a",
                                "orders_b", "support", "confidence_a_to_b", "confidence_b_to_a", "lift",
                                "name_jaccard", "name_overlap", "same_aisle", "is_trivial", "is_cross_department", "pair_type"]],
    }
    expected = {k: len(v) for k, v in dims.items()}
    for table, df in dims.items():
        log(f"Loading {table} ({len(df):,} rows)")
        path, cols = to_csv(df, table)
        load_csv(cur, path, table, cols)
    del prods, cust, pairs

    # 3. fact_orders ------------------------------------------------------------
    fo = pd.read_parquet(CLEAN / "fact_orders.parquet")
    fo["slot_id"] = fo["order_dow"].astype(np.int16) * 100 + fo["order_hour_of_day"].astype(np.int16)
    fo["days_since_prior_order"] = fo["days_since_prior_order"].astype("Int8")   # nullable int -> 'NULL'
    fo = fo[["order_id", "user_id", "slot_id", "eval_set", "order_number", "order_dow", "order_hour_of_day",
             "time_of_day", "is_weekend", "days_since_prior_order", "gap_capped", "is_first_order",
             "basket_size", "reordered_items", "reorder_share", "basket_outlier_iqr", "basket_outlier_z3"]]
    fo = fo.sort_values("order_id")     # insert in primary-key order
    expected["fact_orders"] = len(fo)
    log(f"Loading fact_orders ({len(fo):,} rows)")
    path, cols = to_csv(fo, "fact_orders")
    del fo
    load_csv(cur, path, "fact_orders", cols)

    # 4. fact_order_items (33.8M rows) ------------------------------------------
    # Sort by order_id so rows arrive in clustered-key order (no page splits),
    # then load in 5M-row CSV chunks to keep each transaction and file small.
    t = pq.read_table(CLEAN / "fact_order_items.parquet")
    order = np.argsort(t.column("order_id").to_numpy(), kind="stable")
    cols = ["order_id", "product_id", "add_to_cart_order", "reordered"]
    arrays = {c: t.column(c).to_numpy()[order] for c in cols}
    del t, order
    n = len(arrays["order_id"])
    expected["fact_order_items"] = n
    step = 5_000_000
    for start in range(0, n, step):
        chunk = pa.table({c: arrays[c][start:start + step] for c in cols})
        path = TMP / f"fact_order_items_{start // step}.csv"
        pacsv.write_csv(chunk, path)
        log(f"Loading fact_order_items rows {start:,}-{min(start + step, n):,}")
        load_csv(cur, path, "fact_order_items", cols)
        path.unlink()
    del arrays

    # 5. Foreign keys + indexes -------------------------------------------------
    log("Adding foreign keys and indexes (schema part 2)")
    run_script(cur, part2)
    cur.execute("SET SESSION foreign_key_checks = 1")
    cur.execute("SET SESSION unique_checks = 1")

    # 6. Reconciliation ---------------------------------------------------------
    log("Reconciling row counts")
    lines = ["| Table | Parquet rows | MySQL rows | Match |", "|---|---:|---:|---|"]
    all_ok = True
    for table, exp in expected.items():
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        got = cur.fetchone()[0]
        ok = got == exp
        all_ok &= ok
        lines.append(f"| {table} | {exp:,} | {got:,} | {'OK' if ok else 'MISMATCH'} |")
    log("Checking orphan keys (keys were loaded with checks off)")
    orphan_checks = {
        "items without order": "SELECT COUNT(*) FROM fact_order_items i WHERE NOT EXISTS "
                               "(SELECT 1 FROM fact_orders o WHERE o.order_id = i.order_id)",
        "items without product": "SELECT COUNT(*) FROM fact_order_items i WHERE NOT EXISTS "
                                 "(SELECT 1 FROM dim_products p WHERE p.product_id = i.product_id)",
        "orders without customer": "SELECT COUNT(*) FROM fact_orders o WHERE NOT EXISTS "
                                   "(SELECT 1 FROM dim_customers c WHERE c.user_id = o.user_id)",
        "orders without slot": "SELECT COUNT(*) FROM fact_orders o WHERE NOT EXISTS "
                               "(SELECT 1 FROM dim_day_hour d WHERE d.slot_id = o.slot_id)",
        "products without aisle/department": "SELECT COUNT(*) FROM dim_products p WHERE NOT EXISTS "
                                             "(SELECT 1 FROM dim_aisles a WHERE a.aisle_id = p.aisle_id) OR NOT EXISTS "
                                             "(SELECT 1 FROM dim_departments d WHERE d.department_id = p.department_id)",
        "items: SUM(basket_size) - COUNT(items)": "SELECT (SELECT SUM(basket_size) FROM fact_orders) - "
                                                  "(SELECT COUNT(*) FROM fact_order_items)",
    }
    lines += ["", "| Integrity check | Result |", "|---|---:|"]
    for label, q in orphan_checks.items():
        cur.execute(q)
        v = int(cur.fetchone()[0])
        all_ok &= v == 0
        lines.append(f"| {label} | {v} |")
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs" / "mysql_load_reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if not all_ok:
        raise SystemExit("Reconciliation FAILED")

    # 7. Views ------------------------------------------------------------------
    log("Creating views (sql/03_views.sql)")
    run_script(cur, (ROOT / "sql" / "03_views.sql").read_text(encoding="utf-8"))
    log("Done")
finally:
    cur.execute(f"SET GLOBAL local_infile = {int(original_local_infile)}")
    conn.close()
    shutil.rmtree(TMP, ignore_errors=True)
