"""Shared helpers: project paths, dtypes and the MySQL engine.

Kept in one place so every script reads the data the same way and
nobody re-types file paths or credentials handling.
"""
from pathlib import Path
import os

# Paths are built from this file's location, so scripts work no matter
# which folder they are launched from.
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
POWERBI_DATA = ROOT / "data" / "powerbi"
IMAGES = ROOT / "images" / "analysis"

# Expected row counts from the project brief (Section 3), excluding headers.
EXPECTED_ROWS = {
    "orders.csv": 3_421_083,
    "order_products__prior.csv": 32_434_489,
    "order_products__train.csv": 1_384_617,
    "products.csv": 49_688,
    "aisles.csv": 134,
    "departments.csv": 21,
}

# Explicit small dtypes: the 32M-row prior file would need several GB with the
# default int64, but fits in a few hundred MB with int32/int8.
ORDER_DTYPES = {
    "order_id": "int32", "user_id": "int32", "eval_set": "category",
    "order_number": "int8", "order_dow": "int8", "order_hour_of_day": "int8",
    "days_since_prior_order": "float32",  # float because the first order is NaN
}
ORDER_PRODUCT_DTYPES = {
    "order_id": "int32", "product_id": "int32",
    "add_to_cart_order": "int16",  # can exceed 127 in theory, so int16 not int8
    "reordered": "int8",
}
PRODUCT_DTYPES = {"product_id": "int32", "product_name": "string",
                  "aisle_id": "int16", "department_id": "int8"}


def count_csv_rows(path: Path, chunk_bytes: int = 1 << 24) -> int:
    """Count data rows (lines minus header) by scanning raw bytes.

    Reading bytes and counting newlines is far faster and lighter than parsing
    the CSV with pandas, which matters for the 580 MB prior file.
    """
    lines = 0
    last = b""
    with open(path, "rb") as fh:
        while chunk := fh.read(chunk_bytes):
            lines += chunk.count(b"\n")
            last = chunk
    if last and not last.endswith(b"\n"):
        lines += 1  # final line without a trailing newline still counts
    return lines - 1  # remove the header line


SEGMENT_ORDER = ["Champions", "Loyal Regulars", "Stock-Up Shoppers", "Occasional", "At-Risk / Infrequent"]


def assign_segments(cust):
    """Rule-based, explainable customer segments.

    Thresholds are customer-level quantiles (np.quantile), so the rules adapt
    to the data instead of using hand-picked numbers. np.select applies the
    rules in order and the FIRST matching rule wins, which makes the
    priority explicit (a frequent weekly shopper is a Champion even if they
    also have a big basket).

    Returns (segment labels as a NumPy array, dict of thresholds used).
    """
    import numpy as np

    orders = cust["total_orders"].to_numpy()
    gap = cust["median_days_between_orders"].to_numpy()
    basket = cust["avg_basket_size"].to_numpy()
    t = {
        "orders_p50": float(np.quantile(orders, 0.50)),
        "orders_p75": float(np.quantile(orders, 0.75)),
        "gap_p25": float(np.quantile(gap, 0.25)),
        "gap_p50": float(np.quantile(gap, 0.50)),
        "gap_p75": float(np.quantile(gap, 0.75)),
        "basket_p75": float(np.quantile(basket, 0.75)),
    }
    conditions = [
        (orders >= t["orders_p75"]) & (gap <= t["gap_p25"]),   # many orders, ~weekly or faster
        (orders >= t["orders_p50"]) & (gap <= t["gap_p50"]),   # above-median orders, regular rhythm
        (gap > t["gap_p50"]) & (basket >= t["basket_p75"]),     # slow rhythm but large baskets
        (gap >= t["gap_p75"]),                                   # slow rhythm, small baskets
    ]
    seg = np.select(conditions, SEGMENT_ORDER[:2] + ["Stock-Up Shoppers", "At-Risk / Infrequent"],
                    default="Occasional")
    return seg, t


def get_connection(database: bool = True, local_infile: bool = False):
    """Plain PyMySQL connection from .env (credentials are never printed).

    PyMySQL directly (not SQLAlchemy) is used for bulk loading because
    LOAD DATA LOCAL INFILE needs the client-side local_infile flag.
    """
    import pymysql
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    return pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "localhost"),
        port=int(os.environ.get("MYSQL_PORT", 3306)),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ.get("MYSQL_DB", "freshcart") if database else None,
        charset="utf8mb4",
        local_infile=local_infile,
        autocommit=True,
    )


def split_sql(text: str) -> list:
    """Split a SQL script into statements on ';' at line ends.

    Our scripts never put ';' inside string literals, so this simple rule is
    safe and avoids an extra SQL-parser dependency. Comment-only chunks are skipped.
    """
    stmts = []
    for chunk in text.split(";\n"):
        body = "\n".join(l for l in chunk.splitlines() if not l.strip().startswith("--")).strip()
        if body:
            stmts.append(chunk.strip().rstrip(";"))
    return stmts


def get_engine():
    """Create a SQLAlchemy engine from .env without ever printing secrets."""
    from dotenv import load_dotenv
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL

    load_dotenv(ROOT / ".env")
    # URL.create escapes special characters in the password safely,
    # which a hand-built f-string connection string would not.
    url = URL.create(
        "mysql+pymysql",
        username=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        host=os.environ.get("MYSQL_HOST", "localhost"),
        port=int(os.environ.get("MYSQL_PORT", 3306)),
        database=os.environ.get("MYSQL_DB", "freshcart"),
        query={"charset": "utf8mb4", "local_infile": "1"},
    )
    return create_engine(url, pool_pre_ping=True)
