import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from global_search import search_box
from kpi_detail import kpi_row

from core import (APP_NAME, _init, _persist, alert_banner, delta_text, get_settings, insights, previous_period, render_insights, route_labels, CRITICAL, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, SLA_COLOR, WITHIN_COLOR, AXIS,
                  card_title, empty_note, filter_bar, kpi_card, kpi_grid, load_data, meter_row, page_header,
                  pct, segmented_bar, severity_color, show, style_fig, summarize)

data = load_data()
o = data["orders"]
cfg = get_settings()

page_header(
    f"{APP_NAME} · Operations",
    "Delivery Operations Overview",
    "Final outcomes, SLA compliance and daily trends for closed consignments. Orders are dated by their "
    "closure date (<code>order_delivery_date</code>) — the day the final outcome happened. "
    f"SLA: {cfg['sla_same']} h when pickup city = delivery city, {cfg['sla_out']} h otherwise (change this under Data &amp; settings); "
    "aging runs from pickup to closure.",
)
if search_box(data):   # a search is active: its results replace the dashboard until the search is cleared
    st.stop()

f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()
s = summarize(f)

alert_banner(f)

# ---------------------------------------------- compare with the previous period --
_init("ov_cmp", False)
st.toggle("Compare with the previous period", key="ov_cmp", on_change=_persist, args=("ov_cmp",),
          help="Shows how every number changed against an equally long period right before the dates you picked "
               "(other filters stay the same).")
ps = None
if st.session_state["ov_cmp"]:
    prev_f, (p0, p1) = previous_period()
    if prev_f is None:
        st.caption(f"No orders between {p0:%d %b %Y} and {p1:%d %b %Y}, so there is nothing to compare with. "
                   "Pick a later start date or a shorter range.")
    else:
        ps = summarize(prev_f)
        st.caption(f"Compared with {p0:%d %b %Y} – {p1:%d %b %Y} ({len(prev_f):,} orders). "
                   "Green = better, red = worse.")


def vs(key: str, kind: str, good_up) -> str:
    """Change against the previous period, as a line under the card note (empty when the toggle is off)."""
    return "" if ps is None else "<br>" + delta_text(s[key], ps[key], kind, good_up, "vs previous period")


# ------------------------------------------------------------------ KPIs --
kpi_row(page="overview", min_h=124, items=[
    ("orders", kpi_card("Total orders", f"{s['n']:,}", f"Avg aging {s['avg_aging']:.1f} h · median {s['median_aging']:.1f} h" + vs("n", "pct", None),
             hero=True, help="Closed orders (delivered, returned or lost) in the current filter. Click for details.")),
    ("success", kpi_card("Delivery success rate", pct(s["success"]), "Delivered ÷ all closed orders" + vs("success", "pp", True),
             help="Delivered orders divided by all closed orders (delivered + returned + lost). Click for details.",
             meter=s["success"], meter_color=OUTCOME_COLORS["Delivered"], track="#0e3d7e")),
    ("sla", kpi_card("SLA breach rate", pct(s["breach_rate"]), f"{s['breaches']:,} orders over their SLA" + vs("breach_rate", "pp", False),
             help="Share of orders whose pickup-to-closure time was longer than their SLA. Click for details.",
             meter=s["breach_rate"], meter_color=severity_color(s["breach_rate"], .15, .30),
             track="#4a1d1d" if s["breach_rate"] >= .30 else "#4a3a12")),
    ("dailyret", kpi_card("Daily avg return ratio", pct(s["daily_return"]), f"Mean of daily returns ÷ closed · overall {pct(s['return_rate'])}" + vs("daily_return", "pp", False),
             help="For each day: returned orders divided by orders closed that day. This is the average of those daily ratios. Click for details.")),
])
kpi_row(page="overview", min_h=104, items=[
    ("delivered", kpi_card("Delivered orders", f"{s['delivered']:,}", "order_status = Delivery" + vs("delivered", "pct", None),
             dot=OUTCOME_COLORS["Delivered"], help="Orders whose final status is Delivery. Click for details.")),
    ("returned", kpi_card("Returned orders", f"{s['returned']:,}", f"{pct(s['return_rate'])} of orders" + vs("returned", "pct", False),
             dot=OUTCOME_COLORS["Returned"], help="Orders that went back to the sender (order_status = Return). Click for details.")),
    ("lost", kpi_card("Lost orders", f"{s['lost']:,}", f"{pct(s['lost_rate'])} of orders" + vs("lost", "pct", False),
             dot=OUTCOME_COLORS["Lost"], help="Orders marked Lost. Click for details.")),
    ("breaches", kpi_card("SLA breach count", f"{s['breaches']:,}", f"Aging > {cfg['sla_same']} h same city / {cfg['sla_out']} h outside city" + vs("breaches", "pct", False),
             dot=CRITICAL, help="Number of orders that took longer than their SLA (hours are set under Data & settings). Click for details.")),
])

render_insights(insights(f, data["delivery_men"]))

# ------------------------------------------------- outcome mix + SLA meters --
c1, c2 = st.columns([1.35, 1])
with c1, st.container(border=True):
    card_title("Final status mix", "Share of orders by final outcome in the current filter.")
    st.markdown(segmented_bar([(k, int((f["outcome"] == k).sum()), OUTCOME_COLORS[k]) for k in OUTCOME_ORDER]),
                unsafe_allow_html=True)
    by_out = f.groupby("outcome").agg(orders=("order_id", "size"), breached=("sla_breached", "mean"),
                                      aging=("aging_hours", "mean")).reindex(OUTCOME_ORDER).dropna()
    rows = "".join(
        f"<tr><td><span class='k' style='display:inline-block;width:10px;height:10px;border-radius:2px;"
        f"background:{OUTCOME_COLORS[k]};margin-right:8px'></span>{k}</td><td>{int(r.orders):,}</td>"
        f"<td>{r.aging:.1f} h</td><td>{r.breached:.1%}</td></tr>"
        for k, r in by_out.iterrows())
    st.markdown(
        f"<table style='width:100%;margin-top:14px;font-size:13px;color:{INK};border-collapse:collapse'>"
        f"<tr style='color:{INK2};text-align:left'><th style='font-weight:500'>Outcome</th><th style='font-weight:500'>Orders</th>"
        f"<th style='font-weight:500'>Avg aging</th><th style='font-weight:500'>SLA breached</th></tr>{rows}</table>",
        unsafe_allow_html=True)
with c2, st.container(border=True):
    card_title("SLA breaches by route type", "A breach is aging above the SLA. Lower is better.")
    html = ""
    for rt in route_labels(cfg):
        sub = f[f["route_type"] == rt]
        if len(sub):
            r = sub["sla_breached"].mean()
            html += meter_row(rt, r, f"{int(sub['sla_breached'].sum())} of {len(sub)}", severity_color(r, .15, .30))
    html += meter_row("All orders", s["breach_rate"], f"{s['breaches']} of {s['n']}", severity_color(s["breach_rate"], .15, .30))
    st.markdown(html + f"<div class='cb-hs' style='margin-top:10px'>Bar colour = severity: blue under 15%, "
                f"amber 15–30%, red 30%+.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------- daily trends --
daily = (f.groupby(["closure_day", "outcome"]).size().unstack(fill_value=0)
         .reindex(columns=OUTCOME_ORDER, fill_value=0))
full_idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
daily = daily.reindex(full_idx, fill_value=0)
daily.index.name = "day"

c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Daily closed orders by outcome", "Orders closed per day, stacked by final status.")
    fig = go.Figure()
    for k in OUTCOME_ORDER:
        fig.add_bar(x=daily.index, y=daily[k], name=k, marker_color=OUTCOME_COLORS[k],
                    marker_line=dict(color="#191919", width=1),
                    hovertemplate="%{x|%d %b %Y}<br>" + k + ": %{y}<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.2)
    style_fig(fig, 300)
    fig.update_yaxes(title_text="Orders", showgrid=True)
    show(fig)

with c2, st.container(border=True):
    tot = daily.sum(axis=1)
    ratio = (daily["Returned"] / tot).where(tot > 0)
    mean_ratio = ratio.mean()
    card_title("Daily return ratio", f"Returned ÷ orders closed that day. Mean across days = {pct(mean_ratio)} "
               f"(days with no closures skipped). The last days have very few closures, so they swing to 0% or 100%.")
    fig = go.Figure()
    fig.add_scatter(x=ratio.index, y=ratio, mode="lines", name="Return ratio",
                    line=dict(color=OUTCOME_COLORS["Returned"], width=2), connectgaps=False,
                    customdata=tot, hovertemplate="%{x|%d %b %Y}<br>Return ratio %{y:.1%}<br>Closed %{customdata}<extra></extra>")
    fig.add_hline(y=mean_ratio, line=dict(color=INK2, width=1),
                  annotation_text=f"Daily average {pct(mean_ratio)}", annotation_position="top left",
                  annotation_font=dict(color=INK, size=11), annotation_bgcolor="#191919")
    style_fig(fig, 300, legend=False)
    fig.update_yaxes(tickformat=".0%", rangemode="tozero", showgrid=True)
    show(fig)

# ------------------------------------------------- weekly rates + aging --
c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Weekly delivery success and SLA breach rate",
               "Weeks (Mon–Sun) with fewer than 10 closed orders are left out.")
    wk = f.assign(week=f["closure_day"].dt.to_period("W-SUN").dt.start_time).groupby("week").agg(
        orders=("order_id", "size"), success=("outcome", lambda x: (x == "Delivered").mean()),
        breach=("sla_breached", "mean")).query("orders >= 10")
    fig = go.Figure()
    for col, name, color in (("success", "Delivery success rate", OUTCOME_COLORS["Delivered"]),
                             ("breach", "SLA breach rate", SLA_COLOR)):
        fig.add_scatter(x=wk.index, y=wk[col], name=name, mode="lines+markers",
                        line=dict(color=color, width=2), marker=dict(size=8, line=dict(color="#191919", width=2)),
                        customdata=wk["orders"],
                        hovertemplate="Week of %{x|%d %b}<br>" + name + " %{y:.1%}<br>Orders %{customdata}<extra></extra>")
        if len(wk):
            fig.add_annotation(x=wk.index[-1], y=wk[col].iloc[-1], text=pct(wk[col].iloc[-1]), showarrow=False,
                               xanchor="left", xshift=8, font=dict(color=INK, size=11))
    style_fig(fig, 300)
    fig.update_yaxes(tickformat=".0%", range=[0, 1.02], showgrid=True)
    fig.update_xaxes(tickformat="%d %b")
    show(fig)

with c2, st.container(border=True):
    card_title("Order aging vs SLA", "Pickup-to-closure hours in 4-hour bins; red bins are over the SLA line.")
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.06,
                        subplot_titles=route_labels(cfg))
    for i, (rt, sla) in enumerate(zip(route_labels(cfg), (cfg["sla_same"], cfg["sla_out"])), start=1):
        sub = f[f["route_type"] == rt]
        for breached, name, color in ((False, "Within SLA", WITHIN_COLOR), (True, "Breached", CRITICAL)):
            part = sub[sub["sla_breached"] == breached]
            fig.add_histogram(x=part["aging_hours"], xbins=dict(start=0, end=104, size=4), name=name,
                              marker_color=color, showlegend=(i == 1), legendgroup=name,
                              hovertemplate=name + "<br>%{x} h<br>%{y} orders<extra></extra>", row=1, col=i)
        fig.add_vline(x=sla, line=dict(color=INK, width=1), row=1, col=i)
    fig.update_layout(barmode="stack", bargap=0.08)
    style_fig(fig, 300)
    fig.update_layout(barcornerradius=2, margin=dict(t=64), legend=dict(y=1.16))
    fig.update_annotations(font=dict(color=INK, size=12))
    fig.update_xaxes(title_text="Aging (hours)", range=[0, 104], dtick=24)
    fig.update_yaxes(showgrid=True)
    fig.update_yaxes(title_text="Orders", row=1, col=1)
    show(fig)

# ------------------------------------------------------------------ export --
with st.container(border=True):
    card_title("Export", "Download the orders behind these charts. Respects the filters above.")
    want = ["order_id", "order_status", "outcome", "pickup_city", "delivery_city", "route_type",
            "order_pickup_date", "order_delivery_date", "aging_hours", "sla_hours", "sla_breached",
            "exception_group", "delivery_man_id", "delivery_man_name", "customer_id"]
    cols = [c for c in want if c in f.columns]
    st.download_button(
        f"Download {len(f):,} orders (CSV)",
        f[cols].sort_values("order_id").to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{APP_NAME.lower().replace(' ', '_')}_orders_{f['closure_day'].min():%Y%m%d}_{f['closure_day'].max():%Y%m%d}.csv",
        mime="text/csv",
    )
