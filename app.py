# app.py — NFIRS Incident Finder (DuckDB + Parquet)
import os
from pathlib import Path
import duckdb
import streamlit as st
import pandas as pd

# ---------- Config ----------
PARQUET_DIR = Path(r"C:\Users\lucas.lyons\OneDrive - Skydio Inc\Datasets\Fire\NFIRSParquetFull")

st.set_page_config(page_title="NFIRS Incident Finder", layout="wide")
st.title("NFIRS Incident Finder")

# ---------- Connection (cached) ----------
@st.cache_resource
def get_con():
    con = duckdb.connect()
    con.execute("SET threads TO 4;")
    return con

con = get_con()

PARQ = f"{PARQUET_DIR.as_posix()}/**/*.parquet"

# Dept name is definitively n_name1
DEPT_EXPR  = "NULLIF(TRIM(fire_dept_name1),'')"

# Keep state fallback (your dataset has both sometimes)
STATE_EXPR = "COALESCE(NULLIF(TRIM(state),''), NULLIF(TRIM(State_1),''))"


#quick debug
with st.expander("Debug (counts)"):
    try:
        total = con.execute(
            "SELECT COUNT(*) FROM parquet_scan(?)",
            [f"{PARQUET_DIR.as_posix()}/**/*.parquet"]
        ).fetchone()[0]
        st.write(f"Total rows in Parquet: {total:,}")

        cols = con.execute(
            "DESCRIBE SELECT * FROM parquet_scan(?)",
            [f"{PARQUET_DIR.as_posix()}/**/*.parquet"]
        ).fetchdf()
        st.write("Columns:", ", ".join(cols["column_name"].tolist()))

        top_depts = con.execute(
            f"""
            SELECT {DEPT_EXPR} AS dept, COUNT(*) AS n
            FROM parquet_scan(?)
            WHERE {DEPT_EXPR} IS NOT NULL
            GROUP BY 1
            ORDER BY n DESC
            LIMIT 10
            """,
            [PARQ]
        ).fetchdf()
        st.write("Top dept names sample:", top_depts)
    except Exception as e:
        st.error(f"Debug error: {e}")

#ye old quick peek
peek = con.execute(
    f"""
    SELECT {DEPT_EXPR} AS dept, {STATE_EXPR} AS st
    FROM parquet_scan(?)
    WHERE {DEPT_EXPR} IS NOT NULL
    LIMIT 10
    """,
    [PARQ]
).fetchdf()
st.write("Peek rows:", peek)


# ---------- Sidebar filters ----------
st.sidebar.header("Filters")
state_filter = st.sidebar.text_input("State (optional, e.g., MT, CA)", "").strip().upper()
row_limit = int(st.sidebar.number_input("Max rows", 100, 100_000, 5000, step=1000))

# ---------- Dept lookup (type-ahead) ----------
st.subheader("Find a Fire Department")

q = st.text_input("Type a few letters (case-insensitive):", value="", help="e.g., 'win', 'roa', 'boston'")

suggestions = []
selected = None

suggestions = []
if len(q) >= 2:
    like = f"%{q}%"
    if state_filter:
        suggestions = con.execute(
            f"""
            SELECT DISTINCT {DEPT_EXPR} AS dept
            FROM parquet_scan(?)
            WHERE {DEPT_EXPR} ILIKE ? AND {STATE_EXPR} = ?
            ORDER BY dept
            LIMIT 25;
            """,
            [PARQ, like, state_filter]
        ).fetchdf()["dept"].dropna().tolist()
    else:
        suggestions = con.execute(
            f"""
            SELECT DISTINCT {DEPT_EXPR} AS dept
            FROM parquet_scan(?)
            WHERE {DEPT_EXPR} ILIKE ?
            ORDER BY dept
            LIMIT 25;
            """,
            [PARQ, like]
        ).fetchdf()["dept"].dropna().tolist()

if suggestions:
    selected = st.selectbox("Select a department:", suggestions)
elif len(q) >= 2:
    st.info("No close matches found. Try another few letters or add a State.")

# ---------- Run query once a department is chosen ----------
where = f"{DEPT_EXPR} = ?"
params = [PARQ, selected]
if state_filter:
    where += f" AND {STATE_EXPR} = ?"
    params.append(state_filter)

sql = f"""
    SELECT
        incident_id,
        {DEPT_EXPR}  AS fire_dept_name,
        incident_date,
        incidenttypecode_description,
        {STATE_EXPR} AS state,
        CAST(NULLIF(TRIM(latitude),  '') AS DOUBLE)  AS latitude,
        CAST(NULLIF(TRIM(longitude), '') AS DOUBLE)  AS longitude,
        fdid
    FROM parquet_scan(?)
    WHERE {where}
    LIMIT {row_limit};
"""
df = con.execute(sql, params).fetchdf()
st.dataframe(df, use_container_width=True)


