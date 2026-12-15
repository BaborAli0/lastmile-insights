"""LastMile Insights — delivery operations dashboard.

Run locally:   streamlit run app.py
"""
import streamlit as st

from core import APP_ICON, APP_NAME, inject_css

st.set_page_config(
    page_title=APP_NAME,
    page_icon=APP_ICON,
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_css()

pages = [
    st.Page("views/overview.py", title="Operations overview", icon=":material/monitoring:", default=True),
    st.Page("views/monthly.py", title="Monthly trends", icon=":material/calendar_month:"),
    st.Page("views/cities.py", title="City performance", icon=":material/location_city:"),
    st.Page("views/delivery_men.py", title="Delivery men", icon=":material/two_wheeler:"),
    st.Page("views/customers.py", title="Customers", icon=":material/groups:"),
    st.Page("views/exceptions.py", title="Holds & city changes", icon=":material/report:"),
    st.Page("views/lookup.py", title="Order lookup", icon=":material/search:"),
    st.Page("views/data_settings.py", title="Data & settings", icon=":material/settings:"),
    st.Page("views/kpi_page.py", title="KPI details", icon=":material/insights:", url_path="kpi_details", visibility="hidden"),
]
st.navigation(pages, position="top").run()
