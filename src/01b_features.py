"""Phase 1b: analytical features that need the cleaned tables.

Run after 01_clean.py:  .venv\\Scripts\\python src\\01b_features.py  (~1-2 min)

Adds
  dim_customers.segment            rule-based segments (utils.assign_segments)
  dim_day_hour.parquet             168 day x hour slots with order counts and peak flag
  product_pairs.parquet            market-basket pairs among the top 2,000 products
Writes the numbers it uses to outputs/features_stats.json.
"""
import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from basket import product_pairs
from utils import CLEAN, ROOT, SEGMENT_ORDER, assign_segments

stats = {}

# --- 1. Segments --------------------------------------------------------------
cust = pd.read_parquet(CLEAN / "dim_customers.parquet")
seg, thresholds = assign_segments(cust)
cust["segment"] = seg
# segment_sort lets Power BI and SQL show segments in a meaningful order.
cust["segment_sort"] = pd.Categorical(seg, categories=SEGMENT_ORDER).codes + 1
cust.to_parquet(CLEAN / "dim_customers.parquet", index=False)
stats["segment_thresholds"] = thresholds
stats["segment_customers"] = cust["segment"].value_counts().reindex(SEGMENT_ORDER).astype(int).to_dict()
print("Segment thresholds:", thresholds)
print(cust["segment"].value_counts().reindex(SEGMENT_ORDER))

# --- 2. Day x hour dimension with peak flag -----------------------------------
fo = pd.read_parquet(CLEAN / "fact_orders.parquet",
                     columns=["order_id", "order_dow", "order_hour_of_day", "time_of_day", "is_weekend"])
slots = (fo.groupby(["order_dow", "order_hour_of_day"], observed=True)
           .agg(orders=("order_id", "size"), time_of_day=("time_of_day", "first"),
                is_weekend=("is_weekend", "first"))
           .reset_index())
assert len(slots) == 168, "every day x hour combination should have orders"
slots["slot_id"] = slots["order_dow"].astype(int) * 100 + slots["order_hour_of_day"].astype(int)
slots["day_label"] = "Day " + slots["order_dow"].astype(str)
slots["hour_label"] = slots["order_hour_of_day"].map(lambda h: f"{h:02d}:00")
slots["share_of_orders"] = slots["orders"] / slots["orders"].sum()
# Peak slots = the busiest 10% of the 168 weekly slots (orders >= 90th percentile).
peak_cut = np.percentile(slots["orders"], 90)
slots["is_peak"] = slots["orders"] >= peak_cut
slots["slot_rank"] = slots["orders"].rank(ascending=False, method="first").astype(int)
slots = slots[["slot_id", "order_dow", "day_label", "order_hour_of_day", "hour_label", "time_of_day",
               "is_weekend", "orders", "share_of_orders", "slot_rank", "is_peak"]]
slots.to_parquet(CLEAN / "dim_day_hour.parquet", index=False)
stats["peak_cutoff_orders"] = float(peak_cut)
stats["peak_slots"] = int(slots["is_peak"].sum())
stats["peak_share_of_orders"] = float(slots.loc[slots.is_peak, "share_of_orders"].sum())
print(f"Peak slots: {stats['peak_slots']} carry {stats['peak_share_of_orders']:.1%} of orders")

# --- 3. Habit products --------------------------------------------------------
# Defined ONCE here so the notebook, SQL and Power BI all use the same list:
# top quartile on volume AND top quartile on repeat-customer share, among
# products that sold and are not in the 'missing' category.
products = pd.read_parquet(CLEAN / "dim_products.parquet")
listed = products[~products.is_missing_category & (products.times_ordered > 0)]
v75 = float(np.quantile(listed.times_ordered, 0.75))
r75 = float(np.quantile(listed.repeat_customer_share, 0.75))
products["is_habit_product"] = (~products.is_missing_category & (products.times_ordered >= v75)
                                & (products.repeat_customer_share >= r75)).astype(bool)
products.to_parquet(CLEAN / "dim_products.parquet", index=False)
stats.update(habit_volume_p75=v75, habit_repeat_p75=r75, habit_products=int(products.is_habit_product.sum()))
print(f"Habit products: {stats['habit_products']:,} (volume >= {v75:,.0f}, repeat share >= {r75:.1%})")

# --- 4. Market basket ---------------------------------------------------------
items = pq.read_table(CLEAN / "fact_order_items.parquet", columns=["order_id", "product_id"])
order_ids = items.column("order_id").to_numpy()
product_ids = items.column("product_id").to_numpy()
del items
pairs = product_pairs(order_ids, product_ids, products, n_orders=len(fo), top_n=2000, min_orders=500)
del order_ids, product_ids
pairs.to_parquet(CLEAN / "product_pairs.parquet", index=False)
stats["pairs_total"] = len(pairs)
stats["pairs_trivial"] = int(pairs["is_trivial"].sum())
stats["pairs_cross_department"] = int(pairs["is_cross_department"].sum())
print(f"Pairs with >=500 orders together: {len(pairs):,}; trivial: {stats['pairs_trivial']:,}")

with open(ROOT / "outputs" / "features_stats.json", "w") as fh:
    json.dump(stats, fh, indent=2)
