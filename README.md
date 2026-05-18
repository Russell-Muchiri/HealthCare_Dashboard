# HealthCare_Dashboard
### Patient Flow & Efficiency Analysis — FY2024

> **An end-to-end analytics project** identifying operational bottlenecks
> across a nine-department hospital using a clinical star schema,
> Python-generated synthetic data, SQL analytical views, and an
> interactive Power BI dashboard.

---

## What This Project Found

Four findings. Three actions. No capital expenditure required.

| Finding | Metric | Status |
|---|---|---|
| A&E is the primary bottleneck | Breach rate: 24.3% | 🔴 Critical |
| 68% of breaches in 3-hour peak window | Tue–Fri 6–9pm | 🔴 Staffing gap |
| General Medicine delayed discharge | ~7 beds blocked/day | 🟠 Process gap |
| Winter surge unmatched by response | 9-week lag to action | 🟠 Planning gap |

**Three priority actions** (all operational, no capital required):
1. Redeploy 2 triage staff to A&E peak window — est. −20 min avg wait
2. Discharge coordination for 70+/comorbidity cohort — est. +7 beds/day
3. Winter escalation protocol from 1 November — prevents January crisis

---

## Project Architecture

Synthetic data (Python) → PostgreSQL star schema → SQL analytical views
→ Power BI dashboard (3 pages, DAX measures) → Executive presentation

### Technical Stack

| Layer | Tool | Purpose |
|---|---|---|
| Data generation | Python 3.11, pandas, NumPy, Faker | Realistic patient simulation |
| Database | PostgreSQL 15 | Star schema + analytical views |
| Analysis | pandas, scipy, Jupyter | Cleaning, feature engineering |
| Dashboard | Power BI Desktop, DAX | Interactive 3-page BI report |
| Presentation | PowerPoint, PDF | Executive deck + insights report |

---

## Key Design Decisions

These are the non-obvious choices in this project. Being able to
explain them is more important than the code itself.

**Why a star schema?**
Optimised for analytical read performance. Power BI and Tableau
are designed to sit on star schemas. A normalised database would
require joining six tables per query and is optimised for writes,
not reads.

**Why log-normal distributions for wait times?**
Real hospital wait time data is right-skewed with a heavy tail.
A normal distribution produces symmetric data with impossible
negative values. Log-normal is the empirically documented model
for this data type (Hurwitz et al., 2014).

**Why winsorise rather than drop outliers?**
Extreme wait times in healthcare are real operational events, not
errors. Dropping them underestimates problem severity. Winsorising
at P99 limits distortion while preserving all records. Raw values
retained in audit columns.

**Why 40/35/25 weights in the bottleneck score?**
Breach rate (40%) maps to regulatory compliance — the metric a
hospital board is legally measured against. Average wait (35%)
maps to patient experience. LOS (25%) maps to system efficiency.
Prioritising regulatory compliance over operational throughput
reflects real clinical governance structure.

---

## How to Reproduce This Project

### Prerequisites
- Python 3.9+
- PostgreSQL 15+
- Power BI Desktop (free)
- VsCode/ other IDE

### Step 1 — Install dependencies
```bash
pip install -r requirements.txt
```

### Step 2 — Set up the database
```bash
psql -U postgres -f 01_schema/create_schema.sql
psql -U postgres -d hospital_ops -f 01_schema/seed_departments.sql
python HealthCare_Dashboard\phase_2\Department_times.py
```

### Step 3 — Generate the data
Open and run:

**HealthCare_Dashboard\phase_2\1_Setup.py**

Expected output: ~47,000–50,000 admission records.
Random seed is set to 42 — output is identical on every run.

### Step 4 — Run the analysis
Open and run all cells in:

**HealthCare_Dashboard\phase_3\BI_Export.py**

This produces the six CSV files in /data/ that Power BI uses.

### Step 5 — Open the dashboard
Open `HealthCare Dashboard BI.pbix` in Power BI Desktop.
If prompted to reconnect data sources, point each source to
the corresponding CSV in /data/.

---

## Dataset Characteristics

| Property | Value |
|---|---|
| Total admissions | ~48,000 |
| Date range | 1 Jan 2024 – 31 Dec 2024 |
| Departments | 9 |
| Random seed | 42 (fully reproducible) |
| Generation method | Non-homogeneous Poisson process |
| Wait time distribution | Log-normal (calibrated to NHS patterns) |
| Outlier treatment | Winsorised at P99 |

See `HealthCare_Dashboard\phase_2\dataset_metadata.csv` for full generation parameters.

---

## Repository Structure
01_schema/        Database schema, ERD, date dimension population
02_data_generation/  Python simulation notebook + validation report
03_analysis/      Cleaning notebook + all six SQL analytical views
04_powerbi/       .pbix file, DAX documentation, screenshots
05_presentation/  Executive slide deck + insights report PDF
data/             All CSV outputs ready for Power BI connection

---

## Limitations

This analysis uses synthetic data calibrated to published NHS demand
patterns. Findings are directionally valid but must be validated
against actual admission records before operational decisions are
made. See Section 4 of the insights report for full limitations.

---

## Author
Russell Kenji Muchiri
