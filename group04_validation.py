"""Group 04 - Validation for Phase 1 (Bronze) and Phase 2 (Silver)"""
import argparse
import sys 
from datetime import datetime 
from pathlib import Path
import duckdb 

from group04_pipeline import (BRONZE, DB_FILE, GROUP, SILVER, SRC_CSV, SRC_DUCK, SRC_JSON, q)

OUT_FILE = f"{GROUP}_validation_results.txt"
_lines: list = []
_results: list = [] #(severity, passed)

def out(msg: str = "") -> None: 
    print(msg)
    _lines.append(msg)

def show(con, title: str, sql: str) -> None: 
    """Run a query and print the result as a table."""
    out(f"\n--- {title} ---")
    out(sql.strip())
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = [["NULL" if v is None else str(v) for v in r] for r in cur.fetchall()]
    widths = [max(len(c), *(len(r[i]) for r in rows)) if rows else len(c) for i, c in enumerate(cols)]
    out("")
    out(" | ".join(c.ljust(w) for c, w in zip(cols, widths)))
    out("-+-".join("-" * w for w in widths))
    for r in rows: 
        out(" | ".join(v.ljust(w) for v, w in zip(r, widths)))
    out(f"({len(rows)} rows)")

def check(con, name: str, sql: str, expected=0, severity: str = "FAIL") -> None: 
    """Scalar assertion. severity: FAIL (hard) or WARN (data-quality signal)."""
    got = con.execute(sql).fetchone()[0]
    ok = got == expected
    tag = "PASS" if ok else severity 
    _results.append((severity, ok))
    out(f"[{tag}] {name} (expected={expected}, got={got})")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--db", default=DB_FILE)
    args = ap.parse_args()
    data_dir = Path(args.data_dir)

    con = duckdb.connect(args.db, read_only=True)
    con.execute(f"ATTACH '{q(data_dir / SRC_DUCK)}' AS src_ops (READ_ONLY)")
    out(f"JCF validation run | {datetime.now():%Y-%m-%d %H:%M:%S} | group={GROUP} duckdb {duckdb.__version__}")
    B, S = BRONZE, SILVER

#Suite A
    out("\n" + "=" * 70 + "\nSUITE A - BRONZE INTEGRITY (Phase 1)\n" + "=" * 70)
    show(con, "SQL Validation Script 1", f"""
SELECT 'b_traffic_fines' AS table_name, COUNT(*) AS row_count, MAX(ingested_at) AS latest_ingest 
FROM {B}.b_traffic_fines
UNION ALL 
SELECT 'b_division_crime_stats', COUNT(*), MAX(ingested_at) 
FROM {B}.b_division_crime_stats; """)
    show(con, "Extended Bronze audit (all five tables)", f"""
SELECT 'b_traffic_fines' AS table_name, COUNT(*) AS row_count, MAX(ingested_at) AS latest_ingest, MIN(source_filename) AS source_filename FROM {B}.b_traffic_fines UNION ALL 
SELECT 'b_division_crime_stats', COUNT(*), MAX(ingested_at), MIN(source_filename) FROM {B}.b_division_crime_stats UNION ALL
SELECT 'b_raw_wanted_persons', COUNT(*), MAX(ingested_at), MIN(source_filename) FROM {B}.b_raw_wanted_persons UNION ALL
SELECT 'b_raw_missing_persons', COUNT(*), MAX(ingested_at), MIN(source_filename) FROM {B}.b_raw_missing_persons UNION ALL
SELECT 'b_cdc_person_status_events', COUNT(*), MAX(ingested_at), MIN(source_filename) FROM {B}.b_cdc_person_status_events;""")

    out("\nAssertions:")
    csv_n = con.execute(f"SELECT count(*) FROM read_csv('{q(data_dir / SRC_CSV)}', header=true, all_varchar=true)").fetchone()[0]
    json_n = con.execute(f"SELECT count(*) FROM read_json('{q(data_dir / SRC_JSON)}', format='array')").fetchone()[0]
    check(con, "A1 b_traffic_fines row count == source CSV rows", f"SELECT count(*) FROM {B}.b_traffic_fines", csv_n)
    check(con, "A2 b_division_crime_stats row count == source JSON records", f"SELECT count(*) FROM {B}.b_division_crime_stats", json_n)
    for t in ("raw_wanted_persons", "raw_missing_persons", "cdc_person_status_events"):
        src_n = con.execute(f"SELECT count(*) FROM src_ops.main.{t}").fetchone()[0]
        check(con, f"A3 b_{t} row count == source table", f"SELECT count(*) FROM {B}.b_{t}", src_n)

    all_bronze = " UNION ALL ".join(
        f"SELECT ingested_at, source_filename FROM {B}.{t}"
        for t in ("b_traffic_fines", "b_division_crime_stats", "b_raw_wanted_persons", "b_raw_missing_persons", "b_cdc_person_status_events"))
    check(con, "A4 no NULL audit columns (ingested_at, source_filename) in any Bronze table",
        f"SELECT count(*) FROM ({all_bronze}) WHERE ingested_at IS NULL OR source_filename IS NULL")
    check(con, "A5 CSV landed untouched: every source cloumn is VARCHAR (currency symbols preserved)",
            f"""SELECT count(*) FROM information_schema.columns WHERE table_schema = '{B}' AND table_name = 'b_traffic_fines' AND column_name NOT IN ('ingested_at') AND data_type <> 'VARCHAR'""")
    check(con, "A6 CSV headers preserved raw (CONS_NUM, FINE_AMOUNT, SECTION_OF_RTA present)",
            f"""SELECT count(*) FROM information_schema.columns WHERE table_schema = '{B}' AND table_name = 'b_traffic_fines' AND column_name IN ('CONS_NUM', 'FINE_AMOUNT','SECTION_OF_RTA')""", 3)
    check(con, "A7 JSON NOT flattened: stats_2025 and stats_2026 are STRUCT columns",
                f"""SELECT count(*) FROM information_schema.columns WHERE table_schema = '{B}' AND table_name = 'b_division_crime_stats' AND column_name IN ('stats_2025', 'stats_2026') AND data_type LIKE 'STRUCT%'""", 2)

#Suite B 
    out("\n" + "=" * 70 + "\nSUITE B - SILVER CLEANING & SCD TYPE (Phase 2)\n" + "=" * 70)
    show(con, "SQL Validation Script 2", f"""
SELECT person_id, person_name, current_status, valid_from, valid_to, is_current
FROM {S}.s_person_history
WHERE person_name IN ('DAVE EDWARDS', 'Tiana Williams')
ORDER BY person_id, valid_from ASC;""")
    show(con, "Full SCD2 history (all persons)", f"""
    SELECT person_id, record_type, person_name, current_status, valid_from, valid_to, is_current, change_source
    FROM {S}.s_person_history ORDER BY person_id, record_type, valid_from;""")

    out("\nAssertions - sanitization & unnesting:")
    bronze_fines_ok = f"""SELECT count(*) FROM {B}.b_traffic_fines
        WHERE TRY_CAST(trim(CONS_NUM) AS INTEGER) IS NOT NULL AND NULLIF(trim(DESCRIPTION), '') IS NOT NULL"""
    exp_fines = con.execute(bronze_fines_ok).fetchone()[0]
    check(con, "B1 s_traffic_fines keeps every non-phantom bronze row", f"SELECT count(*) FROM {S}.s_traffic_fines", exp_fines)
    check(con, "B2 fine_amount_jmd is numeric, non-NULL, > 0 for every row",
        f"SELECT count(*) FROM {S}.s_traffic_fines WHERE fine_amount_jmd IS NULL OR fine_amount_jmd <= 0")
    check(con, "B3 fine_amount_jmd tyoed DECIMAL (no '$' / ',' text left)",
        f"""SELECT count(*) FROM information_schema.columns
            WHERE table_schema = '{S}' AND table_name = 's_traffic_fines' AND column_name = 'fine_amount_jmd' AND data_type LIKE 'DECIMAL%'""", 1)
    check(con, "B4 no leading/trailing whitespace in text columns", 
        f"SELECT count(*) FROM {S}.s_traffic_fines WHERE description <> trim(description) OR section_of_rta <> trim(section_of_rta)")
    check(con, "B5 no duplicate cons_num",
        f"SELECT count(*) FROM (SELECT cons_num FROM {S}.s_traffic_fines GROUP BY cons_num HAVING count(*) > 1)")
    check(con, "B6 mca flag parsed (no NULLs)", f"SELECT count(*) FROM {S}.s_traffic_fines WHERE mca IS NULL")
    check(con, "B7 crime stats unnested: 2 rows (2025, 2026) per bronze division",
        f"SELECT count(*) FROM {S}.s_division_crime_stats", 2 * json_n)
    check(con, "B8 long crime table = 7 categories x wide rows",
        f"SELECT count(*) FROM {S}.s_division_crime_stats_long", 7 * 2 * json_n)
    check(con, "B9 grand_total == murder+shooting+rape+robbery+break_in (persons_injured is NOT in the total)",
        f"""SELECT count(*) FROM {S}.s_division_crime_stats
            WHERE grand_total <> murder + shooting + rape + robbery + break_in""")
    check(con, "B10 reported pct_change_total matches recomputed (2025 -> 2026 grand_total, +/-0.1)",
        f"""SELECT count(*) FROM (
                SELECT division,
                    max(CASE WHEN stat_year = 2025 THEN grand_total END) AS g25,
                    max(CASE WHEN stat_year = 2026 THEN grand_total END) AS g26,
                    max(reported_pct_change_total) AS rep
                FROM {S}.s_division_crime_stats GROUP BY division)
              WHERE abs(round((g26 - g25) * 100.0 / g25, 1) - rep) > 0.1""", severity="WARN")
    out("\nAssertions - CDC / SCD Type 2:")
    for t in ("s_wanted_persons", "s_missing_persons", "s_cdc_person_status_events"):
        check(con, f"B11 {t} has no NULL keys", f"SELECT count(*) FROM {S}.{t} WHERE person_id IS NULL")
    check(con, "B12 s_person_history.valid_from never NULL (baseline dates/CDC timestamps parsed)",
        f"SELECT count(*) FROM {S}.s_person_history WHERE valid_from IS NULL")
    check(con, "B13 exactly ONE is_current row per person (person_id, record_type)",
        f"""SELECT count(*) FROM (SELECT person_id, record_type FROM {S}.s_person_history GROUP BY 1, 2 HAVING sum(CASE WHEN is_current THEN 1 ELSE 0 END) <> 1)""")
    check(con, "B14 is_current <=> valid_to IS NULL",
        f"SELECT count(*) FROM {S}.s_person_history WHERE is_current <> (valid_to IS NULL)")
    check(con, "B15 valid_from < valid_to on every closed version",
        f"SELECT count(*) FROM {S}.s_person_history WHERE valid_to IS NOT NULL AND valid_to <= valid_from")
    check(con, "B16 no overlaps / gaps: each valid_to == next version's valid_from",
        f"""SELECT count(*) FROM (SELECT valid_to, LEAD(valid_from) OVER (PARTITION BY person_id, record_type ORDER BY valid_from) AS next_from
            FROM {S}.s_person_history)
            WHERE valid_to IS DISTINCT FROM next_from""")
    check(con, "B17 every CDC event became exactly one history version",
        f"SELECT count(*) FROM {S}.s_person_history WHERE change_source = 'CDC'",
        con.execute(f"SELECT count(*) FROM {S}.s_cdc_person_status_events").fetchone()[0])
    check(con, "B18 every baseline person (wanted + missing) has a BASELINE version",
        f"SELECT count(*) FROM {S}.s_person_history WHERE change_source = 'BASELINE'",
        con.execute(f"SELECT (SELECT count(*) FROM {S}.s_wanted_persons) + (SELECT count(*) FROM {S}.s_missing_persons)").fetchone()[0])
    check(con, "B19 CDC previous_status matches the status of the version it closes",
        f"""SELECT count(*) FROM (SELECT change_source, previous_status,
            LAG(current_status) OVER (PARTITION BY person_id, record_type ORDER BY valid_from) AS prior_status
            FROM {S}.s_person_history)
            WHERE change_source = 'CDC' AND previous_status IS NOT NULL
            AND previous_status IS DISTINCT FROM prior_status""", severity="WARN")

    rows = con.execute(f"""
        SELECT person_name, list(current_status ORDER BY valid_from)
        FROM {S}.s_person_history WHERE person_name IN ('DAVE EDWARDS', 'Tiana Williams')
        GROUP BY person_id, record_type, person_name""").fetchall()
    got = {r[0]: r[1] for r in rows}
    expected = {"DAVE EDWARDS": ["WANTED", "APPREHENDED"], "Tiana Williams": ["MISSING", "LOCATED_SAFE"]}
    for person, seq in expected.items():
        ok = got.get(person) == seq
        _results.append(("FAIL", ok))
        out(f"[{'PASS' if ok else 'FAIL'}] B20 {person} timeline == {seq}  (got={got.get(person)})")

    #Summary 
    hard_fail = sum(1 for sev, ok in _results if sev == "FAIL" and not ok)
    warns = sum(1 for sev, ok in _results if sev == "WARN" and not ok)
    passed = sum(1 for _, ok in _results if ok)
    out("\n" + "=" * 70)
    out(f"SUMMARY: {passed}/{len(_results)} passed | hard failures: {hard_fail} | warnings: {warns}")
    out("=" * 70)

    Path(OUT_FILE).write_text("\n".join(_lines), encoding="utf-8")
    print(f"\nResults saved to {OUT_FILE}")
    con.close()
    return 1 if hard_fail else 0

if __name__ == "__main__":
    sys.exit(main())
