"""Clickable KPI cards and the details that open on their own page.

Every KPI card in the dashboard is a button. Clicking it opens the page "KPI details" (views/kpi_page.py), which shows
everything related to that one number: the trend, the cities, the delivery men, the breakdown by route and hold, and
the orders behind it. This module holds the card widget and the engine for KPIs that are made from a group of orders.
"""
from __future__ import annotations

import html as _html
import re
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import (ACCENT, CRITICAL, GOOD, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, WITHIN_COLOR, card_title, get_settings,
                  kpi_card, kpi_grid, meter_row, pct, rider_table, route_labels, severity_color, show, style_fig, table_height)
from global_search import _RIDER_CFG, _hbar, _orders_card, _rider_view

STATE = "_kpi_open"
DETAIL_PAGE = "views/kpi_page.py"
PAGES = {
    "overview": ("Operations overview", "views/overview.py"),
    "monthly": ("Monthly trends", "views/monthly.py"),
    "cities": ("City performance", "views/cities.py"),
    "delivery_men": ("Delivery men", "views/delivery_men.py"),
    "customers": ("Customers", "views/customers.py"),
    "exceptions": ("Holds & city changes", "views/exceptions.py"),
}
HOLDS = ["No hold", "City change hold", "Customer unreachable hold"]
BLUE = "#338ced"
TREND_H = 340


# --------------------------------------------------------------------------------- the cards --
def _css() -> str:
    return f"""
<style>
[class*="st-key-kc_"] {{ position: relative; margin-bottom: -4px; }}
[class*="st-key-kc_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{
  position: absolute; inset: 0; z-index: 5; width: 100% !important; height: 100% !important; margin: 0; }}
[class*="st-key-kc_"] [data-testid="stButton"], [class*="st-key-kc_"] [data-testid="stButton"] * {{ width: 100%; height: 100%; min-height: 0; }}
[class*="st-key-kc_"] [data-testid="stButton"] button {{ opacity: 0; cursor: pointer; }}
[class*="st-key-kc_"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-kc_"] .cb-card {{ box-sizing: border-box; }}
[class*="st-key-kc_"] .cb-card .lbl {{ padding-right: 62px; }}
[class*="st-key-kc_"]:hover .cb-card {{ transform: translateY(-4px); border-color: rgba(242,166,0,.55); background-color: #1e1e1e;
  box-shadow: 0 10px 28px rgba(0,0,0,.42), 0 0 0 1px rgba(242,166,0,.18); }}
[class*="st-key-kc_"]:hover .cb-card .val {{ color: {ACCENT}; }}
.cb-more {{ position: absolute; top: 12px; right: 14px; font-size: 11px; font-weight: 600; color: {INK2}; opacity: .6;
  letter-spacing: .02em; transition: opacity .2s ease, color .2s ease, transform .2s ease; white-space: nowrap; }}
[class*="st-key-kc_"]:hover .cb-more {{ opacity: 1; color: {ACCENT}; transform: translateX(2px); }}
</style>
"""


def _decorate(card: str, min_h: int = 0) -> str:
    style = f" style='min-height:{min_h}px'" if min_h else ""
    card = card.replace("<div class='cb-card'", "<div class='cb-card'" + style, 1)
    return card[: card.rindex("</div>")] + "<span class='cb-more'>Details ›</span></div>"


def kpi_row(items: list[tuple], page: str, min_h: int = 0) -> None:
    """A row of KPI cards. Each item is (key, card html from kpi_card) or (key, card html, ctx).
    Clicking a card opens the KPI details page for that card."""
    st.markdown(_css(), unsafe_allow_html=True)
    cols = st.columns(len(items))
    for col, it in zip(cols, items):
        key, card = it[0], it[1]
        ctx = it[2] if len(it) > 2 else {}
        m = re.search(r"title='([^']*)'", card)
        base = (_html.unescape(m.group(1)) if m else "").replace(" Click for details.", "")
        tip = (base + " Click for details.").strip()
        with col, st.container(key=f"kc_{page}_{key}"):
            st.markdown(_decorate(card, min_h), unsafe_allow_html=True)
            if st.button(f"Open details: {key}", key=f"kb_{page}_{key}", help=tip):
                st.session_state[STATE] = dict(page=page, key=key, ctx=ctx, help=base)
                st.switch_page(DETAIL_PAGE)


# ------------------------------------------------------------------------------------ helpers --
def _py(x):
    return x.item() if hasattr(x, "item") else x


def _hold(d: pd.DataFrame) -> pd.Series:
    return d["exception_group"] != "No hold"


def _week(d: pd.Series) -> pd.Series:
    return d.dt.to_period("W-SUN").dt.start_time


def _span_days(d: pd.DataFrame) -> int:
    return int((d["closure_day"].max() - d["closure_day"].min()).days) + 1 if len(d) else 0


def _rate_by(d: pd.DataFrame, by, mask: pd.Series, min_n: int = 10) -> pd.DataFrame:
    g = d.assign(_k=mask.values).groupby(by).agg(n=("order_id", "size"), k=("_k", "sum"))
    g["rate"] = g["k"] / g["n"]
    return g[g["n"] >= min_n]


def _mean_by(d: pd.DataFrame, by, min_n: int = 10) -> pd.DataFrame:
    g = d.groupby(by).agg(n=("order_id", "size"), v=("aging_hours", "mean"))
    return g[g["n"] >= min_n]


def _hours_over(d: pd.DataFrame) -> pd.Series:
    return (d["aging_hours"] - d["sla_hours"])[d["sla_breached"].fillna(False).astype(bool)].dropna()


def _day_ratio(d: pd.DataFrame, mask: pd.Series, min_n: int = 5) -> pd.DataFrame:
    g = d.assign(_k=mask.values).groupby("closure_day").agg(n=("order_id", "size"), k=("_k", "sum"))
    g["rate"] = g["k"] / g["n"]
    return g[g["n"] >= min_n]


def _mean_row(name: str, v: float, vmax: float, n: int, color: str) -> str:
    w = 0 if not vmax else max(0.0, min(1.0, v / vmax)) * 100
    return (f"<div class='cb-row'><span class='n'>{escape(name)}</span><span class='v'>{v:.1f} h<small>{n} orders</small></span></div>"
            f"<div class='cb-meter' style='background:#303030'><span style='width:{w:.1f}%;background:{color}'></span></div>")


def _all(d):
    return pd.Series(True, index=d.index)


# ------------------------------------------------------------------------------------- specs --
SPECS: dict[str, dict] = {
    "orders": dict(title="Total orders", kind="count", mask=_all, color=BLUE, stack=True,
                   desc="Every closed order in the current filters: when they closed, where they went and who delivered them.",
                   table="All orders in the current filters", pages=["cities", "delivery_men", "customers"]),
    "success": dict(title="Delivery success rate", kind="rate", mask=lambda d: d["outcome"] == "Delivered", color=OUTCOME_COLORS["Delivered"],
                    desc="Delivered orders as a share of all closed orders. Below you can see where the rate is strong and where it breaks down.",
                    table="Orders that were not delivered (returned or lost)", table_mask=lambda d: d["outcome"] != "Delivered",
                    pages=["delivery_men", "exceptions", "cities"], bad="lowest", rider_title="Delivery men with the lowest success rate"),
    "sla": dict(title="SLA breach rate", kind="rate", mask=lambda d: d["sla_breached"].fillna(False).astype(bool), color=CRITICAL, sev=True,
                desc="Orders whose pickup-to-closure time was longer than their SLA. The SLA hours come from Data &amp; settings.",
                table="Orders that went over their SLA", pages=["cities", "exceptions", "data_settings"], bad="highest",
                rider_title="Delivery men with the highest SLA breach rate"),
    "dailyret": dict(title="Daily avg return ratio", kind="rate", mask=lambda d: d["outcome"] == "Returned", color=OUTCOME_COLORS["Returned"],
                     desc="For every day, returned orders ÷ orders closed that day, then averaged over the days. It treats a quiet day and a busy day the same, "
                          "so it can differ from the overall return rate.",
                     table="Returned orders", pages=["delivery_men", "exceptions", "cities"], bad="highest",
                     rider_title="Delivery men with the highest return ratio"),
    "returnrate": dict(title="Return rate", kind="rate", mask=lambda d: d["outcome"] == "Returned", color=OUTCOME_COLORS["Returned"],
                       desc="Returned orders as a share of all closed orders. Below you can see where returns concentrate.",
                       table="Returned orders", pages=["exceptions", "delivery_men", "cities"], bad="highest",
                       rider_title="Delivery men with the highest return ratio"),
    "delivered": dict(title="Delivered orders", kind="count", mask=lambda d: d["outcome"] == "Delivered", color=OUTCOME_COLORS["Delivered"],
                      desc="Orders whose final status is Delivery.", table="Delivered orders", pages=["delivery_men", "cities", "customers"]),
    "returned": dict(title="Returned orders", kind="count", mask=lambda d: d["outcome"] == "Returned", color=OUTCOME_COLORS["Returned"],
                     desc="Parcels that went back to the sender. Look at the hold and route splits to see what tends to come before a return.",
                     table="Returned orders", pages=["exceptions", "delivery_men", "cities"]),
    "lost": dict(title="Lost orders", kind="count", mask=lambda d: d["outcome"] == "Lost", color=OUTCOME_COLORS["Lost"],
                 desc="Parcels marked as lost. The numbers are small, so counts matter more than rates here.",
                 table="Lost orders", pages=["delivery_men", "cities", "exceptions"]),
    "breaches": dict(title="SLA breach count", kind="count", mask=lambda d: d["sla_breached"].fillna(False).astype(bool), color=CRITICAL, stack=True,
                     desc="How many orders took longer than their SLA, how they ended and how late they were.",
                     table="Orders that went over their SLA", pages=["cities", "exceptions", "delivery_men"]),
    "aging": dict(title="Average aging", kind="mean", mask=_all, color=ACCENT,
                  desc="Average hours from pickup to closure. Lower is better. Below you can see which cities, routes and delivery men are slowest.",
                  table="Orders, slowest first", pages=["cities", "exceptions", "delivery_men"],
                  rider_title="Delivery men with the slowest average aging"),
}
PAGE_BUTTONS = {
    "cities": ("Open City performance", "views/cities.py"), "delivery_men": ("Open Delivery men", "views/delivery_men.py"),
    "customers": ("Open Customers", "views/customers.py"), "exceptions": ("Open Holds & city changes", "views/exceptions.py"),
    "data_settings": ("Open Data & settings", "views/data_settings.py"),
}


# ---------------------------------------------------------------------------------- mini cards --
def _minis(key: str, d: pd.DataFrame, s: dict, spec: dict, cfg: dict, by: str) -> list[str]:
    ev = spec["mask"](d)
    n = len(d)
    noun = "city" if by == "delivery_city" else "pickup city"
    cities = _rate_by(d, by, ev)

    def best_worst(high: bool, label: str, dot=None):
        if cities.empty:
            return kpi_card(label, "–", f"No {noun} has 10 or more orders", dot=dot)
        r = cities.sort_values("rate").iloc[-1 if high else 0]
        return kpi_card(label, escape(str(r.name)), f"{pct(r['rate'])} ({int(r['k'])} of {int(r['n'])} orders) · {noun}s with 10+ orders", dot=dot)

    def top_city_count(label: str, dot=None):
        c = d[ev][by].value_counts()
        if c.empty:
            return kpi_card(label, "–", "None in this period", dot=dot)
        return kpi_card(label, escape(str(c.index[0])), f"{int(c.iloc[0])} orders ({pct(c.iloc[0] / max(int(ev.sum()), 1))} of the total)", dot=dot)

    if key == "orders":
        days = d["closure_day"].nunique()
        busy = d["closure_day"].value_counts()
        return [
            kpi_card("Closed orders", f"{n:,}", f"{days} days with closures · {n / max(days, 1):.1f} per day", hero=True),
            kpi_card("Busiest day", f"{busy.index[0]:%d %b}", f"{int(busy.iloc[0])} orders closed that day"),
            kpi_card("Outside-city share", pct(1 - d["same_city"].mean()), "Orders that left their pickup city"),
            kpi_card("Delivery men on duty", f"{d['delivery_man_id'].nunique()}", f"{d['customer_id'].nunique():,} customers · {d['delivery_city'].nunique()} delivery cities"),
        ]
    if key == "success":
        hold = _hold(d)
        a = (d[hold]["outcome"] == "Delivered").mean() if hold.any() else float("nan")
        b = (d[~hold]["outcome"] == "Delivered").mean() if (~hold).any() else float("nan")
        return [
            kpi_card("Success rate", pct(s["success"]), f"{s['delivered']:,} of {n:,} orders delivered", hero=True, dot=OUTCOME_COLORS["Delivered"]),
            best_worst(True, f"Strongest {noun}"), best_worst(False, f"Weakest {noun}"),
            kpi_card("Orders with a hold", pct(a) if a == a else "–", f"delivered · against {pct(b) if b == b else '–'} for orders with no hold"),
        ]
    if key == "sla":
        over = _hours_over(d)
        out = d[ev]["route_type"] == route_labels(cfg)[1]
        return [
            kpi_card("SLA breach rate", pct(s["breach_rate"]), f"{s['breaches']:,} of {n:,} orders · alert level {cfg['alert']:.0%}", hero=True,
                     dot=severity_color(s["breach_rate"], .15, .30)),
            kpi_card("Average hours over SLA", f"{over.mean():.1f} h" if len(over) else "–", f"worst {over.max():.0f} h over" if len(over) else ""),
            best_worst(True, f"Worst {noun}", CRITICAL),
            kpi_card("Outside-city share of breaches", pct(out.mean()) if len(out) else "–", f"outside-city orders are {pct(1 - d['same_city'].mean())} of all orders"),
        ]
    if key in ("dailyret", "returnrate"):
        hold = _hold(d)
        a = (d[hold]["outcome"] == "Returned").mean() if hold.any() else float("nan")
        b = (d[~hold]["outcome"] == "Returned").mean() if (~hold).any() else float("nan")
        if key == "dailyret":
            dr = _day_ratio(d, ev)
            w = dr.sort_values("rate").iloc[-1] if len(dr) else None
            g = dr.sort_values("rate").iloc[0] if len(dr) else None
            return [
                kpi_card("Daily avg return ratio", pct(s["daily_return"]), f"overall return rate {pct(s['return_rate'])}", hero=True, dot=OUTCOME_COLORS["Returned"]),
                kpi_card("Worst day", f"{w.name:%d %b}" if w is not None else "–", f"{pct(w['rate'])} returned ({int(w['k'])} of {int(w['n'])})" if w is not None else "days with 5+ closures", dot=CRITICAL),
                kpi_card("Best day", f"{g.name:%d %b}" if g is not None else "–", f"{pct(g['rate'])} returned ({int(g['k'])} of {int(g['n'])})" if g is not None else "days with 5+ closures", dot=GOOD),
                best_worst(True, f"Highest-return {noun}"),
            ]
        return [
            kpi_card("Return rate", pct(s["return_rate"]), f"{s['returned']:,} of {n:,} orders returned", hero=True, dot=OUTCOME_COLORS["Returned"]),
            best_worst(True, f"Highest-return {noun}", CRITICAL), best_worst(False, f"Lowest-return {noun}", GOOD),
            kpi_card("Orders with a hold", pct(a) if a == a else "–", f"returned · against {pct(b) if b == b else '–'} for orders with no hold"),
        ]
    if key == "delivered":
        x = d[ev]
        late = int(x["sla_breached"].fillna(False).sum())
        return [
            kpi_card("Delivered", f"{len(x):,}", f"{pct(s['success'])} of closed orders", hero=True, dot=OUTCOME_COLORS["Delivered"]),
            kpi_card("Average aging", f"{x['aging_hours'].mean():.1f} h", f"median {x['aging_hours'].median():.1f} h from pickup to delivery"),
            kpi_card("Delivered within SLA", pct(1 - late / max(len(x), 1)), f"{late:,} delivered late"),
            kpi_card("Outside-city deliveries", f"{int((~x['same_city']).sum()):,}", f"{pct(1 - x['same_city'].mean()) if len(x) else '–'} of delivered orders"),
        ]
    if key in ("returned", "lost"):
        x = d[ev]
        rest = d[d["outcome"] == "Delivered"]
        hx = _hold(x).mean() if len(x) else float("nan")
        hr = _hold(rest).mean() if len(rest) else float("nan")
        rate = s["return_rate"] if key == "returned" else s["lost_rate"]
        dot = OUTCOME_COLORS["Returned" if key == "returned" else "Lost"]
        return [
            kpi_card(spec["title"], f"{len(x):,}", f"{pct(rate)} of orders", hero=True, dot=dot),
            kpi_card("Had a hold", pct(hx) if hx == hx else "–", f"against {pct(hr) if hr == hr else '–'} of delivered orders"),
            top_city_count(f"Most affected {noun}", dot),
            kpi_card("Average aging", f"{x['aging_hours'].mean():.1f} h" if len(x) else "–", f"delivered orders: {rest['aging_hours'].mean():.1f} h" if len(rest) else ""),
        ]
    if key == "aging":
        g = _mean_by(d, by)
        slow = g.sort_values("v").iloc[-1] if len(g) else None
        return [
            kpi_card("Average aging", f"{s['avg_aging']:.1f} h", f"median {s['median_aging']:.1f} h", hero=True),
            kpi_card("90% closed within", f"{d['aging_hours'].quantile(.9):.0f} h", "the slowest 10% took longer than this"),
            kpi_card(f"Slowest {noun}", escape(str(slow.name)) if slow is not None else "–", f"{slow['v']:.1f} h on average ({int(slow['n'])} orders)" if slow is not None else "Not enough volume"),
            kpi_card("Over their SLA", pct(s["breach_rate"]), f"{s['breaches']:,} orders took longer than their SLA", dot=CRITICAL),
        ]
    # breaches
    x = d[ev]
    over = _hours_over(d)
    worst = x.loc[(x["aging_hours"] - x["sla_hours"]).idxmax()] if len(x) and x["aging_hours"].notna().any() else None
    return [
        kpi_card("SLA breaches", f"{len(x):,}", f"{pct(s['breach_rate'])} of {n:,} orders", hero=True, dot=CRITICAL),
        kpi_card("Delivered late", f"{int((x['outcome'] == 'Delivered').sum()):,}", f"{int((x['outcome'] == 'Returned').sum())} returned · {int((x['outcome'] == 'Lost').sum())} lost"),
        kpi_card("Average hours over SLA", f"{over.mean():.1f} h" if len(over) else "–", f"median {over.median():.1f} h" if len(over) else ""),
        kpi_card("Most delayed order", f"{over.max():.0f} h over" if len(over) else "–", f"order {int(worst['order_id'])}" if worst is not None else ""),
    ]


# ------------------------------------------------------------------------------------- charts --
def _trend(d: pd.DataFrame, key: str, spec: dict) -> tuple[str, str]:
    """Draw the trend chart. Returns (title, subtitle)."""
    ev = spec["mask"](d)
    span = _span_days(d)
    if key == "dailyret":
        dr = _day_ratio(d, ev, 5)
        roll = dr["rate"].rolling(7, min_periods=3).mean()
        fig = go.Figure()
        fig.add_scatter(x=dr.index, y=dr["rate"], mode="lines+markers", name="Daily return ratio", line=dict(color=spec["color"], width=1.5),
                        marker=dict(size=5), customdata=dr[["k", "n"]].values,
                        hovertemplate="%{x|%d %b %Y}<br>%{y:.1%} (%{customdata[0]} of %{customdata[1]})<extra></extra>")
        fig.add_scatter(x=roll.index, y=roll, mode="lines", name="7-day average", line=dict(color=INK, width=2.5, dash="dot"),
                        hovertemplate="%{x|%d %b %Y}<br>7-day average %{y:.1%}<extra></extra>")
        fig.add_hline(y=float(dr["rate"].mean()) if len(dr) else 0, line=dict(color=INK2, width=1))
        style_fig(fig, TREND_H)
        fig.update_yaxes(tickformat=".0%", rangemode="tozero", showgrid=True)
        show(fig)
        return "Daily return ratio", "Days with 5 or more closed orders. The dotted line is the 7-day average."
    if spec["kind"] == "mean":
        weekly = span > 21
        b = _week(d["closure_day"]) if weekly else d["closure_day"]
        g = d.assign(_b=b.values).groupby("_b").agg(n=("order_id", "size"), v=("aging_hours", "mean"))
        g = g[g["n"] >= (10 if weekly else 5)]
        fig = go.Figure(go.Scatter(x=g.index, y=g["v"], mode="lines+markers", line=dict(color=spec["color"], width=2.5),
                                   marker=dict(size=8, line=dict(color="#191919", width=2)), customdata=g["n"],
                                   hovertemplate=("Week of %{x|%d %b}" if weekly else "%{x|%d %b %Y}") + "<br>%{y:.1f} h average (%{customdata} orders)<extra></extra>"))
        style_fig(fig, TREND_H, legend=False)
        fig.update_yaxes(title_text="Hours", rangemode="tozero", showgrid=True)
        show(fig)
        return ("Weekly average aging" if weekly else "Daily average aging"), ("Weeks (Mon–Sun) with 10 or more closed orders." if weekly else "Days with 5 or more closed orders.")
    if spec["kind"] == "rate":
        weekly = span > 21
        b = _week(d["closure_day"]) if weekly else d["closure_day"]
        g = d.assign(_k=ev.values, _b=b.values).groupby("_b").agg(n=("order_id", "size"), k=("_k", "sum"))
        g = g[g["n"] >= (10 if weekly else 5)]
        g["rate"] = g["k"] / g["n"]
        fig = go.Figure(go.Scatter(x=g.index, y=g["rate"], mode="lines+markers", line=dict(color=spec["color"], width=2.5),
                                   marker=dict(size=8, line=dict(color="#191919", width=2)), customdata=g[["k", "n"]].values,
                                   hovertemplate=("Week of %{x|%d %b}" if weekly else "%{x|%d %b %Y}") + "<br>%{y:.1%} (%{customdata[0]} of %{customdata[1]} orders)<extra></extra>"))
        style_fig(fig, TREND_H, legend=False)
        fig.update_yaxes(tickformat=".0%", rangemode="tozero", showgrid=True)
        show(fig)
        return ("Weekly trend" if weekly else "Daily trend"), ("Weeks (Mon–Sun) with 10 or more closed orders." if weekly else "Days with 5 or more closed orders.")
    weekly = span > 45
    sub = d[ev]
    b = _week(sub["closure_day"]) if weekly else sub["closure_day"]
    fig = go.Figure()
    if spec.get("stack"):
        m = sub.assign(_b=b.values).groupby(["_b", "outcome"]).size().unstack(fill_value=0).reindex(columns=OUTCOME_ORDER, fill_value=0)
        for oc in OUTCOME_ORDER:
            fig.add_bar(x=m.index, y=m[oc], name=oc, marker_color=OUTCOME_COLORS[oc], hovertemplate="%{x|%d %b}: %{y} " + oc.lower() + "<extra></extra>")
        fig.update_layout(barmode="stack")
        style_fig(fig, TREND_H)
    else:
        c = b.value_counts().sort_index()
        fig.add_bar(x=c.index, y=c.values, marker_color=spec["color"], hovertemplate="%{x|%d %b}: %{y} orders<extra></extra>")
        style_fig(fig, TREND_H, legend=False)
    fig.update_yaxes(title_text="Orders", showgrid=True)
    fig.update_xaxes(tickformat="%d %b")
    show(fig)
    return ("Orders per week" if weekly else "Orders per day"), ("Weeks start on Monday." if weekly else "Closed orders per day.") + (" Stacked by final status." if spec.get("stack") else "")


def _by_city(d: pd.DataFrame, key: str, spec: dict, by: str) -> tuple[str, str]:
    ev = spec["mask"](d)
    word = "delivery city" if by == "delivery_city" else "pickup city"
    plural = word.capitalize().replace("city", "cities")
    if spec["kind"] == "mean":
        g = _mean_by(d, by).sort_values("v", ascending=False).head(10)
        if g.empty:
            st.caption(f"No {word} has 10 or more orders in this period.")
        else:
            _hbar(list(g.index), list(g["v"]), [f"{v:.1f} h  ({int(n)})" for v, n in zip(g["v"], g["n"])], spec["color"], 40 + 30 * len(g))
        return f"By {word}", f"Average hours from pickup to closure. Slowest first. {plural} with 10 or more orders, top 10."
    if spec["kind"] == "rate":
        g = _rate_by(d, by, ev)
        asc = spec.get("bad") == "lowest"
        g = g.sort_values("rate", ascending=asc).head(10)
        if g.empty:
            st.caption(f"No {word} has 10 or more orders in this period.")
        else:
            colors = [severity_color(r, .15, .30) for r in g["rate"]] if spec.get("sev") else spec["color"]
            _hbar(list(g.index), list(g["rate"] * 100), [f"{r:.0%}  ({int(k)}/{int(n)})" for r, k, n in zip(g["rate"], g["k"], g["n"])], colors, 40 + 30 * len(g))
        return f"By {word}", ("Lowest first." if asc else "Highest first.") + f" {plural} with 10 or more orders, top 10."
    c = d[ev].groupby(by).size().sort_values(ascending=False).head(10)
    total = max(int(ev.sum()), 1)
    if c.empty:
        st.caption("Nothing to show in this period.")
    else:
        _hbar(list(c.index), list(c.values), [f"{int(v)}  ({v / total:.0%})" for v in c.values], spec["color"], 40 + 30 * len(c))
    return f"By {word}", "Number of orders and share of the total. Top 10."


def _breakdown(d: pd.DataFrame, key: str, spec: dict, cfg: dict) -> None:
    ev = spec["mask"](d)
    kind = spec["kind"]
    total_ev = max(int(ev.sum()), 1)
    color = lambda r: severity_color(r, .15, .30) if spec.get("sev") else (spec["color"] if kind == "rate" else BLUE)  # noqa: E731
    parts = [("By route type", [(rt, d[d["route_type"] == rt]) for rt in route_labels(cfg)], "Same-city and outside-city orders."),
             ("By hold", [(h, d[d["exception_group"] == h]) for h in HOLDS], "Orders with and without a hold in their log.")]
    vmax = max([x["aging_hours"].mean() for _t, g, _s in parts for _n, x in g if len(x)] or [1.0]) if kind == "mean" else 1.0
    for title, groups, sub in parts:
        card_title(title, sub if kind != "count" else f"Share of these orders by {title[3:]}.")
        html = ""
        for name, part in groups:
            if not len(part):
                continue
            if kind == "mean":
                html += _mean_row(name, float(part["aging_hours"].mean()), vmax, len(part), spec["color"])
                continue
            k = int(ev[part.index].sum())
            r = k / len(part) if kind == "rate" else k / total_ev
            html += meter_row(name, r, f"{k} of {len(part)}" if kind == "rate" else f"{k} orders", color(r))
        st.markdown(html, unsafe_allow_html=True)


def _extra(d: pd.DataFrame, key: str, spec: dict) -> bool:
    """A chart that is specific to the KPI. Returns False when there is none."""
    ev = spec["mask"](d)
    if key in ("sla", "breaches"):
        over = _hours_over(d)
        bins = [-1e9, 6, 12, 24, 48, 1e9]
        labels = ["0–6 h", "6–12 h", "12–24 h", "24–48 h", "48 h +"]
        c = pd.cut(over, bins=bins, labels=labels).value_counts().reindex(labels)
        card_title("How late were they?", "Hours over the SLA for every breached order.")
        fig = go.Figure(go.Bar(x=labels, y=c.values, marker_color=[WITHIN_COLOR, "#e8b33a", "#e8832a", CRITICAL, "#a31f20"],
                               text=c.values, textposition="outside", textfont=dict(color=INK, size=11), cliponaxis=False,
                               hovertemplate="%{x} over: %{y} orders<extra></extra>"))
        style_fig(fig, 300, legend=False)
        fig.update_yaxes(title_text="Orders", showgrid=True)
        show(fig)
        return True
    if key in ("delivered", "returned", "lost", "aging"):
        x = d[ev]["aging_hours"].dropna()
        bins = [-1, 12, 24, 36, 48, 72, 1e9]
        labels = ["≤ 12 h", "12–24 h", "24–36 h", "36–48 h", "48–72 h", "72 h +"]
        c = pd.cut(x, bins=bins, labels=labels).value_counts().reindex(labels)
        card_title("How long did they take?" if key != "aging" else "How the hours are spread", "Pickup-to-closure hours of these orders.")
        fig = go.Figure(go.Bar(x=labels, y=c.values, marker_color=spec["color"], text=c.values, textposition="outside",
                               textfont=dict(color=INK, size=11), cliponaxis=False, hovertemplate="%{x}: %{y} orders<extra></extra>"))
        style_fig(fig, 300, legend=False)
        fig.update_yaxes(title_text="Orders", showgrid=True)
        show(fig)
        return True
    if key in ("orders", "success", "dailyret", "returnrate"):
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        dow = d["closure_day"].dt.dayofweek
        if key == "orders":
            vals = dow.value_counts().reindex(range(7), fill_value=0)
            texts, ttl, sub = [str(int(v)) for v in vals.values], "Orders by weekday", "Which days of the week orders close."
            y, fmt = vals.values, None
        else:
            g = d.assign(_k=ev.values, _d=dow.values).groupby("_d").agg(n=("order_id", "size"), k=("_k", "sum")).reindex(range(7))
            y = (g["k"] / g["n"]).fillna(0).values
            texts = [f"{v:.0%}" for v in y]
            ttl, sub, fmt = ("Success rate by weekday" if key == "success" else "Return rate by weekday"), "Share of orders closed on each weekday.", ".0%"
        card_title(ttl, sub)
        fig = go.Figure(go.Bar(x=days, y=y, marker_color=spec["color"], text=texts, textposition="outside", textfont=dict(color=INK, size=11),
                               cliponaxis=False, hovertemplate="%{x}: %{text}<extra></extra>"))
        style_fig(fig, 300, legend=False)
        fig.update_yaxes(showgrid=True, tickformat=fmt) if fmt else fig.update_yaxes(showgrid=True)
        show(fig)
        return True
    return False


def _riders(d: pd.DataFrame, dm: pd.DataFrame, key: str, spec: dict) -> None:
    if key == "orders":
        card_title("Busiest delivery men", "Top 10 by number of orders, with how those orders ended.")
        rv = _rider_view(rider_table(d, dm), 10)
        st.dataframe(rv, hide_index=True, width="stretch", height=table_height(len(rv)), column_config=_RIDER_CFG)
        return
    if spec["kind"] == "mean":
        g = _mean_by(d, "delivery_man_id").sort_values("v", ascending=False).head(10).reset_index()
        card_title(spec["rider_title"], "Delivery men with 10 or more orders. Ten shown.")
        if g.empty:
            st.caption("No delivery man has 10 or more orders in this period.")
            return
        g = g.merge(dm[["delivery_man_id", "delivery_man_name", "working_area"]], on="delivery_man_id", how="left")
        st.dataframe(g[["delivery_man_id", "delivery_man_name", "working_area", "n", "v"]], hide_index=True, width="stretch",
                     height=table_height(len(g)), column_config={
                         "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
                         "working_area": "Working area", "n": "Orders", "v": st.column_config.NumberColumn("Average aging", format="%.1f h")})
        return
    ev = spec["mask"](d)
    g = d.assign(_k=ev.values).groupby("delivery_man_id").agg(all_orders=("order_id", "size"), in_group=("_k", "sum")).reset_index()
    g["share"] = g["in_group"] / g["all_orders"] * 100
    if spec["kind"] == "rate":
        g = g[g["all_orders"] >= 10]
        g = g.sort_values("share", ascending=(spec.get("bad") == "lowest")).head(10)
        ttl = spec.get("rider_title", "Delivery men with the highest rate")
        sub = "Delivery men with 10 or more orders. Ten shown."
    else:
        g = g.sort_values(["in_group", "share"], ascending=False).head(10)
        ttl, sub = "Delivery men with the most of these orders", "Top 10 by number of orders."
    card_title(ttl, sub)
    if g.empty:
        st.caption("No delivery man has 10 or more orders in this period.")
        return
    g = g.merge(dm[["delivery_man_id", "delivery_man_name", "working_area"]], on="delivery_man_id", how="left")
    st.dataframe(g[["delivery_man_id", "delivery_man_name", "working_area", "in_group", "all_orders", "share"]], hide_index=True, width="stretch",
                 height=table_height(len(g)), column_config={
                     "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name", "working_area": "Working area",
                     "in_group": "In this group" if spec["kind"] == "count" else "Orders counted", "all_orders": "All orders",
                     "share": st.column_config.ProgressColumn("Share of their orders", format="%.0f%%", min_value=0, max_value=100)})


def _month_by_month(all_f: pd.DataFrame, key: str, spec: dict, month) -> None:
    """The same number for every month, with the selected month highlighted."""
    g = all_f.groupby("month").agg(n=("order_id", "size"), delivered=("outcome", lambda s: (s == "Delivered").sum()),
                                   returned=("outcome", lambda s: (s == "Returned").sum()), breaches=("sla_breached", "sum"),
                                   aging=("aging_hours", "mean")).sort_index()
    vals = {"orders": g["n"], "success": g["delivered"] / g["n"], "returnrate": g["returned"] / g["n"], "sla": g["breaches"] / g["n"], "aging": g["aging"]}[key]
    texts = {"orders": [f"{int(v):,}" for v in vals], "aging": [f"{v:.1f} h" for v in vals]}.get(key, [f"{v:.1%}" for v in vals])
    colors = [ACCENT if t == month else "#4a4a4a" for t in vals.index]
    card_title("Month by month", "The selected month is highlighted. Same filters as above.")
    fig = go.Figure(go.Bar(x=[f"{t:%b %Y}" for t in vals.index], y=vals.values, marker_color=colors, text=texts, textposition="outside",
                           textfont=dict(color=INK, size=12), cliponaxis=False, hovertemplate="%{x}: %{text}<extra></extra>"))
    style_fig(fig, 260, legend=False)
    fig.update_yaxes(showgrid=True, rangemode="tozero", tickformat=".0%" if key in ("success", "returnrate", "sla") else None)
    show(fig)


# --------------------------------------------------------------------------------- the body --
def engine_body(key: str, f: pd.DataFrame, dm: pd.DataFrame, by: str = "delivery_city", month=None, all_f: pd.DataFrame | None = None) -> None:
    """Everything about one KPI that is made from a group of orders. f is already filtered (and scoped to a month or city)."""
    from core import summarize
    spec = SPECS[key]
    cfg = get_settings()
    s = summarize(f)
    kpi_grid(_minis(key, f, s, spec, cfg, by))

    if month is not None and all_f is not None:
        with st.container(border=True):
            _month_by_month(all_f, key, spec, month)

    left, right = st.columns([1.35, 1])
    with left, st.container(border=True):
        title_holder = st.container()
        sub = _trend(f, key, spec)
        title_holder.markdown(f"<div class='cb-h'>{escape(sub[0])}</div><div class='cb-hs'>{escape(sub[1])}</div>", unsafe_allow_html=True)
    with right, st.container(border=True):
        ttl = st.container()
        info = _by_city(f, key, spec, by)
        ttl.markdown(f"<div class='cb-h'>{escape(info[0])}</div><div class='cb-hs'>{escape(info[1])}</div>", unsafe_allow_html=True)

    left, right = st.columns([1, 1.5])
    with left, st.container(border=True):
        _breakdown(f, key, spec, cfg)
    with right, st.container(border=True):
        had_extra = _extra(f, key, spec)
        if not had_extra:
            _riders(f, dm, key, spec)
    if had_extra:
        with st.container(border=True):
            _riders(f, dm, key, spec)

    sub_df = f[spec.get("table_mask", spec["mask"])(f)] if key not in ("orders", "aging") else f
    _orders_card(sub_df, spec["table"], f"{len(sub_df):,} orders. Slowest first. Tick a row to open the full story of that order.", f"kpi {key} {by}")
