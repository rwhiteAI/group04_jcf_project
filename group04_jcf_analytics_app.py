"""Group 04 - JCF Analytics App (Streamlit).
Run from the project root:
    .\\venv\\Scripts\\python.exe -m streamlit run group04_jcf_analytics_app.py
Reads the warehouse built by group04_pipeline.py and pipeline/build_gold.py.
"""
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

DB_PATH = Path(__file__).parent / "group04_jcf_warehouse.duckdb"
DATA_DIR = Path(__file__).parent / "data"
BRONZE, SILVER, GOLD = "group04_bronze", "group04_silver", "group04_gold"

# Palette: Jamaican flag, kept restrained
GREEN, GOLD_C, RED, MUTED = "#1E8449", "#E8B800", "#C0392B", "#8A9A91"

st.set_page_config(page_title="JCF Analytics", page_icon="🛡️", layout="wide")

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Public+Sans:wght@400;500;600&display=swap');
html { scroll-behavior: smooth; }
html, body, [class*="css"], .stMarkdown, button { font-family: 'Public Sans', sans-serif; }
.block-container { padding-top: 1.6rem; max-width: 1200px; }

.flag-strip { height: 6px; border-radius: 3px 3px 0 0;
  background: linear-gradient(90deg, #000 0 33.3%, #E8B800 33.3% 66.6%, #1E8449 66.6% 100%); }
.hero { background: #0E3B26; padding: 26px 32px 24px; border-radius: 0 0 6px 6px; margin-bottom: 26px; }
.hero h1 { font-family: 'Newsreader', serif; font-weight: 600; font-size: 2.3rem;
  margin: 0; color: #fff !important; letter-spacing: -0.01em; }
.hero p { margin: 6px 0 0; color: rgba(255,255,255,.82); font-size: 1rem; max-width: 60ch; }
.hero .stamp { margin-top: 14px; font-size: .82rem; color: #E8B800; }

.kpi { padding: 2px 0 2px 20px; border-left: 1px solid rgba(128,128,128,.35); }
.kpi.first { border-left: none; padding-left: 0; }
.kpi .label { font-size: .85rem; opacity: .72; }
.kpi .value { font-family: 'Newsreader', serif; font-weight: 600; font-size: 2.3rem; line-height: 1.15; }
.kpi .sub { font-size: .85rem; font-weight: 500; }
.kpi .good { color: #2E9E5B; } .kpi .bad { color: #D64545; } .kpi .flat { opacity: .72; }

.sec { font-family: 'Newsreader', serif; font-weight: 600; font-size: 1.5rem; margin: 34px 0 2px; }
.sec-sub { opacity: .72; font-size: .92rem; margin-bottom: 14px; max-width: 75ch; }
button[data-baseweb="tab"] { font-weight: 600; font-size: 1rem; }
</style>
""",
    unsafe_allow_html=True,
)


# ---------- data access ----------
@st.cache_data(show_spinner=False, ttl=300)
def run_query(sql: str) -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def money(x: float) -> str:
    return f"${x:,.0f}"


def kpi(label: str, value: str, sub: str = "", tone: str = "flat", first: bool = False) -> None:
    cls = "kpi first" if first else "kpi"
    st.markdown(
        f'<div class="{cls}"><div class="label">{label}</div><div class="value">{value}</div>'
        f'<div class="sub {tone}">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def section(title: str, sub: str) -> None:
    st.markdown(f'<div class="sec">{title}</div><div class="sec-sub">{sub}</div>', unsafe_allow_html=True)


# ---------- header ----------
if not DB_PATH.exists():
    st.error(f"Warehouse not found: {DB_PATH.name}. Run group04_pipeline.py and pipeline/build_gold.py first.")
    st.stop()

loaded = run_query(f"SELECT max(ingested_at) AS t FROM {BRONZE}.b_traffic_fines")["t"][0]
st.markdown(
    f'<div class="flag-strip"></div><div class="hero"><h1>JCF Analytics</h1>'
    f"<p>Crime, traffic fines and case resolution across the Jamaica Constabulary Force.</p>"
    f'<div class="stamp">Data loaded {pd.Timestamp(loaded):%d %b %Y, %H:%M}</div></div>',
    unsafe_allow_html=True,
)

tab_bronze, tab_silver, tab_gold = st.tabs(["Bronze: raw data", "Silver: person history", "Gold: insights"])


# ---------- GOLD ----------
CATEGORY_LABELS = {
    "grand_total": "All crime",
    "murder": "Murder",
    "shooting": "Shooting",
    "persons_injured": "Persons injured",
    "rape": "Rape",
    "robbery": "Robbery",
    "break_in": "Break-ins",
}


def gold_view() -> None:
    crime = run_query(f"SELECT * FROM {GOLD}.fact_divisional_crime")
    rank = run_query(f"SELECT * FROM {GOLD}.v_division_crime_ranking")
    fines = run_query(f"SELECT * FROM {GOLD}.v_fine_escalation ORDER BY fine_amount_jmd, cons_num")
    res = run_query(f"SELECT * FROM {GOLD}.v_resolution_analytics")
    for col in ("fine_amount_jmd", "running_total_fines", "moving_avg_3"):
        fines[col] = fines[col].astype(float)

    # --- KPI strip ---
    t25, t26 = crime["grand_total_2025"].sum(), crime["grand_total_2026"].sum()
    chg = (t26 - t25) / t25 * 100
    hot = crime.loc[crime["murder_2026"].idxmax()]
    top_fine = fines.loc[fines["fine_amount_jmd"].idxmax()]
    solved, cases = res["resolved_cases"].sum(), res["total_cases"].sum()

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi("Reported incidents, 2026", f"{int(t26):,}",
            f"{'Down' if chg < 0 else 'Up'} {abs(chg):.1f}% from {int(t25):,} in 2025",
            "good" if chg < 0 else "bad", first=True)
    with c2:
        kpi("Highest murder count", hot["division"], f"{int(hot['murder_2026'])} murders in 2026", "bad")
    with c3:
        kpi("Highest traffic fine", money(top_fine["fine_amount_jmd"]),
            str(top_fine["description"])[:34] + "...", "flat")
    with c4:
        kpi("Cases resolved", f"{solved / cases * 100:.0f}%", f"{int(solved)} of {int(cases)} tracked persons", "good")

    # --- 1. Division crime ranking ---
    section("How divisions compare", "Each division's 2026 count against 2025, with its rank and share of the national total.")
    cat = st.radio("Crime type", list(CATEGORY_LABELS), format_func=CATEGORY_LABELS.get,
                   horizontal=True, label_visibility="collapsed")
    sub = rank[rank["crime_category"] == cat].copy()

    left, right = st.columns([3, 2], gap="large")
    with left:
        plot = sub.sort_values("cnt_2026")
        fig = go.Figure()
        fig.add_bar(y=plot["division"], x=plot["cnt_2025"], name="2025", orientation="h", marker_color=GOLD_C)
        fig.add_bar(y=plot["division"], x=plot["cnt_2026"], name="2026", orientation="h", marker_color=GREEN,
                    text=plot["cnt_2026"], textposition="outside")
        fig.update_layout(barmode="group", height=440, margin=dict(l=0, r=30, t=30, b=0),
                          legend=dict(orientation="h", y=1.07, x=0), xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig)
    with right:
        table = sub.sort_values(["rk", "division"])[
            ["rk", "drk", "division", "cnt_2026", "change_pct", "share_pct_2026"]]
        table.columns = ["Rank", "Dense rank", "Division", "2026", "Change %", "Share %"]
        st.dataframe(table, hide_index=True, height=440)

    # --- 2. Fine escalation ---
    section("How traffic fines escalate",
            "Offences ordered from the lowest to the highest fine. The line shows the running total and the dashed line a 3-offence moving average.")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    x = fines["cons_num"].astype(str)
    fig.add_bar(x=x, y=fines["fine_amount_jmd"], name="Fine", marker_color=GOLD_C,
                customdata=fines["description"], hovertemplate="%{customdata}<br>%{y:$,.0f}<extra>Fine</extra>")
    fig.add_scatter(x=x, y=fines["moving_avg_3"], name="3-offence average", mode="lines",
                    line=dict(color=MUTED, dash="dash"), hovertemplate="%{y:$,.0f}<extra>Average</extra>")
    fig.add_scatter(x=x, y=fines["running_total_fines"], name="Running total", mode="lines+markers",
                    line=dict(color=GREEN, width=3), hovertemplate="%{y:$,.0f}<extra>Running total</extra>",
                    secondary_y=True)
    fig.update_xaxes(type="category", title_text="Offence number, ordered by fine")
    fig.update_yaxes(title_text="Fine (JMD)", secondary_y=False, tickprefix="$")
    fig.update_yaxes(title_text="Running total (JMD)", secondary_y=True, tickprefix="$", showgrid=False)
    fig.update_layout(height=430, margin=dict(l=0, r=0, t=30, b=0), legend=dict(orientation="h", y=1.1, x=0))
    st.plotly_chart(fig)
    with st.expander("See every offence"):
        t = fines[["penalty_tier", "cons_num", "description", "points", "fine_amount_jmd",
                   "running_total_fines", "moving_avg_3"]].copy()
        t.columns = ["Tier", "Offence no.", "Description", "Points", "Fine", "Running total", "3-offence average"]
        st.dataframe(t, hide_index=True)

    # --- 3. Resolution ---
    section("How many cases are resolved",
            "Wanted persons count as resolved when apprehended, missing persons when located safe. Based on each person's current status.")
    div = res.groupby("division", as_index=False).agg(total=("total_cases", "sum"), resolved=("resolved_cases", "sum"))
    div["open"] = div["total"] - div["resolved"]
    div["rate"] = div["resolved"] / div["total"] * 100
    div = div.sort_values(["resolved", "total", "division"], ascending=[True, True, False])

    left, right = st.columns([3, 2], gap="large")
    with left:
        fig = go.Figure()
        fig.add_bar(y=div["division"], x=div["resolved"], name="Resolved", orientation="h", marker_color=GREEN,
                    customdata=div["rate"], hovertemplate="%{x} resolved (%{customdata:.0f}%)<extra></extra>")
        fig.add_bar(y=div["division"], x=div["open"], name="Still open", orientation="h", marker_color=MUTED,
                    hovertemplate="%{x} still open<extra></extra>")
        fig.update_layout(barmode="stack", height=430, margin=dict(l=0, r=0, t=30, b=0),
                          legend=dict(orientation="h", y=1.07, x=0), xaxis_title="Persons", yaxis_title=None,
                          xaxis=dict(dtick=1))
        st.plotly_chart(fig)
    with right:
        rt = res.groupby("record_type").agg(total=("total_cases", "sum"), resolved=("resolved_cases", "sum"))
        for rtype, label in (("WANTED", "Wanted persons apprehended"), ("MISSING", "Missing persons located safe")):
            tot = int(rt["total"].get(rtype, 0))
            done = int(rt["resolved"].get(rtype, 0))
            kpi(label, f"{done} of {tot}", f"{done / tot * 100:.0f}% resolved" if tot else "No cases",
                "good" if done else "flat", first=True)
            st.write("")
        st.caption("Resolution rates are based on very few records per division, so single cases move them sharply.")


# ---------- SILVER ----------
STATUS_COLORS = {"WANTED": RED, "APPREHENDED": GREEN, "MISSING": GOLD_C, "LOCATED_SAFE": "#48A9A6"}


def silver_view() -> None:
    h = run_query(f"SELECT * FROM {SILVER}.s_person_history ORDER BY person_id, record_type, valid_from")
    h["state"] = h["is_current"].map({True: "Active", False: "Expired"})

    section("Look up a person's status history",
            "Every status change is kept as its own version. The active version is the person's current status, "
            "and expired versions are earlier statuses that were closed when something changed.")
    c1, c2, c3 = st.columns([2, 2, 2], gap="large")
    with c1:
        name = st.text_input("Search by name", placeholder="For example Dave or Tiana")
    with c2:
        div = st.selectbox("Division", ["All divisions"] + sorted(h["division"].dropna().unique()))
    with c3:
        show = st.radio("Show", ["All versions", "Active only", "Expired only"], horizontal=True)

    f = h
    if name.strip():
        f = f[f["person_name"].str.contains(name.strip(), case=False, na=False, regex=False)]
    if div != "All divisions":
        f = f[f["division"] == div]
    if show == "Active only":
        f = f[f["is_current"]]
    elif show == "Expired only":
        f = f[~f["is_current"]]

    if f.empty:
        st.info("No records match these filters. Clear the name search or choose All divisions.")
        return
    f = f.copy()

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi("Persons shown", f"{f['person_id'].nunique()}", "", first=True)
    with k2:
        kpi("Active versions", f"{int(f['is_current'].sum())}", "Current status", "good")
    with k3:
        kpi("Expired versions", f"{int((~f['is_current']).sum())}", "Earlier statuses", "flat")
    with k4:
        kpi("Status changes", f"{int((f['change_source'] == 'CDC').sum())}", "Recorded from change events", "flat")

    # Timeline: open (current) versions are drawn to just past the latest date in the data
    open_end = h["valid_from"].max() + pd.Timedelta(days=7)
    f["end"] = f["valid_to"].fillna(open_end)
    f["label"] = f["person_name"] + " (" + f["person_id"].astype(str) + ")"
    f["Status"] = f["current_status"]
    fig = px.timeline(f, x_start="valid_from", x_end="end", y="label", color="Status",
                      color_discrete_map=STATUS_COLORS, hover_name="person_name",
                      hover_data={"state": True, "division": True, "valid_from": "|%d %b %Y %H:%M",
                                  "end": False, "label": False, "Status": False})
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title=None)
    fig.update_layout(height=max(260, 48 * f["label"].nunique() + 120), margin=dict(l=0, r=0, t=20, b=0),
                      legend=dict(orientation="h", y=1.12, x=0, title_text=""))
    st.plotly_chart(fig)
    st.caption("Bars that run to the right edge are the active version. Shorter bars are expired versions.")

    t = f.copy()
    t["valid_from"] = t["valid_from"].dt.strftime("%d %b %Y %H:%M")
    t["valid_to"] = t["valid_to"].dt.strftime("%d %b %Y %H:%M").fillna("Current")
    t = t[["person_id", "person_name", "record_type", "division", "current_status", "previous_status",
           "valid_from", "valid_to", "state", "change_source"]].fillna("")
    t.columns = ["ID", "Name", "Type", "Division", "Status", "Previous status", "From", "To", "State", "Source"]
    styled = t.style.apply(
        lambda r: ["background-color: rgba(30,132,73,.18)" if r["State"] == "Active" else "" for _ in r], axis=1)
    st.dataframe(styled, hide_index=True)


# ---------- BRONZE ----------
BRONZE_TABLES = [
    ("b_traffic_fines", "jcf_traffic_fines.csv"),
    ("b_division_crime_stats", "jcf_division_crime_stats.json"),
    ("b_raw_wanted_persons", "jcf_persons_operational.duckdb"),
    ("b_raw_missing_persons", "jcf_persons_operational.duckdb"),
    ("b_cdc_person_status_events", "jcf_persons_operational.duckdb"),
]


@st.cache_data(show_spinner=False, ttl=300)
def source_row_counts() -> dict:
    """Count rows straight from the original source files in data/ (for verification)."""
    counts: dict = {}
    try:
        con = duckdb.connect()
        csv_path = (DATA_DIR / "jcf_traffic_fines.csv").as_posix()
        json_path = (DATA_DIR / "jcf_division_crime_stats.json").as_posix()
        counts["b_traffic_fines"] = con.execute(
            f"SELECT count(*) FROM read_csv('{csv_path}', header=true, all_varchar=true)").fetchall()[0][0]
        counts["b_division_crime_stats"] = con.execute(
            f"SELECT count(*) FROM read_json('{json_path}', format='array')").fetchall()[0][0]
        con.close()
        src = duckdb.connect(str(DATA_DIR / "jcf_persons_operational.duckdb"), read_only=True)
        for t in ("raw_wanted_persons", "raw_missing_persons", "cdc_person_status_events"):
            counts[f"b_{t}"] = src.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0]
        src.close()
    except Exception:
        pass  # source files not available, the check column shows n/a
    return counts


def bronze_view() -> None:
    section("Check the raw data landed correctly",
            "Bronze holds each source exactly as received, plus two audit columns: when it was loaded and which file it came from.")
    sql = " UNION ALL ".join(
        f"SELECT '{t}' AS tbl, count(*) AS n, max(ingested_at) AS loaded, min(source_filename) AS src "
        f"FROM {BRONZE}.{t}" for t, _ in BRONZE_TABLES)
    stats = run_query(sql).set_index("tbl")
    src_counts = source_row_counts()

    rows = []
    for t, file in BRONZE_TABLES:
        n = int(stats.loc[t, "n"])
        s = src_counts.get(t)
        check = "n/a" if s is None else ("Match" if s == n else "Mismatch")
        rows.append({"Table": t, "Source file": stats.loc[t, "src"], "Source rows": s, "Bronze rows": n,
                     "Check": check, "Loaded at": pd.Timestamp(stats.loc[t, "loaded"]).strftime("%d %b %Y %H:%M:%S")})
    summary = pd.DataFrame(rows)

    matched = int((summary["Check"] == "Match").sum())
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi("Tables loaded", f"{len(summary)}", "Bronze layer", first=True)
    with k2:
        kpi("Raw rows stored", f"{int(summary['Bronze rows'].sum()):,}", "Across all tables")
    with k3:
        kpi("Counts verified", f"{matched} of {len(summary)}", "Bronze rows equal source rows",
            "good" if matched == len(summary) else "bad")
    with k4:
        kpi("Latest load", pd.Timestamp(stats["loaded"].max()).strftime("%d %b %Y"),
            pd.Timestamp(stats["loaded"].max()).strftime("%H:%M:%S"))

    st.write("")
    styled = summary.style.apply(
        lambda r: ["color: #2E9E5B; font-weight: 600" if c == "Check" and r["Check"] == "Match"
                   else ("color: #D64545; font-weight: 600" if c == "Check" and r["Check"] == "Mismatch" else "")
                   for c in r.index], axis=1)
    st.dataframe(styled, hide_index=True)

    section("Inspect a raw table", "Values are untouched. For example, the fines still carry their $ signs and commas.")
    choice = st.selectbox("Table", [t for t, _ in BRONZE_TABLES], label_visibility="collapsed")
    df = run_query(f"SELECT * FROM {BRONZE}.{choice}")
    for c in df.columns:  # nested JSON (STRUCT) columns show as text
        if df[c].map(lambda v: isinstance(v, dict)).any():
            df[c] = df[c].astype(str)
    st.caption(f"{len(df)} rows and {len(df.columns)} columns. The last two columns, ingested_at and source_filename, are the audit trail.")
    st.dataframe(df, hide_index=True)


# ---------- tabs ----------
with tab_bronze:
    bronze_view()
with tab_silver:
    silver_view()
with tab_gold:
    gold_view()
