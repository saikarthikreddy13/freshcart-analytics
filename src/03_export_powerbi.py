"""Phase 4 data: export the Power BI views from MySQL to data/powerbi/*.csv.

Run after 02_load_mysql.py:  .venv\\Scripts\\python src\\03_export_powerbi.py  (~3-6 min;
v_product_segment scans all 33.8M item rows once)

Why CSV: the .pbip report then opens on any machine without a MySQL
connector or credentials. POWERBI_BUILD_GUIDE.md explains how to switch the
same tables to a live MySQL connection.
"""
import time

import pandas as pd

from utils import POWERBI_DATA, get_connection

POWERBI_DATA.mkdir(parents=True, exist_ok=True)

# view name -> CSV file name (the Power BI table names match the file names)
EXPORTS = {
    "v_kpis": "kpis",
    "v_segment_summary": "segment_summary",
    "v_segment_slot": "fact_segment_slot",
    "v_day_hour_heatmap": "dim_day_hour",
    "v_department_summary": "department_summary",
    "v_aisle_summary": "aisle_summary",
    "v_top_products": "dim_products",
    "v_product_segment": "fact_product_segment",
    "v_product_pairs": "product_pairs",
    "v_customer_summary": "dim_customers",
}

with get_connection() as conn:
    cur = conn.cursor()
    for view, name in EXPORTS.items():
        t = time.time()
        cur.execute(f"SELECT * FROM {view}")
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
        # DECIMAL values arrive as Python Decimal objects; convert to float
        # so the CSV holds plain numbers Power BI parses as Decimal Number.
        for c in df.columns:
            if df[c].dtype == object and len(df) and type(df[c].dropna().iloc[0]).__name__ == "Decimal":
                df[c] = df[c].astype(float)
                # SUM() of integers comes back as DECIMAL; write whole-number
                # columns as integers so Power BI types them as Whole Number.
                if df[c].notna().all() and (df[c] % 1 == 0).all():
                    df[c] = df[c].astype("int64")
        df.to_csv(POWERBI_DATA / f"{name}.csv", index=False, lineterminator="\n", encoding="utf-8")
        print(f"{view:<22} -> {name}.csv  {len(df):>8,} rows  ({time.time() - t:.1f}s)")
