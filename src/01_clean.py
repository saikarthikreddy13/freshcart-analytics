"""Phase 1: audit, clean and feature-engineer the Instacart data.

Run: .venv\\Scripts\\python src\\01_clean.py   (about 30-60 seconds on an 8 GB laptop)

Outputs
  data/clean/*.parquet           cleaned fact and dimension tables
  outputs/data_quality_report.md every check -> finding -> action -> reason
  outputs/clean_stats.json       every number used in the report (traceability)

Memory strategy (the laptop has ~8 GB RAM):
  * order-item files are read in chunks into PRE-ALLOCATED NumPy arrays with
    small dtypes, so 33.8M rows cost ~370 MB instead of several GB;
  * joins (order -> user, product -> department) are done with NumPy "lookup
    arrays" indexed by id instead of pandas merges, which would copy the
    33.8M-row table;
  * big temporary arrays are deleted as soon as they are no longer needed.
"""
import json
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from utils import (CLEAN, EXPECTED_ROWS, ORDER_DTYPES, ORDER_PRODUCT_DTYPES,
                   PRODUCT_DTYPES, RAW, ROOT)

T0 = time.time()
STATS: dict = {}          # every number that goes into the report
CHECKS: list = []         # rows of the data-quality table


def log(msg: str) -> None:
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def check(area, check_name, finding, action, reason):
    """Record one row of the data-quality table."""
    CHECKS.append((area, check_name, finding, action, reason))


def fmt(n) -> str:
    return f"{n:,}"


def pct(a, b) -> str:
    return f"{100 * a / b:.2f}%"


CLEAN.mkdir(parents=True, exist_ok=True)
(ROOT / "outputs").mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# 1. LOAD
# ---------------------------------------------------------------------------
log("Loading small tables")
orders = pd.read_csv(RAW / "orders.csv", dtype=ORDER_DTYPES)
products = pd.read_csv(RAW / "products.csv", dtype=PRODUCT_DTYPES)
aisles = pd.read_csv(RAW / "aisles.csv", dtype={"aisle_id": "int16", "aisle": "string"})
departments = pd.read_csv(RAW / "departments.csv",
                          dtype={"department_id": "int8", "department": "string"})


def read_order_products(name: str) -> dict:
    """Read an order_products file chunk by chunk into pre-sized arrays.

    Pre-allocating (np.empty with the known row count) avoids the memory spike
    of collecting chunks in a list and concatenating them at the end.
    """
    n = EXPECTED_ROWS[name]
    out = {c: np.empty(n, dtype=t) for c, t in ORDER_PRODUCT_DTYPES.items()}
    pos = 0
    for chunk in pd.read_csv(RAW / name, dtype=ORDER_PRODUCT_DTYPES, chunksize=4_000_000):
        k = len(chunk)
        for c in out:
            out[c][pos:pos + k] = chunk[c].to_numpy()
        pos += k
    assert pos == n, f"{name}: read {pos} rows, expected {n}"
    return out


log("Loading order_products__prior (32M rows, chunked)")
prior = read_order_products("order_products__prior.csv")
log("Loading order_products__train")
train = read_order_products("order_products__train.csv")

# ---------------------------------------------------------------------------
# 2. PROFILE every table (shape, dtypes, nulls, duplicates, uniques, min/max)
# ---------------------------------------------------------------------------
PROFILES = {}


def profile_df(name: str, df: pd.DataFrame, key) -> None:
    rows = []
    for c in df.columns:
        s = df[c]
        numeric = pd.api.types.is_numeric_dtype(s)
        rows.append({
            "column": c, "dtype": str(s.dtype), "nulls": int(s.isna().sum()),
            "unique": int(s.nunique(dropna=True)),
            "min": (s.min() if numeric else "-"), "max": (s.max() if numeric else "-"),
        })
    PROFILES[name] = {
        "rows": len(df), "cols": df.shape[1], "columns": rows,
        "duplicate_rows": int(df.duplicated().sum()),
        "duplicate_keys": int(df.duplicated(subset=key).sum()),
        "key": key,
    }


def profile_arrays(name: str, arr: dict) -> None:
    """Same profile for the big tables, computed with NumPy (no DataFrame copy)."""
    rows = []
    for c, a in arr.items():
        # Unique count via bincount>0 is O(n) and far lighter than pd.unique.
        uniq = int(np.count_nonzero(np.bincount(a.astype(np.int64) - a.min())))
        rows.append({"column": c, "dtype": str(a.dtype), "nulls": 0, "unique": uniq,
                     "min": int(a.min()), "max": int(a.max())})
    PROFILES[name] = {"rows": len(next(iter(arr.values()))), "cols": len(arr), "columns": rows}


log("Profiling tables")
profile_df("orders", orders, ["order_id"])
profile_df("products", products, ["product_id"])
profile_df("aisles", aisles, ["aisle_id"])
profile_df("departments", departments, ["department_id"])
profile_arrays("order_products__prior", prior)
profile_arrays("order_products__train", train)


def pair_duplicates(arr: dict) -> int:
    """Count duplicated (order_id, product_id) pairs.

    Encodes the pair as one int64 and sorts in place: equal neighbours are
    duplicates. This is the memory-light way to find duplicate keys in 32M rows.
    """
    key = arr["order_id"].astype(np.int64) * 100_000 + arr["product_id"]
    key.sort()
    d = int(np.count_nonzero(key[1:] == key[:-1]))
    del key
    return d


for name, arr in (("order_products__prior", prior), ("order_products__train", train)):
    d = pair_duplicates(arr)
    PROFILES[name]["duplicate_keys"] = d
    PROFILES[name]["duplicate_rows"] = d  # a full-row duplicate is also a key duplicate
    PROFILES[name]["key"] = ["order_id", "product_id"]
    STATS[f"{name}_duplicate_pairs"] = d

# ---------------------------------------------------------------------------
# 3. ORDERS AUDIT (quirks 1-4, 6 and general checks)
# ---------------------------------------------------------------------------
log("Auditing orders")
n_orders_raw = len(orders)
STATS["orders_raw"] = n_orders_raw
STATS["customers"] = int(orders["user_id"].nunique())
eval_counts = orders["eval_set"].value_counts().to_dict()
STATS["eval_set_counts"] = {k: int(v) for k, v in eval_counts.items()}

# Lookup arrays indexed by order_id / product_id: O(1) vectorized "joins".
max_order_id = int(orders["order_id"].max())
eval_code = np.full(max_order_id + 1, -1, dtype=np.int8)      # -1 = order id not in orders
eval_code[orders["order_id"].to_numpy()] = orders["eval_set"].cat.codes.to_numpy()
cats = list(orders["eval_set"].cat.categories)
CODE = {c: i for i, c in enumerate(cats)}

# Duplicates
STATS["orders_dup_order_id"] = PROFILES["orders"]["duplicate_keys"]
STATS["orders_dup_user_order_number"] = int(orders.duplicated(["user_id", "order_number"]).sum())
check("orders", "Duplicate order_id / duplicate rows",
      f"{STATS['orders_dup_order_id']} duplicate order_ids, {PROFILES['orders']['duplicate_rows']} duplicate rows, "
      f"{STATS['orders_dup_user_order_number']} duplicate (user_id, order_number)",
      "None needed", "Keys are unique, so order_id is a valid primary key.")

# Order sequence per user must be 1..n with no gaps (validates order_number).
g = orders.groupby("user_id")["order_number"].agg(["min", "max", "count"])
STATS["users_bad_sequence"] = int(((g["min"] != 1) | (g["max"] != g["count"])).sum())
STATS["orders_per_user_min"] = int(g["count"].min())
STATS["orders_per_user_max"] = int(g["count"].max())
STATS["orders_per_user_median"] = float(g["count"].median())
check("orders", "order_number sequence per customer",
      f"{STATS['users_bad_sequence']} customers with gaps; every customer has {STATS['orders_per_user_min']}"
      f"-{STATS['orders_per_user_max']} orders (median {STATS['orders_per_user_median']:.0f})",
      "None needed", "Sequences are complete, so order_number can be trusted for 'nth order' analysis.")

# Value ranges
STATS["dow_range"] = [int(orders.order_dow.min()), int(orders.order_dow.max())]
STATS["hour_range"] = [int(orders.order_hour_of_day.min()), int(orders.order_hour_of_day.max())]
days = orders["days_since_prior_order"]
STATS["days_range"] = [float(days.min()), float(days.max())]
STATS["days_non_integer"] = int((days.dropna() % 1 != 0).sum())
check("orders", "Value ranges",
      f"order_dow {STATS['dow_range']}, hour {STATS['hour_range']}, days_since_prior {STATS['days_range']}; "
      f"{STATS['days_non_integer']} non-integer day values",
      "Stored dow/hour as int8 and days as float (NaN allowed)", "All values are inside their valid ranges.")

# Quirk 1: test orders
n_test = int((orders.eval_set == "test").sum())
STATS["test_orders"] = n_test
users_test = orders.loc[orders.eval_set == "test", "user_id"]
users_train = orders.loc[orders.eval_set == "train", "user_id"]
STATS["users_with_test_order"] = int(users_test.nunique())
STATS["users_with_train_order"] = int(users_train.nunique())
STATS["users_with_both"] = int(np.intersect1d(users_test.to_numpy(), users_train.to_numpy()).size)
# Is the test/train order always the customer's LAST order?
last_num = orders.groupby("user_id")["order_number"].transform("max")
holdout = orders.eval_set.isin(["test", "train"])
STATS["holdout_orders_not_last"] = int((holdout & (orders.order_number != last_num)).sum())

# Items per order (bincount = vectorized group-by-count over order_id)
items_per_order = (np.bincount(prior["order_id"], minlength=max_order_id + 1)
                   + np.bincount(train["order_id"], minlength=max_order_id + 1))
test_ids = orders.loc[orders.eval_set == "test", "order_id"].to_numpy()
STATS["test_orders_with_items"] = int(np.count_nonzero(items_per_order[test_ids]))
check("orders", "Quirk 1: eval_set = 'test' orders",
      f"{fmt(n_test)} test orders ({pct(n_test, n_orders_raw)} of orders), "
      f"{STATS['test_orders_with_items']} of them have products. Each is the customer's last order "
      f"({STATS['holdout_orders_not_last']} holdout orders are not last). {fmt(STATS['users_with_test_order'])} customers "
      f"have a test order, {fmt(STATS['users_with_train_order'])} a train order, {STATS['users_with_both']} both.",
      "Excluded from fact_orders and all basket/KPI analysis; kept only in the raw file",
      "A test order has no items, so it has no basket, departments or reorders. Keeping it would make "
      "'Orders' disagree between pages (orders with items vs all orders).")

# Quirk 2: null days_since_prior_order
n_null = int(days.isna().sum())
first = orders.order_number == 1
STATS["days_null"] = n_null
STATS["days_null_not_first"] = int((days.isna() & ~first).sum())
STATS["first_orders_not_null"] = int((days.notna() & first).sum())
check("orders", "Quirk 2: null days_since_prior_order",
      f"{fmt(n_null)} nulls ({pct(n_null, n_orders_raw)}); {STATS['days_null_not_first']} nulls outside first orders, "
      f"{STATS['first_orders_not_null']} first orders with a value",
      "Kept as NULL; added is_first_order flag; gaps are averaged over non-first orders only",
      "A first order has no previous order, so the null is structural. Filling it with 0 or a mean would invent a gap.")

# Quirk 3: cap at 30
non_null = days.dropna()
n30 = int((non_null == 30).sum())
STATS["days_eq_30"] = n30
STATS["days_eq_30_share_all"] = n30 / n_orders_raw
STATS["days_eq_30_share_nonnull"] = n30 / len(non_null)
STATS["days_value_counts_tail"] = {int(k): int(v) for k, v in non_null.value_counts().sort_index().tail(4).items()}
check("orders", "Quirk 3: days_since_prior_order capped at 30",
      f"{fmt(n30)} orders sit exactly at 30 ({pct(n30, n_orders_raw)} of all orders, "
      f"{pct(n30, len(non_null))} of non-first orders); counts at 27-30: {STATS['days_value_counts_tail']}",
      "Kept 30 but treat it as '30 or more'; added gap_capped flag; prefer medians; "
      "averages are reported as lower bounds",
      "The spike at exactly 30 (vs. its neighbours) shows a cap. True gaps above 30 are unknown, so the mean gap is understated "
      "and we cannot measure true churn (customers who stopped ordering).")

# Quirk 4: sample of customers with 4-100 orders
check("orders", "Quirk 4: customers are a 4-100 order sample",
      f"{fmt(STATS['customers'])} customers, min {STATS['orders_per_user_min']} and max "
      f"{STATS['orders_per_user_max']} orders each; zero one-time customers",
      "Segments built on frequency/gap/basket among repeat customers, not 'new vs repeat'",
      "There are no one-time buyers, so retention rates look better than a full population would. "
      "Findings describe engaged customers.")

# Quirk 6: day-of-week mapping (evidence for the weekend assumption)
dow_counts = orders.order_dow.value_counts().sort_index()
STATS["orders_by_dow_raw"] = {int(k): int(v) for k, v in dow_counts.items()}
top2 = sorted(dow_counts.nlargest(2).index.tolist())
STATS["top2_dow"] = top2
assert top2 == [0, 1], f"Weekend assumption needs revisiting: top-2 days are {top2}"
# Hour profile: share of each day's orders placed 09:00-12:59 (weekend-like mornings)
morning = orders[orders.order_hour_of_day.between(9, 12)].order_dow.value_counts().sort_index()
STATS["share_9_to_13_by_dow"] = {int(k): round(float(morning[k] / dow_counts[k]), 4) for k in dow_counts.index}
check("orders", "Quirk 6: unpublished order_dow mapping",
      f"Orders by day: {STATS['orders_by_dow_raw']}. Days 0 and 1 are clearly the two busiest days.",
      "Days labelled 'Day 0'-'Day 6'. is_weekend = Day 0 or Day 1 (ASSUMPTION, stated everywhere)",
      "Grocery demand typically peaks at the weekend, and Days 0-1 are the two highest-volume days. "
      "We never claim 0 = Sunday as fact.")

# ---------------------------------------------------------------------------
# 4. ORDER-PRODUCTS AUDIT (orphans, ranges, consistency)
# ---------------------------------------------------------------------------
log("Auditing order_products")
max_product_id = int(products.product_id.max())
product_exists = np.zeros(max(max_product_id, int(prior["product_id"].max()), int(train["product_id"].max())) + 1, bool)
product_exists[products.product_id.to_numpy()] = True

for name, arr, expected in (("prior", prior, "prior"), ("train", train, "train")):
    oid = arr["order_id"]
    in_range = oid <= max_order_id
    code = np.where(in_range, eval_code[np.minimum(oid, max_order_id)], -1)
    STATS[f"{name}_orphan_order_ids"] = int(np.count_nonzero(code == -1))
    STATS[f"{name}_items_wrong_eval_set"] = int(np.count_nonzero((code != -1) & (code != CODE[expected])))
    STATS[f"{name}_orphan_product_ids"] = int(np.count_nonzero(~product_exists[arr["product_id"]]))
    STATS[f"{name}_reordered_values"] = sorted(np.unique(arr["reordered"]).tolist())
    STATS[f"{name}_add_to_cart_min"] = int(arr["add_to_cart_order"].min())
    STATS[f"{name}_add_to_cart_max"] = int(arr["add_to_cart_order"].max())

check("order_products", "Duplicate (order_id, product_id)",
      f"prior: {STATS['order_products__prior_duplicate_pairs']}, train: {STATS['order_products__train_duplicate_pairs']}",
      "None needed", "Each product appears once per order, so (order_id, product_id) is a valid composite key.")
check("order_products", "Orphan keys",
      f"Orphan order_ids: prior {STATS['prior_orphan_order_ids']}, train {STATS['train_orphan_order_ids']}. "
      f"Orphan product_ids: prior {STATS['prior_orphan_product_ids']}, train {STATS['train_orphan_product_ids']}. "
      f"Items whose order has a different eval_set: prior {STATS['prior_items_wrong_eval_set']}, train {STATS['train_items_wrong_eval_set']}",
      "None needed; foreign keys enforced in MySQL", "Referential integrity holds, so every join is lossless.")

# add_to_cart_order must be exactly 1..n inside every order. Using bincount we
# compare the sum and the sum of squares of positions with those of 1..n, a
# vectorized test that catches gaps and repeats without sorting 33M rows.
n_items = items_per_order.astype(np.float64)
pos_sum = (np.bincount(prior["order_id"], weights=prior["add_to_cart_order"], minlength=max_order_id + 1)
           + np.bincount(train["order_id"], weights=train["add_to_cart_order"], minlength=max_order_id + 1))
pos_sq = (np.bincount(prior["order_id"], weights=prior["add_to_cart_order"].astype(np.float64) ** 2, minlength=max_order_id + 1)
          + np.bincount(train["order_id"], weights=train["add_to_cart_order"].astype(np.float64) ** 2, minlength=max_order_id + 1))
has = n_items > 0
bad_seq = has & ((pos_sum != n_items * (n_items + 1) / 2) | (pos_sq != n_items * (n_items + 1) * (2 * n_items + 1) / 6))
STATS["orders_bad_cart_sequence"] = int(np.count_nonzero(bad_seq))
del pos_sum, pos_sq
check("order_products", "Value ranges and cart sequence",
      f"reordered values prior {STATS['prior_reordered_values']}, train {STATS['train_reordered_values']}; "
      f"add_to_cart_order {STATS['prior_add_to_cart_min']}-{max(STATS['prior_add_to_cart_max'], STATS['train_add_to_cart_max'])}; "
      f"{STATS['orders_bad_cart_sequence']} orders whose cart positions are not exactly 1..n",
      "Stored reordered as int8, add_to_cart_order as int16", "Values are valid; the int16 type is needed because positions exceed 127.")

# Orders (prior/train) with no items at all
pt_ids = orders.loc[orders.eval_set.isin(["prior", "train"]), "order_id"].to_numpy()
STATS["prior_train_orders_without_items"] = int(np.count_nonzero(items_per_order[pt_ids] == 0))

# A product in a customer's first order cannot be a reorder.
first_order = np.zeros(max_order_id + 1, bool)
first_order[orders.loc[first, "order_id"].to_numpy()] = True
STATS["first_order_items_marked_reordered"] = int(
    np.count_nonzero(prior["reordered"][first_order[prior["order_id"]]])
    + np.count_nonzero(train["reordered"][first_order[train["order_id"]]]))
check("order_products", "Logical consistency",
      f"{STATS['prior_train_orders_without_items']} prior/train orders have no items; "
      f"{STATS['first_order_items_marked_reordered']} items in first orders are flagged as reorders",
      "None needed", "The reordered flag is consistent with order history.")

# ---------------------------------------------------------------------------
# 5. PRODUCTS / AISLES / DEPARTMENTS AUDIT (quirk 5)
# ---------------------------------------------------------------------------
log("Auditing products")
products["product_name"] = products["product_name"].str.strip()
STATS["product_name_nulls"] = int(products.product_name.isna().sum())
STATS["product_duplicate_names"] = int(products.product_name.str.lower().duplicated().sum())
STATS["product_names_replacement_char"] = int(products.product_name.str.contains("�", regex=False).sum())
STATS["product_orphan_aisle"] = int((~products.aisle_id.isin(aisles.aisle_id)).sum())
STATS["product_orphan_department"] = int((~products.department_id.isin(departments.department_id)).sum())
check("products", "Nulls, duplicate names, orphan aisle/department",
      f"{STATS['product_name_nulls']} null names; {STATS['product_duplicate_names']} case-insensitive duplicate names; "
      f"{STATS['product_orphan_aisle']} orphan aisle_ids; {STATS['product_orphan_department']} orphan department_ids; "
      f"{STATS['product_names_replacement_char']} name(s) with a broken character (U+FFFD) in the source file",
      "Trimmed whitespace; kept duplicate names (product_id is the key); left the broken character as-is",
      "Duplicate names are separate catalogue entries with their own ids; one unreadable character does not affect any metric.")

missing_dept_id = int(departments.loc[departments.department == "missing", "department_id"].iloc[0])
missing_aisle_id = int(aisles.loc[aisles.aisle == "missing", "aisle_id"].iloc[0])
in_missing_dept = products.department_id == missing_dept_id
in_missing_aisle = products.aisle_id == missing_aisle_id
STATS["missing_department_id"] = missing_dept_id
STATS["missing_aisle_id"] = missing_aisle_id
STATS["products_missing_department"] = int(in_missing_dept.sum())
STATS["products_missing_aisle"] = int(in_missing_aisle.sum())
STATS["products_missing_both"] = int((in_missing_dept & in_missing_aisle).sum())

times_ordered = (np.bincount(prior["product_id"], minlength=max_product_id + 1)
                 + np.bincount(train["product_id"], minlength=max_product_id + 1))
total_items = int(times_ordered.sum())
missing_items = int(times_ordered[products.loc[in_missing_dept, "product_id"].to_numpy()].sum())
STATS["items_total"] = total_items
STATS["items_missing_department"] = missing_items
STATS["products_never_ordered"] = int(np.count_nonzero(times_ordered[products.product_id.to_numpy()] == 0))
check("products", "Quirk 5: 'missing' aisle and department",
      f"{fmt(STATS['products_missing_department'])} products in department 'missing' and {fmt(STATS['products_missing_aisle'])} in aisle 'missing' "
      f"({STATS['products_missing_both']} in both). They account for {fmt(missing_items)} items ({pct(missing_items, total_items)} of all items).",
      "Kept (real purchases); relabelled as 'Unknown' with is_missing_category flag; excluded from department/aisle "
      "rankings and from 'favourite department'",
      "Dropping them would understate basket size and reorders, but ranking an 'Unknown' department would mislead category owners.")
check("products", "Products never ordered",
      f"{STATS['products_never_ordered']} of {fmt(len(products))} products never appear in an order",
      "Kept in dim_products with times_ordered = 0 and reorder_rate NULL",
      "A dimension should list the full catalogue; NULL avoids a fake 0% reorder rate.")

# ---------------------------------------------------------------------------
# 6. BUILD CLEAN FACT TABLES
# ---------------------------------------------------------------------------
log("Building fact_order_items")
# One items fact: train orders are simply each customer's most recent order, so
# they are real purchases and belong with the prior orders.
items = {c: np.concatenate([prior[c], train[c]]) for c in ORDER_PRODUCT_DTYPES}
del prior, train
n_items_total = len(items["order_id"])
STATS["fact_order_items_rows"] = n_items_total

log("Building fact_orders with order-level features")
fo = orders[orders.eval_set.isin(["prior", "train"])].copy()
fo["eval_set"] = fo["eval_set"].astype(str)
oid = fo["order_id"].to_numpy()
fo["basket_size"] = items_per_order[oid].astype(np.int16)
reordered_per_order = np.bincount(items["order_id"], weights=items["reordered"], minlength=max_order_id + 1)
fo["reordered_items"] = reordered_per_order[oid].astype(np.int16)
fo["reorder_share"] = (fo["reordered_items"] / fo["basket_size"]).astype("float32")
fo["is_first_order"] = (fo["order_number"] == 1)

h = fo["order_hour_of_day"].to_numpy()
# np.select is used because there are five buckets (more than np.where's two).
# Night wraps midnight (21:00-04:59), so it is the default branch.
TOD_LABELS = ["Early Morning", "Morning", "Afternoon", "Evening", "Night"]
fo["time_of_day"] = np.select(
    [(h >= 5) & (h <= 8), (h >= 9) & (h <= 11), (h >= 12) & (h <= 16), (h >= 17) & (h <= 20)],
    TOD_LABELS[:4], default="Night")
fo["is_weekend"] = fo["order_dow"].isin([0, 1])          # ASSUMPTION: Day 0 and Day 1
fo["day_label"] = "Day " + fo["order_dow"].astype(str)
fo["gap_capped"] = fo["days_since_prior_order"] == 30    # 30 means "30 or more"

# --- Outliers: flag, never delete ---------------------------------------
b = fo["basket_size"].to_numpy().astype(np.float64)
q1, q3 = np.percentile(b, [25, 75])
iqr = q3 - q1
upper = q3 + 1.5 * iqr
z = (b - np.mean(b)) / np.std(b)
fo["basket_outlier_iqr"] = b > upper
fo["basket_outlier_z3"] = np.abs(z) > 3
STATS["basket_q1_q3_upper"] = [float(q1), float(q3), float(upper)]
STATS["basket_mean_std"] = [float(np.mean(b)), float(np.std(b))]
STATS["basket_outliers_iqr"] = int(fo["basket_outlier_iqr"].sum())
STATS["basket_outliers_z3"] = int(fo["basket_outlier_z3"].sum())
STATS["basket_min_max"] = [int(b.min()), int(b.max())]
check("fact_orders", "Outliers: basket size",
      f"Q1={q1:.0f}, Q3={q3:.0f}, IQR upper fence={upper:.1f}: {fmt(STATS['basket_outliers_iqr'])} orders above it "
      f"({pct(STATS['basket_outliers_iqr'], len(fo))}); |z|>3: {fmt(STATS['basket_outliers_z3'])} orders; range {int(b.min())}-{int(b.max())} items",
      "Flagged (basket_outlier_iqr, basket_outlier_z3), not deleted; medians reported next to means",
      "Large baskets are plausible (stock-up shops) and are real demand; deleting them would understate volume.")

d = fo["days_since_prior_order"].dropna().to_numpy().astype(np.float64)
dq1, dq3 = np.percentile(d, [25, 75])
dupper = dq3 + 1.5 * (dq3 - dq1)
STATS["days_q1_q3_upper"] = [float(dq1), float(dq3), float(dupper)]
STATS["days_outliers_iqr"] = int(np.count_nonzero(d > dupper))
check("fact_orders", "Outliers: days between orders",
      f"Q1={dq1:.0f}, Q3={dq3:.0f}, IQR upper fence={dupper:.1f}; {STATS['days_outliers_iqr']} values above it "
      f"(the cap at 30 keeps every value inside the fence)",
      "No flag needed beyond gap_capped", "Because of the cap the tail is cut off; the cap, not outliers, is the real limitation.")

n_fo = len(fo)
STATS["fact_orders_rows"] = n_fo
STATS["fact_orders_items_check"] = int(fo["basket_size"].sum())
assert STATS["fact_orders_items_check"] == n_items_total

# ---------------------------------------------------------------------------
# 7. CUSTOMER FEATURES
# ---------------------------------------------------------------------------
log("Building customer features")
nf = fo[~fo.is_first_order]
cust = fo.groupby("user_id").agg(
    total_orders=("order_id", "size"),
    total_items=("basket_size", "sum"),
    avg_basket_size=("basket_size", "mean"),
    median_basket_size=("basket_size", "median"),
    avg_days_between_orders=("days_since_prior_order", "mean"),     # NaN (first order) skipped
    median_days_between_orders=("days_since_prior_order", "median"),
    share_gaps_capped=("gap_capped", "mean"),
    weekend_order_share=("is_weekend", "mean"),
)
cust["reorder_ratio"] = (nf.groupby("user_id")["reordered_items"].sum()
                         / nf.groupby("user_id")["basket_size"].sum())
# share_gaps_capped above divides by all orders; recompute over non-first orders only
cust["share_gaps_capped"] = nf.groupby("user_id")["gap_capped"].mean()

# Favourite department: count items per (user, department) with one bincount.
dept_lookup = np.zeros(max_product_id + 1, dtype=np.int8)
dept_lookup[products.product_id.to_numpy()] = products.department_id.to_numpy()
user_lookup = np.zeros(max_order_id + 1, dtype=np.int32)
user_lookup[orders.order_id.to_numpy()] = orders.user_id.to_numpy()
item_user = user_lookup[items["order_id"]]
item_dept = dept_lookup[items["product_id"]]
n_users = int(orders.user_id.max()) + 1
n_depts = int(departments.department_id.max()) + 1
ud = np.bincount(item_user.astype(np.int64) * n_depts + item_dept, minlength=n_users * n_depts).reshape(n_users, n_depts)
ud[:, missing_dept_id] = 0     # 'missing' is not a meaningful favourite
fav = ud.argmax(axis=1)        # ties -> lowest department_id (documented)
del ud, item_dept
dept_name = departments.set_index("department_id")["department"]
cust["favourite_department"] = dept_name.reindex(fav[cust.index]).to_numpy()

tod_code = pd.Categorical(fo["time_of_day"], categories=TOD_LABELS).codes
ut = np.bincount(fo["user_id"].to_numpy().astype(np.int64) * 5 + tod_code, minlength=n_users * 5).reshape(n_users, 5)
cust["preferred_time_of_day"] = np.array(TOD_LABELS)[ut.argmax(axis=1)[cust.index]]
del ut
cust = cust.reset_index()
STATS["dim_customers_rows"] = len(cust)

# ---------------------------------------------------------------------------
# 8. PRODUCT FEATURES
# ---------------------------------------------------------------------------
log("Building product features")
pid = products.product_id.to_numpy()
reorders = np.bincount(items["product_id"], weights=items["reordered"], minlength=max_product_id + 1)
pos_sum = np.bincount(items["product_id"], weights=items["add_to_cart_order"], minlength=max_product_id + 1)
products["times_ordered"] = times_ordered[pid]
with np.errstate(divide="ignore", invalid="ignore"):
    products["reorder_rate"] = np.where(times_ordered[pid] > 0, reorders[pid] / times_ordered[pid], np.nan)
    products["avg_add_to_cart_position"] = np.where(times_ordered[pid] > 0, pos_sum[pid] / times_ordered[pid], np.nan)

# Unique customers per product: encode (user, product) as one int64, sort in
# place, and count runs. Run length >= 2 means the customer bought it again.
key = item_user.astype(np.int64) * (max_product_id + 1) + items["product_id"]
del item_user
key.sort()
starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
run_len = np.diff(np.r_[starts, len(key)])
pair_product = (key[starts] % (max_product_id + 1)).astype(np.int32)
del key
uniq_cust = np.bincount(pair_product, minlength=max_product_id + 1)
repeat_cust = np.bincount(pair_product, weights=(run_len >= 2), minlength=max_product_id + 1)
STATS["user_product_pairs"] = int(len(starts))
del starts, run_len, pair_product
products["unique_customers"] = uniq_cust[pid]
with np.errstate(divide="ignore", invalid="ignore"):
    products["repeat_customer_share"] = np.where(uniq_cust[pid] > 0, repeat_cust[pid] / uniq_cust[pid], np.nan)

# Standardise category labels: keep raw names, add clean display names.
aisles["aisle_label"] = np.where(aisles.aisle == "missing", "Unknown", aisles.aisle.str.title())
departments["department_label"] = np.where(departments.department == "missing", "Unknown",
                                           departments.department.str.title())
aisles["is_missing_category"] = aisles.aisle == "missing"
departments["is_missing_category"] = departments.department == "missing"
products = (products
            .merge(aisles[["aisle_id", "aisle", "aisle_label"]], on="aisle_id", how="left")
            .merge(departments[["department_id", "department", "department_label"]], on="department_id", how="left"))
products["is_missing_category"] = (products.department_id == missing_dept_id) | (products.aisle_id == missing_aisle_id)
cust["favourite_department"] = cust["favourite_department"].str.title()

# ---------------------------------------------------------------------------
# 9. SAVE
# ---------------------------------------------------------------------------
log("Saving Parquet")
fo = fo.drop(columns=[])  # explicit column order below
fo = fo[["order_id", "user_id", "eval_set", "order_number", "order_dow", "day_label", "order_hour_of_day",
         "time_of_day", "is_weekend", "days_since_prior_order", "gap_capped", "is_first_order",
         "basket_size", "reordered_items", "reorder_share", "basket_outlier_iqr", "basket_outlier_z3"]]
fo.to_parquet(CLEAN / "fact_orders.parquet", index=False)
pq.write_table(pa.table(items), CLEAN / "fact_order_items.parquet", row_group_size=2_000_000)
products.to_parquet(CLEAN / "dim_products.parquet", index=False)
aisles.to_parquet(CLEAN / "dim_aisles.parquet", index=False)
departments.to_parquet(CLEAN / "dim_departments.parquet", index=False)
cust.to_parquet(CLEAN / "dim_customers.parquet", index=False)

# ---------------------------------------------------------------------------
# 10. RECONCILIATION + REPORT
# ---------------------------------------------------------------------------
STATS["reconciliation"] = {
    "orders_raw": n_orders_raw, "minus_test_orders": n_test,
    "fact_orders": n_fo, "difference_explained": n_orders_raw - n_test - n_fo,
    "items_raw": EXPECTED_ROWS["order_products__prior.csv"] + EXPECTED_ROWS["order_products__train.csv"],
    "fact_order_items": n_items_total,
    "products_raw": EXPECTED_ROWS["products.csv"], "dim_products": len(products),
    "customers_raw": STATS["customers"], "dim_customers": len(cust),
}
r = STATS["reconciliation"]
assert r["difference_explained"] == 0 and r["items_raw"] == r["fact_order_items"]
assert r["products_raw"] == r["dim_products"] and r["customers_raw"] == r["dim_customers"]

with open(ROOT / "outputs" / "clean_stats.json", "w") as fh:
    json.dump(STATS, fh, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def md_profile(name, p):
    lines = [f"### {name} — {fmt(p['rows'])} rows × {p['cols']} columns",
             f"Duplicate rows: {fmt(p['duplicate_rows'])} · duplicate keys {p['key']}: {fmt(p['duplicate_keys'])}", "",
             "| column | dtype | nulls | unique | min | max |", "|---|---|---:|---:|---:|---:|"]
    for c in p["columns"]:
        mn = c["min"] if c["min"] == "-" else f"{c['min']:g}" if isinstance(c["min"], float) else fmt(int(c["min"]))
        mx = c["max"] if c["max"] == "-" else f"{c['max']:g}" if isinstance(c["max"], float) else fmt(int(c["max"]))
        lines.append(f"| {c['column']} | {c['dtype']} | {fmt(c['nulls'])} | {fmt(c['unique'])} | {mn} | {mx} |")
    return "\n".join(lines)


report = ["# Data Quality Report — FreshCart (Instacart 2017 data)", "",
          "Generated automatically by `src/01_clean.py`; every number below comes from that run "
          "(raw values in `outputs/clean_stats.json`).", "",
          "## 1. Checks, findings and actions", "",
          "| # | Table | Check | Finding | Action taken | Reason |", "|---|---|---|---|---|---|"]
for i, (area, name, finding, action, reason) in enumerate(CHECKS, 1):
    report.append(f"| {i} | {area} | {name} | {finding} | {action} | {reason} |")
report += ["", "## 2. Row reconciliation (raw → clean)", "",
           "| Table | Raw rows | Clean rows | Difference | Explanation |", "|---|---:|---:|---:|---|",
           f"| orders → fact_orders | {fmt(r['orders_raw'])} | {fmt(r['fact_orders'])} | {fmt(r['orders_raw'] - r['fact_orders'])} | "
           f"the {fmt(n_test)} test orders (no products) were excluded; nothing else removed |",
           f"| order_products prior + train → fact_order_items | {fmt(r['items_raw'])} | {fmt(r['fact_order_items'])} | 0 | prior and train combined; no duplicates or orphans |",
           f"| products → dim_products | {fmt(r['products_raw'])} | {fmt(r['dim_products'])} | 0 | all products kept, including never-ordered and 'missing' |",
           f"| customers (distinct user_id) → dim_customers | {fmt(r['customers_raw'])} | {fmt(r['dim_customers'])} | 0 | every customer has at least 3 orders with items |",
           f"| aisles / departments | 134 / 21 | {len(aisles)} / {len(departments)} | 0 | 'missing' relabelled 'Unknown', not dropped |",
           "", "## 3. Engineered features", "",
           "| Level | Feature | Definition |", "|---|---|---|",
           "| Order | basket_size | number of products in the order |",
           "| Order | reorder_share | reordered items ÷ basket_size (always 0 for a first order) |",
           "| Order | time_of_day | `np.select`: Early Morning 05-08, Morning 09-11, Afternoon 12-16, Evening 17-20, Night 21-04 |",
           "| Order | is_weekend | Day 0 or Day 1 (**assumption**, see check on quirk 6) |",
           "| Order | is_first_order, gap_capped | order_number = 1; days_since_prior_order = 30 (means 30+) |",
           "| Order | basket_outlier_iqr, basket_outlier_z3 | above Q3 + 1.5·IQR; \\|z\\| > 3 |",
           "| Customer | total_orders, total_items, avg/median_basket_size | over orders with items |",
           "| Customer | avg/median_days_between_orders | over non-first orders; 30 = 30+, so averages are lower bounds |",
           "| Customer | reorder_ratio | reordered items ÷ items, over non-first orders only (first orders cannot contain reorders) |",
           "| Customer | favourite_department | department with most items, excluding 'missing'; ties → lowest department_id |",
           "| Customer | preferred_time_of_day | most frequent time_of_day bucket; ties → earliest bucket |",
           "| Product | times_ordered, unique_customers | item rows; distinct customers who bought it |",
           "| Product | reorder_rate | reordered items ÷ times_ordered |",
           "| Product | repeat_customer_share | share of its customers who bought it 2+ times (habit strength) |",
           "| Product | avg_add_to_cart_position | mean add_to_cart_order |",
           "", "## 4. Table profiles (raw data)", ""]
for name, p in PROFILES.items():
    report += [md_profile(name, p), ""]
(ROOT / "outputs" / "data_quality_report.md").write_text("\n".join(report), encoding="utf-8")

log(f"Done. fact_orders={fmt(n_fo)}, fact_order_items={fmt(n_items_total)}, "
    f"customers={fmt(len(cust))}, products={fmt(len(products))}")
