-- Create the database
CREATE DATABASE hospital_ops;
\c hospital_ops;

-- ─────────────────────────────────────────
-- DIMENSION: dates
-- ─────────────────────────────────────────
CREATE TABLE dim_dates (
    date_id          SERIAL PRIMARY KEY,
    full_date        DATE NOT NULL UNIQUE,
    year             INT NOT NULL,
    quarter          INT NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month            INT NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name       VARCHAR(10) NOT NULL,
    week_number      INT NOT NULL,
    day_of_week      INT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    day_name         VARCHAR(10) NOT NULL,
    is_weekend       BOOLEAN NOT NULL DEFAULT FALSE,
    is_bank_holiday  BOOLEAN NOT NULL DEFAULT FALSE,
    shift_period     VARCHAR(10) CHECK (shift_period IN ('morning','afternoon','night'))
);

-- ─────────────────────────────────────────
-- DIMENSION: patients
-- ─────────────────────────────────────────
CREATE TABLE dim_patients (
    patient_id        SERIAL PRIMARY KEY,
    gender            VARCHAR(10) CHECK (gender IN ('male','female','other')),
    age_group         VARCHAR(15) CHECK (age_group IN ('0-17','18-34','35-54','55-69','70+')),
    ethnicity         VARCHAR(40),
    postcode_district VARCHAR(10),
    has_comorbidity   BOOLEAN NOT NULL DEFAULT FALSE
);

-- ─────────────────────────────────────────
-- DIMENSION: departments
-- ─────────────────────────────────────────
CREATE TABLE dim_departments (
    department_id       SERIAL PRIMARY KEY,
    dept_name           VARCHAR(60) NOT NULL,
    dept_type           VARCHAR(20) CHECK (dept_type IN
                            ('emergency','inpatient','outpatient','surgical','diagnostic')),
    floor_level         VARCHAR(10),
    total_beds          INT NOT NULL CHECK (total_beds > 0),
    staffed_beds        INT NOT NULL CHECK (staffed_beds <= total_beds),
    target_wait_mins    INT NOT NULL DEFAULT 240,
    occupancy_threshold NUMERIC(4,2) NOT NULL DEFAULT 0.85
);

-- ─────────────────────────────────────────
-- FACT: admissions (central table)
-- ─────────────────────────────────────────
CREATE TABLE fact_admissions (
    admission_id          SERIAL PRIMARY KEY,
    patient_id            INT NOT NULL REFERENCES dim_patients(patient_id),
    department_id         INT NOT NULL REFERENCES dim_departments(department_id),
    date_id               INT NOT NULL REFERENCES dim_dates(date_id),

    -- Timestamp chain
    arrival_time          TIMESTAMP NOT NULL,
    triage_time           TIMESTAMP,
    bed_assigned_time     TIMESTAMP,
    admission_time        TIMESTAMP,
    discharge_time        TIMESTAMP,

    -- Pre-computed metrics (populated by trigger or ETL)
    wait_time_mins        NUMERIC(8,2),
    length_of_stay_hrs    NUMERIC(8,2),

    -- Categorical fields
    admission_type        VARCHAR(20) CHECK (admission_type IN
                              ('emergency','elective','transfer','maternity')),
    acuity_level          VARCHAR(5)  CHECK (acuity_level IN ('P1','P2','P3','P4','P5')),
    discharge_disposition VARCHAR(30) CHECK (discharge_disposition IN
                              ('home','transferred','deceased','self_discharge','admitted')),
    insurance_type        VARCHAR(20) CHECK (insurance_type IN
                              ('nhif','private','cash','government','uninsured'))
);

-- ─────────────────────────────────────────
-- INDEXES (critical for Power BI performance)
-- ─────────────────────────────────────────
CREATE INDEX idx_admissions_dept    ON fact_admissions(department_id);
CREATE INDEX idx_admissions_date    ON fact_admissions(date_id);
CREATE INDEX idx_admissions_patient ON fact_admissions(patient_id);
CREATE INDEX idx_admissions_arrival ON fact_admissions(arrival_time);
CREATE INDEX idx_dates_full_date    ON dim_dates(full_date);

-- ─────────────────────────────────────────
-- SEED: department reference data
-- ─────────────────────────────────────────
INSERT INTO dim_departments
    (dept_name, dept_type, floor_level, total_beds, staffed_beds, target_wait_mins, occupancy_threshold)
VALUES
    ('Accident & Emergency',  'emergency',   'G',  40, 36, 240, 0.85),
    ('ICU',                   'inpatient',   '2',  12, 12,  60, 0.80),
    ('General Medicine',      'inpatient',   '3',  50, 45, 480, 0.90),
    ('Surgical Ward',         'inpatient',   '4',  35, 30, 360, 0.85),
    ('Cardiology',            'inpatient',   '3',  28, 25, 360, 0.85),
    ('Paediatrics',           'inpatient',   '5',  30, 28, 360, 0.80),
    ('Maternity',             'inpatient',   '5',  25, 22, 480, 0.85),
    ('Radiology',             'diagnostic',  '1',   0,  0, 120, 0.90),
    ('Pathology / Lab',       'diagnostic',  '1',   0,  0,  90, 0.90),
    ('Outpatient Clinic',     'outpatient',  '2',   0,  0, 180, 0.85);
