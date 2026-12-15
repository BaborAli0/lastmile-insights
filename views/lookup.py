from html import escape

import pandas as pd
import streamlit as st

from core import APP_NAME, apply_sla, get_settings, load_data, page_header
from global_search import render_order_story

data = load_data()
o = apply_sla(data["orders"])
logs = data["logs"]
dm = data["delivery_men"]
cfg = get_settings()

page_header(
    f"{APP_NAME} · Support",
    "Order Lookup",
    "Find one order and see its whole story: route, time against the SLA, holds, the delivery man and the customer. "
    "This page does not use the filters from the other pages.",
)


def py(x):
    return x.item() if hasattr(x, "item") else x


ids = [py(x) for x in o["order_id"].sort_values()]
if st.session_state.get("lk_order") not in ids:
    st.session_state.pop("lk_order", None)


def pick(kind: str) -> None:
    if kind == "random":
        row = o.sample(1).iloc[0]
    elif kind == "slow":
        row = o.loc[o["aging_hours"].idxmax()]
    elif kind == "returned":
        row = o[o["outcome"] == "Returned"].sample(1).iloc[0]
    else:
        row = o[o["city_change"]].sample(1).iloc[0]
    st.session_state["lk_order"] = py(row["order_id"])


c1, c2 = st.columns([1.3, 3])
with c1:
    st.selectbox("Order ID", ids, index=None, key="lk_order", placeholder="Type or choose an order ID")
with c2:
    st.markdown("<div class='cb-showing' style='margin-bottom:4px'>Quick picks</div>", unsafe_allow_html=True)
    b = st.columns(4)
    b[0].button("Random order", on_click=pick, args=("random",), width="stretch")
    b[1].button("Slowest order", on_click=pick, args=("slow",), width="stretch")
    b[2].button("A returned order", on_click=pick, args=("returned",), width="stretch",
                disabled=not (o["outcome"] == "Returned").any())
    b[3].button("A city change order", on_click=pick, args=("city",), width="stretch", disabled=not o["city_change"].any())

oid = st.session_state.get("lk_order")
if oid is None:
    st.info("Choose an order above, or use a quick pick.")
    st.stop()

render_order_story(oid, o, logs, dm, cfg)
