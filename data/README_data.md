# Data Directory

The CSV files in this directory are generated outputs from the
analysis pipeline. They are excluded from version control due to
file size.

## To regenerate all data files:

1. Run `02_data_generation/phase_2/1_Setup.py` (generates
   the raw admission and patient tables)

2. Run `03_analysis/phase_3/BI_Export.py` (generates the
   six analytical output CSVs)

## Expected files after generation:

| File | Rows | Description |
|---|---|---|
| dim_patients.csv | ~3,000 | Patient demographics |
| dim_departments.csv | 10 | Department reference data |
| fact_admissions_enriched.csv | ~48,000 | Full enriched fact table |
| vw_bottleneck_scores.csv | 9 | Department bottleneck ranking |
| vw_monthly_trend.csv | ~108 | Monthly aggregations |
| vw_hourly_heatmap.csv | ~1,512 | Hour × day wait matrix |
| vw_acuity_analysis.csv | ~45 | Acuity × department cross-tab |
| dataset_metadata.csv | 1 | Generation parameters |

## Generation parameters:

- Random seed: 42
- Year: 2024
- n_patients: 3,000
- Daily base volume: ~130 admissions
- Run time: approximately 90 seconds
