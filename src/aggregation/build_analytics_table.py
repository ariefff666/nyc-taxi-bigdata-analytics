"""Build BigQuery partitioned/clustered analytics tables and local summary Parquet cubes (Stage 6)."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.setup_bigquery import (  # noqa: E402
    audit_local_storage,
    ensure_dataset,
    export_bigquery_storage_report,
    get_bq_client,
)

ANALYTICS_DIR = PROJECT_ROOT / "data" / "analytics"
META_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage6_analytics_meta.json"
WIB_TZ = timezone(timedelta(hours=7))

COLUMN_DESCRIPTIONS = {
    "VendorID": ("INT64", "Original", "Kode penyedia layanan argometer TPEP"),
    "tpep_pickup_datetime": ("DATETIME", "Original", "Waktu penjemputan penumpang (NYC local)"),
    "tpep_dropoff_datetime": ("DATETIME", "Original", "Waktu penurunan penumpang (NYC local)"),
    "pickup_date": ("DATE", "Derived (Temporal)", "Tanggal penjemputan"),
    "pickup_day_of_year": ("INT64", "Derived (Temporal)", "Urutan hari dalam tahun 2024 (1=1 Jan s.d. 91=31 Mar; kunci partisi harian Sandbox)"),
    "pickup_hour": ("INT64", "Derived (Temporal)", "Jam penjemputan (0–23)"),
    "day_of_week": ("INT64", "Derived (Calendar JOIN)", "Indeks hari BigQuery (1=Minggu s.d. 7=Sabtu)"),
    "day_name": ("STRING", "Derived (Calendar JOIN)", "Nama hari dalam bahasa Inggris"),
    "is_weekend": ("BOOL", "Derived (Calendar JOIN)", "Penanda akhir pekan (Sabtu/Minggu)"),
    "time_slot": ("STRING", "Derived (Temporal)", "Kategori periode jam operasional (4 slot)"),
    "pickup_month": ("STRING", "Derived (Temporal)", "Bulan penjemputan (2024-01 s.d. 2024-03)"),
    "passenger_count": ("INT64", "Original (Cleaned)", "Jumlah penumpang (1–6)"),
    "trip_distance": ("FLOAT64", "Original (Cleaned)", "Jarak tempuh perjalanan (mil)"),
    "trip_duration_min": ("FLOAT64", "Derived (Temporal)", "Durasi perjalanan dalam menit (1–180)"),
    "avg_speed_mph": ("FLOAT64", "Derived (Physical)", "Kecepatan rata-rata perjalanan (mil/jam, <=80)"),
    "RatecodeID": ("INT64", "Original (Cleaned)", "Kode tarif akhir TLC (1–6 atau 99=Unknown)"),
    "store_and_fwd_flag": ("STRING", "Original (Cleaned)", "Flag penyimpanan lokal sebelum kirim (Y/N/U)"),
    "PULocationID": ("INT64", "Original", "ID zona penjemputan TLC (1–265)"),
    "PUBorough": ("STRING", "Derived (Zone JOIN)", "Nama Borough penjemputan"),
    "PUZone": ("STRING", "Derived (Zone JOIN)", "Nama zona penjemputan"),
    "DOLocationID": ("INT64", "Original", "ID zona penurunan TLC (1–265)"),
    "DOBorough": ("STRING", "Derived (Zone JOIN)", "Nama Borough penurunan"),
    "DOZone": ("STRING", "Derived (Zone JOIN)", "Nama zona penurunan"),
    "payment_type": ("INT64", "Original", "Kode metode pembayaran (0, 1, 2, 3, 4)"),
    "fare_amount": ("FLOAT64", "Original (Cleaned)", "Tarif dasar argo (USD)"),
    "fare_per_mile": ("FLOAT64", "Derived (Tariff)", "Tarif dasar efektif per mil (USD/mil)"),
    "extra": ("FLOAT64", "Original (Cleaned)", "Biaya tambahan jam sibuk/malam (USD)"),
    "mta_tax": ("FLOAT64", "Original (Cleaned)", "Pajak MTA (USD)"),
    "tip_amount": ("FLOAT64", "Original (Cleaned)", "Nominal tip (USD; otomatis untuk kartu kredit)"),
    "tip_pct": ("FLOAT64", "Derived (Domain Tip)", "Persentase tip atas fare_amount (khusus payment_type=1, else NULL)"),
    "tolls_amount": ("FLOAT64", "Original (Cleaned)", "Biaya tol perjalanan (USD)"),
    "improvement_surcharge": ("FLOAT64", "Original (Cleaned)", "Biaya tambahan peningkatan layanan (USD)"),
    "congestion_surcharge": ("FLOAT64", "Original (Cleaned)", "Biaya kemacetan zona Manhattan selatan 96th St (USD)"),
    "Airport_fee": ("FLOAT64", "Original (Cleaned)", "Biaya tambahan bandara JFK/LGA (USD)"),
    "total_amount": ("FLOAT64", "Original (Cleaned)", "Total tagihan perjalanan (USD, di luar tip tunai)"),
    "is_airport_trip": ("BOOL", "Derived (Domain Route)", "Penanda rute bandara (Ratecode 2/3, Airport_fee>0, atau zona 1/132/138)"),
}


def run_job(client, name: str, sql: str, job_log: list[dict]):
    """Execute a BigQuery DDL/DQL job and record runtime & bytes processed."""
    t0 = time.perf_counter()
    job = client.query(sql)
    result = job.result()
    elapsed = round(time.perf_counter() - t0, 3)
    bytes_proc = int(job.total_bytes_processed or 0)
    bytes_billed = int(job.total_bytes_billed or 0)
    job_log.append(
        {
            "job_name": name,
            "job_id": job.job_id,
            "elapsed_sec": elapsed,
            "bytes_processed": bytes_proc,
            "mb_processed": round(bytes_proc / 1_048_576, 3),
            "bytes_billed": bytes_billed,
            "cache_hit": bool(job.cache_hit),
        }
    )
    print(
        f"  [{name}] done in {elapsed}s | processed={round(bytes_proc / 1_048_576, 2)} MB"
    )
    return result


def main() -> None:
    """Create dim_calendar, fact_taxi_trips, fact_taxi_trips_unopt & local summary cubes."""
    t_start = time.perf_counter()
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    META_OUT.parent.mkdir(parents=True, exist_ok=True)

    client, auth_info = get_bq_client()
    project_id = auth_info["project_id"]
    dataset_id = auth_info["dataset_id"]
    location = auth_info["location"]
    ensure_dataset(client, project_id, dataset_id, location=location)

    ds = f"{project_id}.{dataset_id}"
    jobs_log: list[dict] = []

    print(f"Building analytics tables in `{ds}`...")

    # 1. Build dim_calendar (91 days Q1 2024 incl. Feb 29 leap year)
    sql_dim_calendar = f"""
    CREATE OR REPLACE TABLE `{ds}.dim_calendar` AS
    SELECT
      d AS pickup_date,
      EXTRACT(DAYOFYEAR FROM d) AS pickup_day_of_year,
      EXTRACT(YEAR FROM d) AS year,
      EXTRACT(MONTH FROM d) AS month,
      FORMAT_DATE('%B', d) AS month_name,
      EXTRACT(DAY FROM d) AS day,
      EXTRACT(DAYOFWEEK FROM d) AS day_of_week,
      FORMAT_DATE('%A', d) AS day_name,
      EXTRACT(DAYOFWEEK FROM d) IN (1, 7) AS is_weekend,
      EXTRACT(ISOWEEK FROM d) AS week_of_year,
      d IN (
        DATE '2024-01-01',
        DATE '2024-01-15',
        DATE '2024-02-19'
      ) AS is_us_federal_holiday
    FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-03-31')) AS d
    """
    run_job(client, "ctas_dim_calendar", sql_dim_calendar, jobs_log)

    # 2. Build partitioned & clustered fact_taxi_trips (36 columns)
    # Uses Integer Range Partitioning on pickup_day_of_year (1..91) so BigQuery Sandbox's
    # 60-day TimePartitioning expiration does not auto-drop historical 2024 partitions.
    sql_fact_opt = f"""
    CREATE OR REPLACE TABLE `{ds}.fact_taxi_trips`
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
    FROM `{ds}.yellow_taxi_clean` AS c
    LEFT JOIN `{ds}.taxi_zone_lookup` AS pu
      ON c.PULocationID = pu.LocationID
    LEFT JOIN `{ds}.taxi_zone_lookup` AS doz
      ON c.DOLocationID = doz.LocationID
    LEFT JOIN `{ds}.dim_calendar` AS cal
      ON DATE(c.tpep_pickup_datetime) = cal.pickup_date
    """
    # Drop prior fact_taxi_trips if partitioning spec changed (BigQuery forbids replacing across specs)
    client.delete_table(f"{ds}.fact_taxi_trips", not_found_ok=True)
    run_job(client, "ctas_fact_taxi_trips", sql_fact_opt, jobs_log)

    # 3. Build unoptimized baseline fact_taxi_trips_unopt (identical rows/columns, no partition/cluster)
    sql_fact_unopt = f"""
    CREATE OR REPLACE TABLE `{ds}.fact_taxi_trips_unopt` AS
    SELECT *
    FROM `{ds}.fact_taxi_trips`
    """
    run_job(client, "ctas_fact_taxi_trips_unopt", sql_fact_unopt, jobs_log)

    # 4. Verification & metadata queries
    print("\nRunning Stage 6 verification queries...")
    cal_cnt = list(
        run_job(client, "verify_dim_calendar_count", f"SELECT COUNT(*) AS cnt FROM `{ds}.dim_calendar`", jobs_log)
    )[0]["cnt"]
    assert int(cal_cnt) == 91, f"Expected 91 calendar days, got {cal_cnt}"

    airport_rows = [
        dict(r)
        for r in run_job(
            client,
            "verify_airport_zones",
            f"""
            SELECT LocationID, Borough, Zone, service_zone
            FROM `{ds}.taxi_zone_lookup`
            WHERE LocationID IN (1, 132, 138)
            ORDER BY LocationID
            """,
            jobs_log,
        )
    ]

    unopt_cnt = list(
        run_job(client, "verify_unopt_count", f"SELECT COUNT(*) AS cnt FROM `{ds}.fact_taxi_trips_unopt`", jobs_log)
    )[0]["cnt"]

    summary_row = dict(
        list(
            run_job(
                client,
                "verify_fact_summary",
                f"""
                SELECT
                  COUNT(*) AS total_rows,
                  COUNT(DISTINCT pickup_date) AS distinct_dates,
                  MIN(pickup_date) AS min_date,
                  MAX(pickup_date) AS max_date,
                  COUNTIF(payment_type != 1 AND tip_pct IS NOT NULL) AS invalid_tip_pct_rows,
                  COUNTIF(PUBorough = 'Unknown') AS unmatched_pu_rows,
                  COUNTIF(DOBorough = 'Unknown') AS unmatched_do_rows,
                  COUNTIF(PULocationID IN (264, 265)) AS pu_loc_264_265,
                  COUNTIF(DOLocationID IN (264, 265)) AS do_loc_264_265,
                  COUNTIF(is_airport_trip) AS airport_trip_count,
                  COUNTIF(NOT is_airport_trip) AS non_airport_trip_count,
                  COUNTIF(is_weekend) AS weekend_trip_count,
                  COUNTIF(NOT is_weekend) AS weekday_trip_count,
                  COUNTIF(payment_type = 1 AND tip_pct IS NOT NULL) AS cc_tip_pct_count,
                  ROUND(AVG(IF(payment_type = 1, tip_pct, NULL)), 4) AS cc_tip_pct_avg,
                  APPROX_QUANTILES(IF(payment_type = 1, tip_pct, NULL), 100)[OFFSET(50)] AS cc_tip_pct_median,
                  APPROX_QUANTILES(IF(payment_type = 1, tip_pct, NULL), 100)[OFFSET(99)] AS cc_tip_pct_p99,
                  MAX(IF(payment_type = 1, tip_pct, NULL)) AS cc_tip_pct_max,
                  ROUND(AVG(fare_per_mile), 4) AS fare_per_mile_avg,
                  APPROX_QUANTILES(fare_per_mile, 100)[OFFSET(50)] AS fare_per_mile_median,
                  APPROX_QUANTILES(fare_per_mile, 100)[OFFSET(99)] AS fare_per_mile_p99,
                  MAX(fare_per_mile) AS fare_per_mile_max
                FROM `{ds}.fact_taxi_trips`
                """,
                jobs_log,
            )
        )[0]
    )

    total_rows = int(summary_row["total_rows"])
    assert total_rows == 9_075_541, f"Expected 9,075,541 rows, got {total_rows}"
    assert int(unopt_cnt) == 9_075_541, f"Unopt count mismatch: {unopt_cnt}"
    assert int(summary_row["invalid_tip_pct_rows"]) == 0, "Found non-NULL tip_pct for non-CC!"

    time_slot_dist = [
        dict(r)
        for r in run_job(
            client,
            "verify_time_slot_dist",
            f"""
            SELECT
              time_slot,
              COUNT(*) AS trip_count,
              ROUND(COUNT(*) * 100.0 / {total_rows}, 4) AS pct
            FROM `{ds}.fact_taxi_trips`
            GROUP BY time_slot
            ORDER BY trip_count DESC
            """,
            jobs_log,
        )
    ]

    puborough_dist = [
        dict(r)
        for r in run_job(
            client,
            "verify_puborough_dist",
            f"""
            SELECT
              PUBorough,
              COUNT(*) AS trip_count,
              ROUND(COUNT(*) * 100.0 / {total_rows}, 4) AS pct
            FROM `{ds}.fact_taxi_trips`
            GROUP BY PUBorough
            ORDER BY trip_count DESC
            """,
            jobs_log,
        )
    ]

    part_rows = [
        dict(r)
        for r in run_job(
            client,
            "verify_partitions_meta",
            f"""
            SELECT
              partition_id,
              total_rows,
              total_logical_bytes
            FROM `{ds}.INFORMATION_SCHEMA.PARTITIONS`
            WHERE table_name = 'fact_taxi_trips'
            ORDER BY partition_id
            """,
            jobs_log,
        )
    ]
    daily_parts = sorted(
        [p for p in part_rows if p["partition_id"] not in ("__NULL__", "__UNPARTITIONED__")],
        key=lambda p: int(p["partition_id"]),
    )
    special_parts = [p for p in part_rows if p["partition_id"] in ("__NULL__", "__UNPARTITIONED__")]
    special_part_rows = sum(int(p["total_rows"] or 0) for p in special_parts)
    assert len(daily_parts) == 91, f"Expected 91 daily partitions, got {len(daily_parts)}"
    assert sum(int(p["total_rows"]) for p in daily_parts) == 9_075_541, "Partition row sum mismatch!"
    assert special_part_rows == 0, f"Unexpected rows in special partitions: {special_part_rows}"

    # 5. Export compact local Parquet summary cubes to data/analytics/
    print("\nExporting compact analytical summary Parquet cubes to data/analytics/...")
    export_specs = [
        (
            "dim_calendar.parquet",
            f"SELECT * FROM `{ds}.dim_calendar` ORDER BY pickup_date",
        ),
        (
            "daily_borough_payment_summary.parquet",
            f"""
            SELECT
              pickup_date,
              pickup_month,
              day_of_week,
              day_name,
              is_weekend,
              PUBorough,
              payment_type,
              is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(SUM(trip_distance), 4) AS sum_distance,
              ROUND(SUM(trip_duration_min), 4) AS sum_duration_min,
              ROUND(SUM(fare_amount), 2) AS sum_fare,
              ROUND(SUM(tip_amount), 2) AS sum_tip,
              ROUND(SUM(tolls_amount), 2) AS sum_tolls,
              ROUND(SUM(Airport_fee), 2) AS sum_airport_fee,
              ROUND(SUM(congestion_surcharge), 2) AS sum_congestion_surcharge,
              ROUND(SUM(total_amount), 2) AS sum_total_amount,
              ROUND(SUM(COALESCE(tip_pct, 0.0)), 4) AS cc_tip_pct_sum,
              COUNTIF(payment_type = 1 AND tip_pct IS NOT NULL) AS cc_trip_count
            FROM `{ds}.fact_taxi_trips`
            GROUP BY
              pickup_date, pickup_month, day_of_week, day_name,
              is_weekend, PUBorough, payment_type, is_airport_trip
            ORDER BY pickup_date, PUBorough, payment_type
            """,
        ),
        (
            "hourly_mobility_summary.parquet",
            f"""
            SELECT
              pickup_hour,
              time_slot,
              is_weekend,
              PUBorough,
              is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(AVG(trip_distance), 4) AS avg_distance,
              ROUND(AVG(trip_duration_min), 4) AS avg_duration_min,
              ROUND(AVG(avg_speed_mph), 4) AS avg_speed_mph,
              ROUND(AVG(fare_amount), 4) AS avg_fare,
              ROUND(AVG(fare_per_mile), 4) AS avg_fare_per_mile,
              ROUND(AVG(total_amount), 4) AS avg_total_amount,
              ROUND(SUM(total_amount), 2) AS sum_total_amount,
              COUNTIF(payment_type = 1 AND tip_pct IS NOT NULL) AS cc_trip_count,
              ROUND(AVG(IF(payment_type = 1, tip_pct, NULL)), 4) AS cc_avg_tip_pct
            FROM `{ds}.fact_taxi_trips`
            GROUP BY pickup_hour, time_slot, is_weekend, PUBorough, is_airport_trip
            ORDER BY pickup_hour, is_weekend, PUBorough
            """,
        ),
        (
            "od_route_summary.parquet",
            f"""
            SELECT
              PULocationID,
              PUBorough,
              PUZone,
              DOLocationID,
              DOBorough,
              DOZone,
              is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(AVG(trip_distance), 4) AS avg_distance,
              ROUND(AVG(trip_duration_min), 4) AS avg_duration_min,
              ROUND(AVG(fare_amount), 4) AS avg_fare,
              ROUND(AVG(total_amount), 4) AS avg_total_amount,
              ROUND(SUM(total_amount), 2) AS sum_total_amount
            FROM `{ds}.fact_taxi_trips`
            GROUP BY
              PULocationID, PUBorough, PUZone,
              DOLocationID, DOBorough, DOZone, is_airport_trip
            ORDER BY trip_count DESC
            """,
        ),
    ]

    local_exports = []
    for fname, qsql in export_specs:
        t_q = time.perf_counter()
        job = client.query(qsql)
        arrow_tbl = job.result().to_arrow()
        out_file = ANALYTICS_DIR / fname
        pq.write_table(arrow_tbl, out_file, compression="snappy")
        q_elapsed = round(time.perf_counter() - t_q, 3)
        bytes_proc = int(job.total_bytes_processed or 0)
        f_bytes = out_file.stat().st_size
        jobs_log.append(
            {
                "job_name": f"export_{fname}",
                "job_id": job.job_id,
                "elapsed_sec": q_elapsed,
                "bytes_processed": bytes_proc,
                "mb_processed": round(bytes_proc / 1_048_576, 3),
                "bytes_billed": int(job.total_bytes_billed or 0),
                "cache_hit": bool(job.cache_hit),
            }
        )
        local_exports.append(
            {
                "filename": fname,
                "path": f"data/analytics/{fname}",
                "rows": int(arrow_tbl.num_rows),
                "columns": int(arrow_tbl.num_columns),
                "size_bytes": int(f_bytes),
                "size_kb": round(f_bytes / 1024, 2),
                "size_mb": round(f_bytes / 1_048_576, 4),
            }
        )
        print(
            f"  Exported {fname}: {arrow_tbl.num_rows:,} rows, {round(f_bytes / 1024, 2)} KB"
        )

    # 6. Refresh local and BigQuery storage audits
    local_audit = audit_local_storage()
    bq_audit = export_bigquery_storage_report(client, project_id, dataset_id)

    fact_table = client.get_table(f"{ds}.fact_taxi_trips")
    schema_meta = [
        {
            "name": field.name,
            "bq_type": field.field_type,
            "mode": field.mode,
            "origin": COLUMN_DESCRIPTIONS.get(field.name, ("", "Derived", ""))[1],
            "description": COLUMN_DESCRIPTIONS.get(field.name, ("", "", ""))[2],
        }
        for field in fact_table.schema
    ]

    total_stage6_query_bytes = sum(j["bytes_processed"] for j in jobs_log)
    total_bq_logical_bytes = bq_audit["total_bytes"]
    total_elapsed = round(time.perf_counter() - t_start, 2)

    meta_payload = {
        "built_at_wib": datetime.now(WIB_TZ).isoformat(),
        "elapsed_sec": total_elapsed,
        "project_id": project_id,
        "dataset_id": dataset_id,
        "table_name": f"{ds}.fact_taxi_trips",
        "row_count": total_rows,
        "column_count": len(schema_meta),
        "sandbox_quota_usage": {
            "total_dataset_logical_bytes": int(total_bq_logical_bytes),
            "total_dataset_logical_gib": round(total_bq_logical_bytes / (1024**3), 4),
            "sandbox_storage_limit_gib": 10.0,
            "pct_of_10gib_limit": round(
                total_bq_logical_bytes / (10 * (1024**3)) * 100, 2
            ),
            "stage6_query_bytes_processed": int(total_stage6_query_bytes),
            "stage6_query_gib_processed": round(
                total_stage6_query_bytes / (1024**3), 4
            ),
            "sandbox_monthly_query_limit_gib": 1024.0,
            "pct_of_1tib_monthly_limit": round(
                total_stage6_query_bytes / (1024**4) * 100, 4
            ),
        },
        "join_integrity": {
            "clean_input_rows": 9075541,
            "fact_output_rows": total_rows,
            "unopt_output_rows": int(unopt_cnt),
            "row_preservation_1_to_1": total_rows == 9075541,
            "calendar_days": int(cal_cnt),
            "distinct_pickup_dates": int(summary_row["distinct_dates"]),
            "min_pickup_date": str(summary_row["min_date"]),
            "max_pickup_date": str(summary_row["max_date"]),
            "unmatched_pu_rows": int(summary_row["unmatched_pu_rows"]),
            "unmatched_do_rows": int(summary_row["unmatched_do_rows"]),
            "pu_loc_264_265_rows": int(summary_row["pu_loc_264_265"]),
            "do_loc_264_265_rows": int(summary_row["do_loc_264_265"]),
        },
        "airport_zones_verified": airport_rows,
        "derived_feature_checks": {
            "invalid_non_cc_tip_pct_rows": int(summary_row["invalid_tip_pct_rows"]),
            "airport_trip_count": int(summary_row["airport_trip_count"]),
            "airport_trip_pct": round(
                int(summary_row["airport_trip_count"]) / total_rows * 100, 4
            ),
            "non_airport_trip_count": int(summary_row["non_airport_trip_count"]),
            "weekend_trip_count": int(summary_row["weekend_trip_count"]),
            "weekend_trip_pct": round(
                int(summary_row["weekend_trip_count"]) / total_rows * 100, 4
            ),
            "weekday_trip_count": int(summary_row["weekday_trip_count"]),
            "credit_card_tip_pct_count": int(summary_row["cc_tip_pct_count"]),
            "credit_card_tip_pct_avg": float(summary_row["cc_tip_pct_avg"]),
            "credit_card_tip_pct_median": float(summary_row["cc_tip_pct_median"]),
            "credit_card_tip_pct_p99": float(summary_row["cc_tip_pct_p99"]),
            "credit_card_tip_pct_max": float(summary_row["cc_tip_pct_max"]),
            "fare_per_mile_avg": float(summary_row["fare_per_mile_avg"]),
            "fare_per_mile_median": float(summary_row["fare_per_mile_median"]),
            "fare_per_mile_p99": float(summary_row["fare_per_mile_p99"]),
            "fare_per_mile_max": float(summary_row["fare_per_mile_max"]),
        },
        "time_slot_distribution": time_slot_dist,
        "puborough_distribution": puborough_dist,
        "partitions_summary": {
            "partition_strategy": "RANGE_BUCKET(pickup_day_of_year, GENERATE_ARRAY(1, 92, 1))",
            "partition_column": "pickup_day_of_year",
            "clustering_columns": ["PUBorough", "payment_type"],
            "sandbox_partitioning_note": (
                "BigQuery Sandbox enforces an immutable 60-day partition_expiration_ms on DATE/TIMESTAMP "
                "TimePartitioning tables relative to each partition's date value (immediately dropping "
                "historical 2024 partitions). Integer Range Partitioning on pickup_day_of_year (1..91) "
                "preserves all 9,075,541 historical Q1 2024 rows under the 60-day table-level expiration "
                "while maintaining 91 exact daily partitions and partition pruning."
            ),
            "daily_partition_count": len(daily_parts),
            "special_partition_count": len(special_parts),
            "special_partition_rows": int(special_part_rows),
            "min_partition_id": daily_parts[0]["partition_id"] if daily_parts else None,
            "max_partition_id": daily_parts[-1]["partition_id"] if daily_parts else None,
            "min_rows_per_partition": min(int(p["total_rows"]) for p in daily_parts),
            "avg_rows_per_partition": round(
                sum(int(p["total_rows"]) for p in daily_parts) / len(daily_parts), 1
            ),
            "max_rows_per_partition": max(int(p["total_rows"]) for p in daily_parts),
            "total_partition_logical_bytes": sum(
                int(p["total_logical_bytes"]) for p in daily_parts
            ),
        },
        "local_analytics_exports": local_exports,
        "local_analytics_total_mb": local_audit["layers"]["analytics"]["total_mb"],
        "bq_tables": bq_audit["tables"],
        "jobs_metrics": jobs_log,
        "schema": schema_meta,
    }

    META_OUT.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    print(f"\n=== STAGE 6 COMPLETE in {total_elapsed}s ===")
    print(
        f"fact_taxi_trips: {total_rows:,} rows x {len(schema_meta)} cols | "
        f"Partitions: {len(daily_parts)} ({meta_payload['partitions_summary']['min_partition_id']}..{meta_payload['partitions_summary']['max_partition_id']}) | "
        f"BQ Total: {meta_payload['sandbox_quota_usage']['total_dataset_logical_gib']} GiB / 10 GiB"
    )
    print(f"Saved metadata to {META_OUT}")


if __name__ == "__main__":
    main()
