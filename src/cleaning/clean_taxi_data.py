"""PySpark data validation, deduplication, imputation, and cleansing pipeline (Stage 5)."""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.spark_utils import (  # noqa: E402
    cleanup_spark_tmp,
    create_spark_session,
    read_parquet_safe,
    write_parquet_safe,
)

FILTERED_DIR = PROJECT_ROOT / "data" / "filtered"
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
FILTERING_METRICS = PROJECT_ROOT / "outputs" / "metrics" / "stage3_filtering.json"
RAW_PROFILE_METRICS = PROJECT_ROOT / "outputs" / "metrics" / "stage2_raw_profile.json"
REPORT_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage5_cleaning_report.json"
WIB_TZ = timezone(timedelta(hours=7))

CANONICAL_COLUMNS = [
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "RatecodeID",
    "store_and_fwd_flag",
    "PULocationID",
    "DOLocationID",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
    "Airport_fee",
]

INT64_COLS = {
    "VendorID",
    "passenger_count",
    "RatecodeID",
    "PULocationID",
    "DOLocationID",
    "payment_type",
}

DOUBLE_COLS = {
    "trip_distance",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
    "Airport_fee",
}

NUMERIC_STAT_COLS = [
    "passenger_count",
    "trip_distance",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "congestion_surcharge",
    "Airport_fee",
    "total_amount",
    "trip_duration_min",
    "avg_speed_mph",
]

MONTHS = ["2024-01", "2024-02", "2024-03"]


def _with_duration_speed(df: DataFrame) -> DataFrame:
    """Attach temporary trip_duration_min and avg_speed_mph columns for profiling/rules."""
    duration_sec = (
        F.col("tpep_dropoff_datetime").cast("timestamp").cast("double")
        - F.col("tpep_pickup_datetime").cast("timestamp").cast("double")
    )
    return (
        df.withColumn("_duration_sec", duration_sec)
        .withColumn("trip_duration_min", F.col("_duration_sec") / 60.0)
        .withColumn(
            "avg_speed_mph",
            F.when(
                F.col("_duration_sec") > 0,
                F.col("trip_distance") / (F.col("_duration_sec") / 3600.0),
            ).otherwise(F.lit(None).cast("double")),
        )
    )


def compute_descriptive_stats(df: DataFrame, cols: list[str]) -> dict[str, dict]:
    """Compute count, mean, stddev, min, quartiles, p99, and max in one Spark pass."""
    df_ext = _with_duration_speed(df)
    exprs = []
    for c in cols:
        exprs.extend(
            [
                F.count(F.col(c)).alias(f"{c}__count"),
                F.mean(F.col(c)).alias(f"{c}__mean"),
                F.stddev(F.col(c)).alias(f"{c}__stddev"),
                F.min(F.col(c)).alias(f"{c}__min"),
                F.percentile_approx(F.col(c), [0.25, 0.5, 0.75, 0.99], 10000).alias(
                    f"{c}__pcts"
                ),
                F.max(F.col(c)).alias(f"{c}__max"),
            ]
        )
    row = df_ext.agg(*exprs).collect()[0].asDict()
    stats: dict[str, dict] = {}
    for c in cols:
        pcts = row[f"{c}__pcts"] or [None, None, None, None]
        stats[c] = {
            "count": int(row[f"{c}__count"] or 0),
            "mean": round(float(row[f"{c}__mean"]), 4)
            if row[f"{c}__mean"] is not None
            else None,
            "stddev": round(float(row[f"{c}__stddev"]), 4)
            if row[f"{c}__stddev"] is not None
            else None,
            "min": round(float(row[f"{c}__min"]), 4)
            if row[f"{c}__min"] is not None
            else None,
            "p25": round(float(pcts[0]), 4) if pcts[0] is not None else None,
            "median": round(float(pcts[1]), 4) if pcts[1] is not None else None,
            "p75": round(float(pcts[2]), 4) if pcts[2] is not None else None,
            "p99": round(float(pcts[3]), 4) if pcts[3] is not None else None,
            "max": round(float(row[f"{c}__max"]), 4)
            if row[f"{c}__max"] is not None
            else None,
        }
    return stats


def compute_null_and_violation_profile(df: DataFrame) -> dict:
    """Compute pre-cleaning NULL counts and independent rule violation counts."""
    df_ext = _with_duration_speed(df)
    exprs = [F.count(F.lit(1)).alias("total_rows")]
    for c in CANONICAL_COLUMNS:
        exprs.append(
            F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(f"null__{c}")
        )

    any_null_cond = F.col("passenger_count").isNull()
    for c in CANONICAL_COLUMNS[1:]:
        any_null_cond = any_null_cond | F.col(c).isNull()

    exprs.extend(
        [
            F.sum(F.when(any_null_cond, 1).otherwise(0)).alias("rows_with_any_null"),
            F.sum(
                F.when(
                    F.col("passenger_count").between(1, 6), F.lit(0)
                ).otherwise(F.lit(0))
            ).alias("_dummy"),
            F.percentile_approx(
                F.when(
                    F.col("passenger_count").isNotNull()
                    & F.col("passenger_count").between(1, 6),
                    F.col("passenger_count"),
                ),
                0.5,
                10000,
            ).alias("valid_passenger_median"),
            F.sum(F.when(F.col("fare_amount") <= 0, 1).otherwise(0)).alias("fare_le_0"),
            F.sum(F.when(F.col("fare_amount") > 500, 1).otherwise(0)).alias("fare_gt_500"),
            F.sum(F.when(F.col("total_amount") <= 0, 1).otherwise(0)).alias("total_le_0"),
            F.sum(F.when(F.col("total_amount") > 600, 1).otherwise(0)).alias("total_gt_600"),
            F.sum(F.when(F.col("trip_distance") <= 0, 1).otherwise(0)).alias("dist_le_0"),
            F.sum(F.when(F.col("trip_distance") > 100, 1).otherwise(0)).alias("dist_gt_100"),
            F.sum(F.when(F.col("passenger_count") == 0, 1).otherwise(0)).alias("pax_eq_0"),
            F.sum(F.when(F.col("passenger_count") < 0, 1).otherwise(0)).alias("pax_lt_0"),
            F.sum(F.when(F.col("passenger_count") > 6, 1).otherwise(0)).alias("pax_gt_6"),
            F.sum(F.when(F.col("tip_amount") < 0, 1).otherwise(0)).alias("tip_lt_0"),
            F.sum(
                F.when(
                    (F.col("extra") < 0)
                    | (F.col("mta_tax") < 0)
                    | (F.col("tolls_amount") < 0)
                    | (F.col("improvement_surcharge") < 0)
                    | (F.col("congestion_surcharge") < 0)
                    | (F.col("Airport_fee") < 0),
                    1,
                ).otherwise(0)
            ).alias("surcharge_lt_0"),
            F.sum(
                F.when(
                    (F.col("tpep_pickup_datetime") < F.lit("2024-01-01 00:00:00").cast("timestamp"))
                    | (F.col("tpep_pickup_datetime") >= F.lit("2024-04-01 00:00:00").cast("timestamp")),
                    1,
                ).otherwise(0)
            ).alias("pickup_outside_q1"),
            F.sum(
                F.when(
                    F.col("tpep_dropoff_datetime") <= F.col("tpep_pickup_datetime"),
                    1,
                ).otherwise(0)
            ).alias("dropoff_le_pickup"),
            F.sum(
                F.when(
                    (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
                    & (F.col("_duration_sec") < 60.0),
                    1,
                ).otherwise(0)
            ).alias("duration_lt_1min"),
            F.sum(F.when(F.col("_duration_sec") > 10800.0, 1).otherwise(0)).alias(
                "duration_gt_180min"
            ),
            F.sum(
                F.when(
                    (F.col("_duration_sec") > 0) & (F.col("avg_speed_mph") > 80.0),
                    1,
                ).otherwise(0)
            ).alias("speed_gt_80mph"),
            F.sum(
                F.when(
                    (~F.col("PULocationID").between(1, 265))
                    | (~F.col("DOLocationID").between(1, 265)),
                    1,
                ).otherwise(0)
            ).alias("invalid_zone_id"),
            F.min("tpep_pickup_datetime").alias("min_pickup"),
            F.max("tpep_pickup_datetime").alias("max_pickup"),
        ]
    )

    res = df_ext.agg(*exprs).collect()[0].asDict()
    total_rows = int(res["total_rows"])
    total_cells = total_rows * len(CANONICAL_COLUMNS)

    per_col_nulls = {}
    total_null_cells = 0
    for c in CANONICAL_COLUMNS:
        nc = int(res[f"null__{c}"] or 0)
        total_null_cells += nc
        per_col_nulls[c] = {
            "null_count": nc,
            "null_pct": round(nc / total_rows * 100, 4) if total_rows else 0.0,
        }

    return {
        "total_rows": total_rows,
        "total_cells": total_cells,
        "total_null_cells": total_null_cells,
        "overall_cell_null_pct": round(total_null_cells / total_cells * 100, 4)
        if total_cells
        else 0.0,
        "rows_with_any_null": int(res["rows_with_any_null"] or 0),
        "rows_with_any_null_pct": round(
            int(res["rows_with_any_null"] or 0) / total_rows * 100, 4
        )
        if total_rows
        else 0.0,
        "valid_passenger_median": int(round(float(res["valid_passenger_median"] or 1))),
        "per_column_nulls": per_col_nulls,
        "min_pickup_datetime": str(res["min_pickup"]),
        "max_pickup_datetime": str(res["max_pickup"]),
        "independent_violations": {
            "fare_amount_le_0": int(res["fare_le_0"] or 0),
            "fare_amount_gt_500": int(res["fare_gt_500"] or 0),
            "total_amount_le_0": int(res["total_le_0"] or 0),
            "total_amount_gt_600": int(res["total_gt_600"] or 0),
            "trip_distance_le_0": int(res["dist_le_0"] or 0),
            "trip_distance_gt_100": int(res["dist_gt_100"] or 0),
            "passenger_count_eq_0": int(res["pax_eq_0"] or 0),
            "passenger_count_lt_0": int(res["pax_lt_0"] or 0),
            "passenger_count_gt_6": int(res["pax_gt_6"] or 0),
            "tip_amount_lt_0": int(res["tip_lt_0"] or 0),
            "component_surcharge_lt_0": int(res["surcharge_lt_0"] or 0),
            "pickup_outside_q1": int(res["pickup_outside_q1"] or 0),
            "dropoff_le_pickup": int(res["dropoff_le_pickup"] or 0),
            "duration_lt_1min": int(res["duration_lt_1min"] or 0),
            "duration_gt_180min": int(res["duration_gt_180min"] or 0),
            "avg_speed_gt_80mph": int(res["speed_gt_80mph"] or 0),
            "invalid_zone_id": int(res["invalid_zone_id"] or 0),
        },
    }


def payment_distribution(df: DataFrame, total_rows: int) -> list[dict]:
    """Summarize payment_type counts and tip_amount recording behavior."""
    rows = (
        df.groupBy("payment_type")
        .agg(
            F.count(F.lit(1)).alias("trip_count"),
            F.avg("tip_amount").alias("avg_tip"),
            F.sum(F.when(F.col("tip_amount") == 0, 1).otherwise(0)).alias("zero_tip_count"),
            F.sum(F.when(F.col("tip_amount") > 0, 1).otherwise(0)).alias("positive_tip_count"),
        )
        .orderBy(F.desc("trip_count"))
        .collect()
    )
    return [
        {
            "payment_type": int(r["payment_type"]) if r["payment_type"] is not None else None,
            "trip_count": int(r["trip_count"]),
            "pct": round(int(r["trip_count"]) / total_rows * 100, 4) if total_rows else 0.0,
            "avg_tip": round(float(r["avg_tip"]), 4) if r["avg_tip"] is not None else 0.0,
            "zero_tip_count": int(r["zero_tip_count"] or 0),
            "positive_tip_count": int(r["positive_tip_count"] or 0),
        }
        for r in rows
    ]


def clean_single_month(
    df_all: DataFrame,
    month_label: str,
    passenger_median: int,
) -> tuple[DataFrame, dict]:
    """Apply Rules 1–6 sequentially on a single pickup_month slice."""
    df_m = df_all.filter(F.col("pickup_month") == month_label)
    n_input = df_m.count()

    # Rule 1: Completeness — non-destructive logical imputation & flagging
    df_r1 = (
        df_m.withColumn(
            "passenger_count",
            F.coalesce(F.col("passenger_count"), F.lit(passenger_median)).cast("bigint"),
        )
        .withColumn(
            "RatecodeID",
            F.coalesce(F.col("RatecodeID"), F.lit(99)).cast("bigint"),
        )
        .withColumn(
            "store_and_fwd_flag",
            F.coalesce(F.col("store_and_fwd_flag"), F.lit("U")),
        )
        .withColumn(
            "congestion_surcharge",
            F.coalesce(F.col("congestion_surcharge"), F.lit(0.0)).cast("double"),
        )
        .withColumn(
            "Airport_fee",
            F.coalesce(F.col("Airport_fee"), F.lit(0.0)).cast("double"),
        )
    )

    # Rule 2: Uniqueness — full-row deduplication on all 19 canonical columns
    df_r2 = df_r1.dropDuplicates(CANONICAL_COLUMNS)

    # Precompute temporal & physical expressions once
    df_r2_ext = _with_duration_speed(df_r2)

    pass_r3_core = (
        (F.col("fare_amount") > 0)
        & (F.col("fare_amount") <= 500)
        & (F.col("total_amount") > 0)
        & (F.col("total_amount") <= 600)
        & (F.col("trip_distance") > 0)
        & (F.col("trip_distance") <= 100)
        & (F.col("passenger_count") >= 1)
        & (F.col("passenger_count") <= 6)
        & (F.col("tip_amount") >= 0)
    )
    pass_r3_surcharges = (
        (F.col("extra") >= 0)
        & (F.col("mta_tax") >= 0)
        & (F.col("tolls_amount") >= 0)
        & (F.col("improvement_surcharge") >= 0)
        & (F.col("congestion_surcharge") >= 0)
        & (F.col("Airport_fee") >= 0)
    )
    pass_r3 = pass_r3_core & pass_r3_surcharges

    q1_start = F.lit("2024-01-01 00:00:00").cast("timestamp")
    q1_end_excl = F.lit("2024-04-01 00:00:00").cast("timestamp")
    pass_r4 = (
        (F.col("tpep_pickup_datetime") >= q1_start)
        & (F.col("tpep_pickup_datetime") < q1_end_excl)
        & (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
        & (F.col("_duration_sec") >= 60.0)
        & (F.col("_duration_sec") <= 10800.0)
    )

    pass_r5 = (
        (F.col("avg_speed_mph") <= 80.0)
        & F.col("PULocationID").between(1, 265)
        & F.col("DOLocationID").between(1, 265)
    )

    # Single-pass sequential accounting on df_r2_ext (exact arithmetic!)
    seq_stats = df_r2_ext.agg(
        F.count(F.lit(1)).alias("n_after_r2"),
        F.sum(F.when(pass_r3_core, 1).otherwise(0)).alias("n_after_r3_core"),
        F.sum(F.when(pass_r3, 1).otherwise(0)).alias("n_after_r3"),
        F.sum(F.when(pass_r3 & pass_r4, 1).otherwise(0)).alias("n_after_r4"),
        F.sum(F.when(pass_r3 & pass_r4 & pass_r5, 1).otherwise(0)).alias("n_after_r5"),
        F.sum(
            F.when(
                pass_r3 & (~pass_r4) & (F.col("tpep_dropoff_datetime") <= F.col("tpep_pickup_datetime")),
                1,
            ).otherwise(0)
        ).alias("r4_drop_nonpos_dur"),
        F.sum(
            F.when(
                pass_r3
                & (~pass_r4)
                & (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
                & (F.col("_duration_sec") < 60.0),
                1,
            ).otherwise(0)
        ).alias("r4_drop_lt_1min"),
        F.sum(
            F.when(pass_r3 & (~pass_r4) & (F.col("_duration_sec") > 10800.0), 1).otherwise(0)
        ).alias("r4_drop_gt_180min"),
        F.sum(
            F.when(pass_r3 & pass_r4 & (~pass_r5) & (F.col("avg_speed_mph") > 80.0), 1).otherwise(0)
        ).alias("r5_drop_speed_gt_80"),
        F.sum(
            F.when(
                pass_r3
                & pass_r4
                & (~pass_r5)
                & (
                    (~F.col("PULocationID").between(1, 265))
                    | (~F.col("DOLocationID").between(1, 265))
                ),
                1,
            ).otherwise(0)
        ).alias("r5_drop_invalid_zone"),
    ).collect()[0]

    n_after_r2 = int(seq_stats["n_after_r2"] or 0)
    n_after_r3_core = int(seq_stats["n_after_r3_core"] or 0)
    n_after_r3 = int(seq_stats["n_after_r3"] or 0)
    n_after_r4 = int(seq_stats["n_after_r4"] or 0)
    n_after_r5 = int(seq_stats["n_after_r5"] or 0)

    # Rule 6: Cast schema deterministically for BigQuery compatibility
    df_clean = df_r2_ext.filter(pass_r3 & pass_r4 & pass_r5).select(
        *[
            (
                F.col(c).cast("bigint").alias(c)
                if c in INT64_COLS
                else F.col(c).cast("double").alias(c)
                if c in DOUBLE_COLS
                else F.col(c).cast("string").alias(c)
                if c == "store_and_fwd_flag"
                else F.col(c)
            )
            for c in CANONICAL_COLUMNS
        ],
        F.col("pickup_month").cast("string").alias("pickup_month"),
    )

    counts = {
        "month": month_label,
        "rows_input": int(n_input),
        "rows_after_r1_imputation": int(n_input),
        "rows_after_r2_dedup": n_after_r2,
        "removed_r2_duplicates": int(n_input - n_after_r2),
        "rows_after_r3_numeric": n_after_r3,
        "removed_r3_numeric_total": int(n_after_r2 - n_after_r3),
        "removed_r3_core": int(n_after_r2 - n_after_r3_core),
        "removed_r3_surcharges_only": int(n_after_r3_core - n_after_r3),
        "rows_after_r4_temporal": n_after_r4,
        "removed_r4_temporal_total": int(n_after_r3 - n_after_r4),
        "r4_drop_nonpos_dur": int(seq_stats["r4_drop_nonpos_dur"] or 0),
        "r4_drop_lt_1min": int(seq_stats["r4_drop_lt_1min"] or 0),
        "r4_drop_gt_180min": int(seq_stats["r4_drop_gt_180min"] or 0),
        "rows_after_r5_physical": n_after_r5,
        "removed_r5_physical_total": int(n_after_r4 - n_after_r5),
        "r5_drop_speed_gt_80": int(seq_stats["r5_drop_speed_gt_80"] or 0),
        "r5_drop_invalid_zone": int(seq_stats["r5_drop_invalid_zone"] or 0),
    }
    return df_clean, counts


def main() -> None:
    """Execute full Stage 5 PySpark profiling, validation, cleaning, and verification."""
    t0 = time.perf_counter()
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)

    driver_mem = "1536m"
    shuffle_parts = 48
    spark = create_spark_session(
        "NYC_Taxi_Validation_Cleaning",
        driver_memory=driver_mem,
        shuffle_partitions=shuffle_parts,
    )

    try:
        df_filtered = read_parquet_safe(spark, FILTERED_DIR).select(*CANONICAL_COLUMNS)

        print("Step 1/4: Profiling pre-cleaning filtered dataset (9.55M rows)...")
        null_and_viol = compute_null_and_violation_profile(df_filtered)
        n_filtered = null_and_viol["total_rows"]
        passenger_median = null_and_viol["valid_passenger_median"]
        desc_before = compute_descriptive_stats(df_filtered, NUMERIC_STAT_COLS)
        payment_before = payment_distribution(df_filtered, n_filtered)

        df_with_month = df_filtered.withColumn(
            "pickup_month", F.date_format(F.col("tpep_pickup_datetime"), "yyyy-MM")
        )

        print("Step 2/4: Running sequential cleaning & writing per pickup_month...")
        month_reports = []
        total_part_files = 0
        writer_backends = set()

        for m in MONTHS:
            df_clean_m, m_counts = clean_single_month(
                df_with_month, m, passenger_median
            )
            out_dir_m = CLEAN_DIR / f"pickup_month={m}"
            write_info = write_parquet_safe(
                df_clean_m,
                out_dir_m,
                compression="snappy",
                max_rows_per_file=1_500_000,
            )
            if write_info.get("rows_streamed") is not None:
                assert (
                    write_info["rows_streamed"] == m_counts["rows_after_r5_physical"]
                ), f"Streamed count mismatch for {m}"

            part_files = sorted(out_dir_m.glob("*.parquet"))
            dir_bytes = sum(p.stat().st_size for p in part_files)
            total_part_files += len(part_files)
            writer_backends.add(write_info["writer"])

            m_counts["clean_dir"] = str(out_dir_m.relative_to(PROJECT_ROOT)).replace("\\", "/")
            m_counts["part_files"] = len(part_files)
            m_counts["size_bytes"] = int(dir_bytes)
            m_counts["size_mb"] = round(dir_bytes / 1_048_576, 2)
            month_reports.append(m_counts)
            print(
                f"  - {m}: input={m_counts['rows_input']:,} -> clean={m_counts['rows_after_r5_physical']:,} "
                f"(dup=-{m_counts['removed_r2_duplicates']:,}, num=-{m_counts['removed_r3_numeric_total']:,}, "
                f"temp=-{m_counts['removed_r4_temporal_total']:,}, phys=-{m_counts['removed_r5_physical_total']:,}) "
                f"| {m_counts['size_mb']} MB"
            )

        print("Step 3/4: Verifying written data/clean/ Parquet files...")
        clean_part_files = sorted(
            f for f in CLEAN_DIR.rglob("*.parquet") if not f.name.startswith(".")
        )
        total_clean_bytes = sum(f.stat().st_size for f in clean_part_files)
        df_clean_verify = spark.read.parquet(*[str(f) for f in clean_part_files])
        assert len(df_clean_verify.columns) == 20, (
            f"Expected 20 columns, got {len(df_clean_verify.columns)}: {df_clean_verify.columns}"
        )

        # Post-cleaning null & violation audit (must be 0 across all checks!)
        post_exprs = [
            F.count(F.lit(1)).alias("clean_rows"),
            F.min("tpep_pickup_datetime").alias("min_pickup"),
            F.max("tpep_pickup_datetime").alias("max_pickup"),
        ]
        for c in df_clean_verify.columns:
            post_exprs.append(
                F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(f"null__{c}")
            )
        post_ext = _with_duration_speed(df_clean_verify)
        post_exprs.extend(
            [
                F.sum(
                    F.when(
                        (F.col("fare_amount") <= 0)
                        | (F.col("fare_amount") > 500)
                        | (F.col("total_amount") <= 0)
                        | (F.col("total_amount") > 600)
                        | (F.col("trip_distance") <= 0)
                        | (F.col("trip_distance") > 100)
                        | (F.col("passenger_count") < 1)
                        | (F.col("passenger_count") > 6)
                        | (F.col("tip_amount") < 0)
                        | (F.col("extra") < 0)
                        | (F.col("mta_tax") < 0)
                        | (F.col("tolls_amount") < 0)
                        | (F.col("improvement_surcharge") < 0)
                        | (F.col("congestion_surcharge") < 0)
                        | (F.col("Airport_fee") < 0)
                        | (F.col("tpep_dropoff_datetime") <= F.col("tpep_pickup_datetime"))
                        | (F.col("_duration_sec") < 60.0)
                        | (F.col("_duration_sec") > 10800.0)
                        | (F.col("avg_speed_mph") > 80.0),
                        1,
                    ).otherwise(0)
                ).alias("post_out_of_range"),
            ]
        )
        post_res = post_ext.agg(*post_exprs).collect()[0].asDict()
        clean_rows = int(post_res["clean_rows"])
        post_null_cells = sum(int(post_res[f"null__{c}"] or 0) for c in df_clean_verify.columns)
        post_out_of_range = int(post_res["post_out_of_range"] or 0)
        assert post_null_cells == 0, f"Post-cleaning NULL cells != 0 ({post_null_cells})"
        assert post_out_of_range == 0, f"Post-cleaning out-of-range != 0 ({post_out_of_range})"

        desc_after = compute_descriptive_stats(df_clean_verify, NUMERIC_STAT_COLS)
        payment_after = payment_distribution(df_clean_verify, clean_rows)

        # Aggregate sequential totals and verify exact arithmetic invariant
        sum_input = sum(r["rows_input"] for r in month_reports)
        sum_r2_dup = sum(r["removed_r2_duplicates"] for r in month_reports)
        sum_r3_num = sum(r["removed_r3_numeric_total"] for r in month_reports)
        sum_r3_core = sum(r["removed_r3_core"] for r in month_reports)
        sum_r3_surch = sum(r["removed_r3_surcharges_only"] for r in month_reports)
        sum_r4_temp = sum(r["removed_r4_temporal_total"] for r in month_reports)
        sum_r4_nonpos = sum(r["r4_drop_nonpos_dur"] for r in month_reports)
        sum_r4_lt1 = sum(r["r4_drop_lt_1min"] for r in month_reports)
        sum_r4_gt180 = sum(r["r4_drop_gt_180min"] for r in month_reports)
        sum_r5_phys = sum(r["removed_r5_physical_total"] for r in month_reports)
        sum_r5_spd = sum(r["r5_drop_speed_gt_80"] for r in month_reports)
        sum_r5_zone = sum(r["r5_drop_invalid_zone"] for r in month_reports)

        assert sum_input == n_filtered, f"Input sum {sum_input} != filtered {n_filtered}"
        assert (
            sum_input - sum_r2_dup - sum_r3_num - sum_r4_temp - sum_r5_phys == clean_rows
        ), "Arithmetic invariant failed!"

        # Load prior stage reference totals
        flt_meta = json.loads(FILTERING_METRICS.read_text(encoding="utf-8"))
        raw_meta = json.loads(RAW_PROFILE_METRICS.read_text(encoding="utf-8"))

        elapsed = round(time.perf_counter() - t0, 2)
        total_removed_cleaning = sum_input - clean_rows
        rows_imputed_r1 = null_and_viol["rows_with_any_null"]

        rules_table = [
            {
                "no": 1,
                "aturan": (
                    "Kelengkapan atribut sekunder: imputasi passenger_count (median=1), "
                    "RatecodeID (99=Unknown), store_and_fwd_flag ('U'), congestion_surcharge ($0.0), "
                    "Airport_fee ($0.0)"
                ),
                "dimensi": "Kelengkapan",
                "pelanggaran_ditemukan": rows_imputed_r1,
                "penanganan": "Diimputasi / ditandai (0 baris dihapus)",
                "alasan": (
                    "751.962 baris NULL serentak merupakan transaksi sah payment_type=0 (Flex Fare/e-hail); "
                    "penghapusan akan memicu bias seleksi 7,87% volume."
                ),
                "dampak_baris": 0,
                "rows_after_rule": sum_input,
            },
            {
                "no": 2,
                "aturan": "Keunikan catatan: penghapusan baris duplikat identik di seluruh 19 kolom kanonik",
                "dimensi": "Keunikan",
                "pelanggaran_ditemukan": sum_r2_dup,
                "penanganan": "Dihapus (dropDuplicates per pickup_month)",
                "alasan": (
                    "Duplikat penuh terjadi akibat pengiriman ulang/re-transmisi log argometer; "
                    "wajib dibuang agar total trip & pendapatan tidak terhitung ganda."
                ),
                "dampak_baris": -sum_r2_dup,
                "rows_after_rule": sum_input - sum_r2_dup,
            },
            {
                "no": 3,
                "aturan": (
                    "Validitas numerik & non-negativitas komponen tarif "
                    "(fare 0–500, total 0–600, jarak 0–100 mil, penumpang 1–6, tip & biaya tambahan >= 0)"
                ),
                "dimensi": "Validitas",
                "pelanggaran_ditemukan": sum_r3_num,
                "penanganan": "Dihapus (filter rentang wajar)",
                "alasan": (
                    f"Menghilangkan transaksi koreksi/void negatif, tarif/jarak nol/ekstrem "
                    f"({sum_r3_core:,} pelanggaran inti + {sum_r3_surch:,} baris tambahan hanya karena biaya tambahan negatif)."
                ),
                "dampak_baris": -sum_r3_num,
                "rows_after_rule": sum_input - sum_r2_dup - sum_r3_num,
            },
            {
                "no": 4,
                "aturan": (
                    "Konsistensi temporal: dropoff > pickup, durasi 1–180 menit, dan pickup di Q1 2024"
                ),
                "dimensi": "Konsistensi",
                "pelanggaran_ditemukan": sum_r4_temp,
                "penanganan": "Dihapus (filter durasi & urutan waktu)",
                "alasan": (
                    f"Mengeliminasi error jam argometer (dropoff<=pickup: {sum_r4_nonpos:,}), "
                    f"pembatalan instan (<1 mnt: {sum_r4_lt1:,}), serta outlier >3 jam ({sum_r4_gt180:,})."
                ),
                "dampak_baris": -sum_r4_temp,
                "rows_after_rule": sum_input - sum_r2_dup - sum_r3_num - sum_r4_temp,
            },
            {
                "no": 5,
                "aturan": (
                    "Konsistensi fisik & aturan domain: kecepatan rata-rata <= 80 mph, "
                    "ID zona 1–265, serta dokumentasi domain tip tunai"
                ),
                "dimensi": "Konsistensi & Akurasi Domain",
                "pelanggaran_ditemukan": sum_r5_phys,
                "penanganan": "Kecepatan >80 mph & zona ilegal dihapus; tunai (payment_type=2) dipertahankan",
                "alasan": (
                    f"Kecepatan >80 mph mustahil di lalu lintas perkotaan NYC ({sum_r5_spd:,} baris); "
                    f"ID zona invalid ({sum_r5_zone:,} baris). Transaksi tunai tetap disimpan agar volume/pendapatan akurat, "
                    "namun analisis tip_pct di Bab 7 dibatasi hanya payment_type=1 (Credit Card)."
                ),
                "dampak_baris": -sum_r5_phys,
                "rows_after_rule": clean_rows,
            },
            {
                "no": 6,
                "aturan": (
                    "Standardisasi skema & tipe data (6 kolom ID/kategori -> INT64/bigint, "
                    "10 kolom metrik -> FLOAT64/double, datetime -> timestamp_ntz, + pickup_month)"
                ),
                "dimensi": "Konsistensi Skema",
                "pelanggaran_ditemukan": 0,
                "penanganan": "Explicit casting seluruh 20 kolom ke Parquet Snappy",
                "alasan": (
                    "Menjamin kompatibilitas skema 100% tanpa pergeseran zona waktu saat pemuatan langsung ke BigQuery DATETIME/INT64/FLOAT64."
                ),
                "dampak_baris": 0,
                "rows_after_rule": clean_rows,
            },
        ]

        java_ver = spark.sparkContext._jvm.System.getProperty("java.version")
        payload = {
            "cleaned_at_wib": datetime.now(WIB_TZ).isoformat(),
            "before_raw": {
                "row_count": raw_meta["volume_summary"]["total_trip_rows"],
                "size_bytes": raw_meta["volume_summary"]["total_compressed_bytes"],
                "size_mb": raw_meta["volume_summary"]["total_compressed_mb"],
            },
            "before_filtered": {
                "row_count": n_filtered,
                "size_bytes": flt_meta["totals"]["size_after_bytes"],
                "size_mb": flt_meta["totals"]["size_after_mb"],
                "total_cells": null_and_viol["total_cells"],
                "total_null_cells": null_and_viol["total_null_cells"],
                "overall_cell_null_pct": null_and_viol["overall_cell_null_pct"],
                "rows_with_any_null": rows_imputed_r1,
                "rows_with_any_null_pct": null_and_viol["rows_with_any_null_pct"],
                "min_pickup_datetime": null_and_viol["min_pickup_datetime"],
                "max_pickup_datetime": null_and_viol["max_pickup_datetime"],
            },
            "after": {
                "row_count": clean_rows,
                "column_count": len(df_clean_verify.columns),
                "columns": df_clean_verify.columns,
                "size_bytes": int(total_clean_bytes),
                "size_mb": round(total_clean_bytes / 1_048_576, 2),
                "null_cells": post_null_cells,
                "overall_cell_null_pct": 0.0,
                "duplicates": 0,
                "out_of_range": post_out_of_range,
                "min_pickup_datetime": str(post_res["min_pickup"]),
                "max_pickup_datetime": str(post_res["max_pickup"]),
                "retention_pct_from_filtered": round(clean_rows / n_filtered * 100, 4),
                "retention_pct_from_raw": round(
                    clean_rows / raw_meta["volume_summary"]["total_trip_rows"] * 100, 4
                ),
                "total_rows_removed_cleaning": total_removed_cleaning,
            },
            "imputation_policy": {
                "passenger_count_median": passenger_median,
                "RatecodeID_null_fill": 99,
                "store_and_fwd_flag_null_fill": "U",
                "congestion_surcharge_null_fill": 0.0,
                "Airport_fee_null_fill": 0.0,
            },
            "independent_violations": null_and_viol["independent_violations"],
            "per_column_nulls_before": null_and_viol["per_column_nulls"],
            "rules_table": rules_table,
            "sequential_totals": {
                "input_filtered": sum_input,
                "removed_r2_duplicates": sum_r2_dup,
                "removed_r3_numeric_total": sum_r3_num,
                "removed_r3_core": sum_r3_core,
                "removed_r3_surcharges_only": sum_r3_surch,
                "removed_r4_temporal_total": sum_r4_temp,
                "removed_r4_nonpos_dur": sum_r4_nonpos,
                "removed_r4_lt_1min": sum_r4_lt1,
                "removed_r4_gt_180min": sum_r4_gt180,
                "removed_r5_physical_total": sum_r5_phys,
                "removed_r5_speed_gt_80": sum_r5_spd,
                "removed_r5_invalid_zone": sum_r5_zone,
                "output_clean": clean_rows,
            },
            "per_month": month_reports,
            "profiling_before": desc_before,
            "profiling_after": desc_after,
            "payment_type_before": payment_before,
            "payment_type_after": payment_after,
            "scalability": {
                "elapsed_sec": elapsed,
                "rows_per_sec_input": round(n_filtered / elapsed, 1) if elapsed else 0.0,
                "spark_version": spark.version,
                "python_version": platform.python_version(),
                "java_version": str(java_ver),
                "master": "local[2]",
                "driver_memory": driver_mem,
                "shuffle_partitions": shuffle_parts,
                "arrow_max_records_per_batch": 50000,
                "writer_backends": sorted(writer_backends),
                "part_files": total_part_files,
            },
        }

        REPORT_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print("\n=== STAGE 5 CLEANING COMPLETE ===")
        print(
            f"Filtered: {n_filtered:,} -> Clean: {clean_rows:,} "
            f"({payload['after']['retention_pct_from_filtered']}% retained, -{total_removed_cleaning:,} rows) | "
            f"Size: {payload['after']['size_mb']} MB ({total_part_files} files) | Elapsed: {elapsed}s"
        )
        print(f"Saved Stage 5 report to {REPORT_OUT}")
    finally:
        spark.stop()
        cleanup_spark_tmp()


if __name__ == "__main__":
    main()
