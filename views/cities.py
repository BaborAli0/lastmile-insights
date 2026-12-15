import plotly.graph_objects as go
import streamlit as st

from kpi_detail import kpi_row

from core import (APP_NAME, CITY_COORDS, MAP_METRICS, csv_button, BLUE_RAMP, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, SLA_COLOR,
                  card_title, city_map, delta_text, empty_note, filter_bar, group_scorecard, kpi_card, kpi_grid, load_data,
                  orders_table_open, page_header, pct, rider_table, show, style_fig, summarize, table_height, GOOD, CRITICAL)

data = load_data()
o = data["orders"]

page_header(
    f"{APP_NAME} · City performance",
    "City-Level Performance",
    "How each <code>delivery_city</code> and <code>pickup_city</code> performs on volume, delivery success, "
    "returns and SLA. Click a bubble on the map (or pick a city) to drill into its delivery men and orders. "
    "The route matrix shows every pickup → delivery pair; the diagonal is same-city traffic.",
)
f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()
s = summarize(f)
dc = group_scorecard(f, "delivery_city")

best = dc[dc["orders"] >= 20].sort_values("success_rate", ascending=False)
worst_sla = dc[dc["orders"] >= 20].sort_values("breach_rate", ascending=False)
kpi_row(page="cities", min_h=112, items=[
    ("served", kpi_card("Delivery cities served", f"{dc['delivery_city'].nunique()}", f"{f['pickup_city'].nunique()} pickup cities",
             help="Number of different delivery_city values in the current filter.")),
    ("busiest", kpi_card("Busiest delivery city", dc.sort_values("orders").iloc[-1]["delivery_city"],
             f"{int(dc['orders'].max()):,} orders · {pct(dc['orders'].max() / s['n'])} of volume",
             help="The delivery city with the most closed orders in the current filter.")),
    ("best", kpi_card("Best success rate", best.iloc[0]["delivery_city"] if len(best) else "–",
             f"{pct(best.iloc[0]['success_rate'])} delivered (cities with 20+ orders)" if len(best) else "Not enough volume",
             help="Highest delivered ÷ orders. Only cities with 20 or more orders are compared, so tiny samples do not win.")),
    ("worst", kpi_card("Highest SLA breach rate", worst_sla.iloc[0]["delivery_city"] if len(worst_sla) else "–",
             f"{pct(worst_sla.iloc[0]['breach_rate'])} breached (cities with 20+ orders)" if len(worst_sla) else "Not enough volume",
             help="Highest share of orders that took longer than their SLA. Cities with 20 or more orders only.")),
])

# ------------------------------------------------------ map + drill-down --
def _map_click() -> None:
    """Runs before the page reruns: a clicked bubble becomes the selected city."""
    pts = (st.session_state.get("map_sel") or {}).get("selection", {}).get("points", [])
    if pts:
        cd = pts[0].get("customdata")
        if cd:
            st.session_state["dd_city"] = cd[0]


city_order = list(dc.sort_values("orders", ascending=False)["delivery_city"])
if st.session_state.get("dd_city") not in city_order:
    st.session_state.pop("dd_city", None)

mc1, mc2 = st.columns([1, 1.25])
with mc1, st.container(border=True):
    card_title("Delivery map", "Bubble size = orders, colour = the metric you choose. Click a bubble to see that city on the right.")
    metric_name = st.radio("Map metric", list(MAP_METRICS), index=1, horizontal=True, key="map_metric",
                           label_visibility="collapsed")
    unmapped = [c for c in city_order if c not in CITY_COORDS]
    st.plotly_chart(city_map(dc, metric_name, st.session_state.get("dd_city")), width="stretch", key="map_sel",
                    on_select=_map_click, selection_mode="points", config={"displayModeBar": False})
    if unmapped:
        st.caption("Not on the map (no coordinates yet): " + ", ".join(unmapped))

with mc2, st.container(border=True):
    card_title("City detail", "Pick a city here or click it on the map.")
    st.selectbox("City", city_order, index=None, key="dd_city", placeholder="Choose a delivery city",
                 label_visibility="collapsed")
    city = st.session_state.get("dd_city")
    if city is None:
        st.markdown("<div class='cb-hs' style='margin-top:12px'>Nothing selected yet. You will see this city's volume, "
                    "success and SLA compared with the whole network, then its delivery men and orders below.</div>",
                    unsafe_allow_html=True)
    else:
        sub = f[f["delivery_city"] == city]
        sc = summarize(sub)
        kpi_row(page="cities", min_h=104, items=[
            ("dd_orders", kpi_card("Orders", f"{sc['n']:,}", f"{pct(sc['n'] / s['n'])} of network volume", hero=True), {"city": city}),
            ("dd_success", kpi_card("Delivery success", pct(sc["success"]), delta_text(sc["success"], s["success"], "pp", True, "vs network"),
                     dot=OUTCOME_COLORS["Delivered"]), {"city": city}),
        ])
        kpi_row(page="cities", min_h=104, items=[
            ("dd_sla", kpi_card("SLA breach rate", pct(sc["breach_rate"]), delta_text(sc["breach_rate"], s["breach_rate"], "pp", False, "vs network"),
                     dot=CRITICAL, help="Share of this city's orders that took longer than their SLA."), {"city": city}),
            ("dd_aging", kpi_card("Average aging", f"{sc['avg_aging']:.1f} h", delta_text(sc["avg_aging"], s["avg_aging"], "h", False, "vs network")), {"city": city}),
        ])
        src = sub["pickup_city"].value_counts()
        st.markdown(f"<div class='cb-hs'>Most parcels come from <b style='color:{INK}'>{src.index[0]}</b> "
                    f"({src.iloc[0] / len(sub):.0%} of this city's orders).</div>", unsafe_allow_html=True)

if city is not None:
    sub = f[f["delivery_city"] == city]
    dm = data["delivery_men"]
    with st.container(border=True):
        rt = rider_table(sub, dm).sort_values(["orders"], ascending=False)
        card_title(f"Delivery men in {city}", f"{len(rt)} delivery men delivered or handled orders here. Highest volume first.")
        rv = rt[["delivery_man_id", "delivery_man_name", "working_area", "orders", "delivered", "success_rate",
                 "return_ratio", "breach_rate", "watch"]].copy()
        for c in ("success_rate", "return_ratio", "breach_rate"):
            rv[c] = rv[c] * 100
        st.dataframe(rv, hide_index=True, width="stretch", height=min(table_height(len(rv)), 330), column_config={
            "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
            "working_area": "Working area", "orders": "Orders here", "delivered": "Delivered",
            "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
            "return_ratio": st.column_config.NumberColumn("Return ratio", format="%.1f%%"),
            "breach_rate": st.column_config.NumberColumn("SLA breach", format="%.1f%%"),
            "watch": st.column_config.CheckboxColumn("Watch-list")})
    with st.container(border=True):
        card_title(f"Orders delivered in {city}", "Slowest first. Tick a row to open the full story of that order.")
        orders_table_open(sub, key="dd_orders", csv_name=f"orders_{city.lower()}")



def hbar(df, col, color, avg, title_fmt=".0%"):
    d = df.sort_values(col)
    fig = go.Figure(go.Bar(
        x=d[col], y=d["delivery_city"], orientation="h", marker_color=color,
        text=[pct(v) for v in d[col]], textposition="outside", textfont=dict(color=INK, size=11),
        customdata=d[["orders", "delivered", "sla_breaches"]].values, cliponaxis=False,
        hovertemplate="%{y}<br>%{x:.1%}<br>Orders %{customdata[0]} · delivered %{customdata[1]} · "
                      "breaches %{customdata[2]}<extra></extra>"))
    fig.add_vline(x=avg, line=dict(color=INK2, width=1))
    fig.add_annotation(x=avg, y=1.0, yref="paper", text=f"Network {pct(avg)}", showarrow=False,
                       yanchor="bottom", font=dict(color=INK, size=11), bgcolor="#191919")
    style_fig(fig, 380, legend=False)
    fig.update_layout(margin=dict(t=26, r=40), bargap=0.35)
    fig.update_xaxes(tickformat=title_fmt, range=[0, max(1.0, d[col].max() * 1.15)] if col == "success_rate"
                     else [0, d[col].max() * 1.25], showgrid=True)
    return fig


c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Delivery success rate by delivery city", "Delivered ÷ all orders closed in that city. Line = network rate.")
    show(hbar(dc, "success_rate", OUTCOME_COLORS["Delivered"], s["success"]))
with c2, st.container(border=True):
    card_title("SLA breach rate by delivery city", "Orders over SLA ÷ all orders for the city. Line = network rate. Lower is better.")
    show(hbar(dc, "breach_rate", SLA_COLOR, s["breach_rate"]))

# ------------------------------------------------- outcome mix per city --
c1, c2 = st.columns([1, 1.1])
with c1, st.container(border=True):
    card_title("Outcome mix by delivery city", "100% bars, sorted by order volume (label = orders).")
    mix = (f.groupby(["delivery_city", "outcome"]).size().unstack(fill_value=0)
           .reindex(columns=OUTCOME_ORDER, fill_value=0))
    mix = mix.loc[mix.sum(axis=1).sort_values().index]
    share = mix.div(mix.sum(axis=1), axis=0)
    fig = go.Figure()
    for k in OUTCOME_ORDER:
        fig.add_bar(y=share.index, x=share[k], name=k, orientation="h", marker_color=OUTCOME_COLORS[k],
                    marker_line=dict(color="#191919", width=2), customdata=mix[k],
                    hovertemplate="%{y}<br>" + k + " %{x:.1%} (%{customdata})<extra></extra>")
    totals = mix.sum(axis=1)
    fig.add_scatter(x=[1.02] * len(totals), y=totals.index, mode="text", text=[f"{t}" for t in totals],
                    textposition="middle right", textfont=dict(color=INK2, size=11), showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack", bargap=0.3)
    style_fig(fig, 420)
    fig.update_layout(barcornerradius=0, margin=dict(r=40))
    fig.update_xaxes(tickformat=".0%", range=[0, 1.1], tickvals=[0, .25, .5, .75, 1])
    show(fig)

with c2, st.container(border=True):
    metric = st.radio("Route matrix metric", ["Orders", "SLA breach rate", "Delivery success rate"],
                      horizontal=True, key="matrix_metric", label_visibility="collapsed")
    card_title(f"Pickup city → delivery city · {metric.lower()}",
               "Rows = pickup city, columns = delivery city. Empty cell = no orders on that route.")
    agg = {"Orders": ("order_id", "size"), "SLA breach rate": ("sla_breached", "mean"),
           "Delivery success rate": ("outcome", lambda x: (x == "Delivered").mean())}[metric]
    m = f.groupby(["pickup_city", "delivery_city"]).agg(v=agg, n=("order_id", "size")).reset_index()
    z = m.pivot(index="pickup_city", columns="delivery_city", values="v")
    n = m.pivot(index="pickup_city", columns="delivery_city", values="n").reindex_like(z)
    z = z.sort_index(ascending=False)
    n = n.loc[z.index]
    is_rate = metric != "Orders"
    text = z.map(lambda v: "" if v != v else (f"{v*100:.0f}" if is_rate else f"{int(v)}"))
    fig = go.Figure(go.Heatmap(
        z=z.values, x=z.columns, y=z.index, text=text.values, texttemplate="%{text}",
        textfont=dict(size=10), customdata=n.values, xgap=2, ygap=2,
        colorscale=[[i / (len(BLUE_RAMP) - 2), c] for i, c in enumerate(BLUE_RAMP[1:])],
        zmin=0, zmax=1 if is_rate else None,
        colorbar=dict(thickness=10, outlinewidth=0, tickfont=dict(color=INK2), tickformat=".0%" if is_rate else "d"),
        hovertemplate="%{y} → %{x}<br>" + metric + (" %{z:.1%}" if is_rate else " %{z}") +
                      "<br>Orders %{customdata}<extra></extra>"))
    style_fig(fig, 420, legend=False)
    fig.update_xaxes(side="bottom", tickangle=-40, title_text="Delivery city")
    fig.update_yaxes(title_text="Pickup city")
    show(fig)

# ------------------------------------------------------------ scorecards --
with st.container(border=True):
    card_title("Delivery city scorecard", "All metrics respect the filters above. Click a column header to sort.")
    tbl = dc[["delivery_city", "orders", "delivered", "success_rate", "returned", "return_rate", "lost",
              "sla_breaches", "breach_rate", "avg_aging", "same_city"]].sort_values("orders", ascending=False)
    for c in ("success_rate", "return_rate", "breach_rate", "same_city"):
        tbl[c] = tbl[c] * 100
    st.dataframe(
        tbl, hide_index=True, width="stretch", height=table_height(len(tbl)),
        column_config={
            "delivery_city": "Delivery city", "orders": "Orders", "delivered": "Delivered",
            "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
            "returned": "Returned",
            "return_rate": st.column_config.NumberColumn("Return rate", format="%.1f%%"),
            "lost": "Lost", "sla_breaches": "SLA breaches",
            "breach_rate": st.column_config.ProgressColumn("SLA breach rate", format="%.1f%%", min_value=0, max_value=100),
            "avg_aging": st.column_config.NumberColumn("Avg aging (h)", format="%.1f"),
            "same_city": st.column_config.NumberColumn("Same-city share", format="%.0f%%"),
        })
    csv_button("Download delivery city scorecard (CSV)", tbl, "delivery_city_scorecard")

with st.container(border=True):
    card_title("Pickup city scorecard", "Same metrics grouped by where the parcel was picked up.")
    pc = group_scorecard(f, "pickup_city").sort_values("orders", ascending=False)
    pc = pc[["pickup_city", "orders", "delivered", "success_rate", "returned", "return_rate", "lost",
             "sla_breaches", "breach_rate", "avg_aging"]]
    for c in ("success_rate", "return_rate", "breach_rate"):
        pc[c] = pc[c] * 100
    st.dataframe(
        pc, hide_index=True, width="stretch", height=table_height(len(pc)),
        column_config={
            "pickup_city": "Pickup city", "orders": "Orders", "delivered": "Delivered",
            "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
            "returned": "Returned",
            "return_rate": st.column_config.NumberColumn("Return rate", format="%.1f%%"),
            "lost": "Lost", "sla_breaches": "SLA breaches",
            "breach_rate": st.column_config.ProgressColumn("SLA breach rate", format="%.1f%%", min_value=0, max_value=100),
            "avg_aging": st.column_config.NumberColumn("Avg aging (h)", format="%.1f"),
        })
    csv_button("Download pickup city scorecard (CSV)", pc, "pickup_city_scorecard")
