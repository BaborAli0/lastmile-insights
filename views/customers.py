import plotly.graph_objects as go
import streamlit as st

from kpi_detail import kpi_row
from core import (APP_NAME, CRITICAL, INK, INK2, OUTCOME_COLORS, WITHIN_COLOR, card_title, csv_button, empty_note, filter_bar,
                  kpi_card, kpi_grid, load_data, meter_row, orders_table_open, page_header, pct, severity_color, show,
                  style_fig, table_height)

data = load_data()
o = data["orders"]

page_header(
    f"{APP_NAME} · Customers",
    "Customer Insights",
    "Who orders, who comes back, and who keeps getting parcels returned. "
    "<b>Registered city</b> is the last part of the customer's address; an order is a <b>city mismatch</b> when it was "
    "delivered to a different city than that.",
)
f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()

f = f.assign(mismatch=f["registered_city"].notna() & (f["registered_city"] != f["delivery_city"]),
             returned_flag=(f["outcome"] == "Returned"))
c = f.groupby("customer_id").agg(
    customer_name=("customer_name", "first"), registered_city=("registered_city", "first"),
    orders=("order_id", "size"), delivered=("outcome", lambda s: (s == "Delivered").sum()),
    returned=("returned_flag", "sum"), mismatch_orders=("mismatch", "sum"),
).reset_index()
c["return_rate"] = c["returned"] / c["orders"]

n_cust = len(c)
repeat = c[c["orders"] >= 2]
mm, ok = f[f["mismatch"]], f[~f["mismatch"] & f["registered_city"].notna()]
r_mm = (mm["outcome"] == "Returned").mean() if len(mm) else 0.0
r_ok = (ok["outcome"] == "Returned").mean() if len(ok) else 0.0

kpi_row(page="customers", min_h=112, items=[
    ("customers", kpi_card("Customers", f"{n_cust:,}", f"{len(f) / n_cust:.1f} orders per customer on average", hero=True,
             help="Different customer_id values with at least one closed order in the current filter.")),
    ("repeat", kpi_card("Repeat customers", f"{len(repeat):,}", f"{pct(len(repeat) / n_cust)} ordered 2 or more times",
             help="Customers with two or more closed orders in the current filter.")),
    ("mismatch", kpi_card("City mismatch orders", f"{len(mm):,}", f"{pct(len(mm) / len(f))} delivered outside the registered city",
             help="Orders whose delivery city is different from the city in the customer's registered address.", dot=CRITICAL)),
    ("mismatch_return", kpi_card("Return rate · mismatch vs match", f"{pct(r_mm)} vs {pct(r_ok)}",
             "Delivered to another city vs to the registered city" if len(mm) and len(ok) else "Needs both kinds of orders",
             help="Share of orders returned, split by whether the delivery city matches the registered city.")),
])

# --------------------------------------------------------------------- charts --
c1, c2 = st.columns(2)
with c1, st.container(border=True):
    card_title("How often do customers order?", "Customers grouped by their number of orders in the current filter.")
    bucket = c["orders"].clip(upper=5).map(lambda v: f"{v}" if v < 5 else "5+")
    dist = bucket.value_counts().reindex(["1", "2", "3", "4", "5+"], fill_value=0)
    fig = go.Figure(go.Bar(x=dist.index, y=dist.values, marker_color=OUTCOME_COLORS["Delivered"], text=dist.values,
                           textposition="outside", textfont=dict(color=INK, size=11), cliponaxis=False,
                           hovertemplate="%{x} order(s): %{y} customers<extra></extra>"))
    style_fig(fig, 270, legend=False)
    fig.update_layout(bargap=0.35, margin=dict(t=20))
    fig.update_xaxes(title_text="Orders per customer", type="category")
    fig.update_yaxes(title_text="Customers", showgrid=True)
    show(fig)

with c2, st.container(border=True):
    card_title("Does a city mismatch cause returns?", "Return rate when the parcel goes to the registered city or somewhere else.")
    html = ""
    for name, sub, r in (("Delivered to the registered city", ok, r_ok), ("Delivered to a different city", mm, r_mm)):
        if len(sub):
            html += meter_row(name, r, f"{int((sub['outcome'] == 'Returned').sum())} of {len(sub)}", severity_color(r, .20, .35))
    st.markdown(html or "<div class='cb-hs'>No customer address data to compare.</div>", unsafe_allow_html=True)
    if len(mm) >= 20 and len(ok) >= 20:
        diff = (r_mm - r_ok) * 100
        verdict = (f"Mismatch orders are returned <b style='color:{INK}'>{abs(diff):.1f} pp {'more' if diff > 0 else 'less'}</b> often."
                   if abs(diff) >= 2 else "The two rates are close, so a mismatch does not seem to matter much here.")
        st.markdown(f"<div class='cb-hs' style='margin-top:12px'>{verdict}</div>", unsafe_allow_html=True)
    elif len(mm) or len(ok):
        st.markdown("<div class='cb-hs' style='margin-top:12px'>One group has fewer than 20 orders, so treat this as a hint, not a result.</div>",
                    unsafe_allow_html=True)

# --------------------------------------------------------------------- tables --
cfg_cols = {
    "customer_id": st.column_config.NumberColumn("ID", format="%d"), "customer_name": "Name",
    "registered_city": "Registered city", "orders": "Orders", "delivered": "Delivered", "returned": "Returned",
    "return_rate": st.column_config.ProgressColumn("Return rate", format="%.0f%%", min_value=0, max_value=100),
    "mismatch_orders": "City-mismatch orders",
}
with st.container(border=True):
    t1, t2 = st.tabs(["Top customers", "Follow up (2+ returns)"])
    show_cols = ["customer_id", "customer_name", "registered_city", "orders", "delivered", "returned", "return_rate", "mismatch_orders"]
    with t1:
        card_title("Top customers by orders", "Most orders first; ties by delivered orders.")
        top = c.sort_values(["orders", "delivered"], ascending=False)[show_cols].head(25).copy()
        top["return_rate"] *= 100
        st.dataframe(top, hide_index=True, width="stretch", height=table_height(min(len(top), 12)), column_config=cfg_cols)
        csv_button("Download top customers (CSV)", top, "top_customers")
    with t2:
        card_title("Customers to follow up", "Customers with two or more returned orders, most returns first. A call may save the next parcel.")
        fu = c[c["returned"] >= 2].sort_values(["returned", "orders"], ascending=False)[show_cols].copy()
        fu["return_rate"] *= 100
        if fu.empty:
            st.info("No customer has two or more returned orders in the current filter.")
        else:
            st.dataframe(fu, hide_index=True, width="stretch", height=table_height(min(len(fu), 12)), column_config=cfg_cols)
            csv_button("Download follow-up list (CSV)", fu, "customers_follow_up")

# ------------------------------------------------------------ one customer --
with st.container(border=True):
    card_title("Look at one customer", "Choose a customer to see all their orders in the current filter.")
    opts = list(c.sort_values(["orders", "customer_id"], ascending=[False, True])["customer_id"])
    names = dict(zip(c["customer_id"], c["customer_name"].fillna("")))
    if st.session_state.get("cu_sel") not in opts:
        st.session_state.pop("cu_sel", None)
    pick = st.selectbox("Customer", opts, index=None, key="cu_sel", placeholder="Type an ID or name",
                        format_func=lambda i: f"{int(i)} · {names.get(i, '')}", label_visibility="collapsed")
    if pick is not None:
        row = c[c["customer_id"] == pick].iloc[0]
        st.markdown(f"<div class='cb-hs'>{row['customer_name']} · registered in <b style='color:{INK}'>{row['registered_city']}</b> · "
                    f"{int(row['orders'])} orders · {int(row['returned'])} returned</div>", unsafe_allow_html=True)
        orders_table_open(f[f["customer_id"] == pick], key="cu_orders", csv_name=f"customer_{int(pick)}_orders")
