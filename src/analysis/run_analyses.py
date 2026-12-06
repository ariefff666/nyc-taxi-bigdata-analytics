"""Execute 8 BigQuery analytical queries (A1–A8) and export dashboard Parquet cubes (Stage 7)."""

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

from src.storage.setup_bigquery import get_bq_client  # noqa: E402

TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
DASHBOARD_DATA_DIR = PROJECT_ROOT / "dashboard" / "data"
METRICS_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage7_analyses.json"
WIB_TZ = timezone(timedelta(hours=7))


def _clean_record(rec: dict) -> dict:
    """Convert pandas/numpy/date scalars to JSON-serializable native Python values."""
    out = {}
    for k, v in rec.items():
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        elif hasattr(v, "item"):
            out[k] = v.item()
        else:
            out[k] = v
    return out


def run_query_to_csv(
    client,
    query_id: str,
    sql: str,
    out_csv: Path,
    sample_size_n: int,
    jobs_log: list[dict],
) -> list[dict]:
    """Run a BigQuery DQL query, save CSV, log metrics, and return records."""
    t0 = time.perf_counter()
    job = client.query(sql)
    arrow_tbl = job.result().to_arrow()
    df = arrow_tbl.to_pandas()
    elapsed = round(time.perf_counter() - t0, 3)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)

    bytes_proc = int(job.total_bytes_processed or 0)
    jobs_log.append(
        {
            "query_id": query_id,
            "job_id": job.job_id,
            "sample_size_n": int(sample_size_n),
            "rows_returned": int(len(df)),
            "elapsed_sec": elapsed,
            "bytes_processed": bytes_proc,
            "mb_processed": round(bytes_proc / 1_048_576, 3),
            "cache_hit": bool(job.cache_hit),
            "output_csv": str(out_csv.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "sql": "\n".join(line.rstrip() for line in sql.strip().splitlines()),
        }
    )
    print(
        f"  [{query_id}] rows={len(df):,}, n={sample_size_n:,}, "
        f"time={elapsed}s, processed={round(bytes_proc / 1_048_576, 2)} MB -> {out_csv.name}"
    )
    return [_clean_record(r) for r in df.to_dict(orient="records")]


def run_query_records(
    client,
    query_id: str,
    sql: str,
    jobs_log: list[dict],
) -> list[dict]:
    """Run a lightweight metadata/summary BigQuery query and return records."""
    t0 = time.perf_counter()
    job = client.query(sql)
    df = job.result().to_arrow().to_pandas()
    elapsed = round(time.perf_counter() - t0, 3)
    bytes_proc = int(job.total_bytes_processed or 0)
    jobs_log.append(
        {
            "query_id": query_id,
            "job_id": job.job_id,
            "rows_returned": int(len(df)),
            "elapsed_sec": elapsed,
            "bytes_processed": bytes_proc,
            "mb_processed": round(bytes_proc / 1_048_576, 3),
            "cache_hit": bool(job.cache_hit),
        }
    )
    return [_clean_record(r) for r in df.to_dict(orient="records")]


def main() -> None:
    """Execute A1–A8 queries and build lightweight dashboard Parquet cubes."""
    t_start = time.perf_counter()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_DATA_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)

    client, auth_info = get_bq_client()
    ds = f"{auth_info['project_id']}.{auth_info['dataset_id']}"
    fact = f"`{ds}.fact_taxi_trips`"
    cal = f"`{ds}.dim_calendar`"

    jobs_log: list[dict] = []

    print(f"Running 8 analytical queries (A1–A8) on {ds}.fact_taxi_trips...")

    # Global sample size & KPIs
    overall_kpis = run_query_records(
        client,
        "overall_kpis",
        f"""
        SELECT
          COUNT(*) AS total_trips,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          COUNTIF(payment_type = 1) AS cc_trips,
          ROUND(SUM(IF(payment_type = 1, tip_amount, 0.0)) / SUM(IF(payment_type = 1, fare_amount, 0.0)) * 100.0, 2) AS cc_weighted_tip_pct,
          APPROX_QUANTILES(IF(payment_type = 1, tip_pct, NULL), 100)[OFFSET(50)] AS cc_median_tip_pct,
          COUNTIF(PUBorough IN ('Unknown', 'N/A')) AS unknown_na_pu_trips
        FROM {fact}
        """,
        jobs_log,
    )[0]
    n_total = int(overall_kpis["total_trips"])
    n_cc = int(overall_kpis["cc_trips"])
    n_a8_geo = n_total - int(overall_kpis["unknown_na_pu_trips"])

    # A1: Hourly distribution & time_slot
    a1_hourly = run_query_to_csv(
        client,
        "A1_hourly",
        f"""
        SELECT
          pickup_hour,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_trips,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(APPROX_QUANTILES(trip_distance, 100)[OFFSET(50)], 2) AS median_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(AVG(avg_speed_mph), 2) AS avg_speed_mph,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(SUM(total_amount) * 100.0 / SUM(SUM(total_amount)) OVER (), 2) AS pct_revenue
        FROM {fact}
        GROUP BY pickup_hour
        ORDER BY pickup_hour
        """,
        TABLES_DIR / "A1.csv",
        n_total,
        jobs_log,
    )

    a1_slots = run_query_to_csv(
        client,
        "A1_time_slot",
        f"""
        SELECT
          time_slot,
          CASE time_slot
            WHEN 'Pagi Sibuk (06-09)' THEN 4
            WHEN 'Siang (10-15)' THEN 6
            WHEN 'Sore Sibuk (16-19)' THEN 4
            ELSE 10
          END AS hours_in_slot,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_trips,
          ROUND(COUNT(*) / (CASE time_slot
            WHEN 'Pagi Sibuk (06-09)' THEN 4
            WHEN 'Siang (10-15)' THEN 6
            WHEN 'Sore Sibuk (16-19)' THEN 4
            ELSE 10
          END), 1) AS avg_trips_per_hour_of_slot,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(AVG(avg_speed_mph), 2) AS avg_speed_mph,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(SUM(total_amount) * 100.0 / SUM(SUM(total_amount)) OVER (), 2) AS pct_revenue
        FROM {fact}
        GROUP BY time_slot
        ORDER BY trip_count DESC
        """,
        TABLES_DIR / "A1_time_slot.csv",
        n_total,
        jobs_log,
    )

    # A2: Weekday vs Weekend
    a2_summary = run_query_to_csv(
        client,
        "A2_weekday_weekend",
        f"""
        SELECT
          IF(is_weekend, 'Weekend', 'Weekday') AS day_type,
          COUNT(DISTINCT pickup_date) AS num_days,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_trips,
          ROUND(COUNT(*) / COUNT(DISTINCT pickup_date), 1) AS avg_trips_per_day,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(SUM(total_amount) / COUNT(DISTINCT pickup_date), 2) AS avg_revenue_per_day_usd,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(APPROX_QUANTILES(trip_duration_min, 100)[OFFSET(50)], 2) AS median_duration_min,
          ROUND(AVG(avg_speed_mph), 2) AS avg_speed_mph,
          ROUND(AVG(total_amount), 2) AS avg_total_usd
        FROM {fact}
        GROUP BY day_type
        ORDER BY avg_trips_per_day DESC
        """,
        TABLES_DIR / "A2.csv",
        n_total,
        jobs_log,
    )

    a2_by_day = run_query_to_csv(
        client,
        "A2_by_day",
        f"""
        SELECT
          day_of_week,
          day_name,
          is_weekend,
          COUNT(DISTINCT pickup_date) AS num_days,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) / COUNT(DISTINCT pickup_date), 1) AS avg_trips_per_day,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(SUM(total_amount) / COUNT(DISTINCT pickup_date), 2) AS avg_revenue_per_day_usd
        FROM {fact}
        GROUP BY day_of_week, day_name, is_weekend
        ORDER BY day_of_week
        """,
        TABLES_DIR / "A2_by_day.csv",
        n_total,
        jobs_log,
    )

    # A3: Top 10 Pickup Zones & Borough distribution
    a3_top10_zones = run_query_to_csv(
        client,
        "A3_top10_zones",
        f"""
        SELECT
          PULocationID,
          PUBorough,
          PUZone,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / {n_total}, 2) AS pct_trips,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd
        FROM {fact}
        GROUP BY PULocationID, PUBorough, PUZone
        ORDER BY trip_count DESC
        LIMIT 10
        """,
        TABLES_DIR / "A3.csv",
        n_total,
        jobs_log,
    )

    a3_borough = run_query_to_csv(
        client,
        "A3_borough",
        f"""
        SELECT
          PUBorough,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 4) AS pct_trips,
          ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
          ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(SUM(total_amount) * 100.0 / SUM(SUM(total_amount)) OVER (), 4) AS pct_revenue
        FROM {fact}
        GROUP BY PUBorough
        ORDER BY trip_count DESC
        """,
        TABLES_DIR / "A3_borough.csv",
        n_total,
        jobs_log,
    )

    # A4: Payment Type distribution & revenue share
    a4_payment = run_query_to_csv(
        client,
        "A4_payment_type",
        f"""
        SELECT
          payment_type,
          CASE payment_type
            WHEN 1 THEN 'Credit Card'
            WHEN 2 THEN 'Cash'
            WHEN 0 THEN 'Flex Fare / Tidak Tercatat'
            WHEN 4 THEN 'Dispute'
            WHEN 3 THEN 'No Charge'
            ELSE 'Other'
          END AS payment_label,
          COUNT(*) AS trip_count,
          ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct_trips,
          ROUND(SUM(total_amount), 2) AS total_revenue_usd,
          ROUND(SUM(total_amount) * 100.0 / SUM(SUM(total_amount)) OVER (), 2) AS pct_revenue,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
          ROUND(AVG(total_amount), 2) AS avg_total_usd,
          ROUND(APPROX_QUANTILES(total_amount, 100)[OFFSET(50)], 2) AS median_total_usd,
          COUNTIF(tip_amount > 0) AS positive_tip_trips,
          ROUND(COUNTIF(tip_amount > 0) * 100.0 / COUNT(*), 2) AS positive_tip_rate_pct
        FROM {fact}
        GROUP BY payment_type
        ORDER BY trip_count DESC
        """,
        TABLES_DIR / "A4.csv",
        n_total,
        jobs_log,
    )

    # A5: Diagnostic Credit Card tip_pct (payment_type = 1 only!)
    dist_bucket_expr = """
      CASE
        WHEN trip_distance < 1.0 THEN '1. <1 mil'
        WHEN trip_distance < 3.0 THEN '2. 1-3 mil'
        WHEN trip_distance < 5.0 THEN '3. 3-5 mil'
        WHEN trip_distance < 10.0 THEN '4. 5-10 mil'
        WHEN trip_distance < 20.0 THEN '5. 10-20 mil'
        ELSE '6. >20 mil'
      END
    """
    a5_matrix = run_query_to_csv(
        client,
        "A5_tip_airport_distance",
        f"""
        SELECT
          IF(is_airport_trip, 'Bandara', 'Non-Bandara') AS route_category,
          {dist_bucket_expr} AS distance_bucket,
          COUNT(*) AS n_trips,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
          ROUND(APPROX_QUANTILES(tip_pct, 100)[OFFSET(50)], 2) AS median_tip_pct,
          ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct,
          ROUND(AVG(IF(fare_amount >= 3.0, tip_pct, NULL)), 2) AS avg_tip_pct_fare_ge3,
          ROUND(AVG(tip_pct), 2) AS raw_mean_tip_pct,
          ROUND(COUNTIF(tip_amount = 0) * 100.0 / COUNT(*), 2) AS zero_tip_rate_pct
        FROM {fact}
        WHERE payment_type = 1
        GROUP BY route_category, distance_bucket
        ORDER BY route_category, distance_bucket
        """,
        TABLES_DIR / "A5.csv",
        n_cc,
        jobs_log,
    )

    a5_airport_overall = run_query_records(
        client,
        "A5_airport_overall",
        f"""
        SELECT
          IF(is_airport_trip, 'Bandara', 'Non-Bandara') AS route_category,
          COUNT(*) AS n_trips,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
          ROUND(APPROX_QUANTILES(tip_pct, 100)[OFFSET(50)], 2) AS median_tip_pct,
          ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct,
          ROUND(AVG(IF(fare_amount >= 3.0, tip_pct, NULL)), 2) AS avg_tip_pct_fare_ge3,
          ROUND(COUNTIF(tip_amount = 0) * 100.0 / COUNT(*), 2) AS zero_tip_rate_pct
        FROM {fact}
        WHERE payment_type = 1
        GROUP BY route_category
        ORDER BY route_category
        """,
        jobs_log,
    )

    a5_by_hour = run_query_to_csv(
        client,
        "A5_by_hour",
        f"""
        SELECT
          pickup_hour,
          IF(is_airport_trip, 'Bandara', 'Non-Bandara') AS route_category,
          COUNT(*) AS n_trips,
          ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
          ROUND(APPROX_QUANTILES(tip_pct, 100)[OFFSET(50)], 2) AS median_tip_pct,
          ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct,
          ROUND(AVG(IF(fare_amount >= 3.0, tip_pct, NULL)), 2) AS avg_tip_pct_fare_ge3,
          ROUND(COUNTIF(tip_amount = 0) * 100.0 / COUNT(*), 2) AS zero_tip_rate_pct
        FROM {fact}
        WHERE payment_type = 1
        GROUP BY pickup_hour, route_category
        ORDER BY pickup_hour, route_category
        """,
        TABLES_DIR / "A5_by_hour.csv",
        n_cc,
        jobs_log,
    )

    a5_by_distance = run_query_to_csv(
        client,
        "A5_by_distance",
        f"""
        SELECT
          {dist_bucket_expr} AS distance_bucket,
          COUNT(*) AS n_trips,
          ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
          ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
          ROUND(APPROX_QUANTILES(tip_pct, 100)[OFFSET(50)], 2) AS median_tip_pct,
          ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct,
          ROUND(AVG(IF(fare_amount >= 3.0, tip_pct, NULL)), 2) AS avg_tip_pct_fare_ge3,
          ROUND(COUNTIF(tip_amount = 0) * 100.0 / COUNT(*), 2) AS zero_tip_rate_pct
        FROM {fact}
        WHERE payment_type = 1
        GROUP BY distance_bucket
        ORDER BY distance_bucket
        """,
        TABLES_DIR / "A5_by_distance.csv",
        n_cc,
        jobs_log,
    )

    # A6: Congestion & speed vs effective fare per mile
    a6_slots = run_query_to_csv(
        client,
        "A6_congestion_slots",
        f"""
        SELECT
          time_slot,
          IF(is_weekend, 'Weekend', 'Weekday') AS day_type,
          COUNT(*) AS n_trips,
          ROUND(AVG(avg_speed_mph), 2) AS avg_speed_mph,
          ROUND(APPROX_QUANTILES(avg_speed_mph, 100)[OFFSET(50)], 2) AS median_speed_mph,
          ROUND(SUM(trip_duration_min) / SUM(trip_distance), 2) AS avg_min_per_mile,
          ROUND(SUM(fare_amount) / SUM(trip_distance), 2) AS weighted_fare_per_mile,
          ROUND(APPROX_QUANTILES(fare_per_mile, 100)[OFFSET(50)], 2) AS median_fare_per_mile,
          ROUND(AVG(IF(trip_distance >= 0.5, fare_per_mile, NULL)), 2) AS avg_fare_per_mile_dist_ge05
        FROM {fact}
        GROUP BY time_slot, day_type
        ORDER BY day_type, avg_speed_mph ASC
        """,
        TABLES_DIR / "A6.csv",
        n_total,
        jobs_log,
    )

    a6_hourly = run_query_to_csv(
        client,
        "A6_by_hour",
        f"""
        SELECT
          pickup_hour,
          COUNT(*) AS n_trips,
          ROUND(AVG(avg_speed_mph), 2) AS avg_speed_mph,
          ROUND(APPROX_QUANTILES(avg_speed_mph, 100)[OFFSET(50)], 2) AS median_speed_mph,
          ROUND(SUM(trip_duration_min) / SUM(trip_distance), 2) AS avg_min_per_mile,
          ROUND(SUM(fare_amount) / SUM(trip_distance), 2) AS weighted_fare_per_mile,
          ROUND(APPROX_QUANTILES(fare_per_mile, 100)[OFFSET(50)], 2) AS median_fare_per_mile,
          ROUND(AVG(IF(trip_distance >= 0.5, fare_per_mile, NULL)), 2) AS avg_fare_per_mile_dist_ge05
        FROM {fact}
        GROUP BY pickup_hour
        ORDER BY pickup_hour
        """,
        TABLES_DIR / "A6_by_hour.csv",
        n_total,
        jobs_log,
    )

    a6_corr = run_query_records(
        client,
        "A6_correlation",
        f"""
        SELECT
          COUNTIF(trip_distance >= 0.5) AS n_dist_ge05,
          ROUND(CORR(avg_speed_mph, fare_per_mile), 4) AS corr_all_rows,
          ROUND(
            CORR(
              IF(trip_distance >= 0.5, avg_speed_mph, NULL),
              IF(trip_distance >= 0.5, fare_per_mile, NULL)
            ),
            4
          ) AS corr_dist_ge05
        FROM {fact}
        """,
        jobs_log,
    )[0]

    # A7: Airport vs Non-Airport Cost Structure
    a7_costs = run_query_to_csv(
        client,
        "A7_airport_cost_structure",
        f"""
        WITH tagged AS (
          SELECT
            *,
            CASE
              WHEN NOT is_airport_trip THEN '1. Non-Bandara'
              ELSE '2. Bandara (Total)'
            END AS main_group,
            CASE
              WHEN NOT is_airport_trip THEN 'Non-Bandara'
              WHEN PULocationID = 132 OR DOLocationID = 132 OR RatecodeID = 2 THEN 'JFK Airport'
              WHEN PULocationID = 138 OR DOLocationID = 138 THEN 'LaGuardia Airport'
              WHEN PULocationID = 1 OR DOLocationID = 1 OR RatecodeID = 3 THEN 'Newark Airport (EWR)'
              ELSE 'Bandara Lainnya'
            END AS segment_name
          FROM {fact}
        ),
        combined AS (
          SELECT
            IF(is_airport_trip, 'Bandara (Total)', 'Non-Bandara') AS segment,
            1 AS sort_order,
            COUNT(*) AS trip_count,
            ROUND(COUNT(*) * 100.0 / {n_total}, 2) AS pct_trips,
            ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
            ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
            ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
            ROUND(AVG(extra), 2) AS avg_extra_usd,
            ROUND(AVG(mta_tax), 2) AS avg_mta_tax_usd,
            ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
            ROUND(AVG(tolls_amount), 2) AS avg_tolls_usd,
            ROUND(AVG(improvement_surcharge), 2) AS avg_improvement_usd,
            ROUND(AVG(congestion_surcharge), 2) AS avg_congestion_usd,
            ROUND(AVG(Airport_fee), 2) AS avg_airport_fee_usd,
            ROUND(AVG(total_amount), 2) AS avg_total_usd,
            ROUND(SUM(total_amount), 2) AS total_revenue_usd,
            ROUND(AVG(fare_amount) / AVG(total_amount) * 100.0, 2) AS share_fare_pct,
            ROUND(AVG(tip_amount) / AVG(total_amount) * 100.0, 2) AS share_tip_pct,
            ROUND(AVG(tolls_amount) / AVG(total_amount) * 100.0, 2) AS share_tolls_pct,
            ROUND(AVG(congestion_surcharge) / AVG(total_amount) * 100.0, 2) AS share_congestion_pct,
            ROUND(AVG(Airport_fee) / AVG(total_amount) * 100.0, 2) AS share_airport_fee_pct
          FROM tagged
          GROUP BY segment
          UNION ALL
          SELECT
            segment_name AS segment,
            2 AS sort_order,
            COUNT(*) AS trip_count,
            ROUND(COUNT(*) * 100.0 / {n_total}, 2) AS pct_trips,
            ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
            ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
            ROUND(AVG(fare_amount), 2) AS avg_fare_usd,
            ROUND(AVG(extra), 2) AS avg_extra_usd,
            ROUND(AVG(mta_tax), 2) AS avg_mta_tax_usd,
            ROUND(AVG(tip_amount), 2) AS avg_tip_usd,
            ROUND(AVG(tolls_amount), 2) AS avg_tolls_usd,
            ROUND(AVG(improvement_surcharge), 2) AS avg_improvement_usd,
            ROUND(AVG(congestion_surcharge), 2) AS avg_congestion_usd,
            ROUND(AVG(Airport_fee), 2) AS avg_airport_fee_usd,
            ROUND(AVG(total_amount), 2) AS avg_total_usd,
            ROUND(SUM(total_amount), 2) AS total_revenue_usd,
            ROUND(AVG(fare_amount) / AVG(total_amount) * 100.0, 2) AS share_fare_pct,
            ROUND(AVG(tip_amount) / AVG(total_amount) * 100.0, 2) AS share_tip_pct,
            ROUND(AVG(tolls_amount) / AVG(total_amount) * 100.0, 2) AS share_tolls_pct,
            ROUND(AVG(congestion_surcharge) / AVG(total_amount) * 100.0, 2) AS share_congestion_pct,
            ROUND(AVG(Airport_fee) / AVG(total_amount) * 100.0, 2) AS share_airport_fee_pct
          FROM tagged
          WHERE is_airport_trip
          GROUP BY segment_name
        )
        SELECT * EXCEPT (sort_order)
        FROM combined
        ORDER BY sort_order, trip_count DESC
        """,
        TABLES_DIR / "A7.csv",
        n_total,
        jobs_log,
    )

    # A8a: Top 3 OD routes per Borough via DENSE_RANK
    a8_od_routes = run_query_to_csv(
        client,
        "A8_od_routes_top3",
        f"""
        WITH route_agg AS (
          SELECT
            PUBorough,
            PUZone,
            DOZone,
            DOBorough,
            COUNT(*) AS trip_count,
            ROUND(AVG(trip_distance), 2) AS avg_distance_mi,
            ROUND(AVG(trip_duration_min), 2) AS avg_duration_min,
            ROUND(AVG(total_amount), 2) AS avg_total_usd,
            ROUND(SUM(total_amount), 2) AS total_revenue_usd
          FROM {fact}
          WHERE PUBorough NOT IN ('Unknown', 'N/A')
            AND DOBorough NOT IN ('Unknown', 'N/A')
          GROUP BY PUBorough, PUZone, DOZone, DOBorough
        ),
        ranked AS (
          SELECT
            *,
            SUM(trip_count) OVER (PARTITION BY PUBorough) AS borough_total_trips,
            DENSE_RANK() OVER (PARTITION BY PUBorough ORDER BY trip_count DESC) AS route_rank
          FROM route_agg
        )
        SELECT
          PUBorough,
          route_rank,
          PUZone,
          DOZone,
          DOBorough,
          trip_count,
          ROUND(trip_count * 100.0 / borough_total_trips, 2) AS pct_within_borough,
          avg_distance_mi,
          avg_duration_min,
          avg_total_usd,
          total_revenue_usd
        FROM ranked
        WHERE route_rank <= 3
        ORDER BY borough_total_trips DESC, PUBorough, route_rank
        """,
        TABLES_DIR / "A8.csv",
        n_a8_geo,
        jobs_log,
    )

    # A8b: Daily trend + 7-day moving average
    a8_daily_ma7 = run_query_to_csv(
        client,
        "A8_daily_ma7",
        f"""
        WITH daily AS (
          SELECT
            f.pickup_date,
            c.day_name,
            c.is_weekend,
            c.is_us_federal_holiday,
            COUNT(*) AS daily_trips,
            ROUND(SUM(f.total_amount), 2) AS daily_revenue_usd,
            ROUND(AVG(f.total_amount), 2) AS avg_total_usd,
            ROUND(AVG(f.trip_distance), 2) AS avg_distance_mi
          FROM {fact} AS f
          INNER JOIN {cal} AS c
            ON f.pickup_date = c.pickup_date
          GROUP BY f.pickup_date, c.day_name, c.is_weekend, c.is_us_federal_holiday
        )
        SELECT
          pickup_date,
          day_name,
          is_weekend,
          is_us_federal_holiday,
          daily_trips,
          ROUND(AVG(daily_trips) OVER (ORDER BY pickup_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS ma7_trips,
          daily_revenue_usd,
          ROUND(AVG(daily_revenue_usd) OVER (ORDER BY pickup_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS ma7_revenue_usd,
          avg_total_usd,
          avg_distance_mi
        FROM daily
        ORDER BY pickup_date
        """,
        TABLES_DIR / "A8_daily_ma7.csv",
        n_total,
        jobs_log,
    )

    # 9. Export lightweight dashboard Parquet cubes (<10 MB total)
    print("\nExporting lightweight dashboard Parquet cubes to dashboard/data/...")
    dashboard_specs = [
        (
            "daily_cube.parquet",
            f"""
            SELECT
              f.pickup_date,
              f.pickup_month,
              f.day_of_week,
              f.day_name,
              f.is_weekend,
              c.is_us_federal_holiday,
              f.PUBorough,
              f.payment_type,
              f.is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(SUM(f.trip_distance), 4) AS sum_distance,
              ROUND(SUM(f.trip_duration_min), 4) AS sum_duration_min,
              ROUND(SUM(f.fare_amount), 2) AS sum_fare,
              ROUND(SUM(f.extra), 2) AS sum_extra,
              ROUND(SUM(f.mta_tax), 2) AS sum_mta_tax,
              ROUND(SUM(f.tip_amount), 2) AS sum_tip,
              ROUND(SUM(f.tolls_amount), 2) AS sum_tolls,
              ROUND(SUM(f.improvement_surcharge), 2) AS sum_improvement,
              ROUND(SUM(f.congestion_surcharge), 2) AS sum_congestion,
              ROUND(SUM(f.Airport_fee), 2) AS sum_airport_fee,
              ROUND(SUM(f.total_amount), 2) AS sum_total_amount,
              COUNTIF(f.payment_type = 1) AS cc_trip_count,
              ROUND(SUM(IF(f.payment_type = 1, f.fare_amount, 0.0)), 2) AS cc_sum_fare,
              ROUND(SUM(IF(f.payment_type = 1, f.tip_amount, 0.0)), 2) AS cc_sum_tip,
              COUNTIF(f.payment_type = 1 AND f.tip_amount > 0) AS cc_positive_tip_trips
            FROM {fact} AS f
            LEFT JOIN {cal} AS c
              ON f.pickup_date = c.pickup_date
            GROUP BY
              f.pickup_date, f.pickup_month, f.day_of_week, f.day_name,
              f.is_weekend, c.is_us_federal_holiday, f.PUBorough,
              f.payment_type, f.is_airport_trip
            ORDER BY f.pickup_date, f.PUBorough, f.payment_type
            """,
        ),
        (
            "hourly_cube.parquet",
            f"""
            SELECT
              pickup_month,
              is_weekend,
              pickup_hour,
              time_slot,
              PUBorough,
              is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(SUM(trip_distance), 4) AS sum_distance,
              ROUND(SUM(trip_duration_min), 4) AS sum_duration_min,
              ROUND(SUM(fare_amount), 2) AS sum_fare,
              ROUND(SUM(total_amount), 2) AS sum_total_amount,
              COUNTIF(trip_distance >= 0.5) AS ge05_trip_count,
              ROUND(SUM(IF(trip_distance >= 0.5, trip_distance, 0.0)), 4) AS ge05_sum_distance,
              ROUND(SUM(IF(trip_distance >= 0.5, trip_duration_min, 0.0)), 4) AS ge05_sum_duration_min,
              ROUND(SUM(IF(trip_distance >= 0.5, fare_amount, 0.0)), 2) AS ge05_sum_fare,
              COUNTIF(payment_type = 1) AS cc_trip_count,
              ROUND(SUM(IF(payment_type = 1, fare_amount, 0.0)), 2) AS cc_sum_fare,
              ROUND(SUM(IF(payment_type = 1, tip_amount, 0.0)), 2) AS cc_sum_tip,
              COUNTIF(payment_type = 1 AND tip_amount = 0) AS cc_zero_tip_count
            FROM {fact}
            GROUP BY pickup_month, is_weekend, pickup_hour, time_slot, PUBorough, is_airport_trip
            ORDER BY pickup_month, is_weekend, pickup_hour, PUBorough
            """,
        ),
        (
            "zone_pickup_cube.parquet",
            f"""
            SELECT
              pickup_month,
              is_weekend,
              PUBorough,
              PUZone,
              is_airport_trip,
              COUNT(*) AS trip_count,
              ROUND(SUM(trip_distance), 4) AS sum_distance,
              ROUND(SUM(trip_duration_min), 4) AS sum_duration_min,
              ROUND(SUM(fare_amount), 2) AS sum_fare,
              ROUND(SUM(total_amount), 2) AS sum_total_amount
            FROM {fact}
            GROUP BY pickup_month, is_weekend, PUBorough, PUZone, is_airport_trip
            ORDER BY trip_count DESC
            """,
        ),
        (
            "od_top_routes.parquet",
            f"""
            WITH od AS (
              SELECT
                PUBorough,
                PUZone,
                DOBorough,
                DOZone,
                is_weekend,
                is_airport_trip,
                COUNT(*) AS trip_count,
                ROUND(SUM(trip_distance), 4) AS sum_distance,
                ROUND(SUM(trip_duration_min), 4) AS sum_duration_min,
                ROUND(SUM(total_amount), 2) AS sum_total_amount
              FROM {fact}
              WHERE PUBorough NOT IN ('Unknown', 'N/A')
                AND DOBorough NOT IN ('Unknown', 'N/A')
              GROUP BY PUBorough, PUZone, DOBorough, DOZone, is_weekend, is_airport_trip
            )
            SELECT *
            FROM od
            QUALIFY ROW_NUMBER() OVER (PARTITION BY PUBorough ORDER BY trip_count DESC) <= 150
            ORDER BY PUBorough, trip_count DESC
            """,
        ),
        (
            "distance_tip_cube.parquet",
            f"""
            SELECT
              pickup_month,
              is_weekend,
              time_slot,
              PUBorough,
              is_airport_trip,
              {dist_bucket_expr} AS distance_bucket,
              COUNT(*) AS trip_count,
              ROUND(SUM(fare_amount), 2) AS sum_fare,
              ROUND(SUM(tip_amount), 2) AS sum_tip,
              COUNTIF(tip_amount = 0) AS zero_tip_count
            FROM {fact}
            WHERE payment_type = 1
            GROUP BY pickup_month, is_weekend, time_slot, PUBorough, is_airport_trip, distance_bucket
            ORDER BY distance_bucket, PUBorough
            """,
        ),
    ]

    dashboard_exports = []
    total_dash_bytes = 0
    for fname, qsql in dashboard_specs:
        t_q = time.perf_counter()
        job = client.query(qsql)
        arrow_tbl = job.result().to_arrow()
        out_path = DASHBOARD_DATA_DIR / fname
        pq.write_table(arrow_tbl, out_path, compression="snappy")
        q_elapsed = round(time.perf_counter() - t_q, 3)
        f_bytes = int(out_path.stat().st_size)
        total_dash_bytes += f_bytes
        bytes_proc = int(job.total_bytes_processed or 0)
        jobs_log.append(
            {
                "query_id": f"dash_{fname}",
                "job_id": job.job_id,
                "rows_returned": int(arrow_tbl.num_rows),
                "elapsed_sec": q_elapsed,
                "bytes_processed": bytes_proc,
                "mb_processed": round(bytes_proc / 1_048_576, 3),
                "cache_hit": bool(job.cache_hit),
            }
        )
        dashboard_exports.append(
            {
                "filename": fname,
                "path": f"dashboard/data/{fname}",
                "rows": int(arrow_tbl.num_rows),
                "columns": int(arrow_tbl.num_columns),
                "size_bytes": f_bytes,
                "size_kb": round(f_bytes / 1024, 2),
                "size_mb": round(f_bytes / 1_048_576, 4),
            }
        )
        print(
            f"  Exported {fname}: {arrow_tbl.num_rows:,} rows, {round(f_bytes / 1024, 2)} KB"
        )

    assert total_dash_bytes < 10 * 1024 * 1024, (
        f"Dashboard data exceeds 10 MB: {total_dash_bytes} bytes"
    )

    total_elapsed = round(time.perf_counter() - t_start, 2)
    total_bytes_proc = sum(j["bytes_processed"] for j in jobs_log)

    payload = {
        "executed_at_wib": datetime.now(WIB_TZ).isoformat(),
        "total_elapsed_sec": total_elapsed,
        "total_bytes_processed": int(total_bytes_proc),
        "total_gib_processed": round(total_bytes_proc / (1024**3), 4),
        "overall_kpis": overall_kpis,
        "sample_sizes": {
            "total_clean_trips": n_total,
            "credit_card_trips": n_cc,
            "a8_geographical_known_trips": n_a8_geo,
            "unknown_na_pu_trips": int(overall_kpis["unknown_na_pu_trips"]),
        },
        "analyses": {
            "A1": {"hourly": a1_hourly, "time_slot": a1_slots},
            "A2": {"weekday_vs_weekend": a2_summary, "by_day": a2_by_day},
            "A3": {"top10_zones": a3_top10_zones, "by_borough": a3_borough},
            "A4": {"payment_types": a4_payment},
            "A5": {
                "airport_vs_non_airport_overall": a5_airport_overall,
                "airport_x_distance": a5_matrix,
                "by_distance": a5_by_distance,
                "by_hour": a5_by_hour,
            },
            "A6": {
                "by_slot_daytype": a6_slots,
                "by_hour": a6_hourly,
                "correlations": a6_corr,
            },
            "A7": {"cost_structure": a7_costs},
            "A8": {
                "top3_od_per_borough": a8_od_routes,
                "daily_ma7": a8_daily_ma7,
            },
        },
        "dashboard_exports": dashboard_exports,
        "dashboard_total_bytes": int(total_dash_bytes),
        "dashboard_total_mb": round(total_dash_bytes / 1_048_576, 4),
        "jobs_log": jobs_log,
    }

    METRICS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\n=== STAGE 7 ANALYSES COMPLETE in {total_elapsed}s ===")
    print(
        f"Total BigQuery processed: {payload['total_gib_processed']} GiB | "
        f"Dashboard cubes: {payload['dashboard_total_mb']} MB (< 10 MB OK)"
    )
    print(f"Saved analyses summary to {METRICS_OUT}")


if __name__ == "__main__":
    main()
