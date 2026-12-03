"""Builds group04_gold star schema from group04_silver.
Run from the project root:  .\\venv\\Scripts\\python.exe pipeline\\build_gold.py
To switch to Person A's real database, change DB below.
"""
import duckdb

DB = DB = "group04_jcf_warehouse.duckdb"
con = duckdb.connect(DB)
con.execute("CREATE SCHEMA IF NOT EXISTS group04_gold")

# ---------- Dimensions ----------
# Divisions from BOTH crime stats and person records (person divisions
# such as Manchester or Kingston Western are not in the crime JSON).
con.execute("""
CREATE OR REPLACE TABLE group04_gold.dim_division AS
WITH all_div AS (
    SELECT division FROM group04_silver.s_division_crime_stats
    UNION
    SELECT division FROM group04_silver.s_person_history
)
SELECT ROW_NUMBER() OVER (ORDER BY division) AS division_key,
       division AS division_name
FROM all_div WHERE division IS NOT NULL
""")

con.execute("""
CREATE OR REPLACE TABLE group04_gold.dim_person AS
SELECT ROW_NUMBER() OVER (ORDER BY person_id) AS person_key,
       person_id, person_name, record_type, gender, age, offence
FROM group04_silver.s_person_history
WHERE is_current
""")

con.execute("""
CREATE OR REPLACE TABLE group04_gold.dim_offence AS
SELECT ROW_NUMBER() OVER (ORDER BY cons_num) AS offence_key,
       cons_num, description, section_of_rta, mca
FROM group04_silver.s_traffic_fines
""")

# ---------- Facts ----------
# One row per division, years pivoted into columns (Test 3 needs murder_2026).
cats = ["murder", "shooting", "persons_injured", "rape", "robbery", "break_in", "grand_total"]
pivot = ",\n       ".join(
    f"MAX({c}) FILTER (WHERE s.stat_year = {y}) AS {c}_{y}" for c in cats for y in (2025, 2026)
)
con.execute(f"""
CREATE OR REPLACE TABLE group04_gold.fact_divisional_crime AS
SELECT d.division_key, s.division,
       {pivot},
       MAX(s.reported_pct_change_total) AS reported_pct_change_total
FROM group04_silver.s_division_crime_stats s
JOIN group04_gold.dim_division d ON d.division_name = s.division
GROUP BY d.division_key, s.division
""")

con.execute("""
CREATE OR REPLACE TABLE group04_gold.fact_traffic_fines AS
SELECT o.offence_key, f.cons_num, f.fine_amount_jmd, f.points
FROM group04_silver.s_traffic_fines f
JOIN group04_gold.dim_offence o ON o.cons_num = f.cons_num
""")

con.execute("""
CREATE OR REPLACE TABLE group04_gold.fact_person_status AS
SELECT h.history_key, p.person_key, d.division_key, h.record_type,
       h.current_status, h.previous_status, h.valid_from, h.valid_to,
       h.is_current, h.change_source
FROM group04_silver.s_person_history h
JOIN group04_gold.dim_person p ON p.person_id = h.person_id
LEFT JOIN group04_gold.dim_division d ON d.division_name = h.division
""")

# ---------- quick check ----------
for t in ("dim_division", "dim_person", "dim_offence",
          "fact_divisional_crime", "fact_traffic_fines", "fact_person_status"):
    print(t, con.execute(f"SELECT COUNT(*) FROM group04_gold.{t}").fetchall()[0][0])
print(con.execute("""
    SELECT division, murder_2026,
           RANK() OVER (ORDER BY murder_2026 DESC) AS rk,
           DENSE_RANK() OVER (ORDER BY murder_2026 DESC) AS drk
    FROM group04_gold.fact_divisional_crime ORDER BY rk""").fetchall())
con.close()