"""Generates notebooks/analysis.ipynb (kept in the repo so the notebook can be rebuilt).

Run:  .venv\\Scripts\\python notebooks\\build_notebook.py
Then: .venv\\Scripts\\python -m jupyter nbconvert --to notebook --execute --inplace notebooks\\analysis.ipynb

Narrative cells hold no hard-coded results: every number shown in titles and
"So what?" notes is produced by an f-string in the cell that computed it.
"""
from pathlib import Path

import nbformat as nbf

cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


# ---------------------------------------------------------------- intro
md("""
# FreshCart — Customer & Basket Analytics

**Leadership's question:** *"Help us understand our customers, and tell us what to do next to increase repeat orders and basket size."*

This notebook answers it as a story, one section per question:

| # | Question | Section |
|---|---|---|
| Q1 | Who are our customers? | Segments |
| Q2 | When do they order? | Day × hour timing |
| Q3 | What do they buy? | Departments, aisles, Pareto, basket size |
| Q4 | What do they reorder? | Reorder rates, habit products |
| Q5 | What is bought together? | Market basket: support, confidence, lift |
| Q6 | What should we do next? | Prioritised recommendations |

**Data:** Instacart Online Grocery Shopping Dataset 2017 (Kaggle `psparks/instacart-market-basket-analysis`, CC0), framed as the fictional company FreshCart.
Cleaned by `src/01_clean.py` and `src/01b_features.py` (see `data_quality_report.md`).

**Reading rules used throughout**
* There are no prices, revenue or calendar dates, so value is measured in **orders, items, customers and reorders**.
* `days_since_prior_order` is capped at 30, so **30 means "30 or more"**, and average gaps are lower bounds.
* The weekday mapping was never published: days are **Day 0–Day 6**. *Assumption:* Day 0 and Day 1 (the two busiest days) are the weekend.
* Every customer has 4–100 orders, so this is a sample of **repeat** customers, not the full population.
""")

code(r'''
# Setup -----------------------------------------------------------------------
import sys, json, warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns
from scipy import stats
from IPython.display import Markdown, display

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT / "src"))
from utils import CLEAN, SEGMENT_ORDER, assign_segments   # shared project helpers
from basket import product_pairs

warnings.filterwarnings("ignore", category=FutureWarning)
pd.set_option("display.max_columns", 30)
pd.set_option("display.width", 200)
IMG = ROOT / "images" / "analysis"
IMG.mkdir(parents=True, exist_ok=True)
METRICS = {}            # every headline number, saved to outputs/notebook_metrics.json

# One consistent palette: ONE highlight colour for the insight, greys for context.
HIGHLIGHT, GREY, MID_GREY = "#257de0", "#c9c9c9", "#8c8c8c"
TEXT, TEXT2 = "#191919", "#666666"
SEG_COLORS = dict(zip(SEGMENT_ORDER, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))  # fixed order
plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
    "font.family": "Segoe UI", "font.size": 10, "axes.titlesize": 12.5, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.edgecolor": MID_GREY, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ececec", "grid.linewidth": 0.8, "axes.axisbelow": True,
})

def save(fig, name):
    """Save every key chart as PNG for the README and slides."""
    fig.savefig(IMG / f"{name}.png", facecolor="white")

def so_what(text):
    display(Markdown(f"> **So what?** {text}"))

pct = lambda x, d=1: f"{100 * x:.{d}f}%"
''')

code(r'''
# Load cleaned tables (small dtypes; the 33.8M-row item table is read column-by-column later)
fo   = pd.read_parquet(CLEAN / "fact_orders.parquet")
cust = pd.read_parquet(CLEAN / "dim_customers.parquet")
prod = pd.read_parquet(CLEAN / "dim_products.parquet")
deps = pd.read_parquet(CLEAN / "dim_departments.parquet")
slots = pd.read_parquet(CLEAN / "dim_day_hour.parquet")
fo = fo.merge(cust[["user_id", "segment"]], on="user_id", how="left")   # 3.3M x 1 small column join

N_CUST, N_ORDERS, N_ITEMS = len(cust), len(fo), int(fo.basket_size.sum())
REORDER_RATE = fo.reordered_items.sum() / N_ITEMS
METRICS.update(customers=N_CUST, orders=N_ORDERS, items=N_ITEMS,
               avg_basket=N_ITEMS / N_ORDERS, reorder_rate=float(REORDER_RATE))
display(Markdown(f"**Scale:** {N_CUST:,} customers · {N_ORDERS:,} orders with products · {N_ITEMS:,} items · "
                 f"average basket {N_ITEMS / N_ORDERS:.2f} items · {pct(REORDER_RATE)} of items are reorders."))
''')

# ---------------------------------------------------------------- Q1
md("""
## Q1 — Who are our customers?

**Approach.** Five explainable, rule-based segments. The thresholds are **customer-level quantiles** (`np.quantile`), so they come from the data rather than from guesswork. Rules are applied **in order and the first match wins** (`np.select`):

1. **Champions**: order count ≥ P75 **and** median gap ≤ P25 (many orders, roughly weekly).
2. **Loyal Regulars**: order count ≥ P50 **and** median gap ≤ P50 (above-median orders, steady rhythm).
3. **Stock-Up Shoppers**: median gap > P50 **and** average basket ≥ P75 (slow rhythm, big baskets).
4. **At-Risk / Infrequent**: median gap ≥ P75 (slow rhythm, smaller baskets; many hit the 30+ cap).
5. **Occasional**: everyone else.

The median gap is used rather than the mean because the cap at 30 distorts means.
""")

code(r'''
seg_check, T = assign_segments(cust)
assert (seg_check == cust["segment"].to_numpy()).all()      # same rules as the stored segment
display(pd.Series(T, name="threshold").to_frame())

seg = (fo.groupby("segment")
         .agg(orders=("order_id", "size"), items=("basket_size", "sum"), reordered=("reordered_items", "sum"))
         .join(cust.groupby("segment").agg(customers=("user_id", "size"),
                                           median_gap=("median_days_between_orders", "median"),
                                           reorder_ratio=("reorder_ratio", "mean"),
                                           orders_per_customer=("total_orders", "mean")))
         .reindex(SEGMENT_ORDER))
seg["share_customers"] = seg.customers / seg.customers.sum()
seg["share_orders"] = seg.orders / seg.orders.sum()
seg["share_items"] = seg["items"] / seg["items"].sum()
seg["avg_basket"] = seg["items"] / seg.orders
seg["orders_vs_customers_ratio"] = seg.share_orders / seg.share_customers
display(seg[["customers", "share_customers", "share_orders", "share_items", "orders_per_customer",
             "median_gap", "avg_basket", "reorder_ratio", "orders_vs_customers_ratio"]]
        .style.format({"customers": "{:,}", "share_customers": "{:.1%}", "share_orders": "{:.1%}",
                       "share_items": "{:.1%}", "orders_per_customer": "{:.1f}", "median_gap": "{:.0f}",
                       "avg_basket": "{:.1f}", "reorder_ratio": "{:.1%}", "orders_vs_customers_ratio": "{:.2f}x"}))
METRICS["segments"] = seg.reset_index().to_dict(orient="records")
METRICS["segment_thresholds"] = T
''')

code(r'''
champ, loyal = seg.loc["Champions"], seg.loc["Loyal Regulars"]
title = (f"Champions are {pct(champ.share_customers, 0)} of customers but place {pct(champ.share_orders, 0)} of orders")
fig, ax = plt.subplots(figsize=(9, 4.2))
y = np.arange(len(seg))
ax.barh(y + 0.2, seg.share_customers, height=0.38, color=GREY, label="Share of customers")
ax.barh(y - 0.2, seg.share_orders, height=0.38, color=HIGHLIGHT, label="Share of orders")
for i, (c, o) in enumerate(zip(seg.share_customers, seg.share_orders)):
    ax.text(c + 0.004, i + 0.2, pct(c, 0), va="center", color=TEXT2, fontsize=9)
    ax.text(o + 0.004, i - 0.2, pct(o, 0), va="center", color=TEXT, fontsize=9, fontweight="bold")
ax.set_yticks(y, seg.index); ax.invert_yaxis()
ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Share of total"); ax.set_title(title)
ax.legend(loc="lower right", frameon=False)
save(fig, "q1_segments_share"); plt.show()
METRICS["champions_share_customers"] = float(champ.share_customers)
METRICS["champions_share_orders"] = float(champ.share_orders)
top2 = seg.loc[["Champions", "Loyal Regulars"]]
so_what(f"Champions and Loyal Regulars together are {pct(top2.share_customers.sum())} of customers but place "
        f"{pct(top2.share_orders.sum())} of orders. Champions order every ~{champ.median_gap:.0f} days (median) and "
        f"place {champ.orders_per_customer:.1f} orders each on average. The largest groups, Occasional and At-Risk / Infrequent, "
        f"are {pct(seg.loc[['Occasional', 'At-Risk / Infrequent']].share_customers.sum())} of customers but only "
        f"{pct(seg.loc[['Occasional', 'At-Risk / Infrequent']].share_orders.sum())} of orders: that gap is the repeat-order opportunity.")
''')

code(r'''
# How the segments behave differently (indexed to the all-customer average = 1.0)
behaviour = cust.groupby("segment").agg(
    orders=("total_orders", "mean"), median_gap=("median_days_between_orders", "mean"),
    basket=("avg_basket_size", "mean"), reorder_ratio=("reorder_ratio", "mean"),
    weekend_share=("weekend_order_share", "mean"), capped_gap_share=("share_gaps_capped", "mean")).reindex(SEGMENT_ORDER)
overall = cust[["total_orders", "median_days_between_orders", "avg_basket_size", "reorder_ratio",
                "weekend_order_share", "share_gaps_capped"]].mean().to_numpy()
index = behaviour / overall
display(behaviour.round(3))
display(Markdown("**Index vs the average customer (1.00 = average)**"))
display(index.round(2))
sw = seg.loc["Stock-Up Shoppers"]; ar = behaviour.loc["At-Risk / Infrequent"]
so_what(f"Stock-Up Shoppers order slowly but fill the biggest baskets ({sw.avg_basket:.1f} items vs "
        f"{N_ITEMS / N_ORDERS:.1f} overall). At-Risk / Infrequent customers hit the 30+ day cap on "
        f"{pct(ar.capped_gap_share, 0)} of their gaps, so they are the clearest win-back audience.")
''')

# ---------------------------------------------------------------- Q2
md("""
## Q2 — When do customers order?

A **day × hour heatmap** of all orders. *Peak slots* are the busiest 10% of the 168 weekly slots (orders ≥ the 90th percentile of slot volume), computed in `src/01b_features.py`.
""")

code(r'''
grid = slots.pivot(index="order_dow", columns="order_hour_of_day", values="orders")
peak = slots.pivot(index="order_dow", columns="order_hour_of_day", values="is_peak")
n_peak, peak_share = int(slots.is_peak.sum()), slots.loc[slots.is_peak, "share_of_orders"].sum()
top = slots.sort_values("orders", ascending=False).iloc[0]
peak_hours = slots.loc[slots.is_peak, "order_hour_of_day"]
peak_days = sorted(slots.loc[slots.is_peak, "order_dow"].unique())
title = (f"{n_peak} peak slots (10% of the week) carry {pct(peak_share, 0)} of orders, "
         f"all on Day {' & Day '.join(map(str, peak_days))} between {peak_hours.min():02d}:00 and {peak_hours.max() + 1:02d}:00")
fig, ax = plt.subplots(figsize=(11, 3.9))
sns.heatmap(grid / 1000, cmap="Blues", ax=ax, cbar_kws={"label": "Orders (thousands)", "pad": 0.01},
            linewidths=0.6, linecolor="white")
for (d, h), is_pk in np.ndenumerate(peak.to_numpy()):
    if is_pk:
        ax.add_patch(plt.Rectangle((h, d), 1, 1, fill=False, edgecolor=TEXT, linewidth=1.6))
ax.set_yticklabels([f"Day {d}" for d in grid.index], rotation=0)
ax.set_xticklabels([f"{h:02d}" for h in grid.columns], rotation=0)
ax.set_xlabel("Hour of day (outlined = peak slot)"); ax.set_ylabel("")
ax.set_title(title)
save(fig, "q2_day_hour_heatmap"); plt.show()
METRICS.update(peak_slots=n_peak, peak_share=float(peak_share), peak_days=[int(d) for d in peak_days],
               peak_hour_min=int(peak_hours.min()), peak_hour_max=int(peak_hours.max()),
               top_slot=f"Day {int(top.order_dow)} {int(top.order_hour_of_day):02d}:00", top_slot_orders=int(top.orders))
day_share = fo.order_dow.value_counts(normalize=True).sort_index()
hour_cum = fo.order_hour_of_day.value_counts(normalize=True).sort_index().cumsum()
METRICS["share_weekend_orders"] = float(fo.is_weekend.mean())
METRICS["share_orders_10_to_16"] = float(fo.order_hour_of_day.between(10, 16).mean())
so_what(f"The single busiest slot is Day {int(top.order_dow)} at {int(top.order_hour_of_day):02d}:00 "
        f"({int(top.orders):,} orders). Day 0 and Day 1 together take {pct(fo.is_weekend.mean())} of weekly orders "
        f"(vs {pct(2/7)} if days were equal), and {pct(fo.order_hour_of_day.between(10, 16).mean())} of all orders land "
        f"between 10:00 and 16:59. Rider and picker capacity should be weighted to Day 0/1 late mornings and early afternoons; "
        f"orders before 07:00 are only {pct(hour_cum.loc[6])} of volume.")
''')

code(r'''
# Hourly curve: weekend vs weekday, per day so the two lines are comparable (2 vs 5 days)
curve = (fo.groupby(["is_weekend", "order_hour_of_day"]).size().unstack(0)
           .rename(columns={True: "Weekend*", False: "Weekday"}))
curve["Weekend*"] /= 2; curve["Weekday"] /= 5
peak_we, peak_wd = curve["Weekend*"].idxmax(), curve["Weekday"].idxmax()
ratio = curve.loc[peak_we, "Weekend*"] / curve.loc[peak_wd, "Weekday"]
fig, ax = plt.subplots(figsize=(9, 3.8))
ax.plot(curve.index, curve["Weekday"] / 1000, color=MID_GREY, lw=2)
ax.plot(curve.index, curve["Weekend*"] / 1000, color=HIGHLIGHT, lw=2)
# Direct labels next to each line's peak (no legend needed, labels never collide)
ax.text(peak_we + 0.4, curve["Weekend*"].max() / 1000 + 1.5, "Weekend* (Day 0-1)", color=TEXT, fontweight="bold")
ax.text(peak_wd + 0.4, curve["Weekday"].max() / 1000 - 4.5, "Weekday (Day 2-6)", color=TEXT2)
ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
ax.set_xlabel("Hour of day"); ax.set_ylabel("Orders per day (thousands)")
ax.set_title(f"A weekend* day peaks at {ratio:.1f}x the orders of a weekday at its peak hour")
ax.set_xlim(0, 23.5); ax.set_ylim(0, curve.to_numpy().max() / 1000 * 1.15)
save(fig, "q2_hourly_weekend_vs_weekday"); plt.show()
METRICS["weekend_vs_weekday_peak_ratio"] = float(ratio)
so_what(f"Per day, the weekend* peak ({peak_we:02d}:00) is {ratio:.1f}x the weekday peak ({peak_wd:02d}:00). "
        "*Weekend = Day 0/1 is our stated assumption.")
''')

code(r'''
# Timing by segment and by department
tod_seg = pd.crosstab(fo.segment, fo.time_of_day, normalize="index").reindex(SEGMENT_ORDER)[
    ["Early Morning", "Morning", "Afternoon", "Evening", "Night"]]
tod_seg["Weekend*"] = fo.groupby("segment").is_weekend.mean()
display(tod_seg.style.format("{:.1%}"))
champ_morning = tod_seg.loc["Champions", ["Early Morning", "Morning"]].sum()
all_morning = fo.time_of_day.isin(["Early Morning", "Morning"]).mean()
so_what(f"Segments keep similar clocks: Champions place {pct(champ_morning)} of orders before noon vs {pct(all_morning)} overall. "
        "Timing differs far more by day and hour than by segment, so one capacity plan serves all segments, "
        "and campaign send-times can follow the overall curve.")
''')

md("""
**Statistical check: is the weekend\\* basket really bigger?**
Basket size is skewed (a long right tail), so we use the **Mann–Whitney U test** (no normality assumption) rather than a t-test. With 3.3M orders almost any difference is "significant", so we also report the **effect size** (the difference in means and medians, plus the rank-biserial correlation) to judge whether it matters in practice.
""")

code(r'''
we = fo.loc[fo.is_weekend, "basket_size"].to_numpy()
wd = fo.loc[~fo.is_weekend, "basket_size"].to_numpy()
u, p = stats.mannwhitneyu(we, wd, alternative="two-sided")
rank_biserial = 2 * u / (len(we) * len(wd)) - 1          # effect size in [-1, 1]
res = pd.DataFrame({"weekend*": [len(we), we.mean(), np.median(we)], "weekday": [len(wd), wd.mean(), np.median(wd)]},
                   index=["orders", "mean basket", "median basket"])
display(res.style.format("{:,.2f}"))
METRICS.update(mw_p=float(p), mw_rank_biserial=float(rank_biserial),
               basket_weekend_mean=float(we.mean()), basket_weekday_mean=float(wd.mean()))
p_txt = "< 1e-300 (underflows to 0)" if p == 0 else f"= {p:.2e}"
display(Markdown(f"Mann–Whitney U p-value {p_txt}; rank-biserial effect size = {rank_biserial:.3f}."))
so_what(f"Weekend* baskets average {we.mean():.2f} items vs {wd.mean():.2f} on weekdays. The difference is statistically "
        f"significant (p {p_txt}) but the effect is {'tiny' if abs(rank_biserial) < 0.1 else 'meaningful'} "
        f"(rank-biserial {rank_biserial:.3f}). Days drive **how many** orders arrive, not how big each basket is.")
''')

# ---------------------------------------------------------------- Q3
md("## Q3 — What do customers buy?")

code(r'''
listed = prod[~prod.is_missing_category & (prod.times_ordered > 0)]
dep = (listed.groupby("department_label")
             .agg(items=("times_ordered", "sum"), products=("product_id", "size"))
             .sort_values("items", ascending=False))
dep["share"] = dep["items"] / N_ITEMS          # share of ALL items (incl. the 0.2% 'Unknown')
title = (f"Produce alone is {pct(dep.loc['Produce', 'share'], 0)} of items; produce and dairy & eggs together are "
         f"{pct(dep.loc[['Produce', 'Dairy Eggs'], 'share'].sum(), 0)}")
fig, ax = plt.subplots(figsize=(9, 5.2))
colors = [HIGHLIGHT if d in ("Produce", "Dairy Eggs") else GREY for d in dep.index]
ax.barh(dep.index, dep.share, color=colors)
for i, s in enumerate(dep.share):
    ax.text(s + 0.003, i, pct(s), va="center", fontsize=8.5, color=TEXT2)
ax.invert_yaxis(); ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Share of all items ordered"); ax.set_title(title)
save(fig, "q3_departments"); plt.show()
METRICS["dept_share"] = dep.share.round(4).to_dict()
aisle = (listed.groupby(["aisle_label", "department_label"]).times_ordered.sum()
               .sort_values(ascending=False).head(10).rename("items").reset_index())
aisle["share"] = aisle["items"] / N_ITEMS
display(aisle.style.format({"items": "{:,}", "share": "{:.1%}"}))
METRICS["top_aisles"] = aisle.head(5).to_dict(orient="records")
so_what(f"The top two aisles, {aisle.aisle_label[0]} and {aisle.aisle_label[1]}, are {pct(aisle.share[:2].sum())} of all items. "
        "Fresh categories set the order rhythm, so their availability and quality are the core of the proposition.")
''')

code(r'''
# Pareto: what % of products drive 80% of items?
t = np.sort(prod.loc[prod.times_ordered > 0, "times_ordered"].to_numpy())[::-1]
cum = np.cumsum(t) / t.sum()
k80 = int(np.searchsorted(cum, 0.80) + 1)
share80 = k80 / len(t)
top100 = cum[99]
fig, ax = plt.subplots(figsize=(8.5, 3.8))
x = np.arange(1, len(t) + 1) / len(t)
ax.plot(x, cum, color=HIGHLIGHT, lw=2)
ax.axhline(0.8, color=MID_GREY, lw=1, ls="--"); ax.axvline(share80, color=MID_GREY, lw=1, ls="--")
ax.annotate(f"{k80:,} products ({pct(share80)})\n= 80% of items", xy=(share80, 0.8), xytext=(share80 + 0.08, 0.55),
            arrowprops=dict(arrowstyle="->", color=TEXT2), color=TEXT)
ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0)); ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Share of products sold (ranked by volume)"); ax.set_ylabel("Cumulative share of items")
ax.set_title(f"{pct(share80, 0)} of products drive 80% of all items")
save(fig, "q3_pareto"); plt.show()
METRICS.update(pareto_products_80=k80, pareto_share_80=float(share80), products_sold=int(len(t)), top100_share=float(top100))
so_what(f"Just {k80:,} of {len(t):,} products sold ({pct(share80)}) make up 80% of item volume, and the top 100 products alone "
        f"are {pct(top100)}. Keeping this short list in stock at every dark store protects most of demand; the long tail "
        "is for discovery, not for inventory depth.")
''')

code(r'''
# Basket-size distribution
b = fo.basket_size.to_numpy()
mean_b, med_b, p90_b = b.mean(), np.median(b), np.percentile(b, 90)
fig, ax = plt.subplots(figsize=(9, 3.6))
counts = np.bincount(b)[1:51]
ax.bar(np.arange(1, 51), counts / len(b), color=GREY, width=0.85)
top_y = ax.get_ylim()[1]
for v, lab, col, ha, yf in ((med_b, f"median {med_b:.0f}", HIGHLIGHT, "right", 0.95), (mean_b, f"mean {mean_b:.1f}", TEXT, "left", 0.95),
                            (p90_b, f"p90 {p90_b:.0f}", TEXT2, "left", 0.95)):
    ax.axvline(v, color=col, lw=1.6, ls="-" if col == HIGHLIGHT else "--")
    ax.text(v + (0.5 if ha == "left" else -0.5), top_y * yf, lab, color=col, fontsize=9, ha=ha)
ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Items in basket (orders above 50 items not shown)"); ax.set_ylabel("Share of orders")
above_p90 = (b > p90_b).mean()
ax.set_title(f"Half of all baskets hold {med_b:.0f} items or fewer; only {pct(above_p90)} exceed {p90_b:.0f}")
save(fig, "q3_basket_distribution"); plt.show()
small = (b <= 5).mean()
METRICS.update(basket_mean=float(mean_b), basket_median=float(med_b), basket_p90=float(p90_b), share_basket_le5=float(small))
so_what(f"Mean basket {mean_b:.1f}, median {med_b:.0f}, p90 {p90_b:.0f}. {pct(small)} of orders have 5 items or fewer. "
        "These small baskets are where an 'add one more' prompt (a complement or a habit item) has the most room.")
''')

# ---------------------------------------------------------------- Q4
md("""
## Q4 — What do customers reorder?

*Reorder rate* = reordered items ÷ all items. A product's **repeat-customer share** is the share of its buyers who bought it at least twice, a direct measure of habit.
""")

code(r'''
dep_r = (listed.assign(reordered=listed.times_ordered * listed.reorder_rate)
               .groupby("department_label")[["reordered", "times_ordered"]].sum())
dep_r["reorder_rate"] = dep_r.reordered / dep_r.times_ordered
dep_r = dep_r.sort_values("reorder_rate", ascending=False)
best, worst = dep_r.index[0], dep_r.index[-1]
fig, ax = plt.subplots(figsize=(9, 5.2))
ax.barh(dep_r.index, dep_r.reorder_rate, color=[HIGHLIGHT if i < 3 else GREY for i in range(len(dep_r))])
ax.axvline(REORDER_RATE, color=TEXT2, lw=1, ls="--"); ax.text(REORDER_RATE + 0.005, len(dep_r) - 0.6, f"all items {pct(REORDER_RATE, 0)}", color=TEXT2, fontsize=9)
for i, r in enumerate(dep_r.reorder_rate):
    ax.text(r + 0.005, i, pct(r, 0), va="center", fontsize=8.5, color=TEXT2,
            bbox=dict(facecolor="white", edgecolor="none", pad=0.6))   # keeps labels readable over the average line
ax.invert_yaxis(); ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Reorder rate (reordered items ÷ items)")
ax.set_title(f"{best} items are reordered {pct(dep_r.reorder_rate.iloc[0], 0)} of the time, {worst} only {pct(dep_r.reorder_rate.iloc[-1], 0)}")
save(fig, "q4_reorder_by_department"); plt.show()
METRICS["dept_reorder_rate"] = dep_r.reorder_rate.round(4).to_dict()
so_what(f"{', '.join(dep_r.index[:3])} lead on reorders, the habit engine of the business. "
        f"{', '.join(dep_r.index[-3:])} are rarely repeated, so they grow through discovery and bundles rather than 'buy again'.")
''')

code(r'''
# How the reorder share grows with order number (habit formation)
by_n = fo.groupby("order_number").agg(orders=("order_id", "size"), items=("basket_size", "sum"),
                                      reordered=("reordered_items", "sum"))
by_n["reorder_rate"] = by_n.reordered / by_n["items"]
by_n = by_n[(by_n.orders >= 1000) & (by_n.index >= 2)]   # stable rates only; order 1 is 0% by definition
fig, ax = plt.subplots(figsize=(9, 3.6))
ax.plot(by_n.index, by_n.reorder_rate, color=HIGHLIGHT, lw=2)
for n in (2, 5, 10):
    ax.scatter(n, by_n.reorder_rate[n], color=HIGHLIGHT, s=30, zorder=3)
    ax.annotate(pct(by_n.reorder_rate[n], 0), (n, by_n.reorder_rate[n]), xytext=(4, -14), textcoords="offset points", color=TEXT)
ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Customer's order number"); ax.set_ylabel("Share of items that are reorders")
ax.set_title(f"Reorders jump from {pct(by_n.reorder_rate[2], 0)} of the basket on order 2 to {pct(by_n.reorder_rate[10], 0)} by order 10")
save(fig, "q4_reorder_by_order_number"); plt.show()
METRICS.update(reorder_order2=float(by_n.reorder_rate[2]), reorder_order5=float(by_n.reorder_rate[5]),
               reorder_order10=float(by_n.reorder_rate[10]))
so_what(f"Habits form fast: the reordered share of the basket rises from {pct(by_n.reorder_rate[2])} on the 2nd order to "
        f"{pct(by_n.reorder_rate[5])} by the 5th and {pct(by_n.reorder_rate[10])} by the 10th. Orders 2-5 are where a "
        "customer's 'usual basket' is built, so they are the window for 'buy again' prompts.")
''')

code(r'''
# Add-to-cart position vs reorder (needs the item table: 2 small columns, ~100 MB)
import pyarrow.parquet as pq
it = pq.read_table(CLEAN / "fact_order_items.parquet", columns=["add_to_cart_order", "reordered"])
pos = it.column("add_to_cart_order").to_numpy(); reo = it.column("reordered").to_numpy(); del it
n_pos = np.bincount(pos); r_pos = np.bincount(pos, weights=reo)          # vectorized group-by position
cart = pd.DataFrame({"items": n_pos, "reordered": r_pos})[1:31]
cart["reorder_rate"] = cart.reordered / cart["items"]
fig, ax = plt.subplots(figsize=(9, 3.4))
ax.plot(cart.index, cart.reorder_rate, color=HIGHLIGHT, lw=2, marker="o", ms=3)
ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Position in which the item was added to the cart"); ax.set_ylabel("Reorder rate")
ax.set_title(f"The first item in the cart is a reorder {pct(cart.reorder_rate[1], 0)} of the time vs {pct(cart.reorder_rate[20], 0)} at position 20")
save(fig, "q4_cart_position"); plt.show()
del pos, reo
METRICS.update(reorder_pos1=float(cart.reorder_rate[1]), reorder_pos20=float(cart.reorder_rate[20]))
so_what(f"Customers open their basket with habits ({pct(cart.reorder_rate[1])} of first-added items are reorders) and finish "
        f"with discovery ({pct(cart.reorder_rate[20])} at position 20). The app should surface 'buy again' at the start of a "
        "session and recommendations/bundles at checkout.")
''')

code(r'''
# Habit products: high volume AND high repeat buying (top quartile on both, 'missing' excluded)
hp = listed.copy()
v75, r75 = np.quantile(hp.times_ordered, 0.75), np.quantile(hp.repeat_customer_share, 0.75)
# Same rule as the stored flag from src/01b_features.py (which SQL and Power BI use)
assert ((hp.times_ordered >= v75) & (hp.repeat_customer_share >= r75)).equals(hp.is_habit_product)
habit = hp[hp.is_habit_product]
habit_items_share = habit.times_ordered.sum() / N_ITEMS
fig, ax = plt.subplots(figsize=(8.5, 4.6))
sample = hp.sample(min(len(hp), 15000), random_state=7)        # thin the cloud so the chart stays readable
ax.scatter(sample.times_ordered, sample.repeat_customer_share, s=4, color=GREY, alpha=0.5, linewidths=0)
ax.scatter(habit.times_ordered, habit.repeat_customer_share, s=6, color=HIGHLIGHT, alpha=0.7, linewidths=0)
ax.set_xscale("log"); ax.axvline(v75, color=MID_GREY, ls="--", lw=1); ax.axhline(r75, color=MID_GREY, ls="--", lw=1)
for (_, r), dy in zip(habit.nlargest(3, "times_ordered").iterrows(), (14, -2, -18)):
    ax.annotate(r.product_name, (r.times_ordered, r.repeat_customer_share), xytext=(-10, dy), textcoords="offset points",
                fontsize=8, color=TEXT, ha="right", va="center", arrowprops=dict(arrowstyle="-", color=MID_GREY, lw=0.6))
ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
ax.set_xlabel("Times ordered (log scale)"); ax.set_ylabel("Buyers who bought it 2+ times")
ax.set_title(f"{len(habit):,} habit products ({pct(len(habit) / len(hp))} of the range) carry {pct(habit_items_share, 0)} of all items")
save(fig, "q4_habit_products"); plt.show()
top_habit = habit.nlargest(10, "times_ordered")[["product_name", "department_label", "times_ordered", "reorder_rate", "repeat_customer_share"]]
display(top_habit.style.format({"times_ordered": "{:,}", "reorder_rate": "{:.1%}", "repeat_customer_share": "{:.1%}"}))
r_s, p_s = stats.spearmanr(hp.times_ordered, hp.reorder_rate)
METRICS.update(habit_products=int(len(habit)), habit_items_share=float(habit_items_share),
               habit_volume_p75=float(v75), habit_repeat_p75=float(r75), spearman_volume_reorder=float(r_s),
               top_habit=top_habit.head(5).to_dict(orient="records"))
display(Markdown(f"**Statistical check:** Spearman rank correlation between a product's volume and its reorder rate = "
                 f"{r_s:.3f} (p {'< 1e-300' if p_s == 0 else f'= {p_s:.1e}'}, n = {len(hp):,} products)."))
so_what(f"The {len(habit):,} habit products (volume ≥ {v75:,.0f} orders and ≥ {pct(r75, 0)} of buyers repeating) are "
        f"{pct(len(habit) / len(hp))} of products sold but {pct(habit_items_share)} of items. Popularity and habit go together "
        f"(Spearman ρ = {r_s:.2f}), so the best-sellers are also the products that bring customers back: they deserve "
        "'never out of stock' status and a place in 'buy again'.")
''')

# ---------------------------------------------------------------- Q5
md("""
## Q5 — What is bought together?

**Method.** Restrict to the **top 2,000 products** by volume (they hold most item volume and keep memory small), and build a **sparse order × product matrix** `X` (`scipy.sparse.csr_matrix`, 1 if the order contains the product). Then **co-occurrence = Xᵀ·X**: cell *(i, j)* counts the orders containing both products.

* **Support(A,B)** = orders with both ÷ all orders
* **Confidence(A→B)** = orders with both ÷ orders with A ("if A is in the basket, how often is B?")
* **Lift(A,B)** = support(A,B) ÷ (support(A) × support(B)); lift > 1 means they are bought together more than chance.

**Filters.** Minimum support: the pair must appear in **≥ 500 orders**. **Trivial pairs removed:** two products are treated as variants of one item when their names share ≥ 50% of all their meaningful words (Jaccard ≥ 0.5, ignoring words like "organic"), e.g. *Vanilla* vs *Plain Almond Milk Yogurt*, **or** when ≥ 75% of the shorter name's words appear in the other name (overlap coefficient), e.g. *Apple Cinnamon GoGo Squeez* vs *GoGo Squeez … Apple Strawberry*. The rule ignores the aisle because the catalogue sometimes files one brand's variants in different aisles. Remaining pairs are split into **cross-department complements** (cross-sell, e.g. chips + dip) and **same-department variety** pairs (mix-and-match offers inside one category).
""")

code(r'''
it = pq.read_table(CLEAN / "fact_order_items.parquet", columns=["order_id", "product_id"])
pairs = product_pairs(it.column("order_id").to_numpy(), it.column("product_id").to_numpy(), prod,
                      n_orders=N_ORDERS, top_n=2000, min_orders=500)
del it
top2000_share = prod.nlargest(2000, "times_ordered").times_ordered.sum() / N_ITEMS
display(pairs.pair_type.value_counts().rename("pairs").to_frame())
display(Markdown(f"The top 2,000 products cover {pct(top2000_share)} of all items. {len(pairs):,} pairs pass the ≥500-order "
                 f"support filter; {int(pairs.is_trivial.sum())} near-duplicate variants are removed."))
METRICS.update(pairs_total=int(len(pairs)), pairs_trivial=int(pairs.is_trivial.sum()), top2000_item_share=float(top2000_share),
               pairs_by_type=pairs.pair_type.value_counts().to_dict())
''')

code(r'''
comp = pairs[pairs.pair_type == "Cross-department complement"].head(10).copy()
comp["label"] = comp.product_a.str.slice(0, 32) + "  +  " + comp.product_b.str.slice(0, 32)
fig, ax = plt.subplots(figsize=(9.5, 4.6))
ax.barh(comp.label, comp.lift, color=[HIGHLIGHT] + [GREY] * (len(comp) - 1))
for i, (l, n) in enumerate(zip(comp.lift, comp.orders_together)):
    ax.text(l + 1, i, f"lift {l:.0f} · {n:,} orders", va="center", fontsize=8.5, color=TEXT2)
ax.invert_yaxis(); ax.set_xlabel("Lift (x more often together than by chance)")
first = comp.iloc[0]
ax.set_title(f"{first.product_a} + {first.product_b} are bought together {first.lift:.0f}x more than chance")
ax.set_xlim(0, comp.lift.max() * 1.35)
save(fig, "q5_top_pairs"); plt.show()
cols = ["product_a", "product_b", "department_a", "department_b", "orders_together", "support", "confidence_a_to_b", "confidence_b_to_a", "lift"]
display(comp[cols].style.format({"orders_together": "{:,}", "support": "{:.4%}", "confidence_a_to_b": "{:.1%}",
                                 "confidence_b_to_a": "{:.1%}", "lift": "{:.1f}"}))
variety = pairs[pairs.pair_type == "Same-department variety"].head(5)
display(Markdown("**Top same-department variety pairs** (mix-and-match offer candidates)"))
display(variety[cols].style.format({"orders_together": "{:,}", "support": "{:.4%}", "confidence_a_to_b": "{:.1%}",
                                    "confidence_b_to_a": "{:.1%}", "lift": "{:.1f}"}))
METRICS["top_complements"] = comp[["product_a", "product_b", "orders_together", "lift", "confidence_a_to_b", "confidence_b_to_a"]].head(5).to_dict(orient="records")
METRICS["top_variety"] = variety[["product_a", "product_b", "orders_together", "lift"]].head(3).to_dict(orient="records")
lead, follow, conf = ((first.product_b, first.product_a, first.confidence_b_to_a) if first.confidence_b_to_a >= first.confidence_a_to_b
                      else (first.product_a, first.product_b, first.confidence_a_to_b))
METRICS["top_complement_confidence"] = dict(if_bought=lead, then=follow, confidence=float(conf))
so_what(f"The strongest cross-department complement is {first.product_a} + {first.product_b} (lift {first.lift:.0f}, "
        f"{first.orders_together:,} orders): {pct(conf)} of orders with {lead} also contain {follow}. "
        f"Pairs like these (e.g. {comp.iloc[1].product_a} + {comp.iloc[1].product_b}) are 'complete the meal' bundles "
        "for checkout. Same-department variety pairs suggest 'mix any 3' offers inside one category.")
''')

code(r'''
# Best add-on for each of the top 5 best-sellers (highest confidence, both directions)
both = pd.concat([
    pairs.loc[~pairs.is_trivial, ["product_a", "product_b", "confidence_a_to_b", "lift", "orders_together"]]
         .set_axis(["src", "dst", "confidence", "lift", "orders_together"], axis=1),
    pairs.loc[~pairs.is_trivial, ["product_b", "product_a", "confidence_b_to_a", "lift", "orders_together"]]
         .set_axis(["src", "dst", "confidence", "lift", "orders_together"], axis=1)])
best5 = prod.nlargest(5, "times_ordered").product_name.tolist()
addon = (both[both.src.isin(best5)].sort_values("confidence", ascending=False)
             .groupby("src", sort=False).head(1).set_index("src").reindex(best5))
display(addon.style.format({"confidence": "{:.1%}", "lift": "{:.2f}", "orders_together": "{:,}"}))
METRICS["best_seller_addons"] = addon.reset_index().to_dict(orient="records")
so_what(f"Even for best-sellers the most likely add-on is another fresh staple ({addon.iloc[0].name} → {addon.iloc[0].dst}, "
        f"{pct(addon.iloc[0].confidence)} confidence). Lift near 1-2 means these are popular-with-everything items, so they "
        "suit 'customers also buy' widgets; the high-lift complements above suit targeted bundles.")
''')

# ---------------------------------------------------------------- Q6
md("""
## Q6 — What should we do next?

Each recommendation names the **action**, the **evidence** (a number computed above), the **target**, the **expected impact** and the **KPI** to measure it.
Because there is no revenue or price data, impact is stated as a **transparent scenario** in orders or items (simple arithmetic on the numbers above), not as a revenue forecast. Every recommendation should be validated with an A/B test before rollout.
""")

code(r'''
S = seg
occ, atr, lr = S.loc["Occasional"], S.loc["At-Risk / Infrequent"], S.loc["Loyal Regulars"]
# Scenario arithmetic (not a forecast): what one extra order per customer per segment would add
extra_orders_occ = int(occ.customers)                  # +1 order each
uplift_occ = extra_orders_occ / N_ORDERS
small_orders = int((fo.basket_size <= 5).sum())
plus1_items = small_orders / N_ITEMS                    # +1 item on every <=5-item basket
recs = pd.DataFrame([
    dict(priority=1, action="'Buy again' habit journey for orders 2-5",
         evidence=f"Reorder share of the basket rises from {pct(METRICS['reorder_order2'], 0)} (order 2) to {pct(METRICS['reorder_order10'], 0)} (order 10); "
                  f"{METRICS['habit_products']:,} habit products carry {pct(METRICS['habit_items_share'], 0)} of items",
         target="Customers on orders 2-5; Occasional segment",
         expected_impact=f"Scenario: +1 order from each Occasional customer = +{extra_orders_occ:,} orders (+{pct(uplift_occ)} of all orders)",
         kpi="Share of customers reaching order 5; reorder rate on orders 2-5"),
    dict(priority=2, action=f"Win-back for customers whose gap passes {T['gap_p75']:.0f} days",
         evidence=f"At-Risk / Infrequent are {pct(atr.share_customers, 0)} of customers but {pct(atr.share_orders, 0)} of orders; "
                  f"{pct(behaviour.loc['At-Risk / Infrequent', 'capped_gap_share'], 0)} of their gaps hit the 30+ cap",
         target=f"At-Risk / Infrequent segment (median gap ≥ P75 = {T['gap_p75']:.0f} days)",
         expected_impact=f"Scenario: +1 order from each At-Risk customer = +{int(atr.customers):,} orders (+{pct(atr.customers / N_ORDERS)})",
         kpi="Median days between orders; share of gaps at 30+"),
    dict(priority=3, action="Weekend* late-morning capacity plan",
         evidence=f"{METRICS['peak_slots']} peak slots (10% of the week) carry {pct(METRICS['peak_share'], 0)} of orders, all on Day 0/1 "
                  f"between {METRICS['peak_hour_min']:02d}:00 and {METRICS['peak_hour_max'] + 1:02d}:00",
         target=f"Operations: Day 0/1, {METRICS['peak_hour_min']:02d}:00-{METRICS['peak_hour_max'] + 1:02d}:00 slots",
         expected_impact="Protects on-time delivery for a quarter of weekly orders, where a missed slot is most costly",
         kpi="% orders in peak slots delivered on time; peak-slot rider utilisation"),
    dict(priority=4, action="Cross-department 'complete the meal' bundles at checkout",
         evidence=f"Top complement {METRICS['top_complements'][0]['product_a']} + {METRICS['top_complements'][0]['product_b']} has lift "
                  f"{METRICS['top_complements'][0]['lift']:.0f}; {pct(METRICS['share_basket_le5'], 0)} of baskets have ≤5 items",
         target="Small baskets (≤5 items); top cross-department pairs",
         expected_impact=f"Scenario: +1 item on every ≤5-item basket = +{small_orders:,} items (+{pct(plus1_items)} of items)",
         kpi="Avg basket size; bundle attach rate"),
    dict(priority=5, action="Protect the Champions: never-out-of-stock list + loyalty perks",
         evidence=f"Champions are {pct(S.loc['Champions'].share_customers, 0)} of customers but {pct(S.loc['Champions'].share_orders, 0)} of orders; "
                  f"{METRICS['pareto_products_80']:,} products ({pct(METRICS['pareto_share_80'], 0)}) drive 80% of items",
         target="Champions + Loyal Regulars; the Pareto product list",
         expected_impact=f"Defends the {pct(S.loc[['Champions', 'Loyal Regulars']].share_orders.sum(), 0)} of orders placed by the top two segments",
         kpi="Champion retention (orders in last 30 days); stock-out rate on the Pareto list"),
])
display(recs.set_index("priority"))
recs.to_csv(ROOT / "data" / "powerbi" / "recommendations.csv", index=False, encoding="utf-8")
METRICS["recommendations"] = recs.to_dict(orient="records")
(ROOT / "outputs").mkdir(exist_ok=True)
with open(ROOT / "outputs" / "notebook_metrics.json", "w", encoding="utf-8") as fh:
    json.dump(METRICS, fh, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
print("Saved data/powerbi/recommendations.csv and outputs/notebook_metrics.json")
''')

md("""
### Limitations to keep in mind
* **Sample, not population:** every customer has 4–100 orders, so one-time buyers are missing and loyalty looks stronger than it would across all customers.
* **No revenue or prices:** "value" is orders, items and reorders; a high-volume product may still be low-margin.
* **Capped gaps:** 30 means "30 or more", so true churn cannot be measured and average gaps are lower bounds.
* **Unknown weekday mapping:** "weekend" = Day 0/1 is an assumption supported only by volume.
* **Associations are not causation:** lift shows co-purchase, not that a bundle will *cause* extra purchases. A/B tests are needed.
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"}})
out = Path(__file__).with_name("analysis.ipynb")
nbf.write(nb, out)
print(f"Wrote {out}")
