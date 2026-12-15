import plotly.graph_objects as go
import streamlit as st

from kpi_detail import kpi_row
from core import (APP_NAME, csv_button, get_settings, rider_table, CRITICAL, INK, INK2, OUTCOME_COLORS, card_title, empty_note, filter_bar, kpi_card, kpi_grid,
                  load_data, page_header, pct, show, style_fig, table_height)

data = load_data()
o = data["orders"]
dm = data["delivery_men"]
cfg = get_settings()

page_header(
    f"{APP_NAME} · Field force",
    "Delivery Man Performance",
    "Volume, delivery success, returns and SLA by delivery man. Tenure is counted in days from the joining date to "
    f"the latest closure in the data ({o['closure_day'].max():%d %b %Y}). "
    f"Watch-list = tenure over {cfg['watch_days']} days <b>and</b> return ratio over {cfg['watch_ret']:.0%} "
    "(change this under Data &amp; settings).",
)
f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()

p = rider_table(f, dm)

top = p.sort_values(["delivered", "success_rate"], ascending=False).iloc[0]
kpi_row(page="delivery_men", min_h=112, items=[
    ("active", kpi_card("Active delivery men", f"{len(p)}", f"Median {p['orders'].median():.0f} orders each · max {p['orders'].max()}",
             help="Delivery men who handled at least one closed order in the current filter.")),
    ("most", kpi_card("Most deliveries", f"{top['delivery_man_name']} · {int(top['delivered'])}",
             f"ID {int(top['delivery_man_id'])} · {top['working_area']} · {pct(top['success_rate'])} success",
             help="The delivery man with the most delivered orders (ties: higher success rate).")),
    ("median", kpi_card("Median success rate", pct(p["success_rate"].median()), "Delivered ÷ assigned, per delivery man",
             help="For each delivery man: delivered ÷ orders assigned. This is the middle value across all of them.",
             meter=p["success_rate"].median(), meter_color=OUTCOME_COLORS["Delivered"], track="#0e3d7e")),
    ("watch", kpi_card("Watch-list", f"{int(p['watch'].sum())} of {len(p)}", f"Tenure > {cfg['watch_days']} days and return ratio > {cfg['watch_ret']:.0%}",
             dot=CRITICAL, help="Delivery men who joined more than the set number of days ago and have a return ratio above the set "
                                "limit. Both limits are set under Data & settings.")),
])

c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Volume vs delivery success", "Each dot is a delivery man. Red = on the watch-list.")
    fig = go.Figure()
    for flag, name, color in ((False, "Not on watch-list", OUTCOME_COLORS["Delivered"]), (True, "Watch-list", CRITICAL)):
        d = p[p["watch"] == flag]
        fig.add_scatter(x=d["orders"], y=d["success_rate"], mode="markers", name=name,
                        marker=dict(size=11, color=color, line=dict(color="#191919", width=2)),
                        customdata=d[["delivery_man_name", "delivery_man_id", "working_area", "delivered", "return_ratio"]].values,
                        hovertemplate="%{customdata[0]} (ID %{customdata[1]}) · %{customdata[2]}<br>"
                                      "Orders %{x} · delivered %{customdata[3]}<br>Success %{y:.1%} · "
                                      "return %{customdata[4]:.1%}<extra></extra>")
    style_fig(fig, 340)
    fig.update_xaxes(title_text="Orders assigned", showgrid=True, rangemode="tozero")
    fig.update_yaxes(title_text="Delivery success rate", tickformat=".0%", range=[0, 1.05], showgrid=True)
    show(fig)

with c2, st.container(border=True):
    card_title("Tenure vs return ratio", f"Shaded corner = watch-list zone (tenure > {cfg['watch_days']} days, return ratio > {cfg['watch_ret']:.0%}).")
    fig = go.Figure()
    xmax = max(150, p["tenure_days"].max() + 10)
    fig.add_shape(type="rect", x0=cfg["watch_days"], x1=xmax, y0=cfg["watch_ret"], y1=1.0, fillcolor="rgba(220,60,61,0.10)", line_width=0, layer="below")
    fig.add_hline(y=cfg["watch_ret"], line=dict(color=INK2, width=1))
    fig.add_vline(x=cfg["watch_days"], line=dict(color=INK2, width=1))
    for flag, name, color in ((False, "Not on watch-list", OUTCOME_COLORS["Delivered"]), (True, "Watch-list", CRITICAL)):
        d = p[p["watch"] == flag]
        fig.add_scatter(x=d["tenure_days"], y=d["return_ratio"], mode="markers", name=name,
                        marker=dict(size=11, color=color, line=dict(color="#191919", width=2)),
                        customdata=d[["delivery_man_name", "delivery_man_id", "working_area", "orders", "returned"]].values,
                        hovertemplate="%{customdata[0]} (ID %{customdata[1]}) · %{customdata[2]}<br>"
                                      "Tenure %{x} days<br>Return ratio %{y:.1%} (%{customdata[4]} of %{customdata[3]})<extra></extra>")
    fig.add_annotation(x=xmax, y=0.98, text="Watch-list zone", showarrow=False, xanchor="right", font=dict(color=INK, size=11))
    style_fig(fig, 340)
    fig.update_xaxes(title_text="Tenure (days)", range=[0, xmax], showgrid=True)
    fig.update_yaxes(title_text="Return ratio", tickformat=".0%", range=[0, 1.0], showgrid=True)
    show(fig)

# ---------------------------------------------------- top 3 per city --
with st.container(border=True):
    card_title("Top 3 delivery men per delivery city",
               "Ranked by delivered orders in that city; ties broken by success rate, then lower ID.")
    t = f.groupby(["delivery_city", "delivery_man_id", "delivery_man_name"]).agg(
        delivered=("outcome", lambda s: (s == "Delivered").sum()), orders=("order_id", "size")).reset_index()
    t["rate"] = t["delivered"] / t["orders"]
    t = t.sort_values(["delivery_city", "delivered", "rate", "delivery_man_id"], ascending=[True, False, False, True])
    t["rank"] = t.groupby("delivery_city").cumcount() + 1
    t = t[t["rank"] <= 3]
    t["cell"] = t.apply(lambda r: f"{r.delivery_man_name} ({int(r.delivery_man_id)}) — {int(r.delivered)} delivered · {r.rate:.0%}", axis=1)
    piv = t.pivot(index="delivery_city", columns="rank", values="cell").reindex(columns=[1, 2, 3])
    piv.columns = ["#1", "#2", "#3"]
    st.dataframe(piv.reset_index().rename(columns={"delivery_city": "Delivery city"}), hide_index=True,
                 width="stretch", height=table_height(len(piv)))

# ---------------------------------------------------------- watch-list --
c1, c2 = st.columns([1, 1])
with c1, st.container(border=True):
    w = p[p["watch"]].sort_values("return_ratio", ascending=False)
    card_title(f"Watch-list · {len(w)} delivery men", f"Tenure > {cfg['watch_days']} days and return ratio > {cfg['watch_ret']:.0%}, highest return ratio first.")
    w2 = w[["delivery_man_id", "delivery_man_name", "working_area", "tenure_days", "orders", "returned", "return_ratio"]].copy()
    w2["return_ratio"] *= 100
    st.dataframe(w2, hide_index=True, width="stretch", height=420, column_config={
        "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
        "working_area": "Working area", "tenure_days": "Tenure (days)", "orders": "Total orders",
        "returned": "Returned",
        "return_ratio": st.column_config.ProgressColumn("Return ratio", format="%.1f%%", min_value=0, max_value=100)})
    csv_button("Download watch-list (CSV)", w2, "watch_list")

with c2, st.container(border=True):
    card_title("Delivered orders by delivery man", "Top 15 by delivered orders; bar label = delivered count.")
    d = p.sort_values(["delivered", "success_rate"]).tail(15)
    labels = d["delivery_man_name"] + " · " + d["working_area"]
    fig = go.Figure(go.Bar(x=d["delivered"], y=labels, orientation="h", marker_color=OUTCOME_COLORS["Delivered"],
                           text=d["delivered"], textposition="outside", textfont=dict(color=INK, size=11), cliponaxis=False,
                           customdata=d[["orders", "success_rate"]].values,
                           hovertemplate="%{y}<br>Delivered %{x} of %{customdata[0]} (%{customdata[1]:.1%})<extra></extra>"))
    style_fig(fig, 420, legend=False)
    fig.update_layout(margin=dict(r=30), bargap=0.3)
    fig.update_xaxes(showgrid=True, title_text="Delivered orders")
    show(fig)

# ------------------------------------------------------------- leaderboard --
with st.container(border=True):
    card_title("All delivery men", "Full leaderboard for the current filter (scroll for more rows). Click a header to sort.")
    lb = p[["delivery_man_id", "delivery_man_name", "working_area", "tenure_days", "orders", "delivered", "success_rate",
            "returned", "return_ratio", "lost", "breach_rate", "avg_aging", "watch"]].sort_values("delivered", ascending=False)
    for c in ("success_rate", "return_ratio", "breach_rate"):
        lb[c] = lb[c] * 100
    st.dataframe(lb, hide_index=True, width="stretch", height=table_height(16), column_config={
        "delivery_man_id": st.column_config.NumberColumn("ID", format="%d"), "delivery_man_name": "Name",
        "working_area": "Working area", "tenure_days": "Tenure (days)", "orders": "Orders", "delivered": "Delivered",
        "success_rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
        "returned": "Returned", "return_ratio": st.column_config.NumberColumn("Return ratio", format="%.1f%%"),
        "lost": "Lost", "breach_rate": st.column_config.NumberColumn("SLA breach rate", format="%.1f%%"),
        "avg_aging": st.column_config.NumberColumn("Avg aging (h)", format="%.1f"),
        "watch": st.column_config.CheckboxColumn("Watch-list")})
    csv_button("Download leaderboard (CSV)", lb, "delivery_men_leaderboard")
