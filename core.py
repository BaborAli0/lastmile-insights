"""Shared data preparation, filters, theme and chart helpers for the
LastMile Insights dashboard."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

_BASE = Path(__file__).resolve().parent
DATA_DIR = _BASE / "data"
# A fresh clone from GitHub has no data/ folder (private data is never published),
# so the app falls back to the synthetic sample files in demo_data/.
if not all((DATA_DIR / f"{n}.xlsx").exists() for n in ("orders", "order_logs", "delivery_men", "customers")):
    DATA_DIR = _BASE / "demo_data"

# One place for the product name: change it here and every page picks it up.
APP_NAME = "LastMile Insights"
APP_ICON = "📦"

# What an uploaded dataset must contain (the same columns the built-in Excel files have).
REQUIRED_COLUMNS = {
    "orders": ["order_id", "order_status", "order_pickup_date", "order_delivery_date", "pickup_city",
               "delivery_city", "customer_id", "delivery_man_id"],
    "order_logs": ["order_id", "description"],
    "delivery_men": ["id", "name", "joining_date", "working_area"],
    "customers": ["id", "name", "address"],
}
# Business rules the user can change on the "Data & settings" page.
SETTING_DEFAULTS = {"s_sla_same": 24, "s_sla_out": 48, "s_watch_days": 30, "s_watch_ret": 20, "s_alert": 30}

# ---------------------------------------------------------------- palette --
# Dark-surface steps of the validated categorical palette (CVD-checked).
SURFACE = "#191919"
PAGE = "#0e0e0e"
INK = "#efefef"
INK2 = "#9c9c9c"
GRID = "#303030"
AXIS = "#474747"
ACCENT = "#f2a600"  # brand honey: UI chrome only, never a data colour

OUTCOME_COLORS = {"Delivered": "#338ced", "Returned": "#e76624", "Lost": "#00a888"}
OUTCOME_ORDER = ["Delivered", "Returned", "Lost"]
SLA_COLOR = "#d28e05"          # SLA-breach-rate series
WITHIN_COLOR = "#338ced"       # within SLA
CRITICAL = "#dc3c3d"           # status: breached / watch-list
WARNING = "#fbb315"
GOOD = "#0aac23"
BLUE_RAMP = ["#191919", "#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#519ced", "#6aabf1"]
FONT = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif'

STATUS_MAP = {"Delivery": "Delivered", "Return": "Returned", "Lost": "Lost"}


# ------------------------------------------------------------------ data --
def _prepare(orders, logs, dm, cust) -> dict[str, pd.DataFrame]:
    """Turn the four raw tables into the analysis-ready tables used by every page."""
    orders, logs, dm, cust = (d.copy() for d in (orders, logs, dm, cust))
    for df in (orders, logs, dm, cust):
        df.columns = [str(c).strip() for c in df.columns]
        for col in df.columns:
            if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
                df[col] = df[col].astype(str).str.strip()
    for col in ("order_pickup_date", "order_delivery_date"):
        orders[col] = pd.to_datetime(orders[col], errors="coerce")
    dm["joining_date"] = pd.to_datetime(dm["joining_date"], errors="coerce")

    o = orders.copy()
    o["outcome"] = o["order_status"].map(STATUS_MAP)
    o["aging_hours"] = (o["order_delivery_date"] - o["order_pickup_date"]).dt.total_seconds() / 3600
    o["same_city"] = o["pickup_city"] == o["delivery_city"]
    o["route_type"] = np.where(o["same_city"], "Same city · 24 h SLA", "Outside city · 48 h SLA")
    o["sla_hours"] = np.where(o["same_city"], 24, 48)
    o["sla_breached"] = o["aging_hours"] > o["sla_hours"]
    o["closure_day"] = o["order_delivery_date"].dt.normalize()
    o["month"] = o["closure_day"].dt.to_period("M").dt.to_timestamp()

    # City Change and Customer Unreachable events from the logs
    cc = logs[logs["description"].str.contains("City Change", case=False)].copy()
    parts = cc["description"].str.extract(
        r"Delivery City:\s*(?P<change_from>.*?)\s*->\s*(?P<change_to>.*?)\.\s*Reason:\s*(?P<change_reason>.*)$"
    )
    cc = pd.concat([cc[["order_id"]], parts], axis=1).drop_duplicates("order_id")
    o = o.merge(cc, on="order_id", how="left")
    o["city_change"] = o["change_reason"].notna()
    unreachable = logs[logs["description"].str.contains("Customer Unreachable", case=False)]
    o["unreachable_hold"] = o["order_id"].isin(unreachable["order_id"])
    o["exception_group"] = np.select(
        [o["city_change"], o["unreachable_hold"]],
        ["City change hold", "Customer unreachable hold"],
        default="No hold",
    )

    cust = cust.rename(columns={"id": "customer_id", "name": "customer_name"})
    cust["registered_city"] = cust["address"].str.split(",").str[-1].str.strip()
    o = o.merge(cust[["customer_id", "customer_name", "registered_city"]], on="customer_id", how="left")

    max_day = o["order_delivery_date"].max().normalize()
    dm = dm.rename(columns={"id": "delivery_man_id", "name": "delivery_man_name"})
    dm["tenure_days"] = (max_day - dm["joining_date"].dt.normalize()).dt.days
    o = o.merge(dm[["delivery_man_id", "delivery_man_name", "working_area"]], on="delivery_man_id", how="left")

    return {"orders": o, "logs": logs, "delivery_men": dm, "customers": cust}


@st.cache_data(show_spinner=False)
def _load_default() -> dict[str, pd.DataFrame]:
    return _prepare(*(pd.read_excel(DATA_DIR / f"{n}.xlsx") for n in ("orders", "order_logs", "delivery_men", "customers")))


def load_data() -> dict[str, pd.DataFrame]:
    """The uploaded dataset if the user loaded one in this session, otherwise the files in data/."""
    up = st.session_state.get("_upload")
    return up if up is not None else _load_default()


# ----------------------------------------------------------- upload & validation --
def classify_upload(filename: str) -> str | None:
    """Which of the four tables a file is, judged by its name (order_logs is checked before orders)."""
    n = filename.lower()
    for key in ("order_logs", "delivery_men", "customers", "orders"):
        if key in n:
            return key
    return None


def read_upload(file) -> pd.DataFrame:
    import io
    raw = io.BytesIO(file.getvalue())
    return pd.read_csv(raw) if file.name.lower().endswith(".csv") else pd.read_excel(raw)


def validate_tables(t: dict[str, pd.DataFrame]) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block the upload, warnings are shown but allowed."""
    errors, warnings = [], []
    for name, cols in REQUIRED_COLUMNS.items():
        if name not in t:
            errors.append(f"**{name}** file is missing.")
            continue
        df = t[name]
        df.columns = [str(c).strip() for c in df.columns]
        miss = [c for c in cols if c not in df.columns]
        if miss:
            errors.append(f"**{name}** is missing column(s): {', '.join(miss)}.")
        elif df.empty:
            errors.append(f"**{name}** has no rows.")
    if errors:
        return errors, warnings
    o, dm, cu = t["orders"], t["delivery_men"], t["customers"]
    bad = sorted(set(o["order_status"].astype(str).str.strip()) - {"Delivery", "Return", "Lost"})
    if bad:
        errors.append(f"**orders.order_status** has unknown value(s): {', '.join(bad)}. Allowed: Delivery, Return, Lost.")
    for col, target in (("order_delivery_date", errors), ("order_pickup_date", warnings)):
        n = int(pd.to_datetime(o[col], errors="coerce").isna().sum())
        if n:
            target.append(f"**orders.{col}** has {n:,} missing or unreadable date(s)."
                          + ("" if target is errors else " Those orders get no aging or SLA result."))
    for name, df, col in (("orders", o, "order_id"), ("delivery_men", dm, "id"), ("customers", cu, "id")):
        d = int(df[col].duplicated().sum())
        if d:
            errors.append(f"**{name}.{col}** has {d:,} duplicate value(s); each row must be unique.")
    if not errors:
        a = len(set(o["delivery_man_id"]) - set(dm["id"]))
        b = len(set(o["customer_id"]) - set(cu["id"]))
        if a:
            warnings.append(f"{a:,} delivery man ID(s) in orders are not in delivery_men.")
        if b:
            warnings.append(f"{b:,} customer ID(s) in orders are not in customers.")
    return errors, warnings


def set_uploaded(t: dict[str, pd.DataFrame]) -> None:
    st.session_state["_upload"] = _prepare(t["orders"], t["order_logs"], t["delivery_men"], t["customers"])
    reset_view_state()


def clear_uploaded() -> None:
    st.session_state.pop("_upload", None)
    reset_view_state()


def reset_view_state() -> None:
    """Forget filters and selections that may not exist in a different dataset."""
    _reset()
    for k in ("m_sel", "lk_order"):
        st.session_state.pop(k, None)


# ------------------------------------------------------------------ settings --
def get_settings() -> dict:
    g = lambda k: st.session_state.get(f"_{k}", SETTING_DEFAULTS[k])  # noqa: E731
    return dict(sla_same=int(g("s_sla_same")), sla_out=int(g("s_sla_out")),
                watch_days=int(g("s_watch_days")), watch_ret=float(g("s_watch_ret")) / 100,
                alert=float(g("s_alert")) / 100)


def reset_settings() -> None:
    for k in SETTING_DEFAULTS:
        st.session_state.pop(k, None)
        st.session_state.pop(f"_{k}", None)


def route_labels(cfg: dict | None = None) -> tuple[str, str]:
    cfg = cfg or get_settings()
    return f"Same city · {cfg['sla_same']} h SLA", f"Outside city · {cfg['sla_out']} h SLA"


def apply_sla(o: pd.DataFrame) -> pd.DataFrame:
    """Recalculate SLA columns with the hours chosen on the settings page (never touches the cached data)."""
    cfg = get_settings()
    a, b = route_labels(cfg)
    o = o.copy()
    o["sla_hours"] = np.where(o["same_city"], cfg["sla_same"], cfg["sla_out"])
    o["sla_breached"] = o["aging_hours"] > o["sla_hours"]
    o["route_type"] = np.where(o["same_city"], a, b)
    return o


# --------------------------------------------------------------- filters --
_FILTER_KEYS = ["f_dates", "f_dcity", "f_pcity", "f_status"]


def _persist(key: str) -> None:
    st.session_state[f"_{key}"] = st.session_state[key]


def _reset() -> None:
    for k in _FILTER_KEYS:
        st.session_state.pop(f"_{k}", None)
        st.session_state.pop(k, None)


def _init(key: str, default):
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get(f"_{key}", default)


def _preset(kind: str, dmin: date, dmax: date) -> None:
    start = {"7": max(dmin, dmax - timedelta(days=6)), "30": max(dmin, dmax - timedelta(days=29)),
             "month": max(dmin, dmax.replace(day=1))}.get(kind, dmin)
    st.session_state["f_dates"] = (start, dmax)
    st.session_state["_f_dates"] = (start, dmax)


def filter_bar(o: pd.DataFrame) -> pd.DataFrame:
    """One row of filters above the charts; values persist across pages."""
    o = apply_sla(o)
    dmin, dmax = o["closure_day"].min().date(), o["closure_day"].max().date()
    cities = sorted(o["delivery_city"].unique())
    pcities = sorted(o["pickup_city"].unique())

    _init("f_dates", (dmin, dmax))
    _init("f_dcity", [])
    _init("f_pcity", [])
    _init("f_status", [])

    # a different dataset (or a stale session) must never leave filters that no longer fit
    d = st.session_state["f_dates"]
    if isinstance(d, (tuple, list)) and d:
        lo, hi = d[0], d[-1]
        if lo < dmin or hi > dmax or lo > dmax or hi < dmin:
            lo, hi = max(lo, dmin), min(hi, dmax)
            if lo > hi:
                lo, hi = dmin, dmax
            st.session_state["f_dates"] = st.session_state["_f_dates"] = (lo, hi)
    for k, opts in (("f_dcity", cities), ("f_pcity", pcities), ("f_status", OUTCOME_ORDER)):
        keep = [v for v in st.session_state[k] if v in opts]
        if keep != st.session_state[k]:
            st.session_state[k] = keep

    q = st.columns([0.75, 0.95, 1.0, 1.05, 0.85, 4.4], vertical_alignment="center")
    q[0].markdown("<div class='cb-showing' style='margin:0'>Quick range</div>", unsafe_allow_html=True)
    for col, (kind, lbl) in zip(q[1:5], (("7", "Last 7 days"), ("30", "Last 30 days"),
                                          ("month", "Latest month"), ("all", "All dates"))):
        col.button(lbl, key=f"qr_{kind}", on_click=_preset, args=(kind, dmin, dmax), width="stretch")

    c1, c2, c3, c4, c5 = st.columns([2.1, 2, 2, 2, 0.8], vertical_alignment="bottom")
    with c1:
        st.date_input("Closure date (order_delivery_date)", min_value=dmin, max_value=dmax,
                      key="f_dates", on_change=_persist, args=("f_dates",), format="DD/MM/YYYY")
    with c2:
        st.multiselect("Delivery city", cities, key="f_dcity", placeholder="All cities",
                       on_change=_persist, args=("f_dcity",))
    with c3:
        st.multiselect("Pickup city", pcities, key="f_pcity", placeholder="All cities",
                       on_change=_persist, args=("f_pcity",))
    with c4:
        st.multiselect("Final status", OUTCOME_ORDER, key="f_status", placeholder="All statuses",
                       on_change=_persist, args=("f_status",))
    with c5:
        st.button("Reset", on_click=_reset, width="stretch")

    dates = st.session_state["f_dates"]
    start, end = (dates[0], dates[-1]) if isinstance(dates, (tuple, list)) and dates else (dmin, dmax)
    base = o
    if st.session_state["f_dcity"]:
        base = base[base["delivery_city"].isin(st.session_state["f_dcity"])]
    if st.session_state["f_pcity"]:
        base = base[base["pickup_city"].isin(st.session_state["f_pcity"])]
    if st.session_state["f_status"]:
        base = base[base["outcome"].isin(st.session_state["f_status"])]
    f = base[(base["closure_day"].dt.date >= start) & (base["closure_day"].dt.date <= end)]
    st.session_state["_f_base"], st.session_state["_f_range"] = base, (start, end)

    active = []
    if (start, end) != (dmin, dmax):
        active.append(f"{start:%d %b} – {end:%d %b %Y}")
    for k, lbl in (("f_dcity", "delivery"), ("f_pcity", "pickup"), ("f_status", "status")):
        if st.session_state[k]:
            active.append(f"{lbl}: {', '.join(st.session_state[k])}")
    note = " · ".join(active) if active else "No filters applied"
    if st.session_state.get("_upload") is not None:
        note += " · uploaded data"
    st.markdown(
        f"<div class='cb-showing'>Showing <b>{len(f):,}</b> of {len(o):,} orders · {escape(note)}</div>",
        unsafe_allow_html=True,
    )
    return f


# --------------------------------------------------------------- metrics --
def summarize(f: pd.DataFrame) -> dict:
    n = len(f)
    if n == 0:
        return dict(n=0, delivered=0, returned=0, lost=0, success=0.0, return_rate=0.0, lost_rate=0.0,
                    daily_return=0.0, breaches=0, breach_rate=0.0, avg_aging=0.0, median_aging=0.0)
    delivered = int((f["outcome"] == "Delivered").sum())
    returned = int((f["outcome"] == "Returned").sum())
    lost = int((f["outcome"] == "Lost").sum())
    daily = f.groupby("closure_day")["outcome"].apply(lambda s: (s == "Returned").mean())
    return dict(
        n=n, delivered=delivered, returned=returned, lost=lost,
        success=delivered / n, return_rate=returned / n, lost_rate=lost / n,
        daily_return=float(daily.mean()),
        breaches=int(f["sla_breached"].sum()), breach_rate=float(f["sla_breached"].mean()),
        avg_aging=float(f["aging_hours"].mean()), median_aging=float(f["aging_hours"].median()),
    )


def group_scorecard(f: pd.DataFrame, by: str) -> pd.DataFrame:
    g = f.groupby(by).agg(
        orders=("order_id", "size"),
        delivered=("outcome", lambda s: (s == "Delivered").sum()),
        returned=("outcome", lambda s: (s == "Returned").sum()),
        lost=("outcome", lambda s: (s == "Lost").sum()),
        sla_breaches=("sla_breached", "sum"),
        avg_aging=("aging_hours", "mean"),
        same_city=("same_city", "mean"),
    ).reset_index()
    g["success_rate"] = g["delivered"] / g["orders"]
    g["return_rate"] = g["returned"] / g["orders"]
    g["breach_rate"] = g["sla_breaches"] / g["orders"]
    return g


# ------------------------------------------------------------ html bits --
def inject_css() -> None:
    st.markdown(
        f"""
<style>
html, body, [class*="css"], .stApp {{ font-family: {FONT}; }}
.block-container {{ padding-top: 3.2rem; padding-bottom: 3rem; max-width: 1480px; }}
#MainMenu, .stDeployButton, [data-testid="stAppDeployButton"], [data-testid="stToolbarActions"], [data-testid="stMainMenu"] {{ display: none !important; }}
header[data-testid="stHeader"] {{ background: {PAGE}; border-bottom: 1px solid {GRID}; }}
.cb-eyebrow {{ color: {ACCENT}; font-size: 11px; font-weight: 700; letter-spacing: .14em;
  text-transform: uppercase; margin: 0 0 4px; }}
.cb-title {{ color: {INK}; font-size: 30px; font-weight: 700; letter-spacing: -.01em; margin: 0 0 6px; line-height: 1.15; }}
.cb-sub {{ color: {INK2}; font-size: 13.5px; margin: 0 0 18px; max-width: 980px; line-height: 1.5; }}
.cb-showing {{ color: {INK2}; font-size: 12.5px; margin: 2px 0 14px; }}
.cb-showing b {{ color: {INK}; }}
.cb-grid {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); margin-bottom: 12px; }}
.cb-card {{ background: {SURFACE}; border: 1px solid rgba(255,255,255,.08); border-radius: 12px; padding: 14px 16px 13px; }}
.cb-card .lbl {{ color: {INK2}; font-size: 12.5px; font-weight: 500; display: flex; align-items: center; gap: 7px; }}
.cb-card .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
.cb-card .val {{ color: {INK}; font-size: 28px; font-weight: 650; margin: 6px 0 2px; line-height: 1.1; }}
.cb-card .val.hero {{ font-size: 34px; }}
.cb-card .note {{ color: {INK2}; font-size: 11.5px; line-height: 1.4; }}
.cb-meter {{ height: 6px; border-radius: 3px; margin: 8px 0 6px; overflow: hidden; }}
.cb-meter > span {{ display: block; height: 100%; border-radius: 3px; }}
.cb-h {{ color: {INK}; font-size: 15px; font-weight: 650; margin: 0 0 2px; }}
.cb-hs {{ color: {INK2}; font-size: 12px; margin: 0 0 10px; line-height: 1.45; }}
.cb-seg {{ display: flex; gap: 2px; height: 28px; margin: 6px 0 10px; }}
.cb-seg > div {{ border-radius: 4px; color: #fff; font-size: 12px; font-weight: 600; display: flex;
  align-items: center; padding-left: 8px; white-space: nowrap; overflow: visible; }}
.cb-legend {{ display: flex; gap: 16px; flex-wrap: wrap; color: {INK2}; font-size: 12px; }}
.cb-legend span.k {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; margin-right: 6px; vertical-align: -1px; }}
.cb-legend b {{ color: {INK}; font-weight: 600; }}
.cb-row {{ display: grid; grid-template-columns: 1fr auto; gap: 2px 10px; align-items: baseline; margin: 10px 0 2px; }}
.cb-row .n {{ color: {INK}; font-size: 13px; }}
.cb-row .v {{ color: {INK}; font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; }}
.cb-row .v small {{ color: {INK2}; font-weight: 400; margin-left: 6px; }}
.cb-pill {{ display: inline-block; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
  border: 1px solid; margin-left: 6px; }}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{ background: {SURFACE}; }}
div[data-testid="stContainer"], [data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 12px; }}
[data-testid="stDataFrame"] {{ font-variant-numeric: tabular-nums; }}
.cb-ins {{ list-style: none; margin: 4px 0 0; padding: 0; }}
.cb-ins li {{ display: flex; gap: 10px; align-items: flex-start; color: {INK}; font-size: 13.5px; line-height: 1.5; margin: 0 0 7px; }}
.cb-ins .d {{ width: 8px; height: 8px; border-radius: 50%; margin-top: 7px; flex: none; }}
.cb-tl {{ list-style: none; margin: 8px 0 0 5px; padding: 0; border-left: 2px solid {GRID}; }}
.cb-tl li {{ position: relative; padding: 0 0 14px 18px; color: {INK}; font-size: 13px; line-height: 1.4; }}
.cb-tl li::before {{ content: ""; position: absolute; left: -7px; top: 3px; width: 12px; height: 12px; border-radius: 50%;
  background: var(--c); border: 2px solid {SURFACE}; }}
.cb-tl small {{ display: block; color: {INK2}; font-size: 11.5px; }}
</style>
""",
        unsafe_allow_html=True,
    )
    st.markdown(_anim_css(), unsafe_allow_html=True)


def _anim_css() -> str:
    """Motion layer: entrance animations, hover/press feedback, focus glow. Respects 'reduce motion'."""
    return f"""
<style>
:root {{ --ease: cubic-bezier(.22,.8,.26,1); }}
@keyframes cb-up {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes cb-fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
@keyframes cb-grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
@keyframes cb-pop {{ from {{ opacity: 0; transform: scale(.85); }} to {{ opacity: 1; transform: none; }} }}
@keyframes cb-pulse {{ 0% {{ box-shadow: 0 0 0 0 rgba(220,60,61,.55); }} 70% {{ box-shadow: 0 0 0 10px rgba(220,60,61,0); }}
  100% {{ box-shadow: 0 0 0 0 rgba(220,60,61,0); }} }}
@keyframes cb-sweep {{ from {{ transform: translateX(-120%); }} to {{ transform: translateX(120%); }} }}

/* page header + content entrance (animation-fill-mode: backwards so hover transforms still work afterwards) */
.cb-eyebrow {{ animation: cb-up .45s var(--ease) backwards; }}
.cb-title {{ animation: cb-up .5s var(--ease) .05s backwards; }}
.cb-sub {{ animation: cb-up .5s var(--ease) .1s backwards; }}
.cb-showing {{ animation: cb-fade .5s ease .15s backwards; }}
.cb-card {{ animation: cb-up .5s var(--ease) backwards; position: relative;
  transition: transform .22s var(--ease), border-color .22s ease, box-shadow .22s ease, background-color .22s ease; }}
.cb-grid .cb-card:nth-child(1) {{ animation-delay: .08s; }} .cb-grid .cb-card:nth-child(2) {{ animation-delay: .14s; }}
.cb-grid .cb-card:nth-child(3) {{ animation-delay: .20s; }} .cb-grid .cb-card:nth-child(4) {{ animation-delay: .26s; }}
.cb-grid .cb-card:nth-child(5) {{ animation-delay: .32s; }} .cb-grid .cb-card:nth-child(6) {{ animation-delay: .38s; }}
.cb-grid .cb-card:nth-child(n+7) {{ animation-delay: .44s; }}
.cb-card:hover {{ transform: translateY(-4px); border-color: rgba(242,166,0,.55); background-color: #1e1e1e;
  box-shadow: 0 10px 28px rgba(0,0,0,.42), 0 0 0 1px rgba(242,166,0,.18); }}
.cb-card .val {{ transition: color .2s ease; }}
.cb-card:hover .val {{ color: {ACCENT}; }}
.cb-meter > span {{ transform-origin: left center; animation: cb-grow .9s var(--ease) .25s backwards; }}
.cb-seg > div {{ transform-origin: left center; animation: cb-grow .8s var(--ease) .2s backwards;
  transition: filter .2s ease, transform .2s ease; }}
.cb-seg > div:hover {{ filter: brightness(1.25); transform: scaleY(1.12); }}
.cb-row {{ animation: cb-fade .5s ease backwards; }}
.cb-ins li {{ animation: cb-up .45s var(--ease) backwards; transition: transform .2s ease; }}
.cb-ins li:hover {{ transform: translateX(4px); }}
.cb-ins li:nth-child(1) {{ animation-delay: .10s; }} .cb-ins li:nth-child(2) {{ animation-delay: .17s; }}
.cb-ins li:nth-child(3) {{ animation-delay: .24s; }} .cb-ins li:nth-child(4) {{ animation-delay: .31s; }}
.cb-ins li:nth-child(5) {{ animation-delay: .38s; }} .cb-ins li:nth-child(n+6) {{ animation-delay: .45s; }}
.cb-tl li {{ animation: cb-up .45s var(--ease) backwards; }}
.cb-tl li:nth-child(2) {{ animation-delay: .08s; }} .cb-tl li:nth-child(3) {{ animation-delay: .16s; }}
.cb-tl li:nth-child(4) {{ animation-delay: .24s; }} .cb-tl li:nth-child(n+5) {{ animation-delay: .32s; }}
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"] {{ animation: cb-fade .7s ease .15s backwards; }}
.cb-pill {{ animation: cb-pop .35s var(--ease) backwards; }}

/* alert banner */
.cb-alert {{ display: flex; gap: 12px; align-items: flex-start; background: rgba(220,60,61,.10);
  border: 1px solid rgba(220,60,61,.40); border-left: 4px solid {CRITICAL}; border-radius: 12px;
  padding: 12px 16px; margin: 0 0 14px; color: {INK}; font-size: 13.5px; line-height: 1.5;
  animation: cb-up .5s var(--ease) .1s backwards; }}
.cb-alert .pulse {{ width: 10px; height: 10px; border-radius: 50%; background: {CRITICAL}; margin-top: 6px; flex: none;
  animation: cb-pulse 1.8s ease-out infinite; }}

/* buttons: lift + accent on hover, press on click, light sweep */
button[data-testid^="stBaseButton-secondary"], button[data-testid^="stBaseButton-primary"],
[data-testid="stDownloadButton"] button {{
  position: relative; overflow: hidden;
  transition: transform .18s var(--ease), box-shadow .22s ease, border-color .22s ease, background-color .22s ease, color .22s ease !important; }}
button[data-testid^="stBaseButton-secondary"]:hover, [data-testid="stDownloadButton"] button:hover {{
  transform: translateY(-2px); border-color: {ACCENT} !important; color: {ACCENT} !important;
  box-shadow: 0 6px 18px rgba(242,166,0,.20); }}
button[data-testid^="stBaseButton-primary"]:hover {{ transform: translateY(-2px); box-shadow: 0 8px 22px rgba(242,166,0,.35); filter: brightness(1.08); }}
button[data-testid^="stBaseButton-secondary"]:active, button[data-testid^="stBaseButton-primary"]:active,
[data-testid="stDownloadButton"] button:active {{ transform: translateY(0) scale(.96); box-shadow: none; }}
button[data-testid^="stBaseButton-secondary"]::after, button[data-testid^="stBaseButton-primary"]::after,
[data-testid="stDownloadButton"] button::after {{
  content: ""; position: absolute; inset: 0; pointer-events: none; opacity: 0;
  background: linear-gradient(100deg, transparent 30%, rgba(255,255,255,.14) 50%, transparent 70%); transform: translateX(-120%); }}
button[data-testid^="stBaseButton-secondary"]:hover::after, button[data-testid^="stBaseButton-primary"]:hover::after,
[data-testid="stDownloadButton"] button:hover::after {{ opacity: 1; animation: cb-sweep .7s ease; }}

/* top navigation */
a[data-testid="stTopNavLink"] {{ position: relative; transition: background-color .2s ease, transform .18s var(--ease), color .2s ease; }}
a[data-testid="stTopNavLink"]:hover {{ transform: translateY(-1px); background-color: rgba(242,166,0,.10); }}
a[data-testid="stTopNavLink"]::after {{ content: ""; position: absolute; left: 14%; right: 14%; bottom: 1px; height: 2px;
  border-radius: 2px; background: {ACCENT}; transform: scaleX(0); transition: transform .28s var(--ease); }}
a[data-testid="stTopNavLink"]:hover::after, a[data-testid="stTopNavLink"][aria-current="page"]::after {{ transform: scaleX(1); }}
a[data-testid="stTopNavLink"] [data-testid="stIconMaterial"] {{ transition: transform .22s var(--ease); }}
a[data-testid="stTopNavLink"]:hover [data-testid="stIconMaterial"] {{ transform: scale(1.18) rotate(-6deg); }}

/* inputs: soft border on hover, accent glow on focus */
[data-testid="stMultiSelect"] [role="group"], [data-testid="stSelectbox"] [role="group"], [data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stDateInputField"], [data-testid="stNumberInputContainer"], [data-testid="stTextInputRootElement"] {{
  transition: border-color .2s ease, box-shadow .2s ease, background-color .2s ease; }}
[data-testid="stMultiSelect"] [role="group"]:hover, [data-testid="stSelectbox"] [role="group"]:hover, [data-testid="stSelectbox"] [data-baseweb="select"] > div:hover,
[data-testid="stDateInputField"]:hover, [data-testid="stNumberInputContainer"]:hover, [data-testid="stTextInputRootElement"]:hover {{
  border-color: rgba(242,166,0,.55) !important; }}
[data-testid="stMultiSelect"] [role="group"]:focus-within, [data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stDateInputField"]:focus-within, [data-testid="stNumberInputContainer"]:focus-within, [data-testid="stTextInputRootElement"]:focus-within {{
  border-color: {ACCENT} !important; box-shadow: 0 0 0 3px rgba(242,166,0,.20); }}
[data-testid="stMultiSelectTagsContainer"] span[role="row"], [data-testid="stMultiSelectTagsContainer"] [data-testid="stMultiSelectTag"] {{
  animation: cb-pop .25s var(--ease) backwards; }}

/* map click rows / dataframes: smooth appearance already above */
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation-duration: .001ms !important; animation-delay: 0s !important; animation-iteration-count: 1 !important;
    transition-duration: .001ms !important; }}
}}
</style>
"""


def page_header(eyebrow: str, title: str, sub: str) -> None:
    st.markdown(
        f"<div class='cb-eyebrow'>{escape(eyebrow)}</div><div class='cb-title'>{escape(title)}</div>"
        f"<div class='cb-sub'>{sub}</div>",
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, note: str = "", dot: str | None = None, meter: float | None = None,
             meter_color: str = "#338ced", track: str = "#0e3d7e", hero: bool = False, help: str = "") -> str:
    d = f"<span class='dot' style='background:{dot}'></span>" if dot else ""
    m = ""
    if meter is not None:
        w = max(0.0, min(1.0, meter)) * 100
        m = f"<div class='cb-meter' style='background:{track}'><span style='width:{w:.1f}%;background:{meter_color}'></span></div>"
    tip = f" title='{escape(help, quote=True)}'" if help else ""
    return (f"<div class='cb-card'{tip}><div class='lbl'>{d}{escape(label)}</div>"
            f"<div class='val{' hero' if hero else ''}'>{value}</div>{m}<div class='note'>{note}</div></div>")


def kpi_grid(cards: list[str]) -> None:
    st.markdown(f"<div class='cb-grid'>{''.join(cards)}</div>", unsafe_allow_html=True)


def card_title(title: str, sub: str = "") -> None:
    st.markdown(f"<div class='cb-h'>{escape(title)}</div>" + (f"<div class='cb-hs'>{sub}</div>" if sub else ""),
                unsafe_allow_html=True)


def segmented_bar(parts: list[tuple[str, int, str]]) -> str:
    total = sum(v for _, v, _ in parts) or 1
    blocks, legend = [], []
    for name, v, color in parts:
        if v == 0:
            continue
        share = v / total
        txt = f"{share:.1%}" if share >= 0.07 else ""
        blocks.append(f"<div style='flex:{v} 1 0;background:{color}' title='{escape(name)}: {v:,} ({share:.1%})'>{txt}</div>")
        legend.append(f"<span><span class='k' style='background:{color}'></span>{escape(name)} <b>{v:,}</b>"
                      + ("" if txt else f" · {share:.1%}") + "</span>")
    return f"<div class='cb-seg'>{''.join(blocks)}</div><div class='cb-legend'>{''.join(legend)}</div>"


def severity_color(rate: float, warn: float, crit: float) -> str:
    return CRITICAL if rate >= crit else WARNING if rate >= warn else WITHIN_COLOR


def meter_row(name: str, rate: float, detail: str, color: str) -> str:
    track = {CRITICAL: "#4a1d1d", WARNING: "#4a3a12", WITHIN_COLOR: "#0e3d7e"}.get(color, "#303030")
    return (f"<div class='cb-row'><span class='n'>{escape(name)}</span><span class='v'>{rate:.1%}<small>{detail}</small></span></div>"
            f"<div class='cb-meter' style='background:{track}'><span style='width:{rate*100:.1f}%;background:{color}'></span></div>")


def table_height(n_rows: int) -> int:
    """Height that shows every row of an st.dataframe without inner scrolling."""
    return 35 * (n_rows + 1) + 3


def pct(x: float, d: int = 1) -> str:
    return f"{x*100:.{d}f}%"


# ---------------------------------------------------------------- charts --
CHART_CONFIG = {"displayModeBar": False, "responsive": True}


def style_fig(fig: go.Figure, height: int = 300, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=INK2, size=12),
        margin=dict(l=6, r=10, t=30 if legend else 8, b=6),
        hoverlabel=dict(bgcolor="#262626", bordercolor=AXIS, font=dict(color=INK, family=FONT, size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", title_text="", traceorder="normal",
                    font=dict(color=INK2, size=12), bgcolor="rgba(0,0,0,0)"),
        showlegend=legend,
        bargap=0.3,
        barcornerradius=4,
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK2),
                     title_font=dict(color=INK2, size=12), showgrid=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK2),
                     title_font=dict(color=INK2, size=12), showline=False)
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config=CHART_CONFIG)


def empty_note() -> None:
    st.info("No orders match the current filters.")


def date_span(f: pd.DataFrame) -> tuple[date, date]:
    return f["closure_day"].min().date(), f["closure_day"].max().date()


# --------------------------------------------------------------- shared helpers --
def slug() -> str:
    return APP_NAME.lower().replace(" ", "_")


def csv_button(label: str, df: pd.DataFrame, name: str, key: str | None = None) -> None:
    """Download a table as an Excel-friendly CSV."""
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=f"{slug()}_{name}.csv",
                       mime="text/csv", key=key or f"dl_{name}")


def rider_table(f: pd.DataFrame, dm: pd.DataFrame) -> pd.DataFrame:
    """One row per delivery man with success/return/SLA numbers and the watch-list flag (uses the settings)."""
    cfg = get_settings()
    p = f.groupby("delivery_man_id").agg(
        orders=("order_id", "size"),
        delivered=("outcome", lambda s: (s == "Delivered").sum()),
        returned=("outcome", lambda s: (s == "Returned").sum()),
        lost=("outcome", lambda s: (s == "Lost").sum()),
        breaches=("sla_breached", "sum"),
        avg_aging=("aging_hours", "mean"),
    ).reset_index().merge(dm, on="delivery_man_id", how="left")
    p["success_rate"] = p["delivered"] / p["orders"]
    p["return_ratio"] = p["returned"] / p["orders"]
    p["breach_rate"] = p["breaches"] / p["orders"]
    p["watch"] = (p["tenure_days"] > cfg["watch_days"]) & (p["return_ratio"] > cfg["watch_ret"])
    return p


def insights(f: pd.DataFrame, dm: pd.DataFrame) -> list[tuple[str, str]]:
    """Plain-language findings for the current filter. Each item is (level, html); level = good/warn/bad/info."""
    cfg = get_settings()
    s = summarize(f)
    out: list[tuple[str, str]] = []
    if s["n"] == 0:
        return out
    out.append(("info", f"<b>{s['delivered']:,}</b> of {s['n']:,} orders were delivered (<b>{pct(s['success'])}</b>); "
                        f"{pct(s['return_rate'])} were returned and {pct(s['lost_rate'])} lost."))
    lvl = "bad" if s["breach_rate"] >= .30 else "warn" if s["breach_rate"] >= .15 else "good"
    out.append((lvl, f"<b>{pct(s['breach_rate'])}</b> of orders ({s['breaches']:,}) took longer than their SLA "
                     f"({cfg['sla_same']} h same city, {cfg['sla_out']} h outside the city)."))

    dc = group_scorecard(f, "delivery_city")
    pool = dc[dc["orders"] >= 20]
    if len(pool) >= 2:
        w = pool.sort_values("breach_rate").iloc[-1]
        b = pool.sort_values("success_rate").iloc[-1]
        out.append(("bad" if w["breach_rate"] >= .30 else "warn",
                    f"<b>{w['delivery_city']}</b> has the highest SLA breach rate ({pct(w['breach_rate'])} over "
                    f"{int(w['orders'])} orders, network {pct(s['breach_rate'])})."))
        out.append(("good", f"<b>{b['delivery_city']}</b> has the best delivery success rate ({pct(b['success_rate'])})."))

    g = f.groupby("exception_group").agg(n=("order_id", "size"), ret=("outcome", lambda x: (x == "Returned").mean()))
    if {"No hold", "Customer unreachable hold"} <= set(g.index):
        u, nh = g.loc["Customer unreachable hold"], g.loc["No hold"]
        if u["n"] >= 20 and nh["n"] >= 20 and u["ret"] > nh["ret"]:
            out.append(("warn", f"Orders with a <b>Customer Unreachable</b> hold are returned {pct(u['ret'])} of the time, "
                                f"against {pct(nh['ret'])} with no hold."))

    end = f["closure_day"].max()
    recent = f[f["closure_day"] > end - pd.Timedelta(days=14)]
    before = f[(f["closure_day"] <= end - pd.Timedelta(days=14)) & (f["closure_day"] > end - pd.Timedelta(days=28))]
    if len(recent) >= 30 and len(before) >= 30:
        d = recent["sla_breached"].mean() - before["sla_breached"].mean()
        if abs(d) >= .02:
            out.append(("good" if d < 0 else "bad",
                        f"SLA breach rate {'fell' if d < 0 else 'rose'} by <b>{abs(d) * 100:.1f} pp</b> in the last 14 days "
                        f"of data compared with the 14 days before."))

    p = rider_table(f, dm)
    if len(p) >= 5:
        n_w = int(p["watch"].sum())
        out.append(("warn" if n_w else "good",
                    f"<b>{n_w}</b> of {len(p)} delivery men are on the watch-list (tenure over {cfg['watch_days']} days and "
                    f"return ratio over {cfg['watch_ret']:.0%})."))
    return out


def render_insights(items: list[tuple[str, str]]) -> None:
    colors = {"good": GOOD, "warn": WARNING, "bad": CRITICAL, "info": OUTCOME_COLORS["Delivered"]}
    with st.container(border=True):
        card_title("Key insights", "Written automatically from the current filters. Colour = how much attention it needs.")
        if not items:
            st.caption("Nothing to report for this selection.")
            return
        li = "".join(f"<li><span class='d' style='background:{colors[l]}'></span><span>{t}</span></li>" for l, t in items)
        st.markdown(f"<ul class='cb-ins'>{li}</ul>", unsafe_allow_html=True)


# ------------------------------------------------------------ previous period & alerts --
def previous_period():
    """Orders in the period of equal length right before the current date filter (other filters kept)."""
    base, rng = st.session_state.get("_f_base"), st.session_state.get("_f_range")
    if base is None or rng is None:
        return None, None
    start, end = rng
    n = (end - start).days + 1
    pe = start - timedelta(days=1)
    ps = pe - timedelta(days=n - 1)
    prev = base[(base["closure_day"].dt.date >= ps) & (base["closure_day"].dt.date <= pe)]
    return (prev, (ps, pe)) if len(prev) else (None, (ps, pe))


def delta_text(cur: float, prev: float, kind: str, good_up: bool | None, label: str = "") -> str:
    """Coloured change vs a reference. kind: 'pct' (relative), 'pp' (percentage points) or 'h' (hours)."""
    if kind == "pct":
        d = (cur - prev) / prev if prev else 0.0
        txt = f"{d * 100:+.1f}%"
    elif kind == "pp":
        d = cur - prev
        txt = f"{d * 100:+.1f} pp"
    else:
        d = cur - prev
        txt = f"{d:+.1f} h"
    color = INK2 if (abs(d) < 1e-9 or good_up is None) else (GOOD if (d > 0) == good_up else CRITICAL)
    arrow = "▲" if d > 0 else "▼" if d < 0 else "■"
    return f"<span style='color:{color};font-weight:600'>{arrow} {txt}</span>" + (f" {label}" if label else "")


def alert_banner(f: pd.DataFrame) -> None:
    """A red banner when the SLA breach rate is above the alert level chosen in the settings."""
    cfg = get_settings()
    s = summarize(f)
    if s["n"] < 20 or s["breach_rate"] < cfg["alert"]:
        return
    dc = group_scorecard(f, "delivery_city")
    pool = dc[dc["orders"] >= 10]
    where = ""
    if len(pool):
        w = pool.sort_values("breach_rate").iloc[-1]
        where = f" Worst city: <b>{escape(str(w['delivery_city']))}</b> ({pct(w['breach_rate'])})."
    st.markdown(
        f"<div class='cb-alert'><span class='pulse'></span><div><b>Attention:</b> the SLA breach rate is "
        f"<b>{pct(s['breach_rate'])}</b>, above your alert level of {cfg['alert']:.0%}.{where} "
        f"<span style='color:{INK2}'>(Change the level under Data &amp; settings.)</span></div></div>",
        unsafe_allow_html=True)


def open_order(oid) -> None:
    """Jump to the Order lookup page with this order selected."""
    st.session_state["lk_order"] = oid.item() if hasattr(oid, "item") else oid
    st.switch_page("views/lookup.py")


# ------------------------------------------------------------------------------ map --
CITY_COORDS = {  # (longitude, latitude)
    "Dhaka": (90.4125, 23.8103), "Chattogram": (91.7832, 22.3569), "Sylhet": (91.8687, 24.8949),
    "Khulna": (89.5403, 22.8456), "Rajshahi": (88.6042, 24.3745), "Barishal": (90.3535, 22.7010),
    "Cumilla": (91.1809, 23.4607), "Gazipur": (90.4203, 23.9999), "Mymensingh": (90.4203, 24.7471),
    "Feni": (91.3976, 23.0159), "Bogura": (89.3730, 24.8481), "Narayanganj": (90.5000, 23.6238),
}
_LABEL_POS = {"Dhaka": "middle left", "Gazipur": "top center", "Narayanganj": "middle right", "Barishal": "bottom center",
              "Chattogram": "bottom center", "Cumilla": "middle right", "Feni": "middle right", "Khulna": "bottom center"}
MAP_METRICS = {"Orders": "orders", "SLA breach rate": "breach_rate", "Delivery success rate": "success_rate",
               "Return rate": "return_rate"}


def city_map(dc: pd.DataFrame, metric: str, highlight: str | None = None) -> go.Figure:
    """Bubble map of Bangladesh: bubble area = orders, colour = chosen metric. Works offline (outline is bundled)."""
    from bd_outline import BD_RINGS
    fig = go.Figure()
    for ring in BD_RINGS:
        fig.add_scatter(x=[p[0] for p in ring], y=[p[1] for p in ring], mode="lines", fill="toself",
                        line=dict(color="#3a3a3a", width=1), fillcolor="#151515", hoverinfo="skip", showlegend=False)
    d = dc[dc["delivery_city"].isin(CITY_COORDS)].copy()
    if d.empty:
        return style_fig(fig, 520, legend=False)
    col = MAP_METRICS[metric]
    d = d.sort_values("orders", ascending=False)   # big bubbles first, small ones stay on top and clickable
    d["lon"] = d["delivery_city"].map(lambda c: CITY_COORDS[c][0])
    d["lat"] = d["delivery_city"].map(lambda c: CITY_COORDS[c][1])
    size = 14 + 30 * np.sqrt(d["orders"] / d["orders"].max())
    is_rate = col != "orders"
    scale = {"breach_rate": [[0, "#2370cd"], [.45, "#d28e05"], [1, "#dc3c3d"]],
             "return_rate": [[0, "#2370cd"], [.5, "#d28e05"], [1, "#dc3c3d"]],
             "success_rate": [[0, "#dc3c3d"], [.5, "#d28e05"], [1, "#338ced"]],
             "orders": [[0, "#0e3d7e"], [.5, "#2370cd"], [1, "#6aabf1"]]}[col]
    lines = [dict(color="#ffffff", width=3) if c == highlight else dict(color="#0e0e0e", width=2) for c in d["delivery_city"]]
    fig.add_scatter(
        x=d["lon"], y=d["lat"], mode="markers+text", text=d["delivery_city"],
        textposition=[_LABEL_POS.get(c, "top center") for c in d["delivery_city"]],
        textfont=dict(color=INK, size=11), name="",
        marker=dict(size=size, color=d[col], colorscale=scale, opacity=0.88, line=dict(color=[l["color"] for l in lines],
                    width=[l["width"] for l in lines]),
                    colorbar=dict(thickness=10, outlinewidth=0, tickfont=dict(color=INK2), len=0.6,
                                  tickformat=".0%" if is_rate else "d")),
        customdata=d[["delivery_city", "orders", "success_rate", "return_rate", "breach_rate"]].values,
        hovertemplate="<b>%{customdata[0]}</b><br>Orders %{customdata[1]}<br>Success %{customdata[2]:.1%}"
                      "<br>Returned %{customdata[3]:.1%}<br>SLA breach %{customdata[4]:.1%}<extra></extra>",
        selected=dict(marker=dict(opacity=0.88)), unselected=dict(marker=dict(opacity=0.88)))
    style_fig(fig, 600, legend=False)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), clickmode="event+select", dragmode=False)
    fig.update_xaxes(visible=False, range=[87.7, 93.0], fixedrange=True)
    fig.update_yaxes(visible=False, range=[20.5, 26.8], scaleanchor="x", scaleratio=1 / np.cos(np.radians(23.7)),
                     fixedrange=True)
    return fig


# --------------------------------------------------------------- order lists --
_ORDER_VIEW = ["order_id", "outcome", "pickup_city", "delivery_city", "aging_hours", "sla_hours", "sla_breached",
               "exception_group", "delivery_man_name"]


def orders_table_open(df: pd.DataFrame, key: str, csv_name: str | None = None) -> None:
    """A list of orders. Click the box at the left of a row, then use the button to open it in Order lookup."""
    cols = [c for c in _ORDER_VIEW if c in df.columns]
    view = df[cols].sort_values("aging_hours", ascending=False).reset_index(drop=True)
    ev = st.dataframe(
        view, hide_index=True, width="stretch", height=min(table_height(len(view)), 390),
        on_select="rerun", selection_mode="single-row", key=key,
        column_config={
            "order_id": st.column_config.NumberColumn("Order", format="%d"), "outcome": "Outcome",
            "pickup_city": "Pickup city", "delivery_city": "Delivery city",
            "aging_hours": st.column_config.NumberColumn("Aging (h)", format="%.1f"),
            "sla_hours": st.column_config.NumberColumn("SLA (h)", format="%d"),
            "sla_breached": st.column_config.CheckboxColumn("Over SLA"),
            "exception_group": "Hold / change", "delivery_man_name": "Delivery man"})
    rows = ev.selection.rows
    left, right = st.columns([2.2, 1])
    if rows:
        oid = view.iloc[rows[0]]["order_id"]
        if left.button(f"Open order {int(oid)} in Order lookup  →", key=f"{key}_open", type="primary"):
            open_order(oid)
    else:
        left.caption("Tip: tick the box at the left of a row to open that order in Order lookup.")
    if csv_name:
        with right:
            csv_button("Download these orders (CSV)", view, csv_name, key=f"{key}_csv")
