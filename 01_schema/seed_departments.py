import psycopg2
import pandas as pd

from dotenv import load_dotenv
import os

load_dotenv()   # reads the .env file

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)
cur = conn.cursor()

# UK 2024 bank holidays (extend as needed)
bank_holidays = {
    '2024-01-01', '2024-03-29', '2024-04-01',
    '2024-05-06', '2024-05-27', '2024-08-26',
    '2024-12-25', '2024-12-26'
}

dates = pd.date_range('2024-01-01', '2024-12-31', freq='D')

for d in dates:
    ds = d.strftime('%Y-%m-%d')
    cur.execute("""
        INSERT INTO dim_dates
          (full_date, year, quarter, month, month_name,
           week_number, day_of_week, day_name,
           is_weekend, is_bank_holiday, shift_period)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, NULL)
        ON CONFLICT (full_date) DO NOTHING
    """, (
        ds, d.year, d.quarter, d.month,
        d.strftime('%B'),
        d.isocalendar()[1],
        d.dayofweek + 1,          # 1=Monday, 7=Sunday
        d.strftime('%A'),
        d.dayofweek >= 5,         # Saturday=5, Sunday=6
        ds in bank_holidays
    ))

conn.commit()
cur.close()
conn.close()
print("Date dimension populated — 366 rows inserted.")
