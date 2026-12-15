"""Smart search for the homepage.

Type a city, delivery man, customer, order ID or a topic (for example "SLA breaches"), press Enter, and everything
the dashboard knows about it appears right on the homepage: KPIs, charts, related people and orders, and shortcuts to
the detailed pages.
"""
from __future__ import annotations

import re
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import (ACCENT, CRITICAL, GOOD, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, SLA_COLOR, WARNING, WITHIN_COLOR, apply_sla,
                  card_title, csv_button, delta_text, get_settings, kpi_card, kpi_grid, meter_row, open_order,
                  orders_table_open, pct, rider_table, segmented_bar, severity_color, show, style_fig, summarize,
                  table_height)

# ---------------------------------------------------------------------------- topics --
TOPICS = {
    "SLA breaches": dict(desc="Orders that took longer than their SLA (hours are set under Data & settings).",
                         page="views/cities.py", page_label="Open City performance"),
    "Returned orders": dict(desc="Parcels that went back to the sender.",
                            page="views/delivery_men.py", page_label="Open Delivery men"),
    "Lost orders": dict(desc="Parcels marked as lost.", page="views/delivery_men.py", page_label="Open Delivery men"),
    "City changes": dict(desc="Orders whose delivery city was changed after booking (from the order logs).",
                         page="views/exceptions.py", page_label="Open Holds & city changes"),
    "Customer unreachable holds": dict(desc="Orders put on hold because the customer could not be reached.",
                                       page="views/exceptions.py", page_label="Open Holds & city changes"),
    "Watch-list riders": dict(desc="Delivery men who joined a while ago but still have a high return ratio.",
                              page="views/delivery_men.py", page_label="Open Delivery men"),
}


def _topic_mask(topic: str, df: pd.DataFrame) -> pd.Series:
    return {
        "SLA breaches": df["sla_breached"].fillna(False).astype(bool),
        "Returned orders": df["outcome"] == "Returned",
        "Lost orders": df["outcome"] == "Lost",
        "City changes": df["city_change"].astype(bool),
        "Customer unreachable holds": df["unreachable_hold"].astype(bool),
    }[topic]


def _py(x):
    return x.item() if hasattr(x, "item") else x


def _key(label: str) -> str:
    return re.sub(r"\W+", "_", label).strip("_").lower()[:40]


# ----------------------------------------------------------------------------- index --
def build_index(o: pd.DataFrame, dm: pd.DataFrame, cust: pd.DataFrame) -> dict[str, tuple[str, object]]:
    """label -> (kind, key). The label starts with the kind, so typing "city" or "rider" lists them all."""
    idx: dict[str, tuple[str, object]] = {}
    for t in TOPICS:
        idx[f"Topic · {t}"] = ("topic", t)
    for c in sorted(set(o["delivery_city"].dropna()) | set(o["pickup_city"].dropna())):
        idx[f"City · {c}"] = ("city", c)
    for _, r in dm.sort_values("delivery_man_name").iterrows():
        idx[f"Delivery man · {r['delivery_man_name']} (ID {_py(r['delivery_man_id'])})"] = ("rider", _py(r["delivery_man_id"]))
    names = dict(zip(cust["customer_id"], cust["customer_name"]))
    for cid in sorted(set(cust["customer_id"]) | set(o["customer_id"].dropna())):
        nm = names.get(cid)
        label = f"Customer · {nm} (ID {_py(cid)})" if isinstance(nm, str) and nm and nm != "nan" else f"Customer · ID {_py(cid)}"
        idx[label] = ("customer", _py(cid))
    for oid in sorted(o["order_id"]):
        idx[f"Order · {_py(oid)}"] = ("order", _py(oid))
    return idx


# ------------------------------------------------------------------------------ style --
def _css() -> str:
    return f"""
<style>
.cb-who {{ display: flex; align-items: center; gap: 16px; flex-wrap: wrap; background: #191919; border: 1px solid #303030;
  border-radius: 14px; padding: 16px 20px; margin: 4px 0 14px; animation: cb-up .45s var(--ease) backwards; }}
.cb-who .chip {{ background: rgba(242,166,0,.16); color: {ACCENT}; border: 1px solid rgba(242,166,0,.5); border-radius: 999px;
  padding: 4px 12px; font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; white-space: nowrap; }}
.cb-who .chip.bad {{ background: rgba(220,60,61,.16); color: {CRITICAL}; border-color: rgba(220,60,61,.55); }}
.cb-who .chip.ok {{ background: rgba(10,172,35,.14); color: {GOOD}; border-color: rgba(10,172,35,.5); }}
.cb-who .t {{ font-size: 24px; font-weight: 700; color: {INK}; line-height: 1.2; }}
.cb-who .s {{ font-size: 13px; color: {INK2}; margin-top: 2px; }}
</style>
"""


def _banner(kind: str, title: str, sub: str, extra: tuple[str, str] | None = None) -> None:
    chip2 = f"<span class='chip {extra[1]}'>{escape(extra[0])}</span>" if extra else ""
    st.markdown(f"<div class='cb-who'><span class='chip'>{escape(kind)}</span><div style='flex:1;min-width:220px'>"
                f"<div class='t'>{escape(title)}</div><div class='s'>{sub}</div></div>{chip2}</div>", unsafe_allow_html=True)


def _go(label: str, page: str, state: dict | None = None, key: str = "") -> None:
    if st.button(label + "  →", key=f"gs_go_{_key(label)}_{key}", width="stretch"):
        for k, v in (state or {}).items():
            st.session_state[k] = v
        st.switch_page(page)


# ---------------------------------------------------------------------------- charts --
def _trend_frame(df: pd.DataFrame) -> tuple[pd.Series, str]:
    """Daily buckets for short periods, monthly for long ones."""
    span = (df["closure_day"].max() - df["closure_day"].min()).days if len(df) else 0
    return (df["closure_day"], "day") if span <= 45 else (df["month"], "month")


def _fmt_x(ts, unit: str) -> str:
    return ts.strftime("%d %b") if unit == "day" else ts.strftime("%b %Y")


def _outcome_over_time(df: pd.DataFrame, height: int = 280) -> None:
    bucket, unit = _trend_frame(df)
    m = df.groupby([bucket.rename("b"), "outcome"]).size().unstack(fill_value=0).reindex(columns=OUTCOME_ORDER, fill_value=0)
    fig = go.Figure()
    for oc in OUTCOME_ORDER:
        fig.add_bar(x=[_fmt_x(t, unit) for t in m.index], y=m[oc], name=oc, marker_color=OUTCOME_COLORS[oc],
                    hovertemplate="%{x}: %{y} " + oc.lower() + "<extra></extra>")
    fig.update_layout(barmode="stack")
    style_fig(fig, height)
    fig.update_yaxes(title_text="Orders", showgrid=True)
    show(fig)


def _share_over_time(df: pd.DataFrame, mask: pd.Series, name: str, height: int = 280) -> None:
    bucket, unit = _trend_frame(df)
    g = df.assign(_m=mask.values).groupby(bucket.rename("b")).agg(n=("order_id", "size"), k=("_m", "sum"))
    g["share"] = g["k"] / g["n"] * 100
    fig = go.Figure(go.Scatter(x=[_fmt_x(t, unit) for t in g.index], y=g["share"], mode="lines+markers",
                               line=dict(color=SLA_COLOR, width=2.5), marker=dict(size=7), customdata=g[["k", "n"]].values,
                               hovertemplate="%{x}: %{y:.1f}% (%{customdata[0]} of %{customdata[1]} orders)<extra></extra>"))
    style_fig(fig, height, legend=False)
    fig.update_yaxes(title_text=f"% of orders · {name}", ticksuffix="%", showgrid=True, rangemode="tozero")
    show(fig)


def _hbar(labels, values, texts, color: str, height: int = 300) -> None:
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=color, text=texts, textposition="outside",
                           textfont=dict(color=INK, size=11), cliponaxis=False, hoverinfo="skip"))
    style_fig(fig, height, legend=False)
    fig.update_layout(margin=dict(l=6, r=60, t=8, b=6))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(autorange="reversed")
    show(fig)


def _share_meters(series: pd.Series, total: int, color: str = WITHIN_COLOR) -> str:
    return "".join(meter_row(str(k), v / total, f"{v:,} orders", color) for k, v in series.items())


def _rider_view(rt: pd.DataFrame, n: int = 10, key: str = "") -> pd.DataFrame:
    rv = rt.sort_values("orders", ascending=False).head(n)[
        ["delivery_man_id", "delivery_man_name", "working_area", "orders", "delivered", "success_rate", "return_ratio",
         "breach_rate", "watch"]].copy()
    for c in ("success_rate", "return_ratio", "breach_rate"):
        rv[c] = rv[c] * 100
    return rv


_RIDER_CFG = {
    "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
    "working_area": "Working area", "orders": "Orders", "delivered": "Delivered",
    "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
    "return_ratio": st.column_config.NumberColumn("Return ratio", format="%.1f%%"),
    "breach_rate": st.column_config.NumberColumn("SLA breach", format="%.1f%%"),
    "watch": st.column_config.CheckboxColumn("Watch-list"),
}


def _orders_card(df: pd.DataFrame, title: str, sub: str, label: str) -> None:
    with st.container(border=True):
        card_title(title, sub)
        orders_table_open(df, key=f"gs_orders_{_key(label)}", csv_name=f"search_{_key(label)}_orders")


# ------------------------------------------------------------------------- order story --
def render_order_story(oid, o: pd.DataFrame, logs: pd.DataFrame, dm: pd.DataFrame, cfg: dict) -> None:
    """The full story of one order: summary cards, log timeline, delivery man and customer."""
    r = o[o["order_id"] == oid].iloc[0]
    aging, sla = r["aging_hours"], r["sla_hours"]
    breached = bool(r["sla_breached"])
    dot = OUTCOME_COLORS[r["outcome"]]

    if pd.isna(aging):
        aging_card = kpi_card("Aging vs SLA", "–", f"No pickup date, so no aging. SLA is {int(sla)} h.")
    else:
        note = (f"<span style='color:{CRITICAL};font-weight:600'>▲ {aging - sla:.1f} h over</span> the {int(sla)} h SLA" if breached
                else f"<span style='color:{GOOD};font-weight:600'>Within</span> the {int(sla)} h SLA · {sla - aging:.1f} h to spare")
        aging_card = kpi_card("Aging vs SLA", f"{aging:.1f} h", note, meter=min(aging / sla, 1.0),
                              meter_color=CRITICAL if breached else "#338ced", track="#4a1d1d" if breached else "#0e3d7e")

    if r["city_change"]:
        hold = kpi_card("Hold", "City change", f"{escape(str(r['change_from']))} → {escape(str(r['change_to']))} · "
                                               f"{escape(str(r['change_reason']))}", dot=WARNING)
    elif r["unreachable_hold"]:
        hold = kpi_card("Hold", "Customer unreachable", "The customer could not be reached at least once.", dot=WARNING)
    else:
        hold = kpi_card("Hold", "No hold", "No hold was logged for this order.", dot=GOOD)

    kpi_grid([
        kpi_card(f"Order {oid}", r["outcome"], f"Closed {r['order_delivery_date']:%d %b %Y, %H:%M}", dot=dot, hero=True),
        kpi_card("Route", f"{r['pickup_city']} → {r['delivery_city']}", r["route_type"]),
        aging_card,
        hold,
    ])

    left, right = st.columns([1.3, 1])
    with left, st.container(border=True):
        card_title("Order timeline", "Every entry in the order log, in the order it was recorded.")
        lg = logs[logs["order_id"] == oid]
        tcols = [c for c in lg.columns if pd.api.types.is_datetime64_any_dtype(lg[c])]
        if lg.empty:
            st.caption("No log entries for this order.")
        else:
            items = []
            for _, row in lg.iterrows():
                text = str(row["description"])
                low = text.lower()
                color = (CRITICAL if "unreachable" in low or "lost" in low or "returned" in low
                         else WARNING if "city change" in low else GOOD if "delivered" in low else INK2)
                when = f"<small>{row[tcols[0]]:%d %b %Y, %H:%M}</small>" if tcols and pd.notna(row[tcols[0]]) else ""
                items.append(f"<li style='--c:{color}'>{escape(text)}{when}</li>")
            st.markdown(f"<ul class='cb-tl'>{''.join(items)}</ul>", unsafe_allow_html=True)
        picked = f"{r['order_pickup_date']:%d %b %Y, %H:%M}" if pd.notna(r["order_pickup_date"]) else "not recorded"
        st.markdown(f"<div class='cb-hs' style='margin-top:6px'>Picked up {picked} · closed "
                    f"{r['order_delivery_date']:%d %b %Y, %H:%M}</div>", unsafe_allow_html=True)

    with right:
        with st.container(border=True):
            card_title("Delivery man")
            man = o[o["delivery_man_id"] == r["delivery_man_id"]]
            info = dm[dm["delivery_man_id"] == r["delivery_man_id"]]
            if info.empty:
                st.caption(f"Delivery man {r['delivery_man_id']} is not in the delivery men table.")
            else:
                i = info.iloc[0]
                ret = (man["outcome"] == "Returned").mean()
                on_watch = i["tenure_days"] > cfg["watch_days"] and ret > cfg["watch_ret"]
                rows = [("Name", f"{escape(str(i['delivery_man_name']))} (ID {r['delivery_man_id']})"),
                        ("Working area", escape(str(i["working_area"]))),
                        ("Tenure", f"{int(i['tenure_days'])} days" if pd.notna(i["tenure_days"]) else "–"),
                        ("Orders in data", f"{len(man):,}"),
                        ("Success rate", pct((man['outcome'] == 'Delivered').mean())),
                        ("Return ratio", pct(ret)),
                        ("Watch-list", "Yes" if on_watch else "No")]
                st.markdown("".join(f"<div class='cb-row'><span class='n'>{a}</span><span class='v'>{b}</span></div>"
                                    for a, b in rows), unsafe_allow_html=True)
        with st.container(border=True):
            card_title("Customer")
            if pd.isna(r["customer_name"]):
                st.caption(f"Customer {r['customer_id']} is not in the customers table.")
            else:
                mine = o[o["customer_id"] == r["customer_id"]]
                city = r["registered_city"]
                rows = [("Name", f"{escape(str(r['customer_name']))} (ID {r['customer_id']})"),
                        ("Registered city", escape(str(city)) + (" · differs from delivery city" if city != r["delivery_city"] else "")),
                        ("Orders in data", f"{len(mine):,}")]
                st.markdown("".join(f"<div class='cb-row'><span class='n'>{a}</span><span class='v'>{b}</span></div>"
                                    for a, b in rows), unsafe_allow_html=True)
                other = mine[mine["order_id"] != oid][["order_id", "outcome", "pickup_city", "delivery_city", "order_delivery_date"]]
                if len(other):
                    st.markdown("<div class='cb-hs' style='margin-top:10px'>Other orders from this customer</div>", unsafe_allow_html=True)
                    st.dataframe(other.sort_values("order_delivery_date"), hide_index=True, width="stretch",
                                 height=min(35 * (len(other) + 1) + 3, 220), column_config={
                                     "order_id": st.column_config.NumberColumn("Order ID", format="%d"),
                                     "outcome": "Status", "pickup_city": "Pickup", "delivery_city": "Delivery",
                                     "order_delivery_date": st.column_config.DatetimeColumn("Closed", format="DD MMM YYYY")})


# --------------------------------------------------------------------------- profiles --
def _city_profile(c: str, scope: pd.DataFrame, dm: pd.DataFrame) -> None:
    d, p = scope[scope["delivery_city"] == c], scope[scope["pickup_city"] == c]
    based = dm[dm["working_area"] == c]
    net, s = summarize(scope), summarize(d)
    chg_in, chg_out = int((scope["change_to"] == c).sum()), int((scope["change_from"] == c).sum())
    _banner("City", c, f"{len(d):,} orders delivered here · {len(p):,} picked up here · {len(based)} delivery men based here")
    if d.empty:
        st.info(f"No parcels were delivered to {c} in this period" + (f", but {len(p):,} were picked up here." if len(p) else "."))
        return
    kpi_grid([
        kpi_card("Orders delivered here", f"{s['n']:,}", f"{pct(s['n'] / net['n'])} of network volume", hero=True,
                 help="Closed orders whose delivery city is this city."),
        kpi_card("Delivery success", pct(s["success"]), delta_text(s["success"], net["success"], "pp", True, "vs network"),
                 dot=OUTCOME_COLORS["Delivered"], help="Delivered ÷ closed orders for this city."),
        kpi_card("SLA breach rate", pct(s["breach_rate"]), delta_text(s["breach_rate"], net["breach_rate"], "pp", False, "vs network"),
                 dot=CRITICAL, help="Share of this city's orders that took longer than their SLA."),
        kpi_card("Average aging", f"{s['avg_aging']:.1f} h", delta_text(s["avg_aging"], net["avg_aging"], "h", False, "vs network"),
                 help="Average hours from pickup to closure."),
        kpi_card("Picked up here", f"{len(p):,}", f"{pct(1 - p['same_city'].mean()) if len(p) else '–'} leave for another city",
                 help="Orders whose pickup city is this city."),
        kpi_card("Returned or lost", f"{s['returned'] + s['lost']:,}", f"{pct(s['return_rate'] + s['lost_rate'])} of orders here",
                 dot=OUTCOME_COLORS["Returned"]),
        kpi_card("Delivery men based here", f"{len(based)}", f"{d['delivery_man_id'].nunique()} handled orders here",
                 help="Delivery men whose working area is this city."),
        kpi_card("City changes", f"{chg_in + chg_out:,}", f"{chg_in} changed to here · {chg_out} changed away",
                 dot=WARNING, help="Orders whose delivery city was changed to or from this city."),
    ])
    left, right = st.columns([1.4, 1])
    with left, st.container(border=True):
        card_title("Orders over time", f"Closed orders delivered to {c}, by outcome.")
        _outcome_over_time(d, 340)
    with right, st.container(border=True):
        card_title("Where parcels come from", "Share of this city's orders by pickup city.")
        src = d["pickup_city"].value_counts().head(6)
        st.markdown(_share_meters(src, len(d)), unsafe_allow_html=True)
        st.markdown("<div class='cb-hs' style='margin-top:12px'>Outcome mix</div>", unsafe_allow_html=True)
        st.markdown(segmented_bar([(oc, int((d["outcome"] == oc).sum()), OUTCOME_COLORS[oc]) for oc in OUTCOME_ORDER]),
                    unsafe_allow_html=True)
    with st.container(border=True):
        rt = rider_table(d, dm)
        card_title(f"Delivery men who handled orders in {c}", f"{len(rt)} delivery men. Highest volume first, top 10 shown.")
        rv = _rider_view(rt)
        st.dataframe(rv, hide_index=True, width="stretch", height=table_height(len(rv)), column_config=_RIDER_CFG)
    _orders_card(d, f"Orders delivered to {c}", "Slowest first. Tick a row to open the full story of that order.", f"city {c}")
    b = st.columns(3)
    with b[0]:
        if c in set(scope["delivery_city"]):
            _go("Open in City performance", "views/cities.py", {"dd_city": c}, key=_key(c))
    with b[1]:
        _go("Open Holds & city changes", "views/exceptions.py", key=_key(c))
    with b[2]:
        _go("Open Delivery men", "views/delivery_men.py", key=_key(c))


def _rider_profile(rid, scope: pd.DataFrame, dm: pd.DataFrame, cfg: dict) -> None:
    info = dm[dm["delivery_man_id"] == rid].iloc[0]
    d = scope[scope["delivery_man_id"] == rid]
    net = summarize(scope)
    ten = int(info["tenure_days"]) if pd.notna(info["tenure_days"]) else None
    joined = f"{info['joining_date']:%d %b %Y}" if pd.notna(info["joining_date"]) else "unknown"
    base = f"ID {_py(rid)} · working area {escape(str(info['working_area']))} · joined {joined}" + (f" · {ten} days of tenure" if ten is not None else "")
    if d.empty:
        _banner("Delivery man", str(info["delivery_man_name"]), base)
        st.info("This delivery man has no closed orders in this period.")
        return
    s = summarize(d)
    watch = bool(ten is not None and ten > cfg["watch_days"] and s["return_rate"] > cfg["watch_ret"])
    _banner("Delivery man", str(info["delivery_man_name"]), base, ("On watch-list", "bad") if watch else ("Not on watch-list", "ok"))
    kpi_grid([
        kpi_card("Orders handled", f"{s['n']:,}", f"{pct(s['n'] / net['n'])} of network volume", hero=True),
        kpi_card("Delivery success", pct(s["success"]), delta_text(s["success"], net["success"], "pp", True, "vs network"),
                 dot=OUTCOME_COLORS["Delivered"], meter=s["success"], meter_color=OUTCOME_COLORS["Delivered"], track="#0e3d7e",
                 help="Delivered ÷ orders handled."),
        kpi_card("Return ratio", pct(s["return_rate"]),
                 delta_text(s["return_rate"], net["return_rate"], "pp", False, "vs network"),
                 dot=OUTCOME_COLORS["Returned"], help="Returned ÷ orders handled."),
        kpi_card("SLA breach rate", pct(s["breach_rate"]), delta_text(s["breach_rate"], net["breach_rate"], "pp", False, "vs network"),
                 dot=CRITICAL),
        kpi_card("Lost orders", f"{s['lost']:,}", f"{pct(s['lost_rate'])} of orders handled", dot=OUTCOME_COLORS["Lost"]),
        kpi_card("Average aging", f"{s['avg_aging']:.1f} h", delta_text(s["avg_aging"], net["avg_aging"], "h", False, "vs network")),
        kpi_card("Cities served", f"{d['delivery_city'].nunique()}", f"{int((d['delivery_city'] == info['working_area']).sum()):,} orders "
                 f"in own area ({escape(str(info['working_area']))})"),
        kpi_card("City changes / holds", f"{int(d['city_change'].sum()) + int(d['unreachable_hold'].sum()):,}",
                 f"{int(d['city_change'].sum())} city changes · {int(d['unreachable_hold'].sum())} unreachable holds", dot=WARNING),
    ])
    why = (f"On the watch-list because tenure ({ten} days) is above {cfg['watch_days']} days and the return ratio "
           f"({pct(s['return_rate'])}) is above {cfg['watch_ret']:.0%}." if watch else
           f"Not on the watch-list. The rule flags delivery men with more than {cfg['watch_days']} days of tenure "
           f"and a return ratio above {cfg['watch_ret']:.0%}.")
    st.markdown(f"<div class='cb-hs' style='margin:-2px 0 12px'>{why}</div>", unsafe_allow_html=True)
    left, right = st.columns([1.4, 1])
    with left, st.container(border=True):
        card_title("Orders over time", "Closed orders handled, by outcome.")
        _outcome_over_time(d, 230)
    with right, st.container(border=True):
        card_title("Cities served", "Share of this delivery man's orders by delivery city.")
        st.markdown(_share_meters(d["delivery_city"].value_counts().head(6), len(d)), unsafe_allow_html=True)
        st.markdown("<div class='cb-hs' style='margin-top:12px'>Outcome mix</div>", unsafe_allow_html=True)
        st.markdown(segmented_bar([(oc, int((d["outcome"] == oc).sum()), OUTCOME_COLORS[oc]) for oc in OUTCOME_ORDER]),
                    unsafe_allow_html=True)
    _orders_card(d, "Orders handled", "Slowest first. Tick a row to open the full story of that order.", f"rider {rid}")
    b = st.columns(3)
    with b[0]:
        _go("Open Delivery men", "views/delivery_men.py", key=_key(str(rid)))
    with b[1]:
        if str(info["working_area"]) in set(scope["delivery_city"]):
            _go(f"Open {info['working_area']} in City performance", "views/cities.py", {"dd_city": info["working_area"]}, key=_key(str(rid)))


def _customer_profile(cid, scope: pd.DataFrame, cust: pd.DataFrame, dm: pd.DataFrame) -> None:
    row = cust[cust["customer_id"] == cid]
    d = scope[scope["customer_id"] == cid]
    name = str(row.iloc[0]["customer_name"]) if len(row) else f"Customer {_py(cid)}"
    addr = escape(str(row.iloc[0]["address"])) if len(row) else "address not recorded"
    reg = row.iloc[0]["registered_city"] if len(row) else None
    _banner("Customer", name, f"ID {_py(cid)} · {addr}")
    if d.empty:
        st.info("This customer has no closed orders in this period.")
        return
    net, s = summarize(scope), summarize(d)
    mismatch = d[d["delivery_city"] != reg] if isinstance(reg, str) else d.iloc[0:0]
    first, last = d["closure_day"].min(), d["closure_day"].max()
    kpi_grid([
        kpi_card("Orders", f"{s['n']:,}", f"First {first:%d %b %Y} · latest {last:%d %b %Y}", hero=True),
        kpi_card("Delivery success", pct(s["success"]), delta_text(s["success"], net["success"], "pp", True, "vs network"),
                 dot=OUTCOME_COLORS["Delivered"]),
        kpi_card("Returned orders", f"{s['returned']:,}", f"{pct(s['return_rate'])} of this customer's orders",
                 dot=OUTCOME_COLORS["Returned"], help="Customers with 2 or more returns appear on the Customers follow-up list."),
        kpi_card("Delivered to another city", f"{len(mismatch):,}",
                 f"Registered city is {escape(str(reg))}" if isinstance(reg, str) else "Registered city unknown", dot=WARNING,
                 help="Orders whose delivery city differs from the city in the customer's registered address."),
    ])
    left, right = st.columns(2)
    with left, st.container(border=True):
        card_title("Outcomes", "How this customer's orders ended.")
        st.markdown(segmented_bar([(oc, int((d["outcome"] == oc).sum()), OUTCOME_COLORS[oc]) for oc in OUTCOME_ORDER]),
                    unsafe_allow_html=True)
        st.markdown("<div class='cb-hs' style='margin-top:12px'>Delivered to</div>", unsafe_allow_html=True)
        st.markdown(_share_meters(d["delivery_city"].value_counts().head(5), len(d)), unsafe_allow_html=True)
    with right, st.container(border=True):
        card_title("Delivery men who handled these orders", "Most orders first.")
        rt = rider_table(d, dm)
        rv = _rider_view(rt, 6)
        st.dataframe(rv[["delivery_man_name", "working_area", "orders", "delivered", "return_ratio"]], hide_index=True, width="stretch",
                     height=table_height(len(rv)), column_config={k: v for k, v in _RIDER_CFG.items()
                                                                  if k in ("delivery_man_name", "working_area", "orders", "delivered", "return_ratio")})
    _orders_card(d, "All orders of this customer", "Slowest first. Tick a row to open the full story of that order.", f"customer {cid}")
    b = st.columns(3)
    with b[0]:
        _go("Open Customers", "views/customers.py", {"cu_sel": _py(cid)}, key=_key(str(cid)))


def _topic_profile(topic: str, scope: pd.DataFrame, dm: pd.DataFrame, cfg: dict) -> None:
    meta = TOPICS[topic]
    if topic == "Watch-list riders":
        return _watchlist_profile(scope, dm, cfg, meta)
    m = _topic_mask(topic, scope)
    g, rest = scope[m], scope[~m]
    net = summarize(scope)
    _banner("Topic", topic, escape(meta["desc"]))
    if g.empty:
        st.info(f"No orders match “{topic}” in this period.")
        return
    s = summarize(g)
    cities = scope.assign(_m=m.values).groupby("delivery_city").agg(n=("order_id", "size"), k=("_m", "sum"))
    cities["rate"] = cities["k"] / cities["n"]
    pool = cities[cities["n"] >= 10]
    worst = pool.sort_values("rate").iloc[-1:] if len(pool) else None
    riders = g.groupby("delivery_man_id").size().sort_values(ascending=False)
    top_rider = dm[dm["delivery_man_id"] == riders.index[0]]
    kpi_grid([
        kpi_card("Orders in this group", f"{len(g):,}", f"{pct(len(g) / len(scope))} of all orders", hero=True),
        kpi_card("Average aging", f"{s['avg_aging']:.1f} h", delta_text(s["avg_aging"], net["avg_aging"], "h", None, "vs all orders"),
                 help="Average hours from pickup to closure for orders in this group, compared with all orders."),
        kpi_card("Most affected city", escape(str(worst.index[0])) if worst is not None else "–",
                 f"{pct(worst.iloc[0]['rate'])} of its orders ({int(worst.iloc[0]['k'])} of {int(worst.iloc[0]['n'])}) · cities with 10+ orders"
                 if worst is not None else "Not enough volume", dot=CRITICAL,
                 help="The city where the largest share of orders falls in this group (cities with 10 or more orders)."),
        kpi_card("Most involved delivery man", escape(str(top_rider.iloc[0]["delivery_man_name"])) if len(top_rider) else f"ID {riders.index[0]}",
                 f"{int(riders.iloc[0])} orders in this group"),
    ])
    left, right = st.columns(2)
    with left, st.container(border=True):
        card_title("How these orders ended", "Outcome mix of the orders in this group.")
        st.markdown(segmented_bar([(oc, int((g["outcome"] == oc).sum()), OUTCOME_COLORS[oc]) for oc in OUTCOME_ORDER]),
                    unsafe_allow_html=True)
        st.markdown("<div class='cb-hs' style='margin-top:14px'>For comparison, all other orders</div>", unsafe_allow_html=True)
        st.markdown(segmented_bar([(oc, int((rest["outcome"] == oc).sum()), OUTCOME_COLORS[oc]) for oc in OUTCOME_ORDER]),
                    unsafe_allow_html=True)
    with right, st.container(border=True):
        card_title("Share of orders over time", f"How much of the volume was “{topic.lower()}”.")
        _share_over_time(scope, m, topic.lower(), 210)
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        card_title("By delivery city", "Share of each city's orders in this group (cities with 10+ orders, top 10).")
        top = pool.sort_values("rate", ascending=False).head(10)
        if top.empty:
            st.caption("Not enough volume per city.")
        else:
            _hbar(list(top.index), list(top["rate"] * 100), [f"{r:.0%}" for r in top["rate"]], SLA_COLOR, 60 + 34 * len(top))
    with c2, st.container(border=True):
        card_title("Delivery men with the most of these orders", "Top 10 by count.")
        tot = scope.groupby("delivery_man_id").size()
        rv = pd.DataFrame({"delivery_man_id": riders.index, "in_group": riders.values}).head(10)
        rv["of_all"] = rv["delivery_man_id"].map(tot)
        rv["share"] = rv["in_group"] / rv["of_all"] * 100
        rv = rv.merge(dm[["delivery_man_id", "delivery_man_name", "working_area"]], on="delivery_man_id", how="left")
        st.dataframe(rv[["delivery_man_id", "delivery_man_name", "working_area", "in_group", "of_all", "share"]], hide_index=True,
                     width="stretch", height=table_height(len(rv)), column_config={
                         "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
                         "working_area": "Working area", "in_group": "In group", "of_all": "All orders",
                         "share": st.column_config.ProgressColumn("Share", format="%.0f%%", min_value=0, max_value=100)})
    _orders_card(g, f"Orders in “{topic}”", "Slowest first. Tick a row to open the full story of that order.", f"topic {topic}")
    b = st.columns(3)
    with b[0]:
        _go(meta["page_label"], meta["page"], key=_key(topic))


def _watchlist_profile(scope: pd.DataFrame, dm: pd.DataFrame, cfg: dict, meta: dict) -> None:
    rt = rider_table(scope, dm)
    w = rt[rt["watch"]]
    _banner("Topic", "Watch-list riders", escape(meta["desc"]) + f" Rule: tenure over {cfg['watch_days']} days and return ratio over {cfg['watch_ret']:.0%}.")
    if w.empty:
        st.info("No delivery man is on the watch-list in this period.")
        return
    on, rest = scope[scope["delivery_man_id"].isin(w["delivery_man_id"])], scope[~scope["delivery_man_id"].isin(w["delivery_man_id"])]
    s_on, s_rest = summarize(on), summarize(rest)
    kpi_grid([
        kpi_card("Riders on the watch-list", f"{len(w)}", f"of {len(rt)} active delivery men ({pct(len(w) / len(rt))})", hero=True, dot=CRITICAL),
        kpi_card("Orders they handled", f"{len(on):,}", f"{pct(len(on) / len(scope))} of all orders"),
        kpi_card("Their return rate", pct(s_on["return_rate"]), delta_text(s_on["return_rate"], s_rest["return_rate"], "pp", False, "vs other riders"),
                 dot=OUTCOME_COLORS["Returned"]),
        kpi_card("Their SLA breach rate", pct(s_on["breach_rate"]), delta_text(s_on["breach_rate"], s_rest["breach_rate"], "pp", False, "vs other riders"),
                 dot=CRITICAL),
    ])
    left, right = st.columns([1.2, 1])
    with left, st.container(border=True):
        card_title("Return ratio of watch-list riders", f"The dashed line is the {cfg['watch_ret']:.0%} limit.")
        wt = w.sort_values("return_ratio", ascending=False).head(15)
        fig = go.Figure(go.Bar(x=[str(n) for n in wt["delivery_man_name"]], y=wt["return_ratio"] * 100, marker_color=OUTCOME_COLORS["Returned"],
                               hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
        fig.add_hline(y=cfg["watch_ret"] * 100, line_dash="dash", line_color=INK2)
        style_fig(fig, 300, legend=False)
        fig.update_yaxes(ticksuffix="%", showgrid=True)
        show(fig)
    with right, st.container(border=True):
        card_title("Where they work", "Watch-list riders by working area.")
        st.markdown(_share_meters(w["working_area"].value_counts().head(6), len(w), CRITICAL), unsafe_allow_html=True)
    with st.container(border=True):
        card_title("The watch-list", "Highest return ratio first.")
        rv = w.sort_values("return_ratio", ascending=False)[["delivery_man_id", "delivery_man_name", "working_area", "tenure_days", "orders",
                                                             "returned", "return_ratio", "breach_rate"]].copy()
        rv["return_ratio"] *= 100
        rv["breach_rate"] *= 100
        st.dataframe(rv, hide_index=True, width="stretch", height=min(table_height(len(rv)), 420), column_config={
            "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name", "working_area": "Working area",
            "tenure_days": st.column_config.NumberColumn("Tenure (days)", format="%d"), "orders": "Orders", "returned": "Returned",
            "return_ratio": st.column_config.NumberColumn("Return ratio", format="%.1f%%"),
            "breach_rate": st.column_config.NumberColumn("SLA breach", format="%.1f%%")})
        csv_button("Download the watch-list (CSV)", rv, "search_watch_list", key="gs_watch_csv")
    _go(meta["page_label"], meta["page"], key="watch")


# --------------------------------------------------------------------------- the box --
def _set(label: str) -> None:
    st.session_state["gs_pick"] = label
    st.session_state["_gs_pick"] = label


def _clear() -> None:
    st.session_state["gs_pick"] = None
    st.session_state["_gs_pick"] = None


def _remember() -> None:
    st.session_state["_gs_pick"] = st.session_state.get("gs_pick")


def search_box(data: dict[str, pd.DataFrame]) -> bool:
    """Draw the search box. Returns True when a search is active (its results are already shown below the box)."""
    o = apply_sla(data["orders"])
    dm, cust, logs = data["delivery_men"], data["customers"], data["logs"]
    cfg = get_settings()
    index = build_index(o, dm, cust)
    st.markdown(_css(), unsafe_allow_html=True)

    if "gs_pick" not in st.session_state:
        saved = st.session_state.get("_gs_pick")
        if saved in index:
            st.session_state["gs_pick"] = saved
    elif st.session_state["gs_pick"] is not None and st.session_state["gs_pick"] not in index:
        st.session_state.pop("gs_pick", None)
        st.session_state.pop("_gs_pick", None)

    with st.container(border=True):
        card_title("Smart search", "Type a city, delivery man, customer, order ID or a topic such as SLA breaches. "
                                   "Press Enter, and everything about it appears right here on the homepage.")
        c1, c2 = st.columns([5, 1])
        c1.selectbox("Search", list(index), index=None, key="gs_pick", on_change=_remember, label_visibility="collapsed",
                     placeholder="Search: Dhaka, a delivery man, a customer, an order ID, SLA breaches…")
        pick = st.session_state.get("gs_pick")
        c2.button("Clear search", on_click=_clear, disabled=pick is None, width="stretch", key="gs_clear")
        if pick is None:
            top_city = o["delivery_city"].value_counts().index[0]
            slow = o.loc[o["aging_hours"].idxmax()] if o["aging_hours"].notna().any() else None
            ex = [(f"City · {top_city}", top_city), ("Topic · SLA breaches", "SLA breaches"), ("Topic · Returned orders", "Returned orders"),
                  ("Topic · Watch-list riders", "Watch-list riders")]
            if slow is not None:
                ex.append((f"Order · {_py(slow['order_id'])}", f"Order {_py(slow['order_id'])} (slowest)"))
            ex = [(lab, txt) for lab, txt in ex if lab in index]
            st.markdown("<div class='cb-showing' style='margin:2px 0 4px'>Try one of these</div>", unsafe_allow_html=True)
            cols = st.columns(len(ex))
            for col, (lab, txt) in zip(cols, ex):
                col.button(txt, key=f"gs_ex_{_key(lab)}", on_click=_set, args=(lab,), width="stretch")

    if pick is None:
        return False

    kind, key = index[pick]
    if kind == "order":
        _banner("Order", f"Order {key}", "The full story of this order, shown from all data.")
        render_order_story(key, o, logs, dm, cfg)
        _go("Open on the Order lookup page", "views/lookup.py", {"lk_order": key}, key=str(key))
        return True

    dmax = o["closure_day"].max()
    pc1, pc2 = st.columns([1, 5])
    pc1.markdown("<div class='cb-showing' style='margin-top:8px'>Period</div>", unsafe_allow_html=True)
    choice = pc2.radio("Period", ["All data", "Last 30 days", "Last 7 days"], horizontal=True, key="gs_period", label_visibility="collapsed")
    days = {"All data": None, "Last 30 days": 30, "Last 7 days": 7}[choice]
    scope = o if days is None else o[o["closure_day"] >= dmax - pd.Timedelta(days=days - 1)]
    st.markdown(f"<div class='cb-showing' style='margin:-6px 0 6px'>Search results use all orders closed {scope['closure_day'].min():%d %b %Y} – "
                f"{scope['closure_day'].max():%d %b %Y} ({len(scope):,} orders).</div>"
                if len(scope) else "", unsafe_allow_html=True)
    if scope.empty:
        st.info("No orders in this period.")
        return True

    if kind == "city":
        _city_profile(key, scope, dm)
    elif kind == "rider":
        _rider_profile(key, scope, dm, cfg)
    elif kind == "customer":
        _customer_profile(key, scope, cust, dm)
    else:
        _topic_profile(key, scope, dm, cfg)
    return True
