"""Run every query in sql/02_analysis.sql and save the real outputs.

Run after 02_load_mysql.py:  .venv\\Scripts\\python src\\04_run_analysis_sql.py  (~5-10 min)

Outputs
  outputs/sql_results/Q#.#.csv         full result of each query
  outputs/sql_analysis_results.md      all results in one readable file (with run time)
The "-- Result (from actual run):" comments in 02_analysis.sql summarise these files.
"""
import re
import time

import pandas as pd

from utils import ROOT, get_connection, split_sql

OUT = ROOT / "outputs" / "sql_results"
OUT.mkdir(parents=True, exist_ok=True)

sql_text = (ROOT / "sql" / "02_analysis.sql").read_text(encoding="utf-8")
md = ["# SQL analysis results (from actual run of sql/02_analysis.sql)", ""]
with get_connection() as conn:
    cur = conn.cursor()
    n_ok = 0
    for stmt in split_sql(sql_text):
        m = re.search(r"-- (Q\d\.\d) Business question: (.*)", stmt)
        if not m:
            continue
        qid, question = m.group(1), m.group(2).strip()
        t = time.time()
        cur.execute(stmt)
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
        secs = time.time() - t
        df.to_csv(OUT / f"{qid}.csv", index=False)
        n_ok += 1
        print(f"{qid}: {len(df)} rows in {secs:.1f}s")
        md += [f"## {qid} {question}", f"_{len(df)} rows, {secs:.1f}s_", "", df.to_markdown(index=False), ""]

(ROOT / "outputs" / "sql_analysis_results.md").write_text("\n".join(md), encoding="utf-8")
print(f"{n_ok} queries ran without error")
