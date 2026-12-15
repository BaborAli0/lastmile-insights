"""KPI details: opens when you click a KPI card on any page. Shows everything about that one number."""
import streamlit as st

from core import APP_NAME, empty_note, filter_bar, load_data, page_header
from kpi_detail import DETAIL_PAGE, PAGES, STATE
from kpi_views import describe, render

data = load_data()
o = data["orders"]
sel = st.session_state.get(STATE)

if not sel:
    page_header(f"{APP_NAME} · KPI details", "KPI details",
                "Click any KPI card on a page (for example the cards on the Operations overview) to see everything about that number here.")
    if st.button("Go to Operations overview  →", key="kd_home"):
        st.switch_page(PAGES["overview"][1])
    st.stop()

origin_label, origin_file = PAGES.get(sel["page"], PAGES["overview"])


def _back() -> None:
    """Go back to the page the card was on and bring back what was selected there."""
    ctx = sel.get("ctx") or {}
    if sel["page"] == "monthly" and ctx.get("month") is not None:
        st.session_state["m_sel"] = ctx["month"]
    if sel["page"] == "cities" and ctx.get("city"):
        st.session_state["dd_city"] = ctx["city"]
    st.switch_page(origin_file)


b1, _ = st.columns([1.3, 4])
with b1:
    if st.button(f"←  Back to {origin_label}", key="kd_back"):
        _back()

title, desc = describe(sel)
page_header(f"{APP_NAME} · {origin_label} · KPI details", title, desc)

f = filter_bar(o)
if f.empty:
    empty_note()
    st.stop()

render(sel, f, data)
