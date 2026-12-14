# Resume bullets — FreshCart Customer & Basket Analytics

* **Built an end-to-end retail analytics pipeline** in Python (pandas, NumPy, SciPy) and MySQL that audited, cleaned and modelled **33.8M basket items from 3.35M orders**. It reconciled every raw-to-clean row and loaded a star schema with bulk `LOAD DATA` in under 8 GB of RAM.
* **Segmented 206K customers** with quantile-based rules and showed that **15% of customers (Champions) place 43% of orders**. It also showed that reorders grow from **27% to 63% of the basket between a customer's 2nd and 10th order**, which led to 5 prioritised, KPI-linked recommendations.
* **Ran market-basket analysis** on a sparse 3.3M × 2,000 order-product matrix (Xᵀ·X co-occurrence, support/confidence/lift) to find bundle pairs with **up to 129× lift**, and delivered the story through **20 advanced SQL queries** and a **Power BI dashboard** (TMDL model, dynamic DAX titles, synced slicers, drill-through).
