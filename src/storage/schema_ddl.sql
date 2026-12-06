-- ============================================================================
-- Google BigQuery Sandbox DDL / DQL Schema Design
-- Project : acefile-481917 (Acefile)
-- Dataset : nyc_taxi_dw (isolated from existing datasets; location: US)
-- Notes   : 100% Free-Tier BigQuery Sandbox compatible:
--           * No GCS bucket external staging (direct load_table_from_file).
--           * Zero row-level modification statements (Sandbox restricts DML).
--           * Sandbox tables retain a default 60-day expiration policy.
-- ============================================================================

-- 1. Dataset Creation (executed idempotently via Python google-cloud-bigquery)
CREATE SCHEMA IF NOT EXISTS `acefile-481917.nyc_taxi_dw`
OPTIONS (
  location = "US",
  description = "NYC Yellow Taxi Q1 2024 analytics data warehouse (Big Data Case Project)"
);

-- 2. Spatial Reference Table (loaded from data/raw/taxi_zone_lookup.csv)
CREATE OR REPLACE TABLE `acefile-481917.nyc_taxi_dw.taxi_zone_lookup` (
  LocationID INT64 OPTIONS (description = "Unique NYC TLC taxi zone ID (1-265)"),
  Borough STRING OPTIONS (description = "NYC Borough name, EWR, Unknown, or N/A"),
  Zone STRING OPTIONS (description = "Neighborhood or airport zone name"),
  service_zone STRING OPTIONS (description = "TLC service zone category")
);

-- 3. Calendar Dimension Table for Q1 2024 (built in Stage 6; 91 days incl. Feb 29 leap day)
CREATE OR REPLACE TABLE `acefile-481917.nyc_taxi_dw.dim_calendar` AS
SELECT
  d AS pickup_date,
  EXTRACT(DAYOFYEAR FROM d) AS pickup_day_of_year, -- 1 (Jan 1) .. 91 (Mar 31)
  EXTRACT(YEAR FROM d) AS year,
  EXTRACT(MONTH FROM d) AS month,
  FORMAT_DATE('%B', d) AS month_name,
  EXTRACT(DAY FROM d) AS day,
  EXTRACT(DAYOFWEEK FROM d) AS day_of_week, -- 1=Sunday .. 7=Saturday
  FORMAT_DATE('%A', d) AS day_name,
  EXTRACT(DAYOFWEEK FROM d) IN (1, 7) AS is_weekend,
  EXTRACT(ISOWEEK FROM d) AS week_of_year,
  d IN (
    DATE '2024-01-01', -- New Year's Day
    DATE '2024-01-15', -- Martin Luther King Jr. Day
    DATE '2024-02-19'  -- Presidents' Day
  ) AS is_us_federal_holiday
FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-03-31')) AS d;

-- 4. Clean Layer Table (schema definition; populated in Stage 5 from data/clean/ Parquet chunks)
-- Uses DATETIME for pickup/dropoff to preserve NYC wall-clock timestamps without UTC offset shift.
CREATE TABLE IF NOT EXISTS `acefile-481917.nyc_taxi_dw.yellow_taxi_clean` (
  VendorID INT64,
  tpep_pickup_datetime DATETIME,
  tpep_dropoff_datetime DATETIME,
  passenger_count INT64,
  trip_distance FLOAT64,
  RatecodeID INT64,
  store_and_fwd_flag STRING,
  PULocationID INT64,
  DOLocationID INT64,
  payment_type INT64,
  fare_amount FLOAT64,
  extra FLOAT64,
  mta_tax FLOAT64,
  tip_amount FLOAT64,
  tolls_amount FLOAT64,
  improvement_surcharge FLOAT64,
  total_amount FLOAT64,
  congestion_surcharge FLOAT64,
  Airport_fee FLOAT64,
  pickup_month STRING
);

-- 5. Analytics Fact Table — Optimized (executed in Stage 6 via DDL CTAS)
-- Sandbox Note: DATE-based TimePartitioning in BigQuery Sandbox enforces a 60-day partition_expiration_ms
-- evaluated against the partition date value (dropping historical 2024 partitions immediately).
-- Integer Range Partitioning on pickup_day_of_year (1..91) avoids partition-level expiration, preserves
-- all 9.07M rows under the 60-day table expiration, and still provides 91 exact daily partitions + clustering.
CREATE OR REPLACE TABLE `acefile-481917.nyc_taxi_dw.fact_taxi_trips`
PARTITION BY RANGE_BUCKET(pickup_day_of_year, GENERATE_ARRAY(1, 92, 1))
CLUSTER BY PUBorough, payment_type
AS
SELECT
  c.VendorID,
  c.tpep_pickup_datetime,
  c.tpep_dropoff_datetime,
  DATE(c.tpep_pickup_datetime) AS pickup_date,
  EXTRACT(DAYOFYEAR FROM DATE(c.tpep_pickup_datetime)) AS pickup_day_of_year,
  EXTRACT(HOUR FROM c.tpep_pickup_datetime) AS pickup_hour,
  cal.day_of_week,
  cal.day_name,
  cal.is_weekend,
  CASE
    WHEN EXTRACT(HOUR FROM c.tpep_pickup_datetime) BETWEEN 6 AND 9 THEN 'Pagi Sibuk (06-09)'
    WHEN EXTRACT(HOUR FROM c.tpep_pickup_datetime) BETWEEN 10 AND 15 THEN 'Siang (10-15)'
    WHEN EXTRACT(HOUR FROM c.tpep_pickup_datetime) BETWEEN 16 AND 19 THEN 'Sore Sibuk (16-19)'
    ELSE 'Malam/Dini Hari (20-05)'
  END AS time_slot,
  c.pickup_month,
  c.passenger_count,
  c.trip_distance,
  ROUND(DATETIME_DIFF(c.tpep_dropoff_datetime, c.tpep_pickup_datetime, SECOND) / 60.0, 2) AS trip_duration_min,
  ROUND(
    SAFE_DIVIDE(
      c.trip_distance,
      DATETIME_DIFF(c.tpep_dropoff_datetime, c.tpep_pickup_datetime, SECOND) / 3600.0
    ),
    2
  ) AS avg_speed_mph,
  c.RatecodeID,
  c.store_and_fwd_flag,
  c.PULocationID,
  COALESCE(pu.Borough, 'Unknown') AS PUBorough,
  COALESCE(pu.Zone, 'Unknown') AS PUZone,
  c.DOLocationID,
  COALESCE(doz.Borough, 'Unknown') AS DOBorough,
  COALESCE(doz.Zone, 'Unknown') AS DOZone,
  c.payment_type,
  c.fare_amount,
  ROUND(SAFE_DIVIDE(c.fare_amount, c.trip_distance), 4) AS fare_per_mile,
  c.extra,
  c.mta_tax,
  c.tip_amount,
  -- Domain rule: automatic tip capture applies only to credit card transactions (payment_type = 1)
  CASE
    WHEN c.payment_type = 1 AND c.fare_amount > 0
      THEN ROUND((c.tip_amount / c.fare_amount) * 100.0, 2)
    ELSE NULL
  END AS tip_pct,
  c.tolls_amount,
  c.improvement_surcharge,
  c.congestion_surcharge,
  c.Airport_fee,
  c.total_amount,
  (
    c.RatecodeID IN (2, 3)
    OR c.Airport_fee > 0
    OR c.PULocationID IN (1, 132, 138)
    OR c.DOLocationID IN (1, 132, 138)
  ) AS is_airport_trip
FROM `acefile-481917.nyc_taxi_dw.yellow_taxi_clean` AS c
LEFT JOIN `acefile-481917.nyc_taxi_dw.taxi_zone_lookup` AS pu
  ON c.PULocationID = pu.LocationID
LEFT JOIN `acefile-481917.nyc_taxi_dw.taxi_zone_lookup` AS doz
  ON c.DOLocationID = doz.LocationID
LEFT JOIN `acefile-481917.nyc_taxi_dw.dim_calendar` AS cal
  ON DATE(c.tpep_pickup_datetime) = cal.pickup_date;

-- 6. Unoptimized Baseline Table (built in Stage 6 for Stage 7.3 byte-scan & runtime benchmark)
CREATE OR REPLACE TABLE `acefile-481917.nyc_taxi_dw.fact_taxi_trips_unopt` AS
SELECT *
FROM `acefile-481917.nyc_taxi_dw.fact_taxi_trips`;
