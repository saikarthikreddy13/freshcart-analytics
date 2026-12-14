"""Market-basket analysis (support, confidence, lift) with a sparse matrix.

Why a sparse matrix: an order x product matrix for 3.3M orders x 2,000
products would have 6.7 billion cells, but each order holds only ~10 items.
scipy.sparse stores only the non-zero cells, and the product-pair
co-occurrence counts are then a single matrix product: C = X^T . X, where
C[i, j] = number of orders containing both product i and product j.
"""
import re

import numpy as np
import pandas as pd
import scipy.sparse as sp

# Words that do not identify a product (ignored by the "trivial pair" rule).
STOPWORDS = {"organic", "of", "the", "and", "with", "in", "a", "&", "-", "free", "natural",
             "whole", "original", "classic", "100%", "lb", "oz", "pack", "bag"}


def tokens(name: str) -> set:
    return {w for w in re.findall(r"[a-z0-9%]+", name.lower()) if w not in STOPWORDS and len(w) > 1}


def product_pairs(order_ids: np.ndarray, product_ids: np.ndarray, products: pd.DataFrame,
                  n_orders: int, top_n: int = 2000, min_orders: int = 500) -> pd.DataFrame:
    """Return product pairs among the top_n products with support, confidence and lift.

    order_ids/product_ids: one entry per item (fact_order_items columns).
    products: dim_products (needs product_id, times_ordered, product_name, aisle_id, department_id, labels).
    n_orders: number of orders with items (denominator for support).
    min_orders: minimum number of orders containing the pair (minimum support).
    """
    top = products.nlargest(top_n, "times_ordered")
    top_ids = top["product_id"].to_numpy()
    # Lookup array product_id -> column index (or -1 when not in the top list).
    col_of = np.full(int(products["product_id"].max()) + 1, -1, dtype=np.int32)
    col_of[top_ids] = np.arange(top_n, dtype=np.int32)

    cols = col_of[product_ids]
    keep = cols >= 0
    rows = order_ids[keep]
    cols = cols[keep]
    # Binary order x product matrix in CSR form; float32 keeps the product exact
    # for counts below 16.7M, which every pair count here is.
    X = sp.csr_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)),
                      shape=(int(order_ids.max()) + 1, top_n))
    del rows, cols, keep
    C = (X.T @ X).toarray()                 # top_n x top_n co-occurrence counts
    item_orders = np.diag(C).copy()         # orders containing each product
    del X

    # Upper triangle only: each unordered pair once, no self-pairs.
    i, j = np.triu_indices(top_n, k=1)
    co = C[i, j]
    sel = co >= min_orders
    i, j, co = i[sel], j[sel], co[sel]

    sup_a, sup_b = item_orders[i] / n_orders, item_orders[j] / n_orders
    sup_ab = co / n_orders
    df = pd.DataFrame({
        "product_a_id": top_ids[i], "product_b_id": top_ids[j],
        "orders_together": co.astype(np.int64),
        "orders_a": item_orders[i].astype(np.int64), "orders_b": item_orders[j].astype(np.int64),
        "support": sup_ab,
        "confidence_a_to_b": co / item_orders[i],
        "confidence_b_to_a": co / item_orders[j],
        "lift": sup_ab / (sup_a * sup_b),
    })
    meta = top.set_index("product_id")[["product_name", "aisle_id", "department_label", "aisle_label"]]
    for side in ("a", "b"):
        m = meta.reindex(df[f"product_{side}_id"])
        df[f"product_{side}"] = m["product_name"].to_numpy()
        df[f"aisle_{side}"] = m["aisle_label"].to_numpy()
        df[f"department_{side}"] = m["department_label"].to_numpy()
        df[f"_aisle_id_{side}"] = m["aisle_id"].to_numpy()

    # Trivial-pair rule: two products are variants of one item when their
    # names share at least half of all their meaningful words (Jaccard >= 0.5,
    # ignoring words like 'organic'), e.g. 'Vanilla' vs 'Plain Almond Milk
    # Yogurt', OR when 3/4 of the shorter name's words appear in the other
    # (overlap coefficient >= 0.75), which catches long brand names such as
    # 'Apple Cinnamon GoGo Squeez' vs 'GoGo Squeez ... Apple Strawberry'. The rule ignores the aisle because the catalogue
    # sometimes files variants of one brand in different aisles. Such pairs say
    # "customers like variety", not "bundle these", so they are excluded.
    # This runs on the ~32k surviving pairs only, so a list comprehension is fine.
    ta = [tokens(n) for n in df["product_a"]]
    tb = [tokens(n) for n in df["product_b"]]
    jac = np.array([len(a & b) / len(a | b) if (a | b) else 0.0 for a, b in zip(ta, tb)])
    ovl = np.array([len(a & b) / min(len(a), len(b)) if a and b else 0.0 for a, b in zip(ta, tb)])
    df["name_jaccard"] = jac
    df["name_overlap"] = ovl
    df["same_aisle"] = df["_aisle_id_a"] == df["_aisle_id_b"]
    df["is_trivial"] = (jac >= 0.5) | (ovl >= 0.75)
    df["is_cross_department"] = df["department_a"] != df["department_b"]
    # Three pair types, because they lead to different actions:
    #   Near-duplicate variant      -> excluded (trivial, see rule above)
    #   Same-department variety     -> "mix & match" offers inside one category
    #   Cross-department complement -> classic cross-sell (chips + dip, buns + franks)
    # np.select is used because there are three outcomes.
    df["pair_type"] = np.select([df["is_trivial"], ~df["is_cross_department"]],
                                ["Near-duplicate variant", "Same-department variety"],
                                default="Cross-department complement")
    df = df.drop(columns=["_aisle_id_a", "_aisle_id_b"]).sort_values("lift", ascending=False)
    df.insert(0, "pair_rank", np.arange(1, len(df) + 1))
    return df.reset_index(drop=True)
