# Group 04 Data Dictionary: JCF Medallion Pipeline
 
Warehouse: `group04_jcf_warehouse.duckdb`. Schemas: `group04_bronze`, `group04_silver`, `group04_gold`.
 
## Lineage
 
```
jcf_traffic_fines.csv          -> b_traffic_fines          -> s_traffic_fines
jcf_division_crime_stats.json  -> b_division_crime_stats   -> s_division_crime_stats, s_division_crime_stats_long
jcf_persons_operational.duckdb -> b_raw_wanted_persons     -> s_wanted_persons  \
                               -> b_raw_missing_persons    -> s_missing_persons  > s_person_history (SCD2)
                               -> b_cdc_person_status_events -> s_cdc_person_status_events /
```
 
## Conventions
 
- Every Bronze table has two audit columns: `ingested_at` (TIMESTAMP, load time) and `source_filename` (VARCHAR, source file name).
- Bronze keeps source values untouched. Silver cleans and types them.
- Statuses used in the data: `WANTED`, `MISSING`, `APPREHENDED`, `LOCATED_SAFE`.
- Currency is Jamaican dollars (JMD).
 
---
 
# Bronze layer (`group04_bronze`)
 
Raw, append-only landing tables. Source column types are kept as DuckDB reads them.
 
## b_traffic_fines
 
Source: `jcf_traffic_fines.csv`. All columns are text so symbols and spacing are preserved.
 
| Column | Type | Description |
|---|---|---|
| CONS_NUM | VARCHAR | Offence number |
| DESCRIPTION | VARCHAR | Offence description |
| FINE_AMOUNT | VARCHAR | Fine as raw text, e.g. `$15,000` |
| POINTS | VARCHAR | Demerit points |
| MCA | VARCHAR | Flag, `Y` or `N` |
| SECTION_OF_RTA | VARCHAR | Section of the Road Traffic Act |
| ingested_at | TIMESTAMP | Audit: load time |
| source_filename | VARCHAR | Audit: source file |
 
## b_division_crime_stats
 
Source: `jcf_division_crime_stats.json`. Nested structs are not flattened.
 
| Column | Type | Description |
|---|---|---|
| division | VARCHAR | Police division name |
| stats_2025 | STRUCT | 2025 counts: murder, shooting, persons_injured, rape, robbery, break_in, grand_total (types inferred by DuckDB, integer) |
| stats_2026 | STRUCT | 2026 counts, same fields |
| pct_change_total | VARCHAR | Reported change in total, e.g. `-24.5%` |
| ingested_at | TIMESTAMP | Audit: load time |
| source_filename | VARCHAR | Audit: source file |
 
## b_raw_wanted_persons
 
Source: `raw_wanted_persons` in `jcf_persons_operational.duckdb`.
 
| Column | Type | Description |
|---|---|---|
| person_id | as in source | Person identifier |
| name | VARCHAR | Person name |
| offence | VARCHAR | Offence the person is wanted for |
| division | VARCHAR | Division |
| date_listed | as in source | Date the person was listed as wanted |
| status | VARCHAR | Status at listing |
| ingested_at | TIMESTAMP | Audit: load time |
| source_filename | VARCHAR | Audit: source file |
 
## b_raw_missing_persons
 
Source: `raw_missing_persons`.
 
| Column | Type | Description |
|---|---|---|
| person_id | as in source | Person identifier |
| name | VARCHAR | Person name |
| gender | VARCHAR | Gender |
| age | as in source | Age |
| division | VARCHAR | Division |
| date_reported | as in source | Date reported missing |
| status | VARCHAR | Status at report |
| ingested_at | TIMESTAMP | Audit: load time |
| source_filename | VARCHAR | Audit: source file |
 
## b_cdc_person_status_events
 
Source: `cdc_person_status_events`. One row per status change.
 
| Column | Type | Description |
|---|---|---|
| event_id | as in source | Event identifier |
| person_id | as in source | Person identifier |
| record_type | VARCHAR | `WANTED` or `MISSING` |
| name | VARCHAR | Person name |
| offence_or_age | VARCHAR | Mixed column: age for MISSING, offence for WANTED |
| division | VARCHAR | Division |
| previous_status | VARCHAR | Status before the change (`NONE` for a new record) |
| new_status | VARCHAR | Status after the change |
| event_type | VARCHAR | `INSERT` or `UPDATE` |
| event_timestamp | as in source | When the change happened |
| ingested_at | TIMESTAMP | Audit: load time |
| source_filename | VARCHAR | Audit: source file |
 
Types marked "as in source" are copied from the operational database. Confirm with
`DESCRIBE group04_bronze.<table>;`.
 
---
 
# Silver layer (`group04_silver`)
 
Cleaned, typed tables. Phantom rows (missing keys) are dropped and duplicates removed.
 
## s_traffic_fines
 
One row per offence. Currency symbols, commas and whitespace removed.
 
| Column | Type | Description |
|---|---|---|
| cons_num | INTEGER | Offence number (key) |
| description | VARCHAR | Offence description, trimmed |
| fine_amount_jmd | DECIMAL(12,2) | Fine in JMD, e.g. `15000.00` |
| points | INTEGER | Demerit points |
| mca | BOOLEAN | TRUE for `Y`, FALSE for `N` |
| section_of_rta | VARCHAR | Section of the Road Traffic Act |
| ingested_at | TIMESTAMP | Load time (from Bronze) |
| source_filename | VARCHAR | Source file (from Bronze) |
 
## s_division_crime_stats
 
One row per division per year (nested JSON unnested).
 
| Column | Type | Description |
|---|---|---|
| division | VARCHAR | Police division name |
| stat_year | INTEGER | 2025 or 2026 |
| murder | INTEGER | Murders |
| shooting | INTEGER | Shootings |
| persons_injured | INTEGER | Persons injured |
| rape | INTEGER | Rapes |
| robbery | INTEGER | Robberies |
| break_in | INTEGER | Break-ins |
| grand_total | INTEGER | Murder + shooting + rape + robbery + break_in (excludes persons_injured) |
| reported_pct_change_total | DECIMAL(6,2) | Reported % change in total, 2026 rows only (NULL for 2025) |
| ingested_at | TIMESTAMP | Load time (from Bronze) |
| source_filename | VARCHAR | Source file (from Bronze) |
 
## s_division_crime_stats_long
 
Same data as above, one row per division, year and category.
 
| Column | Type | Description |
|---|---|---|
| division | VARCHAR | Police division name |
| stat_year | INTEGER | 2025 or 2026 |
| crime_category | VARCHAR | murder, shooting, persons_injured, rape, robbery, break_in, grand_total |
| incident_count | INTEGER | Count for that category |
 
## s_wanted_persons
 
Baseline snapshot of wanted persons.
 
| Column | Type | Description |
|---|---|---|
| person_id | VARCHAR | Person identifier (key) |
| person_name | VARCHAR | Name, trimmed, case preserved |
| offence | VARCHAR | Offence |
| division | VARCHAR | Division |
| date_listed | TIMESTAMP | Date listed |
| status | VARCHAR | Upper-cased status |
| ingested_at | TIMESTAMP | Load time (from Bronze) |
| source_filename | VARCHAR | Source file (from Bronze) |
 
## s_missing_persons
 
Baseline snapshot of missing persons.
 
| Column | Type | Description |
|---|---|---|
| person_id | VARCHAR | Person identifier (key) |
| person_name | VARCHAR | Name, trimmed, case preserved |
| gender | VARCHAR | Lower-case gender |
| age | INTEGER | Age |
| division | VARCHAR | Division |
| date_reported | TIMESTAMP | Date reported missing |
| status | VARCHAR | Upper-cased status |
| ingested_at | TIMESTAMP | Load time (from Bronze) |
| source_filename | VARCHAR | Source file (from Bronze) |
 
## s_cdc_person_status_events
 
Cleaned status-change events. `offence_or_age` is split by record type.
 
| Column | Type | Description |
|---|---|---|
| event_id | VARCHAR | Event identifier (key) |
| person_id | VARCHAR | Person identifier |
| record_type | VARCHAR | `WANTED` or `MISSING` |
| person_name | VARCHAR | Name, trimmed |
| age | INTEGER | Age (MISSING events only, else NULL) |
| offence | VARCHAR | Offence (WANTED events only, else NULL) |
| division | VARCHAR | Division |
| previous_status | VARCHAR | Status before the change; NULL if `NONE` |
| new_status | VARCHAR | Status after the change |
| event_type | VARCHAR | `INSERT` or `UPDATE` |
| event_ts | TIMESTAMP | When the change happened |
| ingested_at | TIMESTAMP | Load time (from Bronze) |
| source_filename | VARCHAR | Source file (from Bronze) |
 
## s_person_history
 
SCD Type 2 history, one row per status version per person. Built from the baseline tables
plus every CDC event. `valid_to` is the next version's `valid_from`, so versions do not
overlap or leave gaps.
 
| Column | Type | Description |
|---|---|---|
| history_key | BIGINT | Surrogate key |
| person_id | VARCHAR | Person identifier |
| record_type | VARCHAR | `WANTED` or `MISSING` |
| person_name | VARCHAR | Name |
| gender | VARCHAR | Gender (MISSING persons only) |
| age | INTEGER | Age (MISSING persons only) |
| offence | VARCHAR | Offence (WANTED persons only) |
| division | VARCHAR | Division |
| current_status | VARCHAR | Status held during this version |
| previous_status | VARCHAR | Status before the change (CDC rows only) |
| valid_from | TIMESTAMP | When this version began |
| valid_to | TIMESTAMP | When it ended; NULL for the current version |
| is_current | BOOLEAN | TRUE when `valid_to` is NULL |
| change_source | VARCHAR | `BASELINE` or `CDC` |
| source_event_id | VARCHAR | CDC `event_id`; NULL on baseline rows |
| silver_created_at | TIMESTAMP | When the Silver row was built |
 
---
 

## Gold Layer (group04_gold)

The Gold layer is a star schema built from group04_silver by `pipeline/build_gold.py`. Analytical views are defined in `pipeline/gold_queries.sql`.

### Relationships
- fact_person_status joins to dim_person (person_key) and dim_division (division_key).
- fact_traffic_fines joins to dim_offence (offence_key).
- fact_divisional_crime joins to dim_division (division_key).

### dim_division
Grain: one row per police division. 13 rows. Includes divisions that appear in crime statistics or in person records, so it is larger than the 8 divisions in the crime data.

| Column | Type | Description |
|---|---|---|
| division_key | BIGINT | Surrogate key |
| division_name | VARCHAR | Division name |

### dim_person
Grain: one row per person. 13 rows. Attributes come from each person's current version in s_person_history.

| Column | Type | Description |
|---|---|---|
| person_key | BIGINT | Surrogate key |
| person_id | VARCHAR | Source person ID |
| person_name | VARCHAR | Person's name |
| record_type | VARCHAR | WANTED or MISSING |
| gender | VARCHAR | Missing persons only, otherwise NULL |
| age | INTEGER | Missing persons only, otherwise NULL |
| offence | VARCHAR | Wanted persons only, otherwise NULL |

### dim_offence
Grain: one row per traffic offence. 20 rows.

| Column | Type | Description |
|---|---|---|
| offence_key | BIGINT | Surrogate key |
| cons_num | INTEGER | Source offence number |
| description | VARCHAR | Offence description |
| section_of_rta | VARCHAR | Section of the Road Traffic Act |
| mca | BOOLEAN | MCA flag |

### fact_divisional_crime
Grain: one row per division. 8 rows. Years are pivoted into columns.

| Column | Type | Description |
|---|---|---|
| division_key | BIGINT | Link to dim_division |
| division | VARCHAR | Division name |
| murder_2025, murder_2026 | INTEGER | Murders per year |
| shooting_2025, shooting_2026 | INTEGER | Shootings per year |
| persons_injured_2025, persons_injured_2026 | INTEGER | Persons injured per year |
| rape_2025, rape_2026 | INTEGER | Rapes per year |
| robbery_2025, robbery_2026 | INTEGER | Robberies per year |
| break_in_2025, break_in_2026 | INTEGER | Break-ins per year |
| grand_total_2025, grand_total_2026 | INTEGER | Reported grand total per year (does not include persons injured) |
| reported_pct_change_total | DECIMAL(6,2) | Percentage change in grand total as reported in the source |

### fact_traffic_fines
Grain: one row per offence. 20 rows.

| Column | Type | Description |
|---|---|---|
| offence_key | BIGINT | Link to dim_offence |
| cons_num | INTEGER | Source offence number |
| fine_amount_jmd | DECIMAL(12,2) | Fine in Jamaican dollars |
| points | INTEGER | Licence points |

### fact_person_status
Grain: one row per SCD Type 2 version of a person's status. 17 rows.

| Column | Type | Description |
|---|---|---|
| history_key | BIGINT | Key from s_person_history |
| person_key | BIGINT | Link to dim_person |
| division_key | BIGINT | Link to dim_division |
| record_type | VARCHAR | WANTED or MISSING |
| current_status | VARCHAR | Status held during this version |
| previous_status | VARCHAR | Status before this version, NULL for baseline |
| valid_from | TIMESTAMP | When this version began |
| valid_to | TIMESTAMP | When it ended, NULL if current |
| is_current | BOOLEAN | TRUE for the active version |
| change_source | VARCHAR | BASELINE or CDC |

### v_division_crime_ranking
Query 1. One row per division and crime category (8 divisions x 7 categories = 56 rows). Uses CTEs, RANK() and DENSE_RANK() partitioned by category.

| Column | Type | Description |
|---|---|---|
| division | VARCHAR | Division name |
| crime_category | VARCHAR | murder, shooting, persons_injured, rape, robbery, break_in or grand_total |
| cnt_2025, cnt_2026 | INTEGER | Incident counts |
| change_abs | INTEGER | cnt_2026 minus cnt_2025 |
| change_pct | DOUBLE | Percentage change from 2025 to 2026 |
| share_pct_2026 | DOUBLE | Division's share of the 2026 total for that category |
| rk | BIGINT | RANK() by 2026 count within the category |
| drk | BIGINT | DENSE_RANK() by 2026 count within the category |

### v_fine_escalation
Query 2. One row per offence, ordered by fine amount. Uses explicit ROWS BETWEEN window frames.

| Column | Type | Description |
|---|---|---|
| cons_num | INTEGER | Offence number |
| description | VARCHAR | Offence description |
| points | INTEGER | Licence points |
| fine_amount_jmd | DECIMAL(12,2) | Fine in JMD |
| penalty_tier | BIGINT | DENSE_RANK() of the fine amount |
| running_total_fines | DECIMAL | ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW |
| moving_avg_3 | DOUBLE | ROWS BETWEEN 2 PRECEDING AND CURRENT ROW, average of 3 offences |

### v_resolution_analytics
Query 3. One row per division and person category, based on each person's current status. A case is resolved when the status is APPREHENDED or LOCATED_SAFE.

| Column | Type | Description |
|---|---|---|
| division | VARCHAR | Division name |
| record_type | VARCHAR | WANTED or MISSING |
| total_cases | BIGINT | Persons in this division and category |
| resolved_cases | BIGINT | Persons resolved |
| resolution_pct | DOUBLE | resolved_cases / total_cases x 100 |
| division_total_cases | BIGINT | Window total over the division |
| division_resolved_cases | BIGINT | Window total over the division |
| division_resolution_pct | DOUBLE | Division-level resolution rate |
| share_of_all_resolved_pct | DOUBLE | Share of all resolved cases across divisions |