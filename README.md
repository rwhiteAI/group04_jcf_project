# JCF Medallion Pipeline

Group 04: Jo-Anna Martinez & Richardo White

A Bronze, Silver and Gold pipeline plus an analytics app for the Jamaica Constabulary Force (JCF). Everything is built with DuckDB and Python, and the output is one warehouse file, `group04_jcf_warehouse.duckdb`, with the schemas `group04_bronze`, `group04_silver` and `group04_gold`.

## Setup

```
pip install duckdb streamlit plotly
```

The raw files are in `data/`: `jcf_traffic_fines.csv`, `jcf_division_crime_stats.json`,
`jcf_persons_operational.duckdb`.

## Run order

Run from the repo root. The warehouse file is not committed, so build it first.

```
python group04_pipeline.py --data-dir ./data --db group04_jcf_warehouse.duckdb
python group04_validation.py --data-dir ./data --db group04_jcf_warehouse.duckdb
python pipeline/build_gold.py
python pipeline/run_sql.py pipeline/gold_queries.sql
streamlit run group04_jcf_analytics_app.py
```

1. Builds Bronze and Silver.
2. Runs the Bronze and Silver tests.
3. Builds the Gold star schema and prints the Test 3 ranking.
4. Creates the Gold analytical views and prints their results.
5. Starts the app in your browser.

Pipeline options: `--phase bronze|silver|all`, `--rebuild` (drop schemas and reload).

## Repository structure

| Path | Purpose |
|---|---|
| `group04_pipeline.py` | Bronze and Silver pipeline |
| `group04_validation.py` | Bronze and Silver tests |
| `pipeline/build_gold.py` | Builds the Gold star schema |
| `pipeline/gold_queries.sql` | Gold analytical views |
| `pipeline/run_sql.py` | Runs a .sql file and prints the results |
| `pipeline/build_mock_silver.py` | Development only: mock Silver tables used to build Gold before the real Silver was ready. Not needed to run the pipeline |
| `group04_jcf_analytics_app.py` | Streamlit app (Bronze, Silver and Gold views) |
| `group04_schema_docs.md` | Data dictionary |
| `group04_validation_results.txt` | Saved Bronze and Silver test output |
| `group04_gold_results.txt` | Saved Gold query output, including Test 3 |

## Bronze (Phase 1)

Raw, append-only landing with no transformation. Every table gets `ingested_at` and
`source_filename`. Re-running skips files that are already loaded.

| Table | Source |
|---|---|
| `b_traffic_fines` | CSV, all columns kept as text (`$15,000` preserved) |
| `b_division_crime_stats` | JSON, nested `stats_2025` / `stats_2026` kept as STRUCTs |
| `b_raw_wanted_persons`, `b_raw_missing_persons`, `b_cdc_person_status_events` | Tables copied from the operational DuckDB |

## Silver (Phase 2)

| Table | What it holds |
|---|---|
| `s_traffic_fines` | Fines with `$` and commas stripped, typed (`fine_amount_jmd` DECIMAL), phantom rows dropped |
| `s_division_crime_stats` | One row per division per year (JSON unnested) |
| `s_division_crime_stats_long` | Same data as division / year / category / count |
| `s_wanted_persons`, `s_missing_persons`, `s_cdc_person_status_events` | Trimmed, typed, de-duplicated source tables |
| `s_person_history` | SCD Type 2 history of person status |

**SCD Type 2.** Each person's timeline is a baseline row plus one row per CDC event.
`valid_from` is when a status began, `valid_to` is the next version's `valid_from`
(NULL for the current one), and `is_current` flags the open row. Versions never overlap.

Notes:
- `offence_or_age` is split into `age` (MISSING) and `offence` (WANTED).
- `grand_total` excludes `persons_injured`.
- A person added only by a CDC insert has no baseline row, so their history starts at the event.

## Gold (Phase 3)

A star schema built from Silver by `pipeline/build_gold.py`.

| Table | Grain | Rows |
|---|---|---|
| `dim_division` | One row per division, from both crime and person data | 13 |
| `dim_person` | One row per person (current attributes) | 13 |
| `dim_offence` | One row per traffic offence | 20 |
| `fact_divisional_crime` | One row per division, 2025 and 2026 as columns | 8 |
| `fact_traffic_fines` | One row per offence, with fine amount and points | 20 |
| `fact_person_status` | One row per SCD2 version | 17 |

Joins: `fact_person_status` to `dim_person` and `dim_division`, `fact_traffic_fines` to
`dim_offence`, and `fact_divisional_crime` to `dim_division`.

Analytical views in `pipeline/gold_queries.sql`:

| View | What it answers | Technique |
|---|---|---|
| `v_division_crime_ranking` | Annual change, share of total and rank per crime category | CTEs, `RANK()`, `DENSE_RANK()` |
| `v_fine_escalation` | Running total and moving average of fines by penalty tier | `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, `ROWS BETWEEN 2 PRECEDING AND CURRENT ROW` |
| `v_resolution_analytics` | Apprehension and resolution rates per division | Partition-based window totals |

A case counts as resolved when the status is APPREHENDED (wanted) or LOCATED_SAFE (missing).

## Analytics app (Phase 4)

`streamlit run group04_jcf_analytics_app.py` opens three views:

- **Bronze:** raw table inspection, source versus Bronze row counts, and load timestamps.
- **Silver:** search a person by name or filter by division to see active and expired SCD2 versions.
- **Gold:** headline figures, division crime comparison with rank table, fine escalation chart, and case resolution.

## Validation

`group04_validation.py` runs the spec's Script 1 (Bronze row counts) and Script 2 (SCD2
timeline), plus automated checks:

- **A1-A7:** Bronze row counts match the sources, audit columns are filled, the CSV is
  untouched text, and the JSON is still nested.
- **B1-B10:** Silver fines and crime stats are clean and correctly typed, the JSON is
  unnested, and totals and percent changes match.
- **B11-B20:** SCD2 integrity: one current row per person, no overlaps or gaps, every CDC
  event captured, and the expected timelines for DAVE EDWARDS and Tiana Williams.

Most recent run: 32/32 passed, hard failures: 0, warnings: 0.

**Validation Script 3 (Gold).** The query in the specification is cut off, so an equivalent
was run: the `RANK()` / `DENSE_RANK()` ranking of `murder_2026` from `fact_divisional_crime`.
It is printed by `pipeline/build_gold.py` and saved in `group04_gold_results.txt`. St. James
ranks first with 54, and rank and dense rank match because no divisions tie on murder.

The Gold queries were first built on mock Silver tables, then run on the real warehouse with
identical results.
