"""Phase 4: generate the Power BI Project (powerbi/FreshCart.pbip).

Run after 03_export_powerbi.py and the notebook:
    .venv\\Scripts\\python src\\05_build_powerbi.py

Creates
  powerbi/FreshCart.pbip
  powerbi/FreshCart.SemanticModel/   TMDL model: tables, star-schema relationships, _Measures
  powerbi/FreshCart.Report/          6 story pages + 1 drill-through page (report.json)

Why generate instead of hand-build? The page headings contain real numbers.
Reading them from outputs/*.json at build time means a rerun on new data
refreshes every headline, and no number is typed by hand.
Chart titles are bound to DAX "title" measures, so they also react to the
segment slicer inside Power BI.
"""
import csv
import json
import shutil
import uuid

from utils import POWERBI_DATA, ROOT

PBI = ROOT / "powerbi"
SM = PBI / "FreshCart.SemanticModel"
RP = PBI / "FreshCart.Report"
NS = uuid.UUID("6f1c2a52-9a43-4d55-9c1e-3f7d2b8e0c11")


def gid(name: str) -> str:
    """Deterministic GUID so a rebuild produces identical files (clean git diffs)."""
    return str(uuid.uuid5(NS, name))


M = json.loads((ROOT / "outputs" / "notebook_metrics.json").read_text(encoding="utf-8"))
F = json.loads((ROOT / "outputs" / "features_stats.json").read_text(encoding="utf-8"))
pct = lambda x, d=0: f"{100 * x:.{d}f}%"

# ---------------------------------------------------------------------------
# 1. SEMANTIC MODEL (TMDL)
# ---------------------------------------------------------------------------
# table name -> (csv file, [(column, dataType, formatString or None, summarizeBy, hidden)])
S, I, D = "string", "int64", "double"
TABLES = {
    "dim_segment": ("segment_summary.csv", [
        ("segment", S, None, "none", False), ("segment_sort", I, "0", "none", True),
        ("customers", I, "#,0", "none", False), ("share_of_customers", D, "0.0%", "none", False),
        ("orders", I, "#,0", "none", False), ("share_of_orders", D, "0.0%", "none", False),
        ("items", I, "#,0", "none", False), ("share_of_items", D, "0.0%", "none", False),
        ("orders_per_customer", D, "0.0", "none", False), ("avg_basket_size", D, "0.0", "none", False),
        ("reorder_rate", D, "0.0%", "none", False), ("reorder_rate_after_first", D, "0.0%", "none", False),
        ("weekend_share", D, "0.0%", "none", False), ("avg_median_gap_days", D, "0.0", "none", False),
        ("avg_share_gaps_capped", D, "0.0%", "none", False)]),
    "dim_day_hour": ("dim_day_hour.csv", [
        ("slot_id", I, "0", "none", True), ("order_dow", I, "0", "none", True), ("day_label", S, None, "none", False),
        ("order_hour_of_day", I, "00", "none", False), ("hour_label", S, None, "none", False),
        ("time_of_day", S, None, "none", False), ("is_weekend", I, "0", "none", False),
        ("orders", I, "#,0", "none", True), ("share_of_orders", D, "0.00%", "none", True),
        ("slot_rank", I, "0", "none", False), ("is_peak", I, "0", "none", False),
        ("cumulative_share_by_rank", D, "0.0%", "none", True)]),
    "fact_segment_slot": ("fact_segment_slot.csv", [
        ("segment", S, None, "none", True), ("slot_id", I, "0", "none", True),
        ("orders", I, "#,0", "sum", True), ("items", I, "#,0", "sum", True),
        ("reordered_items", I, "#,0", "sum", True), ("first_orders", I, "#,0", "sum", True),
        ("gap_days_sum", I, "#,0", "sum", True), ("gap_count", I, "#,0", "sum", True),
        ("capped_gaps", I, "#,0", "sum", True)]),
    "dim_products": ("dim_products.csv", [
        ("product_id", I, "0", "none", True), ("product_name", S, None, "none", False),
        ("aisle_id", I, "0", "none", True), ("aisle_label", S, None, "none", False),
        ("department_id", I, "0", "none", True), ("department_label", S, None, "none", False),
        ("is_missing_category", I, "0", "none", False), ("times_ordered", I, "#,0", "sum", False),
        ("unique_customers", I, "#,0", "sum", False), ("reorder_rate", D, "0.0%", "none", False),
        ("repeat_customer_share", D, "0.0%", "none", False), ("avg_add_to_cart_position", D, "0.0", "none", False),
        ("is_habit_product", I, "0", "none", False), ("volume_quartile", I, "0", "none", False),
        ("repeat_quartile", I, "0", "none", False), ("overall_rank", I, "#,0", "none", False),
        ("rank_in_department", I, "#,0", "none", False)]),
    "fact_product_segment": ("fact_product_segment.csv", [
        ("product_id", I, "0", "none", True), ("segment", S, None, "none", True),
        ("items", I, "#,0", "sum", True), ("reordered_items", I, "#,0", "sum", True)]),
    "dim_customers": ("dim_customers.csv", [
        ("user_id", I, "0", "none", False), ("segment", S, None, "none", True), ("segment_sort", I, "0", "none", True),
        ("total_orders", I, "#,0", "sum", False), ("total_items", I, "#,0", "sum", False),
        ("avg_basket_size", D, "0.0", "average", False), ("median_days_between_orders", D, "0.0", "average", False),
        ("avg_days_between_orders", D, "0.0", "average", False), ("reorder_ratio", D, "0.0%", "average", False),
        ("weekend_order_share", D, "0.0%", "average", False), ("favourite_department", S, None, "none", False),
        ("preferred_time_of_day", S, None, "none", False), ("order_decile", I, "0", "none", False)]),
    "product_pairs": ("product_pairs.csv", [
        ("pair_type", S, None, "none", False), ("rank_in_type", I, "#,0", "none", False),
        ("product_a", S, None, "none", False), ("aisle_a", S, None, "none", False), ("department_a", S, None, "none", False),
        ("product_b", S, None, "none", False), ("aisle_b", S, None, "none", False), ("department_b", S, None, "none", False),
        ("orders_together", I, "#,0", "sum", False), ("support", D, "0.000%", "none", False),
        ("confidence_a_to_b", D, "0.0%", "none", False), ("confidence_b_to_a", D, "0.0%", "none", False),
        ("lift", D, "0.0", "none", False), ("is_cross_department", I, "0", "none", False)]),
    "recommendations": ("recommendations.csv", [
        ("priority", I, "0", "none", False), ("action", S, None, "none", False), ("evidence", S, None, "none", False),
        ("target", S, None, "none", False), ("expected_impact", S, None, "none", False), ("kpi", S, None, "none", False)]),
}
SORT_BY = {("dim_segment", "segment"): "segment_sort", ("dim_customers", "segment"): "segment_sort"}
M_TYPE = {S: "type text", I: "Int64.Type", D: "type number"}

# Fail loudly if a CSV header and the model definition ever drift apart.
for t, (fname, cols) in TABLES.items():
    with open(POWERBI_DATA / fname, encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    assert header == [c[0] for c in cols], f"{t}: CSV header {header} != model {[c[0] for c in cols]}"

RELATIONSHIPS = [  # (from many-side table.column, to one-side table.column)
    ("fact_segment_slot", "segment", "dim_segment", "segment"),
    ("fact_segment_slot", "slot_id", "dim_day_hour", "slot_id"),
    ("fact_product_segment", "segment", "dim_segment", "segment"),
    ("fact_product_segment", "product_id", "dim_products", "product_id"),
    ("dim_customers", "segment", "dim_segment", "segment"),
]

# Measures: (name, folder, format, DAX). Multi-line DAX is indented by the writer.
MEASURES = [
    ("Total Customers", "1. Core KPIs", "#,0", "COUNTROWS ( dim_customers )"),
    ("Total Orders", "1. Core KPIs", "#,0", "SUM ( fact_segment_slot[orders] )"),
    ("Total Items", "1. Core KPIs", "#,0", "SUM ( fact_segment_slot[items] )"),
    ("Avg Basket Size", "1. Core KPIs", "0.00", "DIVIDE ( [Total Items], [Total Orders] )"),
    ("Reorder Rate", "1. Core KPIs", "0.0%", "DIVIDE ( SUM ( fact_segment_slot[reordered_items] ), [Total Items] )"),
    ("Avg Days Between Orders", "1. Core KPIs", "0.0",
     "-- 30 means '30 or more' in the source, so this is a lower bound\n"
     "DIVIDE ( SUM ( fact_segment_slot[gap_days_sum] ), SUM ( fact_segment_slot[gap_count] ) )"),
    ("Share of Gaps at 30+", "1. Core KPIs", "0.0%",
     "DIVIDE ( SUM ( fact_segment_slot[capped_gaps] ), SUM ( fact_segment_slot[gap_count] ) )"),
    ("Orders in Peak Slots", "2. Timing", "#,0", "CALCULATE ( [Total Orders], dim_day_hour[is_peak] = 1 )"),
    ("% Orders in Peak Slots", "2. Timing", "0.0%", "DIVIDE ( [Orders in Peak Slots], [Total Orders] )"),
    ("Weekend Order Share", "2. Timing", "0.0%",
     "-- Weekend = Day 0 and Day 1 (assumption: the two busiest days)\n"
     "DIVIDE ( CALCULATE ( [Total Orders], dim_day_hour[is_weekend] = 1 ), [Total Orders] )"),
    ("Orders per Customer", "3. Segments", "0.0", "DIVIDE ( [Total Orders], [Total Customers] )"),
    ("Segment Share of Customers", "3. Segments", "0.0%",
     "DIVIDE ( [Total Customers], CALCULATE ( [Total Customers], ALL ( dim_segment ) ) )"),
    ("Segment Share of Orders", "3. Segments", "0.0%",
     "DIVIDE ( [Total Orders], CALCULATE ( [Total Orders], ALL ( dim_segment ) ) )"),
    ("Product Items", "4. Products", "#,0", "SUM ( fact_product_segment[items] )"),
    ("Product Reorder Rate", "4. Products", "0.0%",
     "DIVIDE ( SUM ( fact_product_segment[reordered_items] ), [Product Items] )"),
    ("Product Share of Items", "4. Products", "0.0%",
     "DIVIDE ( [Product Items], CALCULATE ( [Product Items], ALL ( dim_products ) ) )"),
    ("Habit Items", "4. Products", "#,0",
     "-- Blank for non-habit products, so a table using it lists habit products only\n"
     "CALCULATE ( [Product Items], dim_products[is_habit_product] = 1 )"),
    ("Habit Product Count", "4. Products", "#,0", "CALCULATE ( COUNTROWS ( dim_products ), dim_products[is_habit_product] = 1 )"),
    ("Habit Share of Products", "4. Products", "0.0%",
     "DIVIDE ( [Habit Product Count], CALCULATE ( COUNTROWS ( dim_products ), dim_products[is_missing_category] = 0 ) )"),
    ("Habit Share of Items", "4. Products", "0.0%", "CALCULATE ( [Product Share of Items], dim_products[is_habit_product] = 1 )"),
    ("Complement Lift", "5. Market Basket", "0.0",
     "CALCULATE ( MAX ( product_pairs[lift] ), product_pairs[pair_type] = \"Cross-department complement\" )"),
    ("Complement Orders Together", "5. Market Basket", "#,0",
     "CALCULATE ( SUM ( product_pairs[orders_together] ), product_pairs[pair_type] = \"Cross-department complement\" )"),
    ("Variety Lift", "5. Market Basket", "0.0",
     "CALCULATE ( MAX ( product_pairs[lift] ), product_pairs[pair_type] = \"Same-department variety\" )"),
    ("Title Executive", "9. Dynamic Titles", None,
     "VAR loyalCust = CALCULATE ( [Segment Share of Customers], dim_segment[segment] IN { \"Champions\", \"Loyal Regulars\" } )\n"
     "VAR loyalOrd = CALCULATE ( [Segment Share of Orders], dim_segment[segment] IN { \"Champions\", \"Loyal Regulars\" } )\n"
     "RETURN\n"
     "    \"Our most loyal \" & FORMAT ( loyalCust, \"0%\" ) & \" of customers place \" & FORMAT ( loyalOrd, \"0%\" )\n"
     "        & \" of orders: grow by turning orders 2-5 into habits, winning back slowing customers and filling small baskets with proven pairs\""),
    ("Title Segments", "9. Dynamic Titles", None,
     "VAR c = CALCULATE ( [Segment Share of Customers], dim_segment[segment] = \"Champions\" )\n"
     "VAR o = CALCULATE ( [Segment Share of Orders], dim_segment[segment] = \"Champions\" )\n"
     "RETURN \"Champions are \" & FORMAT ( c, \"0%\" ) & \" of customers but place \" & FORMAT ( o, \"0%\" ) & \" of orders\""),
    ("Title Segment Gap", "9. Dynamic Titles", None,
     "VAR segs = { \"Occasional\", \"At-Risk / Infrequent\" }\n"
     "VAR c = CALCULATE ( [Segment Share of Customers], dim_segment[segment] IN segs )\n"
     "VAR o = CALCULATE ( [Segment Share of Orders], dim_segment[segment] IN segs )\n"
     "RETURN \"Occasional and At-Risk customers are \" & FORMAT ( c, \"0%\" ) & \" of customers but only \" & FORMAT ( o, \"0%\" ) & \" of orders\""),
    ("Title Timing", "9. Dynamic Titles", None,
     "VAR n = CALCULATE ( COUNTROWS ( dim_day_hour ), dim_day_hour[is_peak] = 1 )\n"
     "VAR days = CONCATENATEX ( CALCULATETABLE ( VALUES ( dim_day_hour[day_label] ), dim_day_hour[is_peak] = 1 ), dim_day_hour[day_label], \" & \", dim_day_hour[day_label], ASC )\n"
     "VAR hFrom = CALCULATE ( MIN ( dim_day_hour[order_hour_of_day] ), dim_day_hour[is_peak] = 1 )\n"
     "VAR hTo = CALCULATE ( MAX ( dim_day_hour[order_hour_of_day] ), dim_day_hour[is_peak] = 1 ) + 1\n"
     "RETURN\n"
     "    FORMAT ( n, \"0\" ) & \" peak slots (10% of the week) carry \" & FORMAT ( [% Orders in Peak Slots], \"0%\" )\n"
     "        & \" of orders, all on \" & days & \" between \" & FORMAT ( hFrom, \"00\" ) & \":00 and \" & FORMAT ( hTo, \"00\" ) & \":00\""),
    ("Title Departments", "9. Dynamic Titles", None,
     "VAR topDept = TOPN ( 1, VALUES ( dim_products[department_label] ), [Product Items], DESC )\n"
     "VAR deptName = MAXX ( topDept, dim_products[department_label] )\n"
     "RETURN deptName & \" alone is \" & FORMAT ( CALCULATE ( [Product Share of Items], topDept ), \"0%\" ) & \" of all items\""),
    ("Title Reorder", "9. Dynamic Titles", None,
     "VAR depts = FILTER ( VALUES ( dim_products[department_label] ), dim_products[department_label] <> \"Unknown\" )\n"
     "VAR best = TOPN ( 1, depts, [Product Reorder Rate], DESC )\n"
     "VAR worst = TOPN ( 1, depts, [Product Reorder Rate], ASC )\n"
     "RETURN\n"
     "    MAXX ( best, dim_products[department_label] ) & \" items are reordered \" & FORMAT ( CALCULATE ( [Product Reorder Rate], best ), \"0%\" )\n"
     "        & \" of the time, \" & MAXX ( worst, dim_products[department_label] ) & \" only \" & FORMAT ( CALCULATE ( [Product Reorder Rate], worst ), \"0%\" )"),
    ("Title Habit", "9. Dynamic Titles", None,
     "FORMAT ( [Habit Product Count], \"#,0\" ) & \" habit products (\" & FORMAT ( [Habit Share of Products], \"0%\" )\n"
     "    & \" of the range) carry \" & FORMAT ( [Habit Share of Items], \"0%\" ) & \" of all items\""),
    ("Title Pairs", "9. Dynamic Titles", None,
     "VAR topPair = TOPN ( 1, FILTER ( product_pairs, product_pairs[pair_type] = \"Cross-department complement\" ), product_pairs[lift], DESC )\n"
     "RETURN\n"
     "    MAXX ( topPair, product_pairs[product_a] ) & \" + \" & MAXX ( topPair, product_pairs[product_b] )\n"
     "        & \" are bought together \" & FORMAT ( MAXX ( topPair, product_pairs[lift] ), \"0\" ) & \"x more often than chance\""),
    ("Title Recommendations", "9. Dynamic Titles", None,
     "FORMAT ( COUNTROWS ( recommendations ), \"0\" ) & \" data-backed moves, ranked: build habits first, then win back, staff the peaks, bundle and protect\""),
]


def indent(text: str, n: int) -> str:
    return "\n".join("\t" * n + line for line in text.splitlines())


def q(name: str) -> str:
    """Quote a TMDL object name when it has spaces or special characters."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


def table_tmdl(name, fname, cols):
    out = [f"table {name}", f"\tlineageTag: {gid('t.' + name)}", ""]
    for col, dtype, fmt, summ, hidden in cols:
        out.append(f"\tcolumn {q(col)}")
        out.append(f"\t\tdataType: {dtype}")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        if hidden:
            out.append("\t\tisHidden")
        out.append(f"\t\tlineageTag: {gid(f'c.{name}.{col}')}")
        out.append(f"\t\tsummarizeBy: {summ}")
        out.append(f"\t\tsourceColumn: {col}")
        if (name, col) in SORT_BY:
            out.append(f"\t\tsortByColumn: {SORT_BY[(name, col)]}")
        out += ["", "\t\tannotation SummarizationSetBy = User", ""]
    types = ", ".join(f'{{"{c}", {M_TYPE[t]}}}' for c, t, *_ in cols)
    m = (f'let\n'
         f'    Source = Csv.Document(File.Contents(DataFolder & "{fname}"), [Delimiter = ",", Columns = {len(cols)}, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),\n'
         f'    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),\n'
         f'    // "en-US" so decimals with a dot parse the same on any Windows locale\n'
         f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")\n'
         f'in\n'
         f'    Typed')
    out += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource =", indent(m, 4), "",
            "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table _Measures", f"\tlineageTag: {gid('t._Measures')}", ""]
    for name, folder, fmt, dax in MEASURES:
        if "\n" in dax:
            out.append(f"\tmeasure {q(name)} =")
            out.append(indent(dax, 3))
        else:
            out.append(f"\tmeasure {q(name)} = {dax}")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out.append(f"\t\tdisplayFolder: {folder}")
        out.append(f"\t\tlineageTag: {gid('m.' + name)}")
        out.append("")
    # A measure table needs one (hidden) column; an empty typed table supplies it.
    out += ["\tcolumn Placeholder", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {gid('c._Measures.Placeholder')}",
            "\t\tsummarizeBy: none", "\t\tsourceColumn: Placeholder", "", "\t\tannotation SummarizationSetBy = Automatic", "",
            "\tpartition _Measures = m", "\t\tmode: import", "\t\tsource =",
            indent('let\n    Source = #table(type table [Placeholder = text], {})\nin\n    Source', 4), "",
            "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


if SM.exists():
    shutil.rmtree(SM)
(SM / "definition" / "tables").mkdir(parents=True)
(SM / "definition.pbism").write_text(json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
(SM / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n", encoding="utf-8")
table_names = ["_Measures"] + list(TABLES)
(SM / "definition" / "model.tmdl").write_text(
    "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n"
    "\tsourceQueryCulture: en-US\n\n"
    "annotation PBI_QueryOrder = " + json.dumps(["DataFolder"] + list(TABLES) + ["_Measures"]) + "\n\n"
    "annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
    + "".join(f"ref table {q(t)}\n" for t in table_names), encoding="utf-8")
data_folder = str(POWERBI_DATA).rstrip("\\") + "\\"
(SM / "definition" / "expressions.tmdl").write_text(
    f'/// Folder holding the CSV exports. Change it in Transform data > Manage parameters if the project moves.\n'
    f'expression DataFolder = "{data_folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
    f'\tlineageTag: {gid("e.DataFolder")}\n\n\tannotation PBI_ResultType = Text\n', encoding="utf-8")
for t, (fname, cols) in TABLES.items():
    (SM / "definition" / "tables" / f"{t}.tmdl").write_text(table_tmdl(t, fname, cols), encoding="utf-8")
(SM / "definition" / "tables" / "_Measures.tmdl").write_text(measures_tmdl(), encoding="utf-8")
(SM / "definition" / "relationships.tmdl").write_text("".join(
    f"relationship {gid(f'r.{a}.{b}.{c}.{d}')}\n\tfromColumn: {a}.{b}\n\ttoColumn: {c}.{d}\n\n"
    for a, b, c, d in RELATIONSHIPS), encoding="utf-8")

# ---------------------------------------------------------------------------
# 2. REPORT (report.json, PBIR-legacy format)
# ---------------------------------------------------------------------------
# --- Design tokens --------------------------------------------------------------
# Minimal palette: navy header, light grey canvas, white rounded cards, one blue
# highlight (categorical slot 1) and aqua as the only second series colour
# (slot 3; the pair passes the colour-blind validator). Text never uses series colours.
NAVY, HL, AQUA = "#1E2A3B", "#257DE0", "#00B894"
TEXT, MUTED, BORDER, CANVAS, WHITE = "#1F2937", "#64748B", "#E2E8F0", "#F1F4F8", "#FFFFFF"
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
s_lit = lambda s: lit("'" + s.replace("'", "''") + "'")
color = lambda c: {"solid": {"color": lit(f"'{c}'")}}
PAGES = [("exec", "1 Executive Summary"), ("customers", "2 Who Our Customers Are"), ("timing", "3 When They Order"),
         ("products", "4 What They Buy & Reorder"), ("pairs", "5 What Goes Together"), ("actions", "6 What We Should Do"),
         ("dept_detail", "Department Detail")]
SECTION = {key: f"ReportSection{gid('p.' + key).replace('-', '')[:20]}" for key, _ in PAGES}
CARD_CHROME = {"background": [{"properties": {"show": lit("true"), "color": color(WHITE), "transparency": lit("0D")}}],
               "border": [{"properties": {"show": lit("true"), "color": color(BORDER), "radius": lit("10D")}}]}


class Page:
    def __init__(self, key):
        self.key, self.visuals, self.z = key, [], 0

    def add(self, x, y, w, h, single, title=None, title_measure=None, top=False, chrome=True):
        """chrome=True puts the visual on a white rounded card (the dashboard's 'tile' look)."""
        self.z += 1000
        z = self.z + (100000 if top else 0)   # nav buttons and slicers sit above every other visual
        name = gid(f"v.{self.key}.{len(self.visuals)}").replace("-", "")[:20]
        vc = single.setdefault("vcObjects", {})
        if chrome:
            for k, v in CARD_CHROME.items():
                vc.setdefault(k, v)
        text = None
        if title_measure:   # dynamic title: the answer, computed by a DAX measure, follows the slicer
            text = {"expr": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": title_measure}}}
        elif title:
            text = s_lit(title)
        if text:
            vc["title"] = [{"properties": {"show": lit("true"), "text": text, "fontSize": lit("12D"), "bold": lit("true"),
                                           "fontColor": color(TEXT), "titleWrap": lit("true")}}]
        cfg = {"name": name, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h,
                                                                  "tabOrder": self.z}}], "singleVisual": single}
        self.visuals.append({"x": x, "y": y, "z": z, "width": w, "height": h,
                             "config": json.dumps(cfg), "filters": "[]"})


def text_runs(paragraphs):
    """paragraphs: list of lists of (text, size_pt, bold, color)."""
    return [{"textRuns": [{"value": t, "textStyle": {"fontFamily": "Segoe UI", "fontSize": f"{s}pt",
                                                       **({"fontWeight": "bold"} if b else {}), "color": c}}
                          for t, s, b, c in para]} for para in paragraphs]


def textbox(paragraphs, bg=None):
    v = {"visualType": "textbox", "drillFilterOtherVisuals": True,
         "objects": {"general": [{"properties": {"paragraphs": text_runs(paragraphs)}}]},
         "vcObjects": {"background": [{"properties": {"show": lit("false")}}]}}
    if bg:
        v["vcObjects"]["background"] = [{"properties": {"show": lit("true"), "color": color(bg), "transparency": lit("0D")}}]
    return v


def query(fields, order_by=None):
    """fields: list of (entity, property, is_measure). Returns (prototypeQuery, queryRefs)."""
    aliases, frm, sel, refs = {}, [], [], []
    for ent, prop, is_m in fields:
        if ent not in aliases:
            aliases[ent] = f"t{len(aliases)}"
            frm.append({"Name": aliases[ent], "Entity": ent, "Type": 0})
        ref = f"{ent}.{prop}"
        expr = {"Measure" if is_m else "Column": {"Expression": {"SourceRef": {"Source": aliases[ent]}}, "Property": prop}}
        sel.append({**expr, "Name": ref, "NativeReferenceName": prop})
        refs.append(ref)
    pq = {"Version": 2, "From": frm, "Select": sel}
    if order_by:
        ent, prop, is_m, direction = order_by
        pq["OrderBy"] = [{"Direction": direction, "Expression": {"Measure" if is_m else "Column": {
            "Expression": {"SourceRef": {"Source": aliases[ent]}}, "Property": prop}}}]
    return pq, refs


def visual(vtype, roles, order_by=None, objects=None, names=None):
    """roles: dict role -> list of (entity, property, is_measure). names: queryRef -> friendly header."""
    flat = [f for fs in roles.values() for f in fs]
    pq, refs = query(flat, order_by)
    it = iter(refs)
    # "active" marks the current drill level of a hierarchy, so it is only set on
    # single-field category/row/column roles. On a table's Values it would hide
    # every column except the active one.
    projections = {role: [{"queryRef": next(it), **({"active": True} if role in ("Category", "Rows", "Columns") else {})}
                          for _ in fs] for role, fs in roles.items()}
    v = {"visualType": vtype, "projections": projections, "prototypeQuery": pq, "drillFilterOtherVisuals": True}
    if objects:
        v["objects"] = objects
    if names:   # friendly column headers instead of raw field names
        v["columnProperties"] = {ref: {"displayName": n} for ref, n in names.items()}
    return v


def card(measure, label, units="1D", precision=None):
    """KPI tile. units: 1D = none, 1000D = K, 1000000D = M (dashboards read 206.2K faster than 206,209)."""
    v = visual("card", {"Values": [("_Measures", measure, True)]})
    lab = {"fontSize": lit("30D"), "labelDisplayUnits": lit(units), "color": color(NAVY)}
    if precision is not None:
        lab["labelPrecision"] = lit(f"{precision}L")
    v["objects"] = {"labels": [{"properties": lab}], "categoryLabels": [{"properties": {"show": lit("false")}}]}
    v["vcObjects"] = {"title": [{"properties": {"show": lit("true"), "text": s_lit(label), "fontSize": lit("11D"),
                                                "fontColor": color(MUTED)}}]}
    return v


def bar_objects(fills, legend=False):
    """fills: one colour, or {queryRef: colour} for several series. Labels on, value axis and gridlines off."""
    dp = ([{"properties": {"fill": color(fills)}}] if isinstance(fills, str) else
          [{"properties": {"fill": color(c)}, "selector": {"metadata": m}} for m, c in fills.items()])
    return {"dataPoint": dp,
            "labels": [{"properties": {"show": lit("true"), "fontSize": lit("9D"), "color": color(TEXT)}}],
            # maxMarginFactor = % of the width kept for category labels, so long department names are not cut off
            "categoryAxis": [{"properties": {"fontSize": lit("10D"), "labelColor": color(TEXT), "showAxisTitle": lit("false"),
                                             "maxMarginFactor": lit("40L"), "innerPadding": lit("20L")}}],
            "valueAxis": [{"properties": {"show": lit("false"), "gridlineShow": lit("false")}}],
            "legend": [{"properties": {"show": lit("true" if legend else "false"), "position": s_lit("Top"),
                                       "fontSize": lit("10D"), "labelColor": color(TEXT)}}]}


def table_objects(font=10, widths=None, wrap=True):
    """Readable table: bigger text, soft header band, light banding, no Total row (sums of lifts mean nothing)."""
    o = {"values": [{"properties": {"fontSize": lit(f"{font}D"), "wordWrap": lit("true" if wrap else "false"),
                                    "fontColorPrimary": color(TEXT), "fontColorSecondary": color(TEXT),
                                    "backColorPrimary": color(WHITE), "backColorSecondary": color("#F8FAFC")}}],
         "columnHeaders": [{"properties": {"fontSize": lit(f"{font}D"), "fontColor": color(NAVY),
                                           "backColor": color("#EEF2F7"), "wordWrap": lit("true")}}],
         "grid": [{"properties": {"gridVertical": lit("false"), "gridHorizontal": lit("true"),
                                  "gridHorizontalColor": color(BORDER), "rowPadding": lit("4D")}}],
         "total": [{"properties": {"totals": lit("false")}}]}
    if widths:
        o["columnWidth"] = [{"properties": {"value": lit(f"{w}D")}, "selector": {"metadata": m}} for m, w in widths.items()]
    return o


def segment_slicer():
    v = visual("slicer", {"Values": [("dim_segment", "segment", False)]},
               names={"dim_segment.segment": "Customer segment"})
    v["objects"] = {"data": [{"properties": {"mode": s_lit("Dropdown")}}],
                    "selection": [{"properties": {"selectAllCheckboxEnabled": lit("true")}}],
                    "header": [{"properties": {"fontSize": lit("9D"), "fontColor": color(MUTED)}}],
                    "items": [{"properties": {"fontSize": lit("10D"), "fontColor": color(TEXT)}}]}
    # Same syncGroup on every page = the selection carries across pages.
    v["syncGroup"] = {"groupName": "SegmentSlicer", "fieldChanges": True, "filterChanges": True}
    return v


def button(label, active, link):
    """Pill button. Active page = filled blue with white text; others = white with dark text."""
    state = {"id": "default"}
    return {"visualType": "actionButton", "drillFilterOtherVisuals": True,
            "objects": {"icon": [{"properties": {"show": lit("false")}, "selector": state}],
                        # 'show' lives in a selector-less entry; the styling in the 'default' state
                        "text": [{"properties": {"show": lit("true")}},
                                 {"properties": {"text": s_lit(label), "fontSize": lit("10D"),
                                                 "bold": lit("true" if active else "false"),
                                                 "fontColor": color(WHITE if active else TEXT)}, "selector": state}],
                        "fill": [{"properties": {"show": lit("true")}},
                                 {"properties": {"fillColor": color(HL if active else WHITE), "transparency": lit("0D")},
                                  "selector": state}],
                        "outline": [{"properties": {"show": lit("true")}},
                                    {"properties": {"lineColor": color(HL if active else BORDER), "weight": lit("1D"),
                                                    "roundEdge": lit("16D")}, "selector": state}]},
            "vcObjects": {"visualLink": [{"properties": {"show": lit("true"), **link}}]}}


NAV = [("Summary", "exec"), ("Customers", "customers"), ("Timing", "timing"), ("Products", "products"),
       ("Pairs", "pairs"), ("Actions", "actions")]


def page_frame(p, key, kicker, heading, slicer=True):
    """Navy header band (kicker + one short heading), pill navigation, optional synced segment slicer.
    Content area: y 136-704."""
    p.add(0, 0, 1280, 72, textbox([[(" ", 1, False, NAVY)]], bg=NAVY), chrome=False)
    p.add(16, 4, 1240, 66, textbox([[(kicker.upper(), 9, True, "#93C5FD")], [(heading, 18, True, WHITE)]]), chrome=False)
    for i, (label, target) in enumerate(NAV):
        p.add(24 + i * 124, 88, 116, 32, button(label, target == key, {
            "type": s_lit("PageNavigation"), "navigationSection": s_lit(SECTION[target])}), top=True, chrome=False)
    if slicer:
        p.add(1016, 72, 240, 60, segment_slicer(), top=True)


seg = {r["segment"]: r for r in M["segments"]}
top2_c = seg["Champions"]["share_customers"] + seg["Loyal Regulars"]["share_customers"]
top2_o = seg["Champions"]["share_orders"] + seg["Loyal Regulars"]["share_orders"]
recs = list(csv.DictReader(open(POWERBI_DATA / "recommendations.csv", encoding="utf-8")))
SEG_FILLS = {"_Measures.Segment Share of Customers": AQUA, "_Measures.Segment Share of Orders": HL}
SEG_NAMES = {"_Measures.Segment Share of Customers": "Share of customers", "_Measures.Segment Share of Orders": "Share of orders"}

pages = {}
# --- Page 1: Executive summary ----------------------------------------------
p = pages["exec"] = Page("exec")
page_frame(p, "exec", "Executive summary · the answer first",
           f"Our loyal {pct(top2_c)} of customers place {pct(top2_o)} of orders: grow habits in orders 2-5", slicer=False)
for i, (m_name, label, units, prec) in enumerate([
        ("Total Customers", "Customers", "1000D", 1), ("Total Orders", "Orders", "1000000D", 2),
        ("Avg Basket Size", "Avg items per basket", "1D", 1), ("Reorder Rate", "Items that are reorders", "1D", None)]):
    p.add(24 + i * 312, 136, 296, 112, card(m_name, label, units, prec))
p.add(24, 264, 760, 440, visual("clusteredBarChart", {
    "Category": [("dim_segment", "segment", False)],
    "Y": [("_Measures", "Segment Share of Customers", True), ("_Measures", "Segment Share of Orders", True)]},
    order_by=("dim_segment", "segment", False, 1), objects=bar_objects(SEG_FILLS, legend=True), names=SEG_NAMES),
    title_measure="Title Segments")
moves = [[("Top 3 moves", 14, True, TEXT)], [(" ", 6, False, TEXT)]]
for r in recs[:3]:
    moves += [[(f"{r['priority']}  ", 14, True, HL), (r["action"], 12, True, TEXT)],
              [("Track: " + r["kpi"], 10, False, MUTED)], [(" ", 6, False, TEXT)]]
moves.append([("Full list with impact and targets on the Actions page.", 9, False, MUTED)])
mv = textbox(moves, bg=WHITE)
p.add(800, 264, 456, 440, mv)

# --- Page 2: Customers ------------------------------------------------------
p = pages["customers"] = Page("customers")
page_frame(p, "customers", "Q1 · Segments", "Who are our customers?")
p.add(24, 136, 600, 568, visual("clusteredBarChart", {
    "Category": [("dim_segment", "segment", False)],
    "Y": [("_Measures", "Segment Share of Customers", True), ("_Measures", "Segment Share of Orders", True)]},
    order_by=("dim_segment", "segment", False, 1), objects=bar_objects(SEG_FILLS, legend=True), names=SEG_NAMES),
    title_measure="Title Segments")
seg_cols = [("segment", "Segment", 150), ("customers", "Customers", 90), ("orders_per_customer", "Orders each", 85),
            ("avg_median_gap_days", "Median gap (days)", 105), ("avg_basket_size", "Basket size", 80),
            ("reorder_rate_after_first", "Reorder rate", 85)]
p.add(640, 136, 616, 260, visual("tableEx", {"Values": [("dim_segment", c, False) for c, _, _ in seg_cols]},
    order_by=("dim_segment", "segment", False, 1),
    objects=table_objects(11, {f"dim_segment.{c}": w for c, _, w in seg_cols}),
    names={f"dim_segment.{c}": n for c, n, _ in seg_cols}), title="How each segment behaves")
p.add(640, 412, 616, 292, visual("clusteredBarChart", {
    "Category": [("dim_segment", "segment", False)], "Y": [("_Measures", "Avg Days Between Orders", True)]},
    order_by=("dim_segment", "segment", False, 1), objects=bar_objects(HL),
    names={"_Measures.Avg Days Between Orders": "Avg days between orders"}),
    title="Average days between orders (gaps capped at 30)")

# --- Page 3: Timing -----------------------------------------------------------
p = pages["timing"] = Page("timing")
page_frame(p, "timing", "Q2 · Day and hour", "When do customers order?")
for i, (m_name, label) in enumerate([("% Orders in Peak Slots", f"Orders in the {M['peak_slots']} peak slots"),
                                     ("Weekend Order Share", "Orders on Day 0-1 (assumed weekend)"),
                                     ("Avg Days Between Orders", "Avg days between orders")]):
    p.add(24 + i * 416, 136, 400, 104, card(m_name, label))
heat_measure = {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": "Total Orders"}}
p.add(24, 256, 1232, 448, visual("pivotTable", {
    "Rows": [("dim_day_hour", "day_label", False)], "Columns": [("dim_day_hour", "order_hour_of_day", False)],
    "Values": [("_Measures", "Total Orders", True)]},
    names={"dim_day_hour.day_label": "Day", "dim_day_hour.order_hour_of_day": "Hour"},
    objects={"values": [{"properties": {"fontSize": lit("9D"), "fontColorPrimary": color(TEXT)}},
                        {"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
        "Input": heat_measure, "FillRule": {"linearGradient2": {
            # inside a FillRule, values are bare Literals (no "expr" wrapper); one-hue sequential blue ramp
            "min": {"color": {"Literal": {"Value": "'#EEF5FD'"}}}, "max": {"color": {"Literal": {"Value": "'#0F4A96'"}}},
            "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}}}}},
        "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": "_Measures.Total Orders"}}],
        "subTotals": [{"properties": {"rowSubtotals": lit("false"), "columnSubtotals": lit("false")}}],
        "grid": [{"properties": {"rowPadding": lit("12D"), "gridVertical": lit("false"), "gridHorizontal": lit("false")}}],
        "columnHeaders": [{"properties": {"fontSize": lit("10D"), "fontColor": color(NAVY), "backColor": color(WHITE)}}],
        "rowHeaders": [{"properties": {"fontSize": lit("10D"), "fontColor": color(NAVY)}}]}),
    title_measure="Title Timing")

# --- Page 4: Products & reorders --------------------------------------------
p = pages["products"] = Page("products")
page_frame(p, "products", "Q3 + Q4 · Products and reorders", "What do they buy and reorder?")
for i, (m_name, label, units, prec) in enumerate([
        ("Habit Product Count", "Habit products", "1D", None), ("Habit Share of Items", "Items from habit products", "1D", None),
        ("Reorder Rate", "Items that are reorders", "1D", None), ("Total Items", "Items ordered", "1000000D", 1)]):
    p.add(24 + i * 312, 136, 296, 104, card(m_name, label, units, prec))
p.add(24, 256, 400, 448, visual("clusteredBarChart", {
    "Category": [("dim_products", "department_label", False)], "Y": [("_Measures", "Product Share of Items", True)]},
    order_by=("_Measures", "Product Share of Items", True, 2), objects=bar_objects(HL),
    names={"dim_products.department_label": "Department", "_Measures.Product Share of Items": "Share of items"}),
    title_measure="Title Departments")
p.add(440, 256, 400, 448, visual("clusteredBarChart", {
    "Category": [("dim_products", "department_label", False)], "Y": [("_Measures", "Product Reorder Rate", True)]},
    order_by=("_Measures", "Product Reorder Rate", True, 2), objects=bar_objects(AQUA),
    names={"dim_products.department_label": "Department", "_Measures.Product Reorder Rate": "Reorder rate"}),
    title_measure="Title Reorder")
p.add(856, 256, 400, 448, visual("tableEx", {"Values": [
    ("dim_products", "product_name", False), ("_Measures", "Habit Items", True), ("_Measures", "Product Reorder Rate", True)]},
    order_by=("_Measures", "Habit Items", True, 2),
    objects=table_objects(10, {"dim_products.product_name": 200, "_Measures.Habit Items": 75, "_Measures.Product Reorder Rate": 85}),
    names={"dim_products.product_name": "Habit product", "_Measures.Habit Items": "Items",
           "_Measures.Product Reorder Rate": "Reorder rate"}), title_measure="Title Habit")

# --- Page 5: Pairs ------------------------------------------------------------
p = pages["pairs"] = Page("pairs")
page_frame(p, "pairs", "Q5 · Market basket · lift = times more often than chance", "What goes together?", slicer=False)
p.add(24, 136, 760, 568, visual("tableEx", {"Values": [
    ("product_pairs", "product_a", False), ("product_pairs", "product_b", False),
    ("_Measures", "Complement Lift", True), ("_Measures", "Complement Orders Together", True)]},
    order_by=("_Measures", "Complement Lift", True, 2),
    objects=table_objects(10, {"product_pairs.product_a": 270, "product_pairs.product_b": 270,
                               "_Measures.Complement Lift": 70, "_Measures.Complement Orders Together": 110}),
    names={"product_pairs.product_a": "Product A", "product_pairs.product_b": "Product B",
           "_Measures.Complement Lift": "Lift", "_Measures.Complement Orders Together": "Orders together"}),
    title_measure="Title Pairs")
p.add(800, 136, 456, 568, visual("tableEx", {"Values": [
    ("product_pairs", "product_a", False), ("product_pairs", "product_b", False), ("_Measures", "Variety Lift", True)]},
    order_by=("_Measures", "Variety Lift", True, 2),
    objects=table_objects(10, {"product_pairs.product_a": 185, "product_pairs.product_b": 185, "_Measures.Variety Lift": 60}),
    names={"product_pairs.product_a": "Product A", "product_pairs.product_b": "Product B", "_Measures.Variety Lift": "Lift"}),
    title="Same-department variety pairs: 'mix any 3' offers")

# --- Page 6: Actions ------------------------------------------------------------
# One card per recommendation (action, impact, target, KPI) instead of a dense 6-column table.
p = pages["actions"] = Page("actions")
page_frame(p, "actions", "Q6 · Recommendations, ranked", "What should we do next?", slicer=False)
for i, r in enumerate(recs[:5]):
    y = 136 + i * 114
    p.add(24, y, 6, 104, textbox([[(" ", 1, False, HL)]], bg=HL), chrome=False)   # blue accent bar
    p.add(30, y, 1226, 104, textbox([
        [(f"{r['priority']}   ", 15, True, HL), (r["action"], 14, True, TEXT)],
        [("Impact   ", 10, True, MUTED), (r["expected_impact"], 10, False, TEXT)],
        [("Target   ", 10, True, MUTED), (r["target"], 10, False, TEXT),
         ("        KPI   ", 10, True, MUTED), (r["kpi"], 10, False, TEXT)]], bg=WHITE))

# --- Drill-through page: department detail -------------------------------------
p = pages["dept_detail"] = Page("dept_detail")
p.add(0, 0, 1280, 72, textbox([[(" ", 1, False, NAVY)]], bg=NAVY), chrome=False)
p.add(16, 4, 1240, 66, textbox([[("DRILL-THROUGH", 9, True, "#93C5FD")],
                                [("Department detail: top products", 18, True, WHITE)]]), chrome=False)
p.add(24, 88, 116, 32, button("← Back", True, {"type": s_lit("Back")}), top=True, chrome=False)
p.add(1016, 72, 240, 60, segment_slicer(), top=True)
dd_cols = [("dim_products", "department_label", False, "Department", 150), ("dim_products", "aisle_label", False, "Aisle", 200),
           ("dim_products", "product_name", False, "Product", 470), ("_Measures", "Product Items", True, "Items", 120),
           ("_Measures", "Product Reorder Rate", True, "Reorder rate", 120),
           ("dim_products", "is_habit_product", False, "Habit product (1 = yes)", 130)]
p.add(24, 136, 1232, 568, visual("tableEx", {"Values": [(e, c, m) for e, c, m, _, _ in dd_cols]},
    order_by=("_Measures", "Product Items", True, 2),
    objects=table_objects(11, {f"{e}.{c}": w for e, c, _, _, w in dd_cols}),
    names={f"{e}.{c}": n for e, c, _, n, _ in dd_cols}), title="Products in this department, ranked by items ordered")

sections = []
for i, (key, display_name) in enumerate(PAGES):
    # light grey canvas + outer space so the white visual cards stand out
    bg = {"objects": {k: [{"properties": {"color": color(CANVAS), "transparency": lit("0D")}}] for k in ("background", "outspace")}}
    sec = {"config": json.dumps(bg), "displayName": display_name, "displayOption": 1, "filters": "[]",
           "height": 720.0, "width": 1280.0, "name": SECTION[key], "ordinal": i, "visualContainers": pages[key].visuals}
    if key == "dept_detail":
        # Drill-through target: department_label in the page's drill-through well.
        sec["config"] = json.dumps({**bg, "visibility": 1})
        sec["filters"] = json.dumps([{"name": gid("f.drill").replace("-", "")[:20],
                                      "expression": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_products"}},
                                                                "Property": "department_label"}},
                                      "type": "Categorical", "howCreated": 5}])
    sections.append(sec)

report = {
    "config": json.dumps({"version": "5.43", "themeCollection": {}, "activeSectionIndex": 0,
                          "linguisticSchemaSyncVersion": 0, "objects": {}}),
    "layoutOptimization": 0,
    "sections": sections,
}
if RP.exists():
    shutil.rmtree(RP)
RP.mkdir(parents=True)
(RP / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
(RP / "definition.pbir").write_text(json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/1.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byPath": {"path": "../FreshCart.SemanticModel"}}}, indent=2), encoding="utf-8")
(PBI / "FreshCart.pbip").write_text(json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0", "artifacts": [{"report": {"path": "FreshCart.Report"}}],
    "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
print(f"Built {PBI / 'FreshCart.pbip'}: {len(TABLES) + 1} tables, {len(RELATIONSHIPS)} relationships, "
      f"{len(MEASURES)} measures, {len(PAGES)} pages")
