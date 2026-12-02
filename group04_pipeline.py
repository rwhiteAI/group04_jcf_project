import argparse 
import os 
import sys 
from datetime import datetime
from pathlib import Path 
import duckdb 

GROUP = os.getenv("JCF_GROUP_ID", "group04")
BRONZE, SILVER, GOLD = f"{GROUP}_bronze", f"{GROUP}_silver", f"{GROUP}_gold"
DB_FILE = f"{GROUP}_jcf_warehouse.duckdb"

SRC_CSV = "jcf_traffic_fines.csv"
SRC_JSON = "jcf_division_crime_stats.json"
SRC_DUCK = "jcf_persons_operational.duckdb"

def q(path) -> str:
    """Escape a pathe for use inside a SQL string literal."""
    return str(path).replace("'", "''")

#Phase 1 - Bronze 
def land(con, table: str, select_sql: str, source_name:str, run_ts: str) -> None: 
    """ Land one source into group04_bronze.<table> with no transformation, adding ingesting_at + source_filename. Append-only: if this source file was already loaded, the load is skipped(re-running never duplicates or rewrites rows)."""
    full = f"{BRONZE}.{table}"
    stamped = (
        f"SELECT src.*, TIMESTAMP '{run_ts}' AS ingested_at, "
        f"'{q(source_name)}' AS source_filename FROM ({select_sql}) AS src"
    )
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_catalog = current_database() AND table_schema = ? AND table_name = ?",
        [BRONZE, table],
    ).fetchone()[0]

    if not exists:
        con.execute(f"CREATE TABLE {full} AS {stamped}")
        action = "created"
    else:
        already = con.execute(
            f"SELECT count(*) FROM {full} WHERE source_filename = ?", [source_name]).fetchone()[0]
        if already:
            action = "skipped (already loaded)"
        else: 
            con.execute(f"INSERT INTO {full} {stamped}")
            action = "appended"
    n = con.execute(f"SELECT count(*) FROM {full}").fetchone()[0]
    print(f" [bronze] {full:<52} {action:<26} rows={n}")

def run_bronze(con, data_dir: Path) -> None: 
    print(f"\n Phase 1: BRONZE ({BRONZE}) ")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {BRONZE}")
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")

    # 1) CSV - everything stays VARCHAR 
    land(
        con, "b_traffic_fines",
        f"SELECT * FROM read_csv('{q(data_dir / SRC_CSV)}', header = true, all_varchar = true)",
        SRC_CSV, run_ts, 
    )
    # 2) JSON - read as-is; stats_2025/stats_2026 stay Struct columns
    land(
        con, "b_division_crime_stats",
        f"SELECT * FROM read_json('{q(data_dir / SRC_JSON)}', format = 'array')",
        SRC_JSON, run_ts, 
    )
    # 3) Operational Duckdb tables 
    con.execute(f"ATTACH '{q(data_dir / SRC_DUCK)}' AS src_ops (READ_ONLY)")
    try:
        for src_table in ("raw_wanted_persons", "raw_missing_persons", "cdc_person_status_events"):
            land(
                con, f"b_{src_table}", f"SELECT * FROM src_ops.main.{src_table}", SRC_DUCK, run_ts,
            )
    finally:
        con.execute("DETACH src_ops")

#Phase 2 - Silver 
def silver_traffic_fines(con) -> None: 
    """Strip '$' , ',' and whitespace; enforce types; drop phantom rows."""
    con.execute(f""" CREATE OR REPLACE TABLE {SILVER}.s_traffic_fines AS WITH cleaned AS (
        SELECT
            TRY_CAST(trim(CONS_NUM) AS INTEGER) AS cons_num,
            NULLIF(trim(DESCRIPTION), '') AS description,
            TRY_CAST(regexp_replace(trim(FINE_AMOUNT), '[^0-9.]', '', 'g')
                    AS DECIMAL(12,2)) AS fine_amount_jmd,
            TRY_CAST(trim(POINTS) AS INTEGER) AS points,
            CASE upp
            er (trim(MCA))
                WHEN 'Y' THEN TRUE WHEN 'YES' THEN TRUE
                WHEN 'N' THEN FALSE WHEN 'NO' THEN FALSE
            END AS mca,
            NULLIF(trim(SECTION_OF_RTA), '') AS section_of_rta,
            ingested_at,
            source_filename
        FROM {BRONZE}.b_traffic_fines
    )
    SELECT * 
    FROM cleaned 
    WHERE cons_num is NOT NULL  -- phantom/blank rows
        AND description IS NOT NULL 
    QUALIFY row_number() OVER (PARTITION BY cons_num ORDER BY ingested_at DESC) = 1
    """)

def silver_division_crime(con) -> None:
    """Relationalize nested JSON: one row per division x year (+ a long version)."""
    year_selects = []
    for yr in (2025, 2026):
        pct = (
            "TRY_CAST(replace(replace(trim(pct_change_total), '%', ''), '+', '') AS DECIMAL(6,2))"
            if yr == 2026 else "CAST(NULL AS DECIMAL(6,2))"
        )
        year_selects.append(f"""
        SELECT trim(division) AS division,
               {yr} AS stat_year,
               CAST(stats_{yr}.murder AS INTEGER) AS murder,
               CAST(stats_{yr}.shooting AS INTEGER) AS shooting,
               CAST(stats_{yr}.persons_injured AS INTEGER) AS persons_injured,
               CAST(stats_{yr}.rape AS INTEGER) AS rape,
               CAST(stats_{yr}.robbery AS INTEGER) AS robbery,
               CAST(stats_{yr}.break_in AS INTEGER) AS break_in,
               CAST(stats_{yr}.grand_total AS INTEGER) AS grand_total,
               {pct} AS reported_pct_change_total,
               ingested_at, source_filename
        FROM {BRONZE}.b_division_crime_stats
        WHERE division is NOT NULL AND trim(division) <> '' """)
    con.execute(
        f"CREATE OR REPLACE TABLE {SILVER}.s_division_crime_stats AS " + " UNION ALL ".join(year_selects)
    )

    con.execute(f"""
    CREATE OR REPLACE TABLE {SILVER}.s_division_crime_stats_long AS 
    SELECT division, stat_year, crime_category, incident_count
    FROM {SILVER}.s_division_crime_stats
    UNPIVOT (incident_count FOR crime_category IN (murder, shooting, person_injured, rape, robbery, break_in, grand_total)) """)

def silver_persons(con) -> None: 
    """Clean the three operational tables (trim, type, filter phantom rows, dedupe)."""
    #Names are only trimmed Not recased
    con.execute(f"""
    CREATE OR REPLACE TABLE {SILVER}.s_wanted_persons AS 
    SELECT trim(CAST(person_id AS VARCHAR)) AS person_id,
           trim(name) AS person_name,
           NULLIF(trim(offence), '') AS offence,
           NULLIF(trim(division), '') AS division, 
           TRY_CAST(date_listed AS TIMESTAMP) AS date_listed, 
           upper(trim(status)) AS status, 
           ingested_at, source_filename
    FROM {BRONZE}.b_raw_wanted_persons
    WHERE person_id IS NOT NULL AND name IS NOT NULL AND trim(name) <> ''
    QUALIFY row_number() OVER(PARTITION BY trim(CAST(person_id AS VARCHAR))ORDER BY ingested_at DESC) = 1
    """)

    con.execute(f"""
    CREATE OR REPLACE TABLE {SILVER}.s_missing_persons AS 
    SELECT trim(CAST(person_id AS VARCHAR)) AS person_id,
           trim(name) AS person_name,
           NULLIF(lower(trim(gender)), '') AS gender,
           TRY_CAST(trim(CAST(age AS VARCHAR)) AS INTEGER) AS age,
           NULLIF(trim(division), '') AS division,
           TRY_CAST(date_reported AS TIMESTAMP) AS date_reported, 
           upper(trim(status)) AS status, 
           ingested_at, source_filename
    FROM {BRONZE}.b_raw_missing_persons
    WHERE person_id IS NOT NULL AND name IS NOT NULL AND trim(name) <> ''
    QUALIFY row_number() OVER (PARTITION BY trim(CAST(person_id AS VARCHAR))ORDER BY ingested_at DESC) = 1
    """)

    #offence_or_age is a mixed meeaning column - age for missing , offence for wanted 
    con.execute(f"""
    CREATE OR REPLACE TABLE {SILVER}.s_cdc_person_status_events AS WITH base AS (
    SELECT trim(CAST(event_id AS VARCHAR)) AS event_id,
            trim(CAST(person_id AS VARCHAR)) AS person_id, 
            upper(trim(record_type)) AS record_type, 
            NULLIF(trim(CAST(offence_or_age AS VARCHAR)), '') AS offence_or_age, 
            NULLIF(trim(division), '') AS division, 
            NULLIF(NULLIF(upper(trim(previous_status)), ''), 'NONE') AS previous_status,
            upper(trim(new_status)) AS new_status,
            upper(trim(event_type)) AS event_type,
            TRY_CAST(event_timestamp AS TIMESTAMP) AS event_ts, 
            ingested_at, source_filename
    FROM {BRONZE}.b_cdc_person_status_events)
    SELECT event_id, person_id, record_type, person_name, 
        CASE WHEN record_type = 'MISSING' THEN TRY_CAST(offence_or_age AS INTEGER) END AS age,
        CASE WHEN record_type = 'WANTED' THEN offence_or_age END AS offence,
        division, previous_status, new_status, event_type, event_ts, ingested_at, source_filename
    FROM base
    WHERE event_id IS NOT NULL AND person_id IS NOT NULL AND new_status IS NOT NULL AND event_ts IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY event_id ORDER BY ingested_at DESC) = 1
    """)

def silver_person_history(con) -> None: 
    """ SCD Type 2 over (person_id, record_type).
        Timeline = baseline snapshot row (Wanted/Missing list) + every CDC event. 
        Each row is a *version*:
            valid_from = when that status began
            valid_to = valid_from of the NEXT version (half_open [from, to] => no overlaps, no gaps); 
            NULL for the open/current version is_current = (vlid_to IS NULL)
        A person first seen through a CDC INSERT (previous_status NONE) has no baseline, so their history starts at the CDC event. """
    con.execute(f""" CREATE OR REPLACE TABLE {SILVER}.s_person_history AS WITH baseline AS (
        SELECT person_id, 'WANTED' AS record_type, person_name, CAST(NULL AS VARCHAR) AS gender, CAST(NULL AS INTEGER) AS age, offence, division, status AS version_status, CAST(NULL AS VARCHAR AS previous_status, date_listed AS effective_ts, 'BASELINE' AS change_source, CAST(NULL AS VARCHAR) AS source_event_id, 0 AS seq
        FROM {SILVER}.s_wanted_persons
        UNION ALL
        SELECT person_id, 'MISSING', person_name, gender, age, CAST(NULL AS VARCHAR), division, status, CAST(NULL AS VARCHAR), date_reported, 'BASELINE', CAST(NULL AS VARCHAR), 0
        FROM {SILVER}. s_missing_persons),
    cdc AS (
        SELECT person_id, record_type, person_name, CAST(NULL AS VARCHAR) AS gender, age, offence, division, new_status AS version_status, previous_status, event_ts AS effective_ts, 'CDC' AS change_source, event_id AS source_event_id, 1 AS seq
        FROM {SILVER}. s_cdc_person_status_events),
    unioned AS (SELECT * FROM baseline UNION ALL SELECT * FROM cdc),
    -- carry descriptive attributes (gender/age/offence/division) forward onto CDC versions) filled AS (
        SELECT person_id, record_type, person_name, 
            COALESCE(gender, last_value(gender IGNORE NULLS) OVER w) AS gender, 
            COALESCE(age, last_value(age IGNORE NULLS) OVER w) AS age,
            COALESCE(offence, last_value(offence IGNORE NULLS) OVER w) AS offence,
            COALESCE(division, last_value(division IGNORE NULLS) OVER w) AS division,
            version_status, previous_status, effective_ts, change_source, source_event_id, seq 
        FROM unioned
        WINDOW w AS (PARTITION BY person_id, record_type ORDER BY effective_ts, seq, source_event_id)
    ),
    versioned AS (
        SELECT *, 
            LEAD(effective_ts) OVER (PARTITIONED BY person_id, record_type ORDER BY effective_ts, seq, source_)event_id) AS valid_to_ts
        FROM filled 
    )
    SELECT row_number() OVER (ORDER BY person_id, record_type, effective_ts, seq) AS history_key,
        person_id, record_type, person_name, gender, age, offence, division, version_status AS current_status, -- status held during this version previous status,
        effective_ts AS valid_from, 
        valid_to_ts AS valid_to, 
        (valid_to_ts IS NULL) AS is_current, 
        change_source, source_event_id, 
        CAST(current_timestamp AS TIMESTAMP) AS silver_created_at
    FROM versioned
""")

def run_silver(con) -> None:
    print(f"\n PHASE 2: SILVER ({SILVER}) ==")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SILVER}")
    steps = [
        ("s_traffic_fines", silver_traffic_fines),
        ("s_division_crime_stats (+_long)", silver_division_crime),
        ("s_wanted/missing/cdc", silver_persons),
        ("s_person_history (SCD2)", silver_person_history),
    ]
    for label, fn in steps:
        fn(con)
        print(f" [silver] bult {label}")
    for t in ("s_traffic_fines", "s_division_crime_stats", "s_division_crime_stats_long", "s_wanted_persons", "s_missing_persons", "s_cdc_person_status_events", "s_person_history"):
        n = con.execute(f"SELECT count(*) FRON {SILVER}.{t}"). fetchone()[0]
        print(f" [silver] {SILVER}.{t:<30} rows={n}")


def main() -> int: 
    ap = argparse.ArgumentParser(description="JCF medallion pipeline: Bronze + Silver")
    ap.add_argument("--data-dir", default=".", help="folder holding the 3 source files")
    ap.add_argument("--db", default="DB_FILE", help="target DuckDB warehouse file")
    ap.add_argument("--phase", choices=["bronze", "silver", "all"], default="all")
    ap.add_argument("--rebuild", action="store_true", help="drop the group's bronze/silver schemas before running")
    args = ap.parse_args()
    data_dir = Path(args.data_dir)

    for f in (SRC_CSV, SRC_JSON, SRC_DUCK):
        if not (data_dir / f).exists():
            print(f"Missing source file: {data_dir / f}")
            return 1
    con = duckdb.connect(args.db)
    print(f"DuckDB {duckdb.__version__} | warehouse: {args.db} | group: {GROUP}")
    if args.rebuild: 
        for s in (SILVER, BRONZE):
            con.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
        print(" schemas dropped (rebuild)")
    if args.phase in ("bronze", "all"): 
        run_bronze(con, data_dir)
    if args.phase in ("silver", "all"): 
        run_silver(con)
    con.close()
    print("\nDone.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
    