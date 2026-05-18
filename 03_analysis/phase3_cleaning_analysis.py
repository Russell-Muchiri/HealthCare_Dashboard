import pandas as pd
import numpy as np
import psycopg2
import scipy.stats as stats
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import timedelta

from dotenv import load_dotenv
import os

load_dotenv() 

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)

admissions = pd.read_sql("""
    SELECT
        fa.*,
        dd.dept_name, dd.dept_type,
        dd.total_beds, dd.staffed_beds,
        dd.target_wait_mins, dd.occupancy_threshold,
        dp.gender, dp.age_group,
        dp.ethnicity, dp.has_comorbidity,
        dt.full_date, dt.day_name, dt.month,
        dt.month_name, dt.is_weekend,
        dt.is_bank_holiday, dt.week_number,
        dt.day_of_week, dt.year
    FROM fact_admissions fa
    JOIN dim_departments dd ON fa.department_id = dd.department_id
    JOIN dim_patients    dp ON fa.patient_id     = dp.patient_id
    JOIN dim_dates       dt ON fa.date_id         = dt.date_id
    ORDER BY fa.arrival_time
""", conn)

print(f"Loaded {len(admissions):,} rows × {admissions.shape[1]} columns")

#----------------------------------------------
#Null audit - Check 1
#----------------------------------------------

print("\n── NULL AUDIT ──────────────────────────────────────")
null_report = admissions.isnull().sum()
null_pct    = (admissions.isnull().mean() * 100).round(2)
null_df = pd.DataFrame({'nulls': null_report, 'pct': null_pct})
print(null_df[null_df['nulls'] > 0].to_string())

# Acceptable: triage_time may be null for outpatient/diagnostic
# Not acceptable: wait_time_mins, arrival_time, dept_name nulls
critical_cols = ['wait_time_mins', 'length_of_stay_hrs',
                 'arrival_time', 'dept_name', 'acuity_level']
for col in critical_cols:
    n = admissions[col].isnull().sum()
    status = "✓" if n == 0 else "✗ PROBLEM"
    print(f"  {col:<30} nulls={n}  {status}")


#----------------------------------------------
#Logic -- Check 2
#----------------------------------------------

print("\n── LOGICAL CONSISTENCY ─────────────────────────────")

# Discharge must be after arrival
bad_timestamps = admissions[
    admissions['discharge_time'] <= admissions['arrival_time']
]
print(f"Discharge ≤ arrival       : {len(bad_timestamps)} rows")

# Wait time must be positive
bad_wait = admissions[admissions['wait_time_mins'] <= 0]
print(f"Wait time ≤ 0 mins        : {len(bad_wait)} rows")

# LOS must be positive
bad_los = admissions[admissions['length_of_stay_hrs'] <= 0]
print(f"LOS ≤ 0 hours             : {len(bad_los)} rows")

# Triage must be after arrival (where it exists)
bad_triage = admissions[
    admissions['triage_time'].notna() &
    (admissions['triage_time'] < admissions['arrival_time'])
]
print(f"Triage before arrival     : {len(bad_triage)} rows")

# Fix: drop any rows with logical violations
before = len(admissions)
admissions = admissions[
    (admissions['discharge_time'] > admissions['arrival_time']) &
    (admissions['wait_time_mins'] > 0) &
    (admissions['length_of_stay_hrs'] > 0)
].copy()
print(f"\nRows removed in cleaning  : {before - len(admissions)}")
print(f"Clean dataset             : {len(admissions):,} rows")

#----------------------------------------------
#Outliers -- Check 3
#----------------------------------------------

print("\n── OUTLIER ANALYSIS ────────────────────────────────")

def outlier_report(series, name, unit):
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr     = q3 - q1
    lower   = q1 - 3.0 * iqr   # 3×IQR = extreme outliers only
    upper   = q3 + 3.0 * iqr
    outliers = series[(series < lower) | (series > upper)]
    print(f"\n  {name} ({unit}):")
    print(f"    Mean={series.mean():.1f}  Median={series.median():.1f}  "
          f"P95={series.quantile(0.95):.1f}  P99={series.quantile(0.99):.1f}")
    print(f"    IQR bounds: [{lower:.1f}, {upper:.1f}]")
    print(f"    Extreme outliers: {len(outliers)} ({len(outliers)/len(series)*100:.2f}%)")
    return lower, upper

wt_lo, wt_hi = outlier_report(admissions['wait_time_mins'],   'Wait time',       'mins')
ls_lo, ls_hi = outlier_report(admissions['length_of_stay_hrs'],'Length of stay',  'hrs')

# Decision: cap (winsorise) rather than drop — preserves row count
# Rationale: extreme wait times represent real events (surge days, incidents)
# Cap at 99th percentile to reduce distortion without discarding data
wt_p99  = admissions['wait_time_mins'].quantile(0.99)
los_p99 = admissions['length_of_stay_hrs'].quantile(0.99)

admissions['wait_time_mins_raw']     = admissions['wait_time_mins'].copy()
admissions['los_hrs_raw']            = admissions['length_of_stay_hrs'].copy()

admissions['wait_time_mins']         = admissions['wait_time_mins'].clip(upper=wt_p99)
admissions['length_of_stay_hrs']     = admissions['length_of_stay_hrs'].clip(upper=los_p99)

print(f"\n  Winsorised wait at P99  : {wt_p99:.1f} mins")
print(f"  Winsorised LOS at P99   : {los_p99:.1f} hrs")
print("  Raw values preserved in _raw columns for audit trail")

print("\n── FEATURE ENGINEERING ─────────────────────────────")

# ── 1. Breach flag — did this patient exceed the target wait? ──────
admissions['breach_flag'] = (
    admissions['wait_time_mins'] > admissions['target_wait_mins']
).astype(int)

# ── 2. Shift period — morning / afternoon / night ──────────────────
def assign_shift(hour):
    if 6 <= hour < 14:  return 'morning'
    elif 14 <= hour < 22: return 'afternoon'
    else:               return 'night'

admissions['arrival_hour']  = admissions['arrival_time'].dt.hour
admissions['shift_period']  = admissions['arrival_hour'].apply(assign_shift)

# ── 3. Day type ───────────────────────────────────────────────────
admissions['day_type'] = admissions.apply(
    lambda r: 'Bank Holiday' if r['is_bank_holiday']
              else ('Weekend' if r['is_weekend'] else 'Weekday'), axis=1
)

# ── 4. Throughput — patients discharged per day per department ─────
daily_discharges = (
    admissions
    .assign(discharge_date=admissions['discharge_time'].dt.date)
    .groupby(['discharge_date', 'dept_name'])
    .size()
    .reset_index(name='daily_discharges')
)

# ── 5. Rolling 7-day average wait time per department ─────────────
admissions_sorted = admissions.sort_values('arrival_time')

dept_daily_wait = (
    admissions_sorted
    .groupby(['full_date', 'dept_name'])['wait_time_mins']
    .mean()
    .reset_index()
    .rename(columns={'wait_time_mins': 'avg_daily_wait'})
)
dept_daily_wait['rolling_7d_wait'] = (
    dept_daily_wait
    .groupby('dept_name')['avg_daily_wait']
    .transform(lambda x: x.rolling(7, min_periods=1).mean())
)

# ── 6. Occupancy rate — snapshot per day per department ───────────
#   count admissions active at midnight each day
def compute_daily_occupancy(df):
    results = []
    dates = pd.date_range('2024-01-01', '2024-12-31', freq='D')
    depts = df[['dept_name','total_beds','staffed_beds']].drop_duplicates('dept_name')
    
    for date in dates:
        midnight = pd.Timestamp(date) + timedelta(hours=23, minutes=59)
        # Active = arrived before midnight AND not yet discharged
        active = df[
            (df['arrival_time']   <= midnight) &
            (df['discharge_time'] >  midnight) &
            (df['total_beds']     >  0)         # exclude diagnostic (no beds)
        ]
        for _, dept_row in depts[depts['total_beds'] > 0].iterrows():
            dept_active = active[active['dept_name'] == dept_row['dept_name']]
            n_occupied  = len(dept_active)
            occ_rate    = n_occupied / dept_row['staffed_beds'] if dept_row['staffed_beds'] > 0 else 0
            results.append({
                'date':         date.date(),
                'dept_name':    dept_row['dept_name'],
                'n_occupied':   n_occupied,
                'staffed_beds': dept_row['staffed_beds'],
                'occupancy_rate': round(min(occ_rate, 1.0), 4)
            })
    
    return pd.DataFrame(results)

print("Computing daily occupancy (this takes ~60 seconds)...")
occupancy_df = compute_daily_occupancy(admissions)
print(f"Occupancy table: {len(occupancy_df):,} rows ✓")

# ── 7. Bottleneck score — composite ranking per department ─────────
#    Combines: breach rate + normalised avg wait + avg occupancy
bottleneck = admissions.groupby('dept_name').agg(
    avg_wait      = ('wait_time_mins',   'mean'),
    median_wait   = ('wait_time_mins',   'median'),
    breach_rate   = ('breach_flag',      'mean'),
    avg_los_hrs   = ('length_of_stay_hrs','mean'),
    total_visits  = ('admission_id',     'count'),
    p95_wait      = ('wait_time_mins',   lambda x: x.quantile(0.95))
).reset_index()

# Normalise 0–1 for composite score
def normalise(s): return (s - s.min()) / (s.max() - s.min() + 1e-9)

bottleneck['score'] = (
    0.40 * normalise(bottleneck['breach_rate']) +
    0.35 * normalise(bottleneck['avg_wait'])    +
    0.25 * normalise(bottleneck['avg_los_hrs'])
).round(4)

bottleneck['bottleneck_rank'] = bottleneck['score'].rank(
    ascending=False, method='min'
).astype(int)

bottleneck = bottleneck.sort_values('bottleneck_rank')
print("\nBottleneck ranking:")
print(bottleneck[['dept_name','avg_wait','breach_rate',
                   'score','bottleneck_rank']].to_string(index=False))



#  export everything Power BI needs

views = {
    'fact_admissions_enriched' : 'SELECT * FROM vw_admissions_enriched',
    'dept_kpis'                : 'SELECT * FROM vw_dept_kpis',
    'monthly_trend'            : 'SELECT * FROM vw_monthly_trend',
    'hourly_heatmap'           : 'SELECT * FROM vw_hourly_heatmap',
    'bottleneck_scores'        : 'SELECT * FROM vw_bottleneck_scores',
    'acuity_analysis'          : 'SELECT * FROM vw_acuity_analysis',
    
    'dim_departments'          : 'SELECT * FROM dim_departments',
    'dim_patients'             : 'SELECT * FROM dim_patients',
    'dim_dates'                : 'SELECT * FROM dim_dates',

    'vw_bottleneck_scores'     : 'SELECT * FROM vw_bottleneck_scores',
    'vw_monthly_trend'         : 'SELECT * FROM vw_monthly_trend',
    'vw_hourly_heatmap'        : 'SELECT * FROM vw_hourly_heatmap',
    'vw_acuity_analysis'       : 'SELECT * FROM vw_acuity_analysis',
}

for filename, query in views.items():
    df = pd.read_sql(query, conn)
    df.to_csv(f'{filename}.csv', index=False)
    print(f"  {filename}.csv — {len(df):,} rows ✓")

conn.close()
print("\nAll analytical tables exported ✓")
