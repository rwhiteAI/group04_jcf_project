# Group 04 Contribution Report

JCF Medallion Pipeline | AAI4002

## Team and roles

| Member | Individual responsibility | Shared responsibility |
|---|---|---|
| Jo-Anna Martinez | Phase 1 (Bronze), Phase 2 (Silver) and their test cases | Documentation, contribution report, video |
| Richardo White | Phase 3 (Gold star schema and window analytics), Phase 4 (app) and the Gold test cases | Documentation, contribution report, video |

## Individual work

### Jo-Anna Martinez: Bronze, Silver and their tests

**Phase 1 - Bronze**
- Wrote `group04_pipeline.py`: lands the CSV, JSON and operational DuckDB tables into
  `group04_bronze` with `ingested_at` and `source_filename`, no transformation, append-only.
- Kept the CSV as raw text and the JSON nested, as the specification requires.

**Phase 2 - Silver**
- Cleaned the fines (currency symbols, whitespace, types, phantom rows) and unnested the
  division crime JSON into per-year and long tables.
- Designed the SCD Type 2 history `s_person_history` from the baseline tables and the CDC events.

**Test cases**
- Wrote `group04_validation.py`: the specification's Validation Scripts 1 and 2 plus
  automated Bronze and Silver checks (row counts, audit columns, types, SCD2 integrity).
- Validation results (32 of 32 checks passed) are saved in `group04_validation_results.txt`.

### Richardo White: Gold, app, Gold tests and integration

**Phase 3 - Gold**
- Gold star schema in `build_gold.py` (`dim_division`, `dim_person`, `dim_offence`,
  `fact_divisional_crime`, `fact_traffic_fines`, `fact_person_status`).
- `gold_queries.sql`: divisional crime ranking (`RANK()`, `DENSE_RANK()`), fine escalation
  with running totals and `ROWS BETWEEN` moving averages, and resolution analytics.
- Built Gold against mock Silver tables (`build_mock_silver.py`, `run_sql.py`) agreed with
  Jo-Anna's table schemas, then switched to her real warehouse with identical results.

**Phase 4 - App**
- `group04_jcf_analytics_app.py`: Bronze, Silver and Gold views.

**Test cases**
- Gold layer tests, including the specification's Validation Script 3 (its supplied query is
  incomplete, so an equivalent ranking query was run). Results are saved in
  `group04_gold_results.txt`.

**Integration**
- Debugged and fixed errors in `group04_pipeline.py` and `group04_validation.py` so the full
  pipeline ran end to end.
- Set up the repository and corrected `.gitignore` so the virtual environment and mock
  database are not tracked.

**Documentation**
- Gold sections of the README and of `group04_schema_docs.md`.

## Shared work (Jo-Anna and Richardo)

| Task | Done by |
|---|---|
| Modular pipeline structure and clean repository layout | Jo-Anna and Richardo |
| README | Jo-Anna (Phases 1 and 2), Richardo (Gold section) |
| Data dictionary `group04_schema_docs.md` | Jo-Anna (Bronze and Silver), Richardo (Gold) |
| Contribution report | Jo-Anna and Richardo |
| 15-minute video presentation (layers and transformations) | Jo-Anna (Bronze and Silver), Richardo (Gold and app) |
| Repository setup | Richardo |
