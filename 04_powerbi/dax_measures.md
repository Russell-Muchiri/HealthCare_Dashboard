# DAX Measures Reference
### Healthcare Operations Dashboard

All measures live in the `_Measures` table.
Created separately from data tables to keep the model organised.

---

## Group 1 — Core Volume KPIs

### Total Admissions
```dax
Total Admissions =
COUNTROWS( fact_admissions_enriched )
```
**Business definition:** Count of all patient visits in the current
filter context. Responds to all slicers (department, date, acuity).

**Why COUNTROWS and not COUNT(column)?**
COUNTROWS counts rows regardless of null values in any column.
COUNT(column) skips nulls. For an admission count, every row is
a valid admission — COUNTROWS is correct.

---

### Total Patients
```dax
Total Patients =
DISTINCTCOUNT( fact_admissions_enriched[patient_id] )
```
**Business definition:** Number of unique patients, not visits.
A patient admitted three times counts as one patient here.

**Why not COUNTROWS?**
COUNTROWS would count visits, not people. For a patient volume
metric, distinct patients is the correct denominator.

---

### Breach Rate %
```dax
Breach Rate % =
DIVIDE(
    [Total Breaches],
    [Total Admissions],
    0
) * 100
```
**Business definition:** Percentage of visits exceeding the
department's target_wait_mins.

**Why DIVIDE() and not /?**
DIVIDE() handles division by zero gracefully — returns the third
argument (0) instead of an error. When a slicer filters to a
department with no data, [Total Admissions] = 0. Without DIVIDE(),
the KPI card shows an error. With it, it shows 0%.

---

## Group 2 — Wait Time Measures

### Avg Wait Time (mins)
```dax
Avg Wait Time (mins) =
AVERAGE( fact_admissions_enriched[wait_time_mins] )
```

### Median Wait Time
```dax
Median Wait Time =
MEDIANX(
    fact_admissions_enriched,
    fact_admissions_enriched[wait_time_mins]
)
```
**Why both mean and median?**
Mean is pulled upward by extreme values — a surge day with ten
patients waiting six hours raises the monthly mean significantly.
Median is resistant to outliers and better represents the typical
patient's experience. Clinical directors need both: mean for
resource planning, median for patient experience benchmarking.

### P95 Wait Time
```dax
P95 Wait Time =
PERCENTILEX.INC(
    fact_admissions_enriched,
    fact_admissions_enriched[wait_time_mins],
    0.95
)
```
**Business definition:** 95% of patients wait less than this value.
Used to characterise the tail of the distribution — how bad is the
worst-case experience for patients in the top 5%?

---

## Group 3 — Time Intelligence

### Rolling 7-Day Average Wait
```dax
Rolling 7D Avg Wait =
AVERAGEX(
    DATESINPERIOD(
        dim_dates[full_date],
        LASTDATE( dim_dates[full_date] ),
        -7,
        DAY
    ),
    [Avg Wait Time (mins)]
)
```
**How it works:** DATESINPERIOD creates a dynamic window of the
seven days ending on the last visible date. AVERAGEX iterates
over each day in that window, computes [Avg Wait Time] for each,
then averages the results. This smooths daily noise and reveals
the structural trend beneath short-term variance.

**Why this matters:** Daily wait time data is noisy — a single
surge day can spike the daily average. The rolling 7-day average
removes that noise. The seasonal pattern (winter rise, summer dip)
becomes visible only with this smoothing applied.

### Month-over-Month Wait Change
```dax
MoM Wait Change =
VAR CurrentMonth = [Avg Wait Time (mins)]
VAR PreviousMonth =
    CALCULATE(
        [Avg Wait Time (mins)],
        DATEADD( dim_dates[full_date], -1, MONTH )
    )
RETURN
    IF(
        NOT ISBLANK( PreviousMonth ),
        CurrentMonth - PreviousMonth,
        BLANK()
    )
```
**How it works:** DATEADD shifts the filter context back by exactly
one month. VAR stores intermediate values for readability. The IF
check returns BLANK() for the first month (no previous month
exists) rather than an error.

**Why store in VAR?**
Using VAR makes the formula readable and prevents the engine from
evaluating [Avg Wait Time (mins)] twice. In a large dataset,
evaluating a measure twice doubles the computation cost.

---

## Group 4 — RAG Status

### Dept RAG Status
```dax
Dept RAG Status =
VAR BreachPct = [Breach Rate %]
RETURN
    SWITCH(
        TRUE(),
        BreachPct >= 20, "Red",
        BreachPct >= 10, "Amber",
        "Green"
    )
```
**Thresholds:** < 10% = Green (acceptable), 10–19% = Amber
(early warning), ≥ 20% = Red (critical). Based on NHS operational
performance classification standards.

**Why SWITCH(TRUE(),...) and not nested IF?**
SWITCH(TRUE(),...) is the DAX equivalent of CASE WHEN. It is
more readable than nested IF statements, evaluates conditions
in order, and returns the first match. Three conditions in nested
IF would require IF(x, "Red", IF(y, "Amber", "Green")) — readable
with two levels but unmanageable at five or more.

### Wait RAG Numeric
```dax
Wait RAG Numeric =
SWITCH( [Wait Time RAG], "Green", 1, "Amber", 2, "Red", 3, 0 )
```
**Why does this exist?**
Power BI's conditional formatting rules require numeric inputs,
not text. You cannot say "colour the cell red if the value is
'Red'". You say "colour the cell red if the value is 3". This
companion measure converts the text RAG to a number that the
conditional formatting rules can consume.

---

## Group 5 — Time Intelligence Reference

| Measure | Window | Primary Use |
|---|---|---|
| Rolling 7D Avg Wait | 7 days ending on last visible date | Trend smoothing |
| MoM Wait Change | vs same metric one month prior | Monthly delta |
| YTD Admissions | 1 Jan to last visible date | Cumulative volume |
| Breach Rate % | Current filter context | KPI cards, bar chart |
| P95 Wait Time | Current filter context | Distribution tail |
