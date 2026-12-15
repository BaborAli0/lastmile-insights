"""The content of the "KPI details" page: one function per card, grouped by the page the card sits on."""
from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import (ACCENT, CRITICAL, GOOD, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, card_title, csv_button, get_settings, group_scorecard,
                  kpi_card, kpi_grid, meter_row, pct, rider_table, segmented_bar, severity_color, show, style_fig, summarize, table_height)
from global_search import (TOPICS, _city_profile, _go, _hbar, _orders_card, _rider_profile, _topic_profile)
from kpi_detail import PAGE_BUTTONS, PAGES, SPECS, BLUE, engine_body

MONTH_KEYS = {"orders", "success", "returnrate", "sla", "aging"}
DRILL_KEYS = {"dd_orders": "orders", "dd_success": "success", "dd_sla": "sla", "dd_aging": "aging"}


def _py(x):
    return x.item() if hasattr(x, "item") else x


# ------------------------------------------------------------------------------------ titles --
def describe(sel: dict) -> tuple[str, str]:
    """(page title, one-paragraph description) for the opened card."""
    page, key, ctx = sel["page"], sel["key"], sel.get("ctx") or {}
    help_ = sel.get("help") or ""
    if page == "overview":
        return SPECS[key]["title"], SPECS[key]["desc"]
    if page == "monthly":
        m = ctx.get("month")
        label = f"{pd.Timestamp(m):%b %Y}" if m is not None else "the selected month"
        return f"{SPECS[key]['title']} · {label}", f"{SPECS[key]['desc']} Shown for {label} and compared with the other months."
    if page == "cities" and key in DRILL_KEYS:
        city = ctx.get("city", "the selected city")
        return f"{SPECS[DRILL_KEYS[key]]['title']} · {city}", f"{SPECS[DRILL_KEYS[key]]['desc']} Shown for orders delivered to {escape(str(city))}."
    table = {
        ("cities", "served"): ("Delivery cities served", "Every delivery city in the current filters, ranked, with its success, return, SLA and aging numbers."),
        ("cities", "busiest"): ("Busiest delivery city", "The delivery city with the most closed orders, compared with every other city, and everything about it."),
        ("cities", "best"): ("Best success rate", "The city with the highest delivery success rate (cities with 20 or more orders), compared with every other city, and everything about it."),
        ("cities", "worst"): ("Highest SLA breach rate", "The city where the largest share of orders went over their SLA (cities with 20 or more orders), compared with every other city, and everything about it."),
        ("delivery_men", "active"): ("Active delivery men", "Every delivery man who handled at least one closed order in the current filters, with how busy each one is."),
        ("delivery_men", "most"): ("Most deliveries", "The delivery man with the most delivered orders, compared with the rest of the field, and everything about him."),
        ("delivery_men", "median"): ("Median success rate", "How delivery success is spread across delivery men: who is above the middle, who is below, and by how much."),
        ("delivery_men", "watch"): ("Watch-list", "The delivery men who joined a while ago but still have a high return ratio, with the rule that flags them."),
        ("customers", "customers"): ("Customers", "Who orders: how often customers order, where they are registered and who orders the most."),
        ("customers", "repeat"): ("Repeat customers", "Customers who ordered two or more times, how much of the volume they bring and whether they are returned more or less often."),
        ("customers", "mismatch"): ("City mismatch orders", "Orders delivered to a different city than the customer's registered city: which routes, when, and the orders themselves."),
        ("customers", "mismatch_return"): ("Return rate · mismatch vs match", "Whether a parcel is returned more often when it goes to a city other than the registered one."),
        ("exceptions", "cc_orders"): ("City change orders", TOPICS["City changes"]["desc"]),
        ("exceptions", "cc_return"): ("City change return rate", "How often orders with a city change are returned, compared with orders that had no hold at all."),
        ("exceptions", "un_orders"): ("Customer unreachable holds", TOPICS["Customer unreachable holds"]["desc"]),
        ("exceptions", "un_return"): ("Unreachable-hold return rate", "How often orders held because the customer could not be reached end up returned, compared with orders that had no hold."),
    }
    title, desc = table.get((page, key), ("KPI details", ""))
    if help_:
        desc = (desc + " " if desc else "") + f"<b>How it is calculated:</b> {escape(help_)}"
    return title, desc


# ----------------------------------------------------------------------------------- helpers --
def _footer(pages: list[str], tag: str) -> None:
    cols = st.columns(3)
    for col, p in zip(cols, pages):
        label, page = PAGE_BUTTONS[p]
        with col:
            _go(label, page, key=f"kv_{tag}")


def _rank_chart(names, values, texts, highlight, color, height=None) -> None:
    names = list(names)
    _hbar(names, list(values), list(texts), [ACCENT if n == highlight else color for n in names], height or 40 + 30 * len(names))


def _riders_table(p: pd.DataFrame, height_rows: int | None = None, order_col: str = "orders", ascending: bool = False) -> pd.DataFrame:
    rv = p.sort_values(order_col, ascending=ascending)[["delivery_man_id", "delivery_man_name", "working_area", "orders", "delivered", "success_rate",
                                                         "return_ratio", "breach_rate", "watch"]].copy()
    for c in ("success_rate", "return_ratio", "breach_rate"):
        rv[c] = rv[c] * 100
    cfg = {"delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name", "working_area": "Working area",
           "orders": "Orders", "delivered": "Delivered",
           "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
           "return_ratio": st.column_config.NumberColumn("Return ratio", format="%.1f%%"),
           "breach_rate": st.column_config.NumberColumn("SLA breach", format="%.1f%%"), "watch": st.column_config.CheckboxColumn("Watch-list")}
    n = len(rv) if height_rows is None else min(len(rv), height_rows)
    st.dataframe(rv, hide_index=True, width="stretch", height=table_height(n), column_config=cfg)
    return rv


# ---------------------------------------------------------------------------------- cities --
def _cities(key: str, f: pd.DataFrame, data: dict) -> None:
    dm = data["delivery_men"]
    dc = group_scorecard(f, "delivery_city")
    s = summarize(f)
    if key == "served":
        pc = group_scorecard(f, "pickup_city")
        top3 = dc.sort_values("orders", ascending=False).head(3)["orders"].sum() / max(s["n"], 1)
        kpi_grid([
            kpi_card("Delivery cities", f"{len(dc)}", f"{len(pc)} pickup cities", hero=True),
            kpi_card("Top 3 cities", pct(top3), "share of all orders delivered to the three busiest cities"),
            kpi_card("Cities with few orders", f"{int((dc['orders'] < 20).sum())}", "delivery cities with fewer than 20 orders"),
            kpi_card("Same-city share", pct(f["same_city"].mean()), "orders delivered in their pickup city"),
        ])
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            card_title("Orders by delivery city", "Where parcels are delivered.")
            t = dc.sort_values("orders", ascending=False)
            _hbar(list(t["delivery_city"]), list(t["orders"]), [f"{int(v)}  ({v / s['n']:.0%})" for v in t["orders"]], BLUE, 40 + 30 * len(t))
        with c2, st.container(border=True):
            card_title("Orders by pickup city", "Where parcels are picked up.")
            t = pc.sort_values("orders", ascending=False)
            _hbar(list(t["pickup_city"]), list(t["orders"]), [f"{int(v)}  ({v / s['n']:.0%})" for v in t["orders"]], ACCENT, 40 + 30 * len(t))
        with st.container(border=True):
            card_title("Delivery city scorecard", "Click a column header to sort.")
            tbl = dc[["delivery_city", "orders", "delivered", "success_rate", "returned", "return_rate", "lost", "sla_breaches", "breach_rate",
                      "avg_aging"]].sort_values("orders", ascending=False)
            for c in ("success_rate", "return_rate", "breach_rate"):
                tbl[c] = tbl[c] * 100
            st.dataframe(tbl, hide_index=True, width="stretch", height=table_height(len(tbl)), column_config={
                "delivery_city": "Delivery city", "orders": "Orders", "delivered": "Delivered", "returned": "Returned", "lost": "Lost",
                "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
                "return_rate": st.column_config.NumberColumn("Return rate", format="%.1f%%"), "sla_breaches": "SLA breaches",
                "breach_rate": st.column_config.ProgressColumn("SLA breach rate", format="%.1f%%", min_value=0, max_value=100),
                "avg_aging": st.column_config.NumberColumn("Avg aging (h)", format="%.1f")})
            csv_button("Download delivery city scorecard (CSV)", tbl, "delivery_city_scorecard")
        _footer(["cities", "exceptions", "delivery_men"], "served")
        return

    pool = dc[dc["orders"] >= 20]
    if key == "busiest":
        row, metric, label, color, fmt = dc.sort_values("orders").iloc[-1], "orders", "Orders by delivery city", BLUE, lambda r: f"{int(r['orders'])}"
        ranked = dc.sort_values("orders", ascending=False)
        values = ranked["orders"]
    elif key == "best":
        if pool.empty:
            st.info("No city has 20 or more orders in the current filters.")
            return
        ranked = pool.sort_values("success_rate", ascending=False)
        row, label, color = ranked.iloc[0], "Delivery success rate by city (cities with 20+ orders)", OUTCOME_COLORS["Delivered"]
        values = ranked["success_rate"] * 100
        fmt = lambda r: f"{r['success_rate']:.0%}"  # noqa: E731
    else:
        if pool.empty:
            st.info("No city has 20 or more orders in the current filters.")
            return
        ranked = pool.sort_values("breach_rate", ascending=False)
        row, label, color = ranked.iloc[0], "SLA breach rate by city (cities with 20+ orders)", CRITICAL
        values = ranked["breach_rate"] * 100
        fmt = lambda r: f"{r['breach_rate']:.0%}"  # noqa: E731
    city = row["delivery_city"]
    with st.container(border=True):
        card_title(label, f"{city} is highlighted. All cities in the current filters, best placed first.")
        _rank_chart(ranked["delivery_city"], values, [f"{fmt(r)}  ({int(r['orders'])} orders)" for _, r in ranked.iterrows()], city, color)
    _city_profile(city, f, dm)


# ------------------------------------------------------------------------------ delivery men --
def _delivery_men(key: str, f: pd.DataFrame, data: dict) -> None:
    dm, cfg = data["delivery_men"], get_settings()
    p = rider_table(f, dm)
    if key == "watch":
        _topic_profile("Watch-list riders", f, dm, cfg)
        return
    if key == "most":
        top = p.sort_values(["delivered", "success_rate"], ascending=False).iloc[0]
        t = p.sort_values(["delivered", "success_rate"], ascending=False).head(10)
        with st.container(border=True):
            card_title("Most delivered orders", f"{top['delivery_man_name']} is highlighted. Top 10 delivery men by delivered orders.")
            _rank_chart(t["delivery_man_name"], t["delivered"], [f"{int(r['delivered'])}  ({r['success_rate']:.0%} success)" for _, r in t.iterrows()],
                        top["delivery_man_name"], OUTCOME_COLORS["Delivered"])
        _rider_profile(int(top["delivery_man_id"]), f, dm, cfg)
        return
    if key == "active":
        busy = p.sort_values("orders", ascending=False).iloc[0]
        kpi_grid([
            kpi_card("Active delivery men", f"{len(p)}", f"{int((p['orders'] < 10).sum())} with fewer than 10 orders", hero=True),
            kpi_card("Median orders each", f"{p['orders'].median():.0f}", f"most: {int(p['orders'].max())} · fewest: {int(p['orders'].min())}"),
            kpi_card("Busiest delivery man", escape(str(busy["delivery_man_name"])), f"ID {int(busy['delivery_man_id'])} · {int(busy['orders'])} orders · {busy['working_area']}"),
            kpi_card("Working areas", f"{p['working_area'].nunique()}", "different areas the delivery men are based in"),
        ])
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            card_title("How busy is everyone?", "Number of delivery men by orders handled.")
            fig = go.Figure(go.Histogram(x=p["orders"], nbinsx=12, marker_color=BLUE, hovertemplate="%{x} orders: %{y} delivery men<extra></extra>"))
            style_fig(fig, 320, legend=False)
            fig.update_xaxes(title_text="Orders handled")
            fig.update_yaxes(title_text="Delivery men", showgrid=True)
            show(fig)
        with c2, st.container(border=True):
            card_title("Delivery men by working area", "How many delivery men are based in each area.")
            a = p["working_area"].value_counts()
            _hbar(list(a.index), list(a.values), [str(int(v)) for v in a.values], ACCENT, 40 + 30 * len(a))
        with st.container(border=True):
            card_title("All active delivery men", "Click a column header to sort.")
            rv = _riders_table(p)
            csv_button("Download delivery men (CSV)", rv, "active_delivery_men")
        _footer(["delivery_men", "cities", "exceptions"], "active")
        return
    # median success
    med = p["success_rate"].median()
    lo, hi = p.sort_values("success_rate").iloc[0], p.sort_values("success_rate").iloc[-1]
    kpi_grid([
        kpi_card("Median success rate", pct(med), "the middle delivery man's delivered ÷ assigned", hero=True, dot=OUTCOME_COLORS["Delivered"]),
        kpi_card("Lowest success rate", pct(lo["success_rate"]), f"{escape(str(lo['delivery_man_name']))} · {int(lo['orders'])} orders", dot=CRITICAL),
        kpi_card("Highest success rate", pct(hi["success_rate"]), f"{escape(str(hi['delivery_man_name']))} · {int(hi['orders'])} orders", dot=GOOD),
        kpi_card("Below the median", f"{int((p['success_rate'] < med).sum())}", f"of {len(p)} delivery men · {int((p['success_rate'] < .5).sum())} are below 50%"),
    ])
    c1, c2 = st.columns([1.2, 1])
    with c1, st.container(border=True):
        card_title("How success is spread", "Number of delivery men by success rate. The dashed line is the median.")
        fig = go.Figure(go.Histogram(x=p["success_rate"] * 100, xbins=dict(start=0, end=100, size=5), marker_color=OUTCOME_COLORS["Delivered"],
                                     hovertemplate="%{x}%: %{y} delivery men<extra></extra>"))
        fig.add_vline(x=med * 100, line=dict(color=INK, width=2, dash="dash"))
        style_fig(fig, 320, legend=False)
        fig.update_xaxes(title_text="Delivery success rate (%)", range=[0, 100])
        fig.update_yaxes(title_text="Delivery men", showgrid=True)
        show(fig)
    with c2, st.container(border=True):
        card_title("Lowest success rates", "Delivery men with 10 or more orders. Ten shown.")
        t = p[p["orders"] >= 10].sort_values("success_rate").head(10)
        _hbar(list(t["delivery_man_name"]), list(t["success_rate"] * 100), [f"{r['success_rate']:.0%}  ({int(r['orders'])})" for _, r in t.iterrows()],
              CRITICAL, 40 + 30 * len(t))
    with st.container(border=True):
        card_title("All delivery men, lowest success first", "Small samples swing a lot, so look at the order counts too.")
        rv = _riders_table(p, order_col="success_rate", ascending=True)
        csv_button("Download delivery men (CSV)", rv, "delivery_men_success")
    _footer(["delivery_men", "exceptions", "cities"], "median")


# ----------------------------------------------------------------------------------- customers --
def _cust_frame(f: pd.DataFrame):
    f = f.assign(mismatch=f["registered_city"].notna() & (f["registered_city"] != f["delivery_city"]), returned_flag=(f["outcome"] == "Returned"))
    c = f.groupby("customer_id").agg(customer_name=("customer_name", "first"), registered_city=("registered_city", "first"), orders=("order_id", "size"),
                                     delivered=("outcome", lambda s: (s == "Delivered").sum()), returned=("returned_flag", "sum"),
                                     mismatch_orders=("mismatch", "sum")).reset_index()
    c["return_rate"] = c["returned"] / c["orders"]
    return f, c


_CUST_CFG = {"customer_id": st.column_config.NumberColumn("ID", format="%d"), "customer_name": "Name", "registered_city": "Registered city",
             "orders": "Orders", "delivered": "Delivered", "returned": "Returned",
             "return_rate": st.column_config.ProgressColumn("Return rate", format="%.0f%%", min_value=0, max_value=100),
             "mismatch_orders": "City-mismatch orders"}
_CUST_COLS = ["customer_id", "customer_name", "registered_city", "orders", "delivered", "returned", "return_rate", "mismatch_orders"]


def _cust_table(c: pd.DataFrame, title: str, sub: str, name: str, rows: int = 25) -> None:
    with st.container(border=True):
        card_title(title, sub)
        t = c.sort_values(["orders", "delivered"], ascending=False)[_CUST_COLS].head(rows).copy()
        t["return_rate"] *= 100
        st.dataframe(t, hide_index=True, width="stretch", height=table_height(min(len(t), 12)), column_config=_CUST_CFG)
        csv_button("Download this list (CSV)", t, name)


def _dist_chart(c: pd.DataFrame, lo: int, color: str, title: str) -> None:
    labels = [str(i) for i in range(lo, 5)] + ["5+"]
    bucket = c["orders"].clip(upper=5).map(lambda v: f"{v}" if v < 5 else "5+")
    dist = bucket.value_counts().reindex(labels, fill_value=0)
    card_title(title, "Customers grouped by their number of orders in the current filters.")
    fig = go.Figure(go.Bar(x=dist.index, y=dist.values, marker_color=color, text=dist.values, textposition="outside", textfont=dict(color=INK, size=11),
                           cliponaxis=False, hovertemplate="%{x} order(s): %{y} customers<extra></extra>"))
    style_fig(fig, 300, legend=False)
    fig.update_layout(bargap=0.35, margin=dict(t=20))
    fig.update_xaxes(title_text="Orders per customer", type="category")
    fig.update_yaxes(title_text="Customers", showgrid=True)
    show(fig)


def _customers(key: str, f: pd.DataFrame, data: dict) -> None:
    f, c = _cust_frame(f)
    n_cust = len(c)
    mm = f[f["mismatch"]]
    ok = f[~f["mismatch"] & f["registered_city"].notna()]
    r_mm = (mm["outcome"] == "Returned").mean() if len(mm) else 0.0
    r_ok = (ok["outcome"] == "Returned").mean() if len(ok) else 0.0
    if key == "customers":
        top = c.sort_values(["orders", "delivered"], ascending=False).iloc[0]
        kpi_grid([
            kpi_card("Customers", f"{n_cust:,}", f"{len(f) / n_cust:.1f} orders per customer on average", hero=True),
            kpi_card("Most orders by one customer", f"{int(top['orders'])}", f"{escape(str(top['customer_name']))} (ID {int(top['customer_id'])})"),
            kpi_card("Registered cities", f"{c['registered_city'].nunique()}", "different cities in customer addresses"),
            kpi_card("Ordered once", pct((c["orders"] == 1).mean()), f"{int((c['orders'] == 1).sum()):,} customers ordered a single time"),
        ])
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            _dist_chart(c, 1, OUTCOME_COLORS["Delivered"], "How often do customers order?")
        with c2, st.container(border=True):
            card_title("Customers by registered city", "Where customers live. Top 10.")
            a = c["registered_city"].value_counts().head(10)
            _hbar(list(a.index), list(a.values), [f"{int(v)}  ({v / n_cust:.0%})" for v in a.values], BLUE, 40 + 30 * len(a))
        _cust_table(c, "Top customers by orders", "Most orders first; ties by delivered orders.", "top_customers")
        _footer(["customers", "delivery_men", "cities"], "customers")
    elif key == "repeat":
        rep = c[c["orders"] >= 2]
        one = c[c["orders"] == 1]
        rep_orders = int(rep["orders"].sum())
        o_rep = f[f["customer_id"].isin(rep["customer_id"])]
        o_one = f[f["customer_id"].isin(one["customer_id"])]
        r_rep = (o_rep["outcome"] == "Returned").mean() if len(o_rep) else 0.0
        r_one = (o_one["outcome"] == "Returned").mean() if len(o_one) else 0.0
        kpi_grid([
            kpi_card("Repeat customers", f"{len(rep):,}", f"{pct(len(rep) / n_cust)} of customers ordered 2 or more times", hero=True),
            kpi_card("Their share of orders", pct(rep_orders / max(len(f), 1)), f"{rep_orders:,} of {len(f):,} orders come from repeat customers"),
            kpi_card("Return rate · repeat", pct(r_rep), f"{pct(r_one)} for customers who ordered once", dot=OUTCOME_COLORS["Returned"]),
            kpi_card("Most loyal customer", f"{int(rep['orders'].max())} orders" if len(rep) else "–",
                     escape(str(rep.sort_values('orders').iloc[-1]["customer_name"])) if len(rep) else "No repeat customers"),
        ])
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            _dist_chart(c[c["orders"] >= 2], 2, OUTCOME_COLORS["Delivered"], "How many times do repeat customers order?")
        with c2, st.container(border=True):
            card_title("Are repeat customers returned more or less?", "Return rate of the orders placed by each group.")
            html = ""
            for name, sub, r in (("Repeat customers", o_rep, r_rep), ("Ordered once", o_one, r_one)):
                if len(sub):
                    html += meter_row(name, r, f"{int((sub['outcome'] == 'Returned').sum())} of {len(sub)}", severity_color(r, .20, .35))
            st.markdown(html or "<div class='cb-hs'>Nothing to compare.</div>", unsafe_allow_html=True)
        if len(rep):
            _cust_table(rep, "Repeat customers", "Most orders first.", "repeat_customers")
        _footer(["customers", "delivery_men", "exceptions"], "repeat")
    elif key == "mismatch":
        if mm.empty:
            st.info("No order was delivered outside the registered city in the current filters.")
            return
        routes = mm.groupby(["registered_city", "delivery_city"]).size().sort_values(ascending=False).head(10)
        top_route = routes.index[0]
        kpi_grid([
            kpi_card("City mismatch orders", f"{len(mm):,}", f"{pct(len(mm) / len(f))} of all orders", hero=True, dot=CRITICAL),
            kpi_card("Return rate", pct(r_mm), f"against {pct(r_ok)} when the city matches", dot=OUTCOME_COLORS["Returned"]),
            kpi_card("Most common route", f"{top_route[0]} → {top_route[1]}", f"{int(routes.iloc[0])} orders (registered city → delivery city)"),
            kpi_card("Customers affected", f"{mm['customer_id'].nunique():,}", f"{pct(mm['customer_id'].nunique() / max(len(c), 1))} of customers"),
        ])
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            card_title("Where mismatch orders go", "Registered city → delivery city. Top 10 routes.")
            _hbar([f"{a} → {b}" for a, b in routes.index], list(routes.values), [str(int(v)) for v in routes.values], CRITICAL, 40 + 30 * len(routes))
        with c2, st.container(border=True):
            card_title("Mismatch orders by delivery city", "Where they are delivered. Top 10.")
            a = mm["delivery_city"].value_counts().head(10)
            _hbar(list(a.index), list(a.values), [f"{int(v)}  ({v / len(mm):.0%})" for v in a.values], ACCENT, 40 + 30 * len(a))
        _orders_card(mm, "City mismatch orders", f"{len(mm):,} orders. Slowest first. Tick a row to open the full story of that order.", "kpi mismatch")
        _footer(["customers", "cities", "exceptions"], "mismatch")
    else:
        if ok.empty or mm.empty:
            st.info("This comparison needs both kinds of orders (matching and mismatched city) in the current filters.")
            return
        diff = (r_mm - r_ok) * 100
        kpi_grid([
            kpi_card("Return rate · mismatch", pct(r_mm), f"{int((mm['outcome'] == 'Returned').sum())} of {len(mm)} orders returned", hero=True, dot=CRITICAL),
            kpi_card("Return rate · match", pct(r_ok), f"{int((ok['outcome'] == 'Returned').sum())} of {len(ok)} orders returned", dot=GOOD),
            kpi_card("Difference", f"{diff:+.1f} pp", "mismatch minus match", dot=CRITICAL if diff > 2 else None),
            kpi_card("Ratio", f"{r_mm / r_ok:.1f}×" if r_ok else "–", "how many times higher the mismatch rate is"),
        ])
        c1, c2 = st.columns([1, 1.2])
        with c1, st.container(border=True):
            card_title("Does a city mismatch cause returns?", "Return rate when the parcel goes to the registered city or somewhere else.")
            html = ""
            for name, sub, r in (("Delivered to the registered city", ok, r_ok), ("Delivered to a different city", mm, r_mm)):
                html += meter_row(name, r, f"{int((sub['outcome'] == 'Returned').sum())} of {len(sub)}", severity_color(r, .20, .35))
            st.markdown(html, unsafe_allow_html=True)
            verdict = (f"Mismatch orders are returned <b style='color:{INK}'>{abs(diff):.1f} pp {'more' if diff > 0 else 'less'}</b> often."
                       if abs(diff) >= 2 else "The two rates are close, so a mismatch does not seem to matter much here.")
            st.markdown(f"<div class='cb-hs' style='margin-top:12px'>{verdict}</div>", unsafe_allow_html=True)
            card_title("Outcome mix", "How the two groups ended.")
            for name, sub in (("Registered city", ok), ("Different city", mm)):
                st.markdown(f"<div class='cb-hs'>{name}</div>" + segmented_bar([(k, int((sub["outcome"] == k).sum()), OUTCOME_COLORS[k]) for k in OUTCOME_ORDER]),
                            unsafe_allow_html=True)
        with c2, st.container(border=True):
            card_title("Return rate by delivery city", "Mismatch orders against matching orders. Cities with 8 or more mismatch orders.")
            a = _rate_pair(mm, ok)
            if a.empty:
                st.caption("No city has 8 or more mismatch orders.")
            else:
                fig = go.Figure()
                fig.add_bar(y=a.index, x=a["mm"] * 100, name="Different city", orientation="h", marker_color=CRITICAL, text=[f"{v:.0%}" for v in a["mm"]], textposition="outside")
                fig.add_bar(y=a.index, x=a["ok"] * 100, name="Registered city", orientation="h", marker_color=GOOD, text=[f"{v:.0%}" for v in a["ok"].fillna(0)], textposition="outside")
                fig.update_layout(barmode="group")
                style_fig(fig, 80 + 52 * len(a))
                fig.update_xaxes(ticksuffix="%", showgrid=True)
                fig.update_yaxes(autorange="reversed")
                show(fig)
        _orders_card(mm[mm["outcome"] == "Returned"], "Returned mismatch orders", "Returned orders that went to a different city. Tick a row to open it.", "kpi mismatch returns")
        _footer(["customers", "exceptions", "cities"], "mmreturn")


def _rate_pair(mm: pd.DataFrame, ok: pd.DataFrame) -> pd.DataFrame:
    a = mm.groupby("delivery_city").agg(n=("order_id", "size"), mm=("outcome", lambda s: (s == "Returned").mean()))
    a = a[a["n"] >= 8]
    a["ok"] = ok.groupby("delivery_city")["outcome"].apply(lambda s: (s == "Returned").mean()).reindex(a.index)
    return a.sort_values("mm", ascending=False).head(8)


# ---------------------------------------------------------------------------------- exceptions --
def _exceptions(key: str, f: pd.DataFrame, data: dict) -> None:
    dm, cfg = data["delivery_men"], get_settings()
    if key == "cc_orders":
        _topic_profile("City changes", f, dm, cfg)
        return
    if key == "un_orders":
        _topic_profile("Customer unreachable holds", f, dm, cfg)
        return
    name, group = ("City change", "City change hold") if key == "cc_return" else ("Customer unreachable", "Customer unreachable hold")
    g, base = f[f["exception_group"] == group], f[f["exception_group"] == "No hold"]
    if g.empty or base.empty:
        st.info("This comparison needs orders with and without this hold in the current filters.")
        return
    rg, rb = (g["outcome"] == "Returned").mean(), (base["outcome"] == "Returned").mean()
    kpi_grid([
        kpi_card(f"{name} · return rate", pct(rg), f"{int((g['outcome'] == 'Returned').sum())} of {len(g)} orders returned", hero=True, dot=OUTCOME_COLORS["Returned"]),
        kpi_card("No hold · return rate", pct(rb), f"{int((base['outcome'] == 'Returned').sum())} of {len(base)} orders returned"),
        kpi_card("Ratio", f"{rg / max(rb, 1e-9):.1f}×", "how many times higher the return rate is with this hold", dot=CRITICAL),
        kpi_card("Difference", f"{(rg - rb) * 100:+.1f} pp", "this hold minus no hold"),
    ])
    c1, c2 = st.columns([1, 1.2])
    with c1, st.container(border=True):
        card_title("How the orders ended", "Outcome mix with this hold and with no hold.")
        for nm, sub in ((f"{name} hold", g), ("No hold", base)):
            st.markdown(f"<div class='cb-hs'>{nm} · {len(sub):,} orders</div>" + segmented_bar([(k, int((sub["outcome"] == k).sum()), OUTCOME_COLORS[k]) for k in OUTCOME_ORDER]),
                        unsafe_allow_html=True)
        if key == "cc_return" and g["change_reason"].notna().any():
            card_title("By reason for the change", "Return rate for each reason given in the order log.")
            r = g.groupby("change_reason").agg(n=("order_id", "size"), k=("outcome", lambda s: (s == "Returned").sum()))
            html = "".join(meter_row(str(i), row["k"] / row["n"], f"{int(row['k'])} of {int(row['n'])}", severity_color(row["k"] / row["n"], .20, .35))
                           for i, row in r.sort_values("n", ascending=False).head(6).iterrows())
            st.markdown(html, unsafe_allow_html=True)
    with c2, st.container(border=True):
        card_title("Return rate by delivery city", "With this hold against no hold. Cities with 8 or more orders on hold.")
        a = g.groupby("delivery_city").agg(n=("order_id", "size"), r=("outcome", lambda s: (s == "Returned").mean()))
        a = a[a["n"] >= 8].sort_values("r", ascending=False).head(8)
        a["b"] = base.groupby("delivery_city")["outcome"].apply(lambda s: (s == "Returned").mean()).reindex(a.index).fillna(0)
        if a.empty:
            st.caption("No city has 8 or more orders on hold.")
        else:
            fig = go.Figure()
            fig.add_bar(y=a.index, x=a["r"] * 100, name=f"{name} hold", orientation="h", marker_color=CRITICAL, text=[f"{v:.0%}" for v in a["r"]], textposition="outside")
            fig.add_bar(y=a.index, x=a["b"] * 100, name="No hold", orientation="h", marker_color=GOOD, text=[f"{v:.0%}" for v in a["b"]], textposition="outside")
            fig.update_layout(barmode="group")
            style_fig(fig, 80 + 52 * len(a))
            fig.update_xaxes(ticksuffix="%", showgrid=True)
            fig.update_yaxes(autorange="reversed")
            show(fig)
    _orders_card(g[g["outcome"] == "Returned"], f"Returned orders with a {name.lower()} hold", "Slowest first. Tick a row to open the full story of that order.", f"kpi {key}")
    _footer(["exceptions", "delivery_men", "cities"], key)


# ------------------------------------------------------------------------------- dispatcher --
def render(sel: dict, f: pd.DataFrame, data: dict) -> None:
    page, key, ctx = sel["page"], sel["key"], sel.get("ctx") or {}
    dm = data["delivery_men"]
    if page == "overview" and key in SPECS:
        engine_body(key, f, dm)
        _footer(SPECS[key]["pages"], f"ov_{key}")
    elif page == "monthly" and key in MONTH_KEYS:
        month = pd.Timestamp(ctx["month"])
        scope = f[f["month"] == month]
        if scope.empty:
            st.info(f"No orders in {month:%b %Y} with the current filters. Change the filters above or go back and pick another month.")
            return
        engine_body(key, scope, dm, month=month, all_f=f)
        _footer(SPECS[key]["pages"], f"mo_{key}")
    elif page == "cities" and key in DRILL_KEYS:
        city = ctx["city"]
        scope = f[f["delivery_city"] == city]
        if scope.empty:
            st.info(f"No orders delivered to {city} with the current filters.")
            return
        engine_body(DRILL_KEYS[key], scope, dm, by="pickup_city")
        _footer(["cities", "delivery_men", "exceptions"], f"dd_{key}")
    elif page == "cities":
        _cities(key, f, data)
    elif page == "delivery_men":
        _delivery_men(key, f, data)
    elif page == "customers":
        _customers(key, f, data)
    elif page == "exceptions":
        _exceptions(key, f, data)
    else:
        st.info("This card has no details page yet.")
