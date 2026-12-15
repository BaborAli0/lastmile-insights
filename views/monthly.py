import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from kpi_detail import kpi_row
from core import (APP_NAME, csv_button, CRITICAL, GOOD, INK, INK2, OUTCOME_COLORS, OUTCOME_ORDER, SLA_COLOR, card_title, empty_note,
                  filter_bar, kpi_card, kpi_grid, load_data, page_header, pct, show, style_fig, table_height)

data = load_data()
o = data["orders"]

page_header(
    f"{APP_NAME} · Trends",
    "Monthly Trends",
    "Month-over-month view of volume, delivery success, returns and SLA. Orders are dated by closure date "
    "(<code>order_delivery_date</code>). A month the data or the current filter only partly covers is marked "
    "<b>partial</b>, so compare it with care.",
)
f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()

# ------------------------------------------------------------ monthly table --
m = f.groupby("month").agg(
    orders=("order_id", "size"),
    delivered=("outcome", lambda s: (s == "Delivered").sum()),
    returned=("outcome", lambda s: (s == "Returned").sum()),
    lost=("outcome", lambda s: (s == "Lost").sum()),
    breaches=("sla_breached", "sum"),
    avg_aging=("aging_hours", "mean"),
).sort_index()
m["success_rate"] = m["delivered"] / m["orders"]
m["return_rate"] = m["returned"] / m["orders"]
m["breach_rate"] = m["breaches"] / m["orders"]

first_day, last_day = f["closure_day"].min(), f["closure_day"].max()
tol = pd.Timedelta(days=3)  # a month that starts/ends a few days off the 1st/last is still "full"
m["partial"] = [(first_day - t > tol) or (last_day < t + pd.offsets.MonthEnd(0) - tol) for t in m.index]
months = list(m.index)
label = {t: f"{t:%b %Y}" + (" (partial)" if m.loc[t, "partial"] else "") for t in months}

full = [t for t in months if not m.loc[t, "partial"]]
default = full[-1] if full else months[-1]
if st.session_state.get("m_sel") not in months:  # filters changed and the old month is gone
    st.session_state.pop("m_sel", None)
c1, _ = st.columns([1.2, 3])
with c1:
    sel = st.selectbox("Month to review", months, index=months.index(default), format_func=lambda t: label[t],
                       key="m_sel")
i = months.index(sel)
prev = months[i - 1] if i > 0 else None
cur = m.loc[sel]


# --------------------------------------------------------------------- KPIs --
def delta_note(key: str, kind: str, good_up: bool | None) -> str:
    """kind: 'pct' (relative change), 'pp' (percentage points) or 'h' (hours)."""
    if prev is None:
        return "No earlier month to compare with"
    a, b = cur[key], m.loc[prev, key]
    if kind == "pct":
        d = (a - b) / b if b else 0.0
        txt = f"{d * 100:+.1f}%"
    elif kind == "pp":
        d = a - b
        txt = f"{d * 100:+.1f} pp"
    else:
        d = a - b
        txt = f"{d:+.1f} h"
    if abs(d) < 1e-9 or good_up is None:
        color = INK2
    else:
        color = GOOD if (d > 0) == good_up else CRITICAL
    arrow = "▲" if d > 0 else "▼" if d < 0 else "■"
    return f"<span style='color:{color};font-weight:600'>{arrow} {txt}</span> vs {label[prev]}"


kpi_row(page="monthly", min_h=128, items=[
    ("orders", kpi_card(f"Orders · {label[sel]}", f"{int(cur['orders']):,}", delta_note("orders", "pct", None), hero=True,
             help="Closed orders in the selected month. The coloured change compares with the month before."), {"month": sel}),
    ("success", kpi_card("Delivery success rate", pct(cur["success_rate"]), delta_note("success_rate", "pp", True),
             dot=OUTCOME_COLORS["Delivered"], help="Delivered ÷ all closed orders in the month. pp = percentage points."), {"month": sel}),
    ("returnrate", kpi_card("Return rate", pct(cur["return_rate"]), delta_note("return_rate", "pp", False),
             dot=OUTCOME_COLORS["Returned"], help="Returned ÷ all closed orders in the month."), {"month": sel}),
    ("sla", kpi_card("SLA breach rate", pct(cur["breach_rate"]), delta_note("breach_rate", "pp", False), dot=CRITICAL,
             help="Share of the month's orders that took longer than their SLA."), {"month": sel}),
    ("aging", kpi_card("Average aging", f"{cur['avg_aging']:.1f} h", delta_note("avg_aging", "h", False),
             help="Average hours from pickup to closure. Lower is better."), {"month": sel}),
])

# ------------------------------------------------------------------- charts --
xlab = [f"{t:%b %Y}" + (" *" if m.loc[t, "partial"] else "") for t in months]
c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("Orders per month", "Closed orders stacked by final status. * = partial month.")
    fig = go.Figure()
    for k in OUTCOME_ORDER:
        col = {"Delivered": "delivered", "Returned": "returned", "Lost": "lost"}[k]
        fig.add_bar(x=xlab, y=m[col], name=k, marker_color=OUTCOME_COLORS[k],
                    marker_line=dict(color="#191919", width=1),
                    hovertemplate="%{x}<br>" + k + ": %{y}<extra></extra>")
    fig.add_scatter(x=xlab, y=m["orders"], mode="text", text=[f"{v:,}" for v in m["orders"]],
                    textposition="top center", textfont=dict(color=INK, size=11), showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack", bargap=0.3)
    style_fig(fig, 320)
    fig.update_yaxes(title_text="Orders", showgrid=True)
    fig.update_xaxes(type="category")
    show(fig)

with c2, st.container(border=True):
    card_title("Rates by month", "Share of that month's closed orders. * = partial month.")
    fig = go.Figure()
    for col, name, color in (("success_rate", "Delivery success rate", OUTCOME_COLORS["Delivered"]),
                             ("return_rate", "Return rate", OUTCOME_COLORS["Returned"]),
                             ("breach_rate", "SLA breach rate", SLA_COLOR)):
        fig.add_scatter(x=xlab, y=m[col], name=name, mode="lines+markers",
                        line=dict(color=color, width=2), marker=dict(size=8, line=dict(color="#191919", width=2)),
                        customdata=m["orders"],
                        hovertemplate="%{x}<br>" + name + " %{y:.1%}<br>Orders %{customdata}<extra></extra>")
        fig.add_annotation(x=xlab[-1], y=m[col].iloc[-1], text=pct(m[col].iloc[-1]), showarrow=False,
                           xanchor="left", xshift=8, font=dict(color=INK, size=11))
    style_fig(fig, 320)
    fig.update_layout(margin=dict(r=40))
    fig.update_yaxes(tickformat=".0%", range=[0, 1.02], showgrid=True)
    fig.update_xaxes(type="category")
    show(fig)

MIN_N = 5
c1, c2 = st.columns([1.3, 1])
with c1, st.container(border=True):
    card_title("SLA breach rate by delivery city and month",
               f"Cities sorted by overall breach rate (worst on top). Cells with fewer than {MIN_N} orders are left blank.")
    cm = f.groupby(["delivery_city", "month"]).agg(rate=("sla_breached", "mean"), n=("order_id", "size")).reset_index()
    cm.loc[cm["n"] < MIN_N, "rate"] = float("nan")
    z = cm.pivot(index="delivery_city", columns="month", values="rate").reindex(columns=months)
    n = cm.pivot(index="delivery_city", columns="month", values="n").reindex(columns=months).reindex(z.index)
    order = f.groupby("delivery_city")["sla_breached"].mean().sort_values(ascending=False).index
    z, n = z.loc[order], n.loc[order]
    text = z.map(lambda v: "" if v != v else f"{v * 100:.0f}")
    fig = go.Figure(go.Heatmap(
        z=z.values, x=[f"{t:%b %Y}" + (" *" if m.loc[t, "partial"] else "") for t in months], y=z.index,
        text=text.values, texttemplate="%{text}", textfont=dict(size=10, color="#ffffff"), customdata=n.values, xgap=2, ygap=2,
        colorscale=[[0, "#191919"], [.35, "#4a3a12"], [.65, "#d28e05"], [1, "#dc3c3d"]], zmin=0, zmax=1,
        colorbar=dict(thickness=10, outlinewidth=0, tickfont=dict(color=INK2), tickformat=".0%"),
        hovertemplate="%{y} · %{x}<br>SLA breach %{z:.1%}<br>Orders %{customdata}<extra></extra>"))
    style_fig(fig, 420, legend=False)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(type="category", side="bottom")
    show(fig)

with c2, st.container(border=True):
    if prev is None:
        card_title("SLA breach change by delivery city", "Needs at least two months of data.")
        st.caption("Pick a later month to see how each city moved.")
    else:
        card_title("SLA breach change by delivery city",
                   f"{label[sel]} vs {label[prev]}, in percentage points. Red = worse. "
                   f"Cities with fewer than {MIN_N} orders in either month are left out.")
        a = z[sel].where(n[sel] >= MIN_N)
        b = z[prev].where(n[prev] >= MIN_N)
        d = (a - b).dropna().sort_values()
        if d.empty:
            st.caption("Not enough orders per city in both months to compare.")
        else:
            fig = go.Figure(go.Bar(
                x=d * 100, y=d.index, orientation="h",
                marker_color=[CRITICAL if v > 0 else OUTCOME_COLORS["Delivered"] for v in d],
                text=[f"{v * 100:+.0f} pp" for v in d], textposition="outside", cliponaxis=False,
                textfont=dict(color=INK, size=11),
                hovertemplate="%{y}<br>%{x:+.1f} pp<extra></extra>"))
            fig.add_vline(x=0, line=dict(color=INK2, width=1))
            style_fig(fig, 420, legend=False)
            fig.update_layout(margin=dict(r=50), bargap=0.35)
            lim = max(10.0, float((d.abs() * 100).max()) * 1.3)
            fig.update_xaxes(range=[-lim, lim], showgrid=True, title_text="Change in SLA breach rate (pp)")
            show(fig)

# -------------------------------------------------------------- scorecard --
with st.container(border=True):
    card_title("Monthly scorecard", "Change columns compare each month with the one before it. Partial months are marked.")
    t = pd.DataFrame({
        "Month": [label[x] for x in months],
        "Orders": m["orders"].values,
        "Orders chg": ["–" if v != v else f"{v * 100:+.1f}%" for v in m["orders"].pct_change()],
        "Delivered": m["delivered"].values,
        "Success rate": m["success_rate"].values * 100,
        "Success chg": ["–" if v != v else f"{v * 100:+.1f} pp" for v in m["success_rate"].diff()],
        "Returned": m["returned"].values,
        "Return rate": m["return_rate"].values * 100,
        "Lost": m["lost"].values,
        "SLA breaches": m["breaches"].values.astype(int),
        "SLA breach rate": m["breach_rate"].values * 100,
        "Breach chg": ["–" if v != v else f"{v * 100:+.1f} pp" for v in m["breach_rate"].diff()],
        "Avg aging (h)": m["avg_aging"].values,
    })
    st.dataframe(t, hide_index=True, width="stretch", height=table_height(len(t)), column_config={
        "Success rate": st.column_config.ProgressColumn("Success rate", format="%.1f%%", min_value=0, max_value=100),
        "Return rate": st.column_config.NumberColumn("Return rate", format="%.1f%%"),
        "SLA breach rate": st.column_config.ProgressColumn("SLA breach rate", format="%.1f%%", min_value=0, max_value=100),
        "Avg aging (h)": st.column_config.NumberColumn("Avg aging (h)", format="%.1f"),
    })
    csv_button("Download monthly scorecard (CSV)", t, "monthly_scorecard")
