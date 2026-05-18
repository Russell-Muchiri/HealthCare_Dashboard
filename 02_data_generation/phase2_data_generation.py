import pandas as pd
import numpy as np
from faker import Faker
from datetime import datetime, timedelta
import psycopg2
import random
import scipy.stats as stats

fake = Faker('en_GB')       # British locale — postcodes, names
np.random.seed(42)          # reproducibility — critical to reproduce exact data
random.seed(42)

print("Libraries loaded ✓")

# Department config: (mean_wait_mins, std_dev, mean_los_hrs, acuity_distribution)
DEPT_CONFIG = {
    'Accident & Emergency': {
        'type': 'emergency',
        'wait_mu': 3.6,    # log-normal mu (exp(3.6) ≈ 36 mins average)
        'wait_sigma': 0.8,
        'los_mu': 4.2,     # log-normal mu for length of stay in hours
        'los_sigma': 0.9,
        'acuity_weights': [0.05, 0.20, 0.40, 0.25, 0.10],  # P1–P5
        'admission_types': {'emergency': 0.90, 'transfer': 0.10},
        'discharge_dispo': {
            'home': 0.55, 'admitted': 0.30,
            'transferred': 0.08, 'self_discharge': 0.05, 'deceased': 0.02
        }
    },
    'ICU': {
        'type': 'inpatient',
        'wait_mu': 2.5,
        'wait_sigma': 0.6,
        'los_mu': 3.8,     # ICU stays are long: exp(3.8) ≈ 45 hrs average
        'los_sigma': 1.2,
        'acuity_weights': [0.60, 0.35, 0.05, 0.0, 0.0],   # Almost all P1/P2
        'admission_types': {'emergency': 0.70, 'transfer': 0.30},
        'discharge_dispo': {
            'home': 0.02, 'admitted': 0.65,
            'transferred': 0.20, 'self_discharge': 0.00, 'deceased': 0.13
        }
    },
    'General Medicine': {
        'type': 'inpatient',
        'wait_mu': 4.1,
        'wait_sigma': 0.7,
        'los_mu': 3.2,
        'los_sigma': 0.8,
        'acuity_weights': [0.02, 0.15, 0.45, 0.30, 0.08],
        'admission_types': {'emergency': 0.50, 'elective': 0.45, 'transfer': 0.05},
        'discharge_dispo': {
            'home': 0.72, 'admitted': 0.10,
            'transferred': 0.10, 'self_discharge': 0.05, 'deceased': 0.03
        }
    },
    'Surgical Ward': {
        'type': 'surgical',
        'wait_mu': 3.8,
        'wait_sigma': 0.6,
        'los_mu': 3.5,
        'los_sigma': 0.7,
        'acuity_weights': [0.01, 0.10, 0.40, 0.40, 0.09],
        'admission_types': {'elective': 0.75, 'emergency': 0.20, 'transfer': 0.05},
        'discharge_dispo': {
            'home': 0.80, 'admitted': 0.08,
            'transferred': 0.08, 'self_discharge': 0.02, 'deceased': 0.02
        }
    },
    'Cardiology': {
        'type': 'inpatient',
        'wait_mu': 3.9,
        'wait_sigma': 0.7,
        'los_mu': 3.0,
        'los_sigma': 0.8,
        'acuity_weights': [0.10, 0.30, 0.40, 0.15, 0.05],
        'admission_types': {'emergency': 0.55, 'elective': 0.40, 'transfer': 0.05},
        'discharge_dispo': {
            'home': 0.68, 'admitted': 0.15,
            'transferred': 0.10, 'self_discharge': 0.03, 'deceased': 0.04
        }
    },
    'Paediatrics': {
        'type': 'inpatient',
        'wait_mu': 3.7,
        'wait_sigma': 0.7,
        'los_mu': 2.8,
        'los_sigma': 0.8,
        'acuity_weights': [0.03, 0.18, 0.45, 0.28, 0.06],
        'admission_types': {'emergency': 0.65, 'elective': 0.35},
        'discharge_dispo': {
            'home': 0.82, 'admitted': 0.10,
            'transferred': 0.05, 'self_discharge': 0.01, 'deceased': 0.02
        }
    },
    'Maternity': {
        'type': 'inpatient',
        'wait_mu': 3.5,
        'wait_sigma': 0.6,
        'los_mu': 2.5,
        'los_sigma': 0.6,
        'acuity_weights': [0.01, 0.05, 0.30, 0.50, 0.14],
        'admission_types': {'elective': 0.55, 'emergency': 0.35, 'maternity': 0.10},
        'discharge_dispo': {
            'home': 0.90, 'admitted': 0.05,
            'transferred': 0.03, 'self_discharge': 0.01, 'deceased': 0.01
        }
    },
    'Radiology': {
        'type': 'diagnostic',
        'wait_mu': 4.0,
        'wait_sigma': 0.7,
        'los_mu': 1.8,     # Short: diagnostic appointment, not a stay
        'los_sigma': 0.5,
        'acuity_weights': [0.01, 0.10, 0.40, 0.40, 0.09],
        'admission_types': {'elective': 0.60, 'emergency': 0.30, 'transfer': 0.10},
        'discharge_dispo': {
            'home': 0.70, 'admitted': 0.20,
            'transferred': 0.05, 'self_discharge': 0.04, 'deceased': 0.01
        }
    },
    'Outpatient Clinic': {
        'type': 'outpatient',
        'wait_mu': 4.2,
        'wait_sigma': 0.6,
        'los_mu': 1.5,
        'los_sigma': 0.4,
        'acuity_weights': [0.00, 0.05, 0.30, 0.50, 0.15],
        'admission_types': {'elective': 0.90, 'transfer': 0.10},
        'discharge_dispo': {
            'home': 0.88, 'admitted': 0.07,
            'transferred': 0.03, 'self_discharge': 0.01, 'deceased': 0.01
        }
    },
}

def get_hourly_arrival_weights(dept_type: str, is_weekend: bool, month: int) -> list:
    """
    Returns 24 probability weights (one per hour) for patient arrivals.
    Based on published NHS demand patterns and ALOS studies.
    """
    if dept_type == 'emergency':
        if is_weekend:
            # Weekend A&E: flatter curve, bigger late-night spike (Fri/Sat nights)
            weights = [
                3, 2, 2, 2, 2, 3,   # 0–5am:  low but not zero (overnight presentations)
                5, 8, 10, 11, 11, 10, # 6–11am: morning ramp
                10, 9, 9, 9, 9, 10,  # 12–5pm: sustained afternoon
                11, 12, 10, 8, 6, 4  # 6–11pm: evening/night surge
            ]
        else:
            weights = [
                2, 1, 1, 1, 2, 4,    # 0–5am
                7, 10, 13, 14, 13, 11, # 6–11am: sharp morning peak
                10, 9, 9, 9, 8, 8,   # 12–5pm
                8, 7, 5, 4, 3, 2     # 6–11pm
            ]
    elif dept_type == 'surgical':
        # Elective surgery: almost all arrivals 6am–2pm (theatre lists)
        weights = [
            0, 0, 0, 0, 0, 1,
            8, 15, 18, 16, 14, 10,
            8, 5, 3, 1, 0, 0,
            0, 0, 0, 0, 0, 0
        ]
    elif dept_type == 'outpatient':
        # Clinic hours: 8am–5pm only
        weights = [
            0, 0, 0, 0, 0, 0,
            0, 5, 12, 16, 16, 12,
            10, 12, 10, 5, 2, 0,
            0, 0, 0, 0, 0, 0
        ]
    else:
        # Inpatient (ward transfers, GP admissions): bimodal
        weights = [
            1, 1, 1, 1, 1, 2,
            4, 8, 12, 13, 12, 10,
            9, 8, 8, 7, 6, 5,
            4, 3, 2, 1, 1, 1
        ]

    # Seasonal modifier: winter months boost volume by up to 25%
    # (respiratory illness, falls, festive excess)
    winter_boost = {12: 1.25, 1: 1.20, 2: 1.15, 11: 1.10, 3: 1.05}
    summer_dip   = {7: 0.90, 8: 0.88, 6: 0.92}
    
    modifier = winter_boost.get(month, summer_dip.get(month, 1.0))
    weights = [w * modifier for w in weights]
    
    # Normalise to probabilities
    total = sum(weights)
    return [w / total for w in weights]

fake = Faker()

def generate_admissions(n_patients: int = 3000, year: int = 2024) -> tuple:
    """
    Generates synthetic patient and admission records.
    Returns: (patients_df, admissions_df)
    """
    
    # --- Step 1: Generate patient pool ---
    patients = []
    for i in range(1, n_patients + 1):
        age_group = np.random.choice(
            ['0-17', '18-34', '35-54', '55-69', '70+'],
            p=[0.12, 0.18, 0.25, 0.22, 0.23]  # weighted toward older adults
        )
        # Comorbidity correlates with age — realistic
        comorbidity_p = {'0-17': 0.05, '18-34': 0.08, '35-54': 0.20,
                         '55-69': 0.42, '70+': 0.65}
        patients.append({
            'patient_id': i,
            'gender': np.random.choice(['male', 'female', 'other'], p=[0.49, 0.50, 0.01]),
            'age_group': age_group,
            'ethnicity': np.random.choice(
                ['White British', 'African', 'Asian/British Asian',
                 'Mixed/Multiple', 'Other'],
                p=[0.44, 0.26, 0.14, 0.08, 0.08]   # Nairobi-relevant demographics
            ),
            'postcode_district': fake.postcode()[:4],
            'has_comorbidity': np.random.random() < comorbidity_p[age_group]
        })
    patients_df = pd.DataFrame(patients)

    # --- Step 2: Generate admissions ---
    admissions = []
    dept_names = list(DEPT_CONFIG.keys())
    
    # Volume weights per department (A&E and General get most admissions)
    dept_weights = [0.28, 0.04, 0.18, 0.12, 0.10, 0.08, 0.06, 0.07, 0.07]
    dept_weights = [w / sum(dept_weights) for w in dept_weights]

    # Generate dates across the full year
    start_date = datetime(year, 1, 1)
    end_date   = datetime(year, 12, 31)
    date_range = (end_date - start_date).days

    admission_id = 1

    # Daily volume varies: base ~100–150/day with seasonal + weekend modifiers
    for day_offset in range(date_range + 1):
        current_date = start_date + timedelta(days=day_offset)
        is_weekend   = current_date.weekday() >= 5
        month        = current_date.month
        
        # Base daily volume with seasonal noise
        base_volume = 130
        seasonal_factor = {12: 1.3, 1: 1.25, 2: 1.2, 11: 1.1, 3: 1.05,
                           6: 0.9, 7: 0.85, 8: 0.88}.get(month, 1.0)
        weekend_factor = 0.82 if is_weekend else 1.0
        daily_volume = int(np.random.poisson(
            base_volume * seasonal_factor * weekend_factor
        ))

        for _ in range(daily_volume):
            # Pick department
            dept_name = np.random.choice(dept_names, p=dept_weights)
            cfg = DEPT_CONFIG[dept_name]

            # Pick arrival hour from realistic distribution
            hour_weights = get_hourly_arrival_weights(
                cfg['type'], is_weekend, month
            )
            hour    = np.random.choice(range(24), p=hour_weights)
            minute  = np.random.randint(0, 60)
            second  = np.random.randint(0, 60)
            arrival = datetime(
                current_date.year, current_date.month, current_date.day,
                hour, minute, second
            )

            # Wait time — log-normal (always positive, right-skewed)
            wait_mins = np.random.lognormal(cfg['wait_mu'], cfg['wait_sigma'])
            wait_mins = max(2.0, min(wait_mins, 600.0))  # clip to [2, 600] mins

            # Acuity modifies wait time: P1 gets faster service
            acuity = np.random.choice(
                ['P1', 'P2', 'P3', 'P4', 'P5'],
                p=cfg['acuity_weights']
            )
            acuity_multiplier = {'P1': 0.25, 'P2': 0.55, 'P3': 1.0,
                                  'P4': 1.40, 'P5': 1.80}[acuity]
            wait_mins *= acuity_multiplier

            # Length of stay — also log-normal
            los_hrs = np.random.lognormal(cfg['los_mu'], cfg['los_sigma'])
            los_hrs = max(0.5, min(los_hrs, 720.0))   # clip: 30 min to 30 days

            # Comorbidity bumps LOS by up to 40%
            patient = patients_df.sample(1).iloc[0]
            if patient['has_comorbidity']:
                los_hrs *= np.random.uniform(1.10, 1.40)

            # Build timestamp chain
            triage_time      = arrival      + timedelta(minutes=wait_mins * 0.15)
            bed_assigned     = triage_time  + timedelta(minutes=wait_mins * 0.85)
            admission_time   = bed_assigned + timedelta(minutes=np.random.uniform(10, 45))
            discharge_time   = admission_time + timedelta(hours=los_hrs)

            # Admission type
            adm_types = cfg['admission_types']
            admission_type = np.random.choice(
                list(adm_types.keys()), p=list(adm_types.values())
            )

            # Discharge disposition
            dispo = cfg['discharge_dispo']
            discharge_dispo = np.random.choice(
                list(dispo.keys()), p=list(dispo.values())
            )

            # Insurance
            insurance = np.random.choice(
                ['nhif', 'private', 'cash', 'government', 'uninsured'],
                p=[0.35, 0.25, 0.20, 0.12, 0.08]
            )

            admissions.append({
                'admission_id':          admission_id,
                'patient_id':            int(patient['patient_id']),
                'dept_name':             dept_name,   # we'll join to dept_id later
                'arrival_time':          arrival,
                'triage_time':           triage_time,
                'bed_assigned_time':     bed_assigned,
                'admission_time':        admission_time,
                'discharge_time':        discharge_time,
                'wait_time_mins':        round(wait_mins, 2),
                'length_of_stay_hrs':    round(los_hrs,   2),
                'admission_type':        admission_type,
                'acuity_level':          acuity,
                'discharge_disposition': discharge_dispo,
                'insurance_type':        insurance
            })
            admission_id += 1

    admissions_df = pd.DataFrame(admissions)
    print(f"Generated {len(admissions_df):,} admissions for {len(patients_df):,} patients ✓")
    return patients_df, admissions_df


# Run it
patients_df, admissions_df = generate_admissions(n_patients=3000, year=2024)

print("=" * 55)
print("DATA VALIDATION REPORT")
print("=" * 55)

# 1. Volume and shape
print(f"\nTotal admissions : {len(admissions_df):,}")
print(f"Total patients   : {len(patients_df):,}")
print(f"Date range       : {admissions_df['arrival_time'].min().date()} "
      f"to {admissions_df['arrival_time'].max().date()}")

# 2. Wait time distribution — should be right-skewed, no negatives
wt = admissions_df['wait_time_mins']
print(f"\nWait time (mins):")
print(f"  Mean   : {wt.mean():.1f}")
print(f"  Median : {wt.median():.1f}")
print(f"  P95    : {wt.quantile(0.95):.1f}")
print(f"  Negatives: {(wt < 0).sum()}")   # Must be 0

# 3. Department distribution
print(f"\nAdmissions by department:")
dept_counts = admissions_df['dept_name'].value_counts()
for dept, count in dept_counts.items():
    pct = count / len(admissions_df) * 100
    print(f"  {dept:<30} {count:>5,}  ({pct:.1f}%)")

# 4. Acuity distribution — check it matches your config intent
print(f"\nAcuity distribution:")
print(admissions_df['acuity_level'].value_counts(normalize=True).round(3))

# 5. Seasonal check — December should be highest
print(f"\nMonthly admissions (seasonality check):")
admissions_df['month'] = admissions_df['arrival_time'].dt.month
monthly = admissions_df.groupby('month').size()
print(monthly.to_string())

# 6. Logical timestamp check — discharge must be after arrival
invalid_timestamps = (admissions_df['discharge_time'] <= admissions_df['arrival_time']).sum()
print(f"\nInvalid timestamps (discharge ≤ arrival): {invalid_timestamps}")  # Must be 0



from dotenv import load_dotenv
import os

load_dotenv()

#PostgreSQL Load

def load_to_postgres(patients_df, admissions_df):
    conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)
    cur = conn.cursor()

    # --- Load patients ---
    cur.executemany("""
        INSERT INTO dim_patients
            (patient_id, gender, age_group, ethnicity,
             postcode_district, has_comorbidity)
        VALUES (%(patient_id)s, %(gender)s, %(age_group)s, %(ethnicity)s,
                %(postcode_district)s, %(has_comorbidity)s)
        ON CONFLICT (patient_id) DO NOTHING
    """, patients_df.to_dict('records'))
    print(f"Patients loaded: {len(patients_df):,} ✓")

    # --- Map dept_name to dept_id ---
    cur.execute("SELECT department_id, dept_name FROM dim_departments")
    dept_map = {name: did for did, name in cur.fetchall()}

    # --- Map arrival_time date to date_id ---
    cur.execute("SELECT date_id, full_date FROM dim_dates")
    date_map = {str(d): did for did, d in cur.fetchall()}

    # --- Load admissions ---
    loaded = 0
    for _, row in admissions_df.iterrows():
        date_key = str(row['arrival_time'].date())
        dept_id  = dept_map.get(row['dept_name'])
        date_id  = date_map.get(date_key)

        if not dept_id or not date_id:
            continue  # skip unmapped rows

        cur.execute("""
            INSERT INTO fact_admissions (
                admission_id, patient_id, department_id, date_id,
                arrival_time, triage_time, bed_assigned_time,
                admission_time, discharge_time,
                wait_time_mins, length_of_stay_hrs,
                admission_type, acuity_level,
                discharge_disposition, insurance_type
            ) VALUES (
                %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
            ) ON CONFLICT (admission_id) DO NOTHING
        """, (
            int(row['admission_id']), int(row['patient_id']),
            dept_id, date_id,
            row['arrival_time'], row['triage_time'],
            row['bed_assigned_time'], row['admission_time'],
            row['discharge_time'],
            float(row['wait_time_mins']), float(row['length_of_stay_hrs']),
            row['admission_type'], row['acuity_level'],
            row['discharge_disposition'], row['insurance_type']
        ))
        loaded += 1

    conn.commit()
    cur.close()
    conn.close()
    print(f"Admissions loaded: {loaded:,} ✓")

load_to_postgres(patients_df, admissions_df)

# Export CSV ---------

# Export all four tables
patients_df.to_csv('dim_patients.csv', index=False)
admissions_df.to_csv('fact_admissions.csv', index=False)
print("CSVs exported ✓")

# Quick summary
summary = {
    'total_admissions': len(admissions_df),
    'total_patients': len(patients_df),
    'date_range': f"{admissions_df['arrival_time'].min().date()} to "
                  f"{admissions_df['arrival_time'].max().date()}",
    'departments': admissions_df['dept_name'].nunique(),
    'random_seed': 42,
    'generation_date': datetime.now().strftime('%Y-%m-%d')
}
pd.DataFrame([summary]).to_csv('dataset_metadata.csv', index=False)
print("Metadata saved ✓")

