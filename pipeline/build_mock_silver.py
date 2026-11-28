"""Builds group04_mock.duckdb with mock Silver tables matching Person A's schemas.
Run from the project root:  .\\venv\\Scripts\\python.exe pipeline\\build_mock_silver.py
Reads the real files in data/. Throwaway: Person B uses it until A's real Silver is ready.
"""
import csv
import json
from datetime import datetime

import duckdb

DB = "group04_mock.duckdb"
CSV = "data/jcf_traffic_fines.csv"
JSON = "data/jcf_division_crime_stats.json"
PERSONS = "data/jcf_persons_operational.duckdb"
NOW = datetime.now()

con = duckdb.connect(DB)
con.execute("CREATE SCHEMA IF NOT EXISTS group04_silver")
for t in ("s_traffic_fines", "s_division_crime_stats",
          "s_division_crime_stats_long", "s_person_history"):
    con.execute(f"DROP TABLE IF EXISTS group04_silver.{t}")

# ---------- s_traffic_fines ----------
con.execute("""CREATE TABLE group04_silver.s_traffic_fines (
    cons_num INTEGER, description VARCHAR, fine_amount_jmd DECIMAL(12,2),
    points INTEGER, mca BOOLEAN, section_of_rta VARCHAR,
    ingested_at TIMESTAMP, source_filename VARCHAR)""")
rows = []
with open(CSV, newline="", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if not (r["CONS_NUM"] or "").strip():
            continue  # phantom null rows
        fine = r["FINE_AMOUNT"].replace("$", "").replace(",", "").strip()
        rows.append((int(r["CONS_NUM"]), r["DESCRIPTION"].strip(), fine,
                     int(r["POINTS"]), r["MCA"].strip().upper() == "Y",
                     r["SECTION_OF_RTA"].strip(), NOW, "jcf_traffic_fines.csv"))
con.executemany("INSERT INTO group04_silver.s_traffic_fines VALUES (?,?,?,?,?,?,?,?)", rows)

# ---------- s_division_crime_stats (+ long) ----------
con.execute("""CREATE TABLE group04_silver.s_division_crime_stats (
    division VARCHAR, stat_year INTEGER, murder INTEGER, shooting INTEGER,
    persons_injured INTEGER, rape INTEGER, robbery INTEGER, break_in INTEGER,
    grand_total INTEGER, reported_pct_change_total DECIMAL(6,2),
    ingested_at TIMESTAMP, source_filename VARCHAR)""")
con.execute("""CREATE TABLE group04_silver.s_division_crime_stats_long (
    division VARCHAR, stat_year INTEGER, crime_category VARCHAR, incident_count INTEGER)""")
cats = ["murder", "shooting", "persons_injured", "rape", "robbery", "break_in"]
wide, long_ = [], []
for d in json.load(open(JSON, encoding="utf-8")):
    pct = float(d["pct_change_total"].replace("%", "").replace("+", ""))
    for yr in (2025, 2026):
        s = d[f"stats_{yr}"]
        wide.append((d["division"], yr, *[s[c] for c in cats], s["grand_total"],
                     pct, NOW, "jcf_division_crime_stats.json"))
        long_ += [(d["division"], yr, c, s[c]) for c in cats]
con.executemany("INSERT INTO group04_silver.s_division_crime_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", wide)
con.executemany("INSERT INTO group04_silver.s_division_crime_stats_long VALUES (?,?,?,?)", long_)

# ---------- s_person_history (SCD Type 2) ----------
con.execute("""CREATE TABLE group04_silver.s_person_history (
    history_key BIGINT, person_id VARCHAR, record_type VARCHAR, person_name VARCHAR,
    gender VARCHAR, age INTEGER, offence VARCHAR, division VARCHAR,
    current_status VARCHAR, previous_status VARCHAR, valid_from TIMESTAMP,
    valid_to TIMESTAMP, is_current BOOLEAN, change_source VARCHAR,
    source_event_id VARCHAR, silver_created_at TIMESTAMP)""")

src = duckdb.connect(PERSONS, read_only=True)
wanted = src.execute("SELECT person_id,name,offence,division,date_listed,status FROM raw_wanted_persons").fetchall()
missing = src.execute("SELECT person_id,name,gender,age,division,date_reported,status FROM raw_missing_persons").fetchall()
events = src.execute("""SELECT event_id,person_id,record_type,name,offence_or_age,division,
                        previous_status,new_status,event_type,event_timestamp
                        FROM cdc_person_status_events ORDER BY event_timestamp, event_id""").fetchall()
src.close()

hist = []  # dicts, so rows can be closed/updated
def add(pid, rtype, name, gender, age, offence, div, status, prev, vfrom, source, eid):
    hist.append(dict(person_id=str(pid), record_type=rtype, person_name=name, gender=gender,
                     age=age, offence=offence, division=div, current_status=status,
                     previous_status=prev, valid_from=vfrom, valid_to=None, is_current=True,
                     change_source=source, source_event_id=eid))

for pid, name, off, div, dl, st in wanted:
    add(pid, "WANTED", name, None, None, off, div, st, None,
        datetime.combine(dl, datetime.min.time()), "BASELINE", None)
for pid, name, gen, age, div, dr, st in missing:
    add(pid, "MISSING", name, gen, age, None, div, st, None,
        datetime.combine(dr, datetime.min.time()), "BASELINE", None)

for eid, pid, rtype, name, off_or_age, div, prev, new, etype, ts in events:
    cur = next((h for h in hist if h["person_id"] == str(pid) and h["is_current"]), None)
    if cur:  # close old version, open new one
        cur["valid_to"], cur["is_current"] = ts, False
        base = dict(cur)
    else:    # INSERT for a person with no baseline row
        base = dict(person_id=str(pid), record_type=rtype, person_name=name, gender=None,
                    age=int(off_or_age) if rtype == "MISSING" else None,
                    offence=off_or_age if rtype == "WANTED" else None, division=div)
    new_row = dict(base, current_status=new, previous_status=None if prev == "NONE" else prev,
                   valid_from=ts, valid_to=None, is_current=True,
                   change_source="CDC", source_event_id=str(eid))
    hist.append(new_row)

cols = ["person_id", "record_type", "person_name", "gender", "age", "offence", "division",
        "current_status", "previous_status", "valid_from", "valid_to", "is_current",
        "change_source", "source_event_id"]
out = [(i, *[h[c] for c in cols], NOW) for i, h in enumerate(hist, 1)]
con.executemany("INSERT INTO group04_silver.s_person_history VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", out)

# ---------- quick check ----------
for t in ("s_traffic_fines", "s_division_crime_stats", "s_division_crime_stats_long", "s_person_history"):
        print(t, con.execute(f"SELECT COUNT(*) FROM group04_silver.{t}").fetchall()[0][0])
print(con.execute("""SELECT person_id, person_name, current_status, valid_from, valid_to, is_current
    FROM group04_silver.s_person_history
    WHERE person_name IN ('DAVE EDWARDS','Tiana Williams')
    ORDER BY person_id, valid_from""").fetchall())
con.close()