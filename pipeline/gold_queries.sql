-- ============================================================
-- QUERY 1: Divisional Crime Ranking (Spec Phase 3, item 1)
-- Annual change, % share of total, RANK() and DENSE_RANK() per category
-- ============================================================
CREATE OR REPLACE VIEW group04_gold.v_division_crime_ranking AS
WITH by_category AS (
    SELECT division, 'murder' AS crime_category, murder_2025 AS cnt_2025, murder_2026 AS cnt_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'shooting', shooting_2025, shooting_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'persons_injured', persons_injured_2025, persons_injured_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'rape', rape_2025, rape_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'robbery', robbery_2025, robbery_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'break_in', break_in_2025, break_in_2026 FROM group04_gold.fact_divisional_crime
    UNION ALL
    SELECT division, 'grand_total', grand_total_2025, grand_total_2026 FROM group04_gold.fact_divisional_crime
),
changes AS (
    SELECT division, crime_category, cnt_2025, cnt_2026,
           cnt_2026 - cnt_2025 AS change_abs,
           ROUND(100.0 * (cnt_2026 - cnt_2025) / NULLIF(cnt_2025, 0), 1) AS change_pct
    FROM by_category
),
shares AS (
    SELECT *,
           ROUND(100.0 * cnt_2026 / NULLIF(SUM(cnt_2026) OVER (PARTITION BY crime_category), 0), 1) AS share_pct_2026
    FROM changes
)
SELECT division, crime_category, cnt_2025, cnt_2026, change_abs, change_pct, share_pct_2026,
       RANK()       OVER (PARTITION BY crime_category ORDER BY cnt_2026 DESC) AS rk,
       DENSE_RANK() OVER (PARTITION BY crime_category ORDER BY cnt_2026 DESC) AS drk
FROM shares;

-- Preview: top 3 divisions per category
SELECT * FROM group04_gold.v_division_crime_ranking
WHERE rk <= 3
ORDER BY crime_category, rk, division;

-- ============================================================
-- QUERY 2: Fine Escalation (Spec Phase 3, item 2)
-- Offences ordered by penalty tier (fine amount), running total and
-- 3-offence moving average using explicit ROWS BETWEEN frames
-- ============================================================
CREATE OR REPLACE VIEW group04_gold.v_fine_escalation AS
WITH ordered AS (
    SELECT f.cons_num, o.description, f.points, f.fine_amount_jmd,
           DENSE_RANK() OVER (ORDER BY f.fine_amount_jmd) AS penalty_tier
    FROM group04_gold.fact_traffic_fines f
    JOIN group04_gold.dim_offence o ON o.offence_key = f.offence_key
)
SELECT cons_num, description, points, fine_amount_jmd, penalty_tier,
       SUM(fine_amount_jmd) OVER (
           ORDER BY fine_amount_jmd, cons_num
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total_fines,
       ROUND(AVG(fine_amount_jmd) OVER (
           ORDER BY fine_amount_jmd, cons_num
           ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS moving_avg_3
FROM ordered;

SELECT * FROM group04_gold.v_fine_escalation
ORDER BY fine_amount_jmd, cons_num;

-- ============================================================
-- QUERY 3: Operational Resolution Analytics (Spec Phase 3, item 3)
-- Per division and person category (WANTED or MISSING) using current SCD2 rows.
-- Resolved means APPREHENDED or LOCATED_SAFE. Partition-based window totals.
-- ============================================================
CREATE OR REPLACE VIEW group04_gold.v_resolution_analytics AS
WITH current_state AS (
    SELECT d.division_name AS division, s.record_type,
           CASE WHEN s.current_status IN ('APPREHENDED', 'LOCATED_SAFE') THEN 1 ELSE 0 END AS is_resolved
    FROM group04_gold.fact_person_status s
    JOIN group04_gold.dim_division d ON d.division_key = s.division_key
    WHERE s.is_current
),
grouped AS (
    SELECT division, record_type,
           COUNT(*) AS total_cases,
           SUM(is_resolved) AS resolved_cases
    FROM current_state
    GROUP BY division, record_type
)
SELECT division, record_type, total_cases, resolved_cases,
       ROUND(100.0 * resolved_cases / NULLIF(total_cases, 0), 1) AS resolution_pct,
       SUM(total_cases)    OVER (PARTITION BY division) AS division_total_cases,
       SUM(resolved_cases) OVER (PARTITION BY division) AS division_resolved_cases,
       ROUND(100.0 * SUM(resolved_cases) OVER (PARTITION BY division)
             / NULLIF(SUM(total_cases) OVER (PARTITION BY division), 0), 1) AS division_resolution_pct,
       ROUND(100.0 * resolved_cases / NULLIF(SUM(resolved_cases) OVER (), 0), 1) AS share_of_all_resolved_pct
FROM grouped;

SELECT * FROM group04_gold.v_resolution_analytics
ORDER BY division, record_type;