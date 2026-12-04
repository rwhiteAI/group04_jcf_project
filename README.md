# JCF Medallion Pipeline

Group 04: Jo-Anna Martinez & Richardo White

## Bronze and Silver (Phases 1-2)

Loads the three raw JCF files into a Bronze layer, then cleans them into Silver, including
an SCD Type 2 person history. Output is one warehouse file, `group04_jcf_warehouse.duckdb`
(schemas `group04_bronze` and `group04_silver`).
 
## Setup
 
```
pip install duckdb
```
 
Put the raw files in `data/`: `jcf_traffic_fines.csv`, `jcf_division_crime_stats.json`,
`jcf_persons_operational.duckdb`.
 
## Usage
 
Run from the repo root:
 
```
python group04_pipeline.py --data-dir ./data      # build Bronze + Silver
python group04_validation.py --data-dir ./data    # run tests
```
 
Options: `--phase bronze|silver|all`, `--rebuild` (drop schemas and reload), `--db <file>`.
Test output is saved to `group04_validation_results.txt`.
 
## Bronze
 
Raw, append-only landing with no transformation. Every table gets `ingested_at` and
`source_filename`. Re-running skips files that are already loaded.
 
| Table | Source |
|---|---|
| `b_traffic_fines` | CSV, all columns kept as text (`$15,000` preserved) |
| `b_division_crime_stats` | JSON, nested `stats_2025` / `stats_2026` kept as STRUCTs |
| `b_raw_wanted_persons`, `b_raw_missing_persons`, `b_cdc_person_status_events` | Tables copied from the operational DuckDB |
 
## Silver
 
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
- A person added only by a CDC insert has no baseline row; their history starts at the event.
 
## Validation
 
`group04_validation.py` runs the spec's Script 1 (Bronze row counts) and Script 2 (SCD2
timeline), plus automated checks:
 
- **A1-A7:** Bronze row counts match the sources, audit columns are filled, the CSV is
  untouched text, and the JSON is still nested.
- **B1-B10:** Silver fines and crime stats are clean and correctly typed, the JSON is
  unnested, and totals and percent changes match.
- **B11-B20:** SCD2 integrity: one current row per person, no overlaps or gaps, every CDC
  event captured, and the expected timelines for DAVE EDWARDS and Tiana Williams.

Most recent run:
- SUMMARY: 32/32 passed | hard failures: 0 | warnings: 0
