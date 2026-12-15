import pandas as pd
import streamlit as st

from core import (APP_NAME, DATA_DIR, REQUIRED_COLUMNS, SETTING_DEFAULTS, _init, _persist, card_title, classify_upload, clear_uploaded,
                  kpi_card, kpi_grid, load_data, page_header, read_upload, reset_settings, set_uploaded, validate_tables)

page_header(
    f"{APP_NAME} · Setup",
    "Data & Settings",
    "Set the business rules the dashboard uses and, if you like, load your own data. "
    "Changes apply to every page straight away.",
)

# ------------------------------------------------------------------ business rules --
with st.container(border=True):
    card_title("Business rules",
               "SLA hours decide what counts as a late order. The watch-list rule decides which delivery men get flagged. "
               "The alert level decides when the red warning banner shows.")
    for k, default in SETTING_DEFAULTS.items():
        _init(k, default)
    a, b, c, d, e = st.columns(5)
    a.number_input("SLA · same city (hours)", min_value=1, max_value=240, step=1, key="s_sla_same",
                   on_change=_persist, args=("s_sla_same",))
    b.number_input("SLA · outside city (hours)", min_value=1, max_value=240, step=1, key="s_sla_out",
                   on_change=_persist, args=("s_sla_out",))
    c.number_input("Watch-list · tenure over (days)", min_value=0, max_value=365, step=1, key="s_watch_days",
                   on_change=_persist, args=("s_watch_days",))
    d.number_input("Watch-list · return ratio over (%)", min_value=0, max_value=100, step=1, key="s_watch_ret",
                   on_change=_persist, args=("s_watch_ret",))
    e.number_input("Alert · SLA breach rate over (%)", min_value=1, max_value=100, step=1, key="s_alert",
                   on_change=_persist, args=("s_alert",),
                   help="A red banner appears on the overview when the SLA breach rate is above this level.")
    st.button("Reset to defaults (24 h, 48 h, 30 days, 20%, 30%)", on_click=reset_settings)

# --------------------------------------------------------------------- current data --
uploaded = st.session_state.get("_upload") is not None
o = load_data()["orders"]
kpi_grid([
    kpi_card("Data source", "Your upload" if uploaded else ("Built-in files" if DATA_DIR.name == "data" else "Sample data"),
             "Kept for this browser session only" if uploaded else f"The files in the {DATA_DIR.name}/ folder"),
    kpi_card("Orders", f"{len(o):,}", f"{o['delivery_city'].nunique()} delivery cities"),
    kpi_card("Closure dates", f"{o['closure_day'].min():%d %b %Y}", f"to {o['closure_day'].max():%d %b %Y}"),
])
if uploaded:
    st.button("Go back to the built-in data", on_click=clear_uploaded)

# ---------------------------------------------------------------------------- upload --
with st.container(border=True):
    card_title("Load your own data",
               "Choose all four files together (Excel .xlsx or CSV). Each file name must contain "
               "<b>orders</b>, <b>order_logs</b>, <b>delivery_men</b> or <b>customers</b>.")
    files = st.file_uploader("Data files", type=["xlsx", "csv"], accept_multiple_files=True,
                             label_visibility="collapsed", key="uploader")
    with st.expander("Which columns are required?"):
        st.dataframe(pd.DataFrame({"File": list(REQUIRED_COLUMNS), "Required columns": [", ".join(v) for v in REQUIRED_COLUMNS.values()]}),
                     hide_index=True, width="stretch")
        st.caption("order_status must be Delivery, Return or Lost. Dates should be real dates (or text like 2026-04-21 10:30).")
    if files:
        tables, problems = {}, []
        for fobj in files:
            key = classify_upload(fobj.name)
            if key is None:
                problems.append(f"**{fobj.name}**: the name must contain orders, order_logs, delivery_men or customers.")
                continue
            if key in tables:
                problems.append(f"More than one file looks like **{key}**; upload just one of each.")
                continue
            try:
                tables[key] = read_upload(fobj)
            except Exception as e:  # unreadable file: say so instead of crashing the page
                problems.append(f"**{fobj.name}** could not be read ({type(e).__name__}).")
        errors, warnings = validate_tables(tables)
        errors = problems + errors
        if errors:
            st.error("This data cannot be loaded yet:\n\n" + "\n".join(f"- {e}" for e in errors))
        else:
            st.success(f"All four files look good: {len(tables['orders']):,} orders, {len(tables['order_logs']):,} log lines, "
                       f"{len(tables['delivery_men']):,} delivery men, {len(tables['customers']):,} customers.")
            if warnings:
                st.warning("Worth a look:\n\n" + "\n".join(f"- {w}" for w in warnings))
            if st.button("Use these files", type="primary"):
                set_uploaded(tables)
                st.rerun()
