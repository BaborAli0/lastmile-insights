import plotly.graph_objects as go
import streamlit as st

from kpi_detail import kpi_row
from core import (APP_NAME, csv_button, CRITICAL, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, card_title, empty_note, filter_bar, kpi_card,
                  kpi_grid, load_data, page_header, pct, show, style_fig)

data = load_data()
o = data["orders"]

page_header(
    f"{APP_NAME} · Exceptions",
    "Holds & City Changes",
    "Orders that went on hold in <code>order_logs</code>: <b>Customer Unreachable</b> holds and <b>City Change</b> "
    "holds (delivery city changed mid-route). No order has both. Shows how these exceptions affect returns and SLA.",
)
f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()

GROUPS = ["No hold", "Customer unreachable hold", "City change hold"]
g = f.groupby("exception_group").agg(
    orders=("order_id", "size"),
    returned=("outcome", lambda s: (s == "Returned").sum()),
    breach=("sla_breached", "mean"),
    aging=("aging_hours", "mean"),
).reindex(GROUPS).fillna(0)
g["return_rate"] = (g["returned"] / g["orders"].where(g["orders"] > 0)).fillna(0)

cc = f[f["city_change"]]
un = f[f["unreachable_hold"]]
base = f[f["exception_group"] == "No hold"]
kpi_row(page="exceptions", min_h=112, items=[
    ("cc_orders", kpi_card("City change orders", f"{len(cc):,}", f"{pct(len(cc) / len(f))} of orders · {int((cc['outcome'] == 'Returned').sum())} returned",
             dot=CRITICAL, help="Orders whose delivery city was changed after booking (found in the order logs).")),
    ("cc_return", kpi_card("City change return rate", pct(g.loc["City change hold", "return_rate"]),
             f"vs {pct(g.loc['No hold', 'return_rate'])} for orders with no hold",
             help="Returned ÷ orders for the city-change group, compared with orders that had no hold.")),
    ("un_orders", kpi_card("Customer unreachable holds", f"{len(un):,}", f"{pct(len(un) / len(f))} of orders",
             help="Orders that were put on hold because the customer could not be reached (from the order logs).")),
    ("un_return", kpi_card("Unreachable-hold return rate", pct(g.loc["Customer unreachable hold", "return_rate"]),
             f"{g.loc['Customer unreachable hold', 'return_rate'] / max(g.loc['No hold', 'return_rate'], 1e-9):.1f}× the no-hold rate",
             help="Returned ÷ orders for the unreachable-hold group. The note shows how many times higher it is than orders with no hold.")),
])

c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Outcome mix by hold type", "100% bars; label = orders in the group.")
    mix = (f.groupby(["exception_group", "outcome"]).size().unstack(fill_value=0)
           .reindex(index=GROUPS[::-1], columns=OUTCOME_ORDER, fill_value=0))
    share = mix.div(mix.sum(axis=1).where(mix.sum(axis=1) > 0), axis=0).fillna(0)
    fig = go.Figure()
    for k in OUTCOME_ORDER:
        fig.add_bar(y=share.index, x=share[k], name=k, orientation="h", marker_color=OUTCOME_COLORS[k],
                    marker_line=dict(color="#191919", width=2), customdata=mix[k],
                    text=[pct(v, 0) if v >= .08 else "" for v in share[k]], textposition="inside",
                    insidetextanchor="start", textfont=dict(color="#ffffff", size=11),
                    hovertemplate="%{y}<br>" + k + " %{x:.1%} (%{customdata})<extra></extra>")
    fig.add_scatter(x=[1.02] * len(mix), y=mix.index, mode="text", text=[str(v) for v in mix.sum(axis=1)],
                    textposition="middle right", textfont=dict(color=INK2, size=11), showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack", bargap=0.45)
    style_fig(fig, 280)
    fig.update_layout(barcornerradius=0, margin=dict(r=40))
    fig.update_xaxes(tickformat=".0%", range=[0, 1.1], tickvals=[0, .25, .5, .75, 1])
    show(fig)

with c2, st.container(border=True):
    card_title("SLA breach rate and average aging by hold type", "Holds add time on the road.")
    gg = g.loc[GROUPS]
    rows = ""
    for name, r in gg.iterrows():
        w = r["breach"] * 100
        rows += (f"<div class='cb-row'><span class='n'>{name}</span><span class='v'>{r['breach']:.1%}"
                 f"<small>{int(r['orders'])} orders · avg aging {r['aging']:.1f} h</small></span></div>"
                 f"<div class='cb-meter' style='background:#4a1d1d'><span style='width:{w:.1f}%;background:{CRITICAL}'></span></div>")
    st.markdown(rows, unsafe_allow_html=True)
    nh, uh, ch = (g.loc[k] for k in GROUPS)
    st.markdown(
        f"<div class='cb-hs' style='margin-top:16px;color:{INK}'><b>Reading</b></div>"
        f"<ul class='cb-hs' style='margin-top:-4px;padding-left:18px'>"
        f"<li>Customer-unreachable holds return {pct(uh['return_rate'])} of orders, "
        f"{pct(uh['return_rate'] - nh['return_rate'])} points above orders with no hold.</li>"
        f"<li>City changes barely move the return rate ({pct(ch['return_rate'])}) but "
        f"{pct(ch['breach'])} of them miss the SLA, against {pct(nh['breach'])} with no hold.</li>"
        f"<li>Both hold types add about {((uh['aging'] + ch['aging']) / 2 - nh['aging']):.0f} hours of aging on average.</li></ul>",
        unsafe_allow_html=True)

c1, c2 = st.columns([1, 1])
with c1, st.container(border=True):
    card_title("City change reasons and final outcome", "Orders per reason, stacked by final status.")
    if len(cc):
        r = (cc.groupby(["change_reason", "outcome"]).size().unstack(fill_value=0)
             .reindex(columns=OUTCOME_ORDER, fill_value=0))
        r = r.loc[r.sum(axis=1).sort_values().index]
        fig = go.Figure()
        for k in OUTCOME_ORDER:
            fig.add_bar(y=r.index, x=r[k], name=k, orientation="h", marker_color=OUTCOME_COLORS[k],
                        marker_line=dict(color="#191919", width=2),
                        hovertemplate="%{y}<br>" + k + " %{x}<extra></extra>")
        tot = r.sum(axis=1)
        fig.add_scatter(x=tot + tot.max() * 0.02, y=r.index, mode="text", text=[str(v) for v in tot],
                        textposition="middle right", textfont=dict(color=INK, size=11), showlegend=False, hoverinfo="skip")
        fig.update_layout(barmode="stack", bargap=0.4)
        style_fig(fig, 300)
        fig.update_layout(barcornerradius=0, margin=dict(r=30))
        fig.update_xaxes(showgrid=True, title_text="Orders", range=[0, tot.max() * 1.15])
        show(fig)
    else:
        st.caption("No City Change orders in the current filter.")

with c2, st.container(border=True):
    card_title("Return rate by city change reason", "Returned ÷ orders for each reason. Line = no-hold baseline.")
    if len(cc):
        rr = cc.groupby("change_reason").agg(n=("order_id", "size"),
                                             rr=("outcome", lambda s: (s == "Returned").mean())).sort_values("rr")
        fig = go.Figure(go.Bar(x=rr["rr"], y=rr.index, orientation="h", marker_color=OUTCOME_COLORS["Returned"],
                               text=[pct(v) for v in rr["rr"]], textposition="outside", cliponaxis=False,
                               textfont=dict(color=INK, size=11), customdata=rr["n"],
                               hovertemplate="%{y}<br>Return rate %{x:.1%} of %{customdata} orders<extra></extra>"))
        b = g.loc["No hold", "return_rate"]
        fig.add_vline(x=b, line=dict(color=INK2, width=1))
        fig.add_annotation(x=b, y=1.0, yref="paper", yanchor="bottom", showarrow=False,
                           text=f"No-hold {pct(b)}", font=dict(color=INK, size=11), bgcolor="#191919")
        style_fig(fig, 300, legend=False)
        fig.update_layout(margin=dict(t=26, r=40), bargap=0.4)
        fig.update_xaxes(tickformat=".0%", range=[0, max(0.5, rr["rr"].max() * 1.2)], showgrid=True)
        show(fig)

with st.container(border=True):
    card_title("City change orders", "One row per order with a City Change log (same output as SQL Q6, plus the route).")
    t = cc[["order_id", "change_reason", "change_from", "change_to", "pickup_city", "outcome", "aging_hours",
            "sla_hours", "sla_breached"]].sort_values("order_id").copy()
    t["sla_breached"] = t["sla_breached"].map({True: "Yes", False: "No"})
    st.dataframe(t, hide_index=True, width="stretch", height=360, column_config={
        "order_id": st.column_config.NumberColumn("Order ID", format="%d"), "change_reason": "City change reason",
        "change_from": "Changed from", "change_to": "Changed to (final delivery city)", "pickup_city": "Pickup city",
        "outcome": "Final status", "aging_hours": st.column_config.NumberColumn("Aging (h)", format="%.2f"),
        "sla_hours": st.column_config.NumberColumn("SLA (h)", format="%d"), "sla_breached": "SLA breached"})
    csv_button("Download city change orders (CSV)", t, "city_change_orders")
