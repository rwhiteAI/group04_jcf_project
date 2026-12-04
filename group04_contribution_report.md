# Group 04 Contribution Report
 
JCF Medallion Pipeline | AAI4002
 
## Team and roles
 
| Member | Individual responsibility | Shared responsibility |
|---|---|---|
| Jo-Anna Martinez | Phase 1 (Bronze), Phase 2 (Silver) and their test cases | Code quality, documentation, contribution report, video |
| Richardo White | Phase 3 (Gold star schema and window analytics), Phase 4 (app) and the Gold test cases | Code quality, documentation, contribution report, video |

## Individual work
### Jo-Anna Martinez: Bronze, Silver and their tests

**Phase 1 - Bronze**
- Wrote `group04_pipeline.py`: lands the CSV, JSON and operational DuckDB tables into
  `group04_bronze` with `ingested_at` and `source_filename`, no transformation, append-only.
- Kept the CSV as raw text and the JSON nested, as the specification requires.
 
**Phase 2 - Silver**
- Cleaned the fines (currency symbols, whitespace, types, phantom rows) and unnested the
  division crime JSON into per-year and long tables.
- Built `s_person_history`, the SCD Type 2 history, from the baseline tables and the CDC events.
 
**Test cases**
- Wrote `group04_validation.py`: the specification's Validation Scripts 1 and 2 plus
  automated Bronze and Silver checks (row counts, audit columns, types, SCD2 integrity).
- Ran the pipeline and validation, fixed the errors found, and saved the results in
  `group04_validation_results.txt`.

### Richardo White: Gold, app and Gold tests
**Phase 3 - Gold**
- Gold star schema in `build_gold.py` (`dim_division`, `dim_person`, `dim_offence`,
  `fact_divisional_crime`, `fact_traffic_fines`, `fact_person_status`).
- `gold_queries.sql`: divisional crime ranking (`RANK()`, `DENSE_RANK()`), fine escalation
  with running totals and `ROWS BETWEEN` moving averages, and resolution analytics.
- Supporting scripts `build_mock_silver.py` and `run_sql.py`.
 
**Phase 4 - App**
- `group04_jcf_analytics_app.py`: Bronze, Silver and Gold views. `<update status>`
 
**Test cases**
- Gold layer tests, including the specification's Validation Script 3.
  `<list the checks and where they live>`
 
**Documentation**
- Gold sections of the README and of `group04_schema_docs.md`. `<update status>`

## Shared work (Jo-Anna and Richardo): code quality, documentation, report, video
 
| Task | Done by |
|---|---|
| Modular pipeline structure and clean repository layout | `Richardo & Jo-Anna>` |
| README (Phases 1 and 2 section by Jo-Anna, Gold section by Richardo, merged into one file)|
| Data dictionary `group04_schema_docs.md` (Bronze and Silver by Jo-Anna, Gold by Richardo) | `<name(s)>` |
| Contribution report | Jo-Anna & Richardo |
| 15-minute video presentation (layers and transformations) | `Jo-Anna (Bronze & Silver) & Richardo (Gold) ` |
| Repository setup | `Richardo` |
