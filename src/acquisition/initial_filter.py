"""Initial scope filtering (Q1 2024 period & schema alignment) using PySpark."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyspark.sql import functions as F

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.spark_utils import cleanup_spark_tmp, create_spark_session, read_parquet_safe, write_parquet_safe  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"
FILTERED_DIR = PROJECT_ROOT / "data" / "filtered"
METRICS_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage3_filtering.json"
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

CANONICAL_CASE_MAP = {col.lower(): col for col in CANONICAL_COLUMNS}

MONTH_SPECS = [
    ("2024-01", "yellow_tripdata_2024-01.parquet", "yellow_tripdata_2024-01_filtered"),
    ("2024-02", "yellow_tripdata_2024-02.parquet", "yellow_tripdata_2024-02_filtered"),
    ("2024-03", "yellow_tripdata_2024-03.parquet", "yellow_tripdata_2024-03_filtered"),
]


def dir_parquet_bytes(path: Path) -> tuple[int, int]:
    """Return total size in bytes and count of .parquet part files in a directory."""
    part_files = list(path.glob("*.parquet"))
    return sum(p.stat().st_size for p in part_files), len(part_files)


def main() -> None:
    """Apply Q1 2024 scope filtering without modifying raw data or cleaning rows."""
    t0 = time.perf_counter()
    FILTERED_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)

    spark = create_spark_session(
        "NYC_Taxi_Initial_Filter", driver_memory="1024m", shuffle_partitions=8
    )

    try:
        q1_start = F.lit("2024-01-01 00:00:00").cast("timestamp")
        q1_end_excl = F.lit("2024-04-01 00:00:00").cast("timestamp")

        per_month_results = []
        total_before_rows = 0
        total_after_rows = 0
        total_before_bytes = 0
        total_after_bytes = 0
        total_removed_before_q1 = 0
        total_removed_after_q1 = 0
        total_removed_null_pickup = 0
        renamed_columns_log = []

        for month_label, raw_fname, out_dirname in MONTH_SPECS:
            raw_path = RAW_DIR / raw_fname
            out_path = FILTERED_DIR / out_dirname
            raw_bytes = raw_path.stat().st_size

            df_raw = spark.read.parquet(str(raw_path))

            # Canonicalize column casing in-memory while keeping all 19 columns
            select_exprs = []
            for field in df_raw.schema.fields:
                target_name = CANONICAL_CASE_MAP.get(field.name.lower(), field.name)
                if target_name != field.name:
                    renamed_columns_log.append(
                        {"file": raw_fname, "from": field.name, "to": target_name}
                    )
                select_exprs.append(F.col(field.name).alias(target_name))

            df_aligned = df_raw.select(*select_exprs)

            # Verify canonical columns exist
            missing_cols = [c for c in CANONICAL_COLUMNS if c not in df_aligned.columns]
            if missing_cols:
                raise ValueError(f"{raw_fname} missing canonical columns: {missing_cols}")
            df_aligned = df_aligned.select(*CANONICAL_COLUMNS)

            stats_before = df_aligned.agg(
                F.count(F.lit(1)).alias("rows_before"),
                F.sum(
                    F.when(F.col("tpep_pickup_datetime").isNull(), 1).otherwise(0)
                ).alias("null_pickup"),
                F.sum(
                    F.when(F.col("tpep_pickup_datetime") < q1_start, 1).otherwise(0)
                ).alias("before_q1"),
                F.sum(
                    F.when(F.col("tpep_pickup_datetime") >= q1_end_excl, 1).otherwise(0)
                ).alias("after_q1"),
            ).collect()[0]

            rows_before = int(stats_before["rows_before"])
            null_pickup = int(stats_before["null_pickup"] or 0)
            before_q1 = int(stats_before["before_q1"] or 0)
            after_q1 = int(stats_before["after_q1"] or 0)

            df_filtered = df_aligned.filter(
                (F.col("tpep_pickup_datetime") >= q1_start)
                & (F.col("tpep_pickup_datetime") < q1_end_excl)
            )

            print(f"Writing filtered output for {month_label} -> {out_path} ...")
            write_info = write_parquet_safe(
                df_filtered,
                out_path,
                compression="snappy",
                max_rows_per_file=1_600_000,
            )

            # Re-read written Parquet to verify exact post-filter counts and bounds
            df_verified = read_parquet_safe(spark, out_path)
            verify_row = df_verified.agg(
                F.count(F.lit(1)).alias("rows_after"),
                F.min("tpep_pickup_datetime").alias("min_pickup"),
                F.max("tpep_pickup_datetime").alias("max_pickup"),
            ).collect()[0]
            rows_after = int(verify_row["rows_after"])
            after_bytes, part_count = dir_parquet_bytes(out_path)

            removed_total = rows_before - rows_after
            total_before_rows += rows_before
            total_after_rows += rows_after
            total_before_bytes += raw_bytes
            total_after_bytes += after_bytes
            total_removed_before_q1 += before_q1
            total_removed_after_q1 += after_q1
            total_removed_null_pickup += null_pickup

            per_month_results.append(
                {
                    "month": month_label,
                    "raw_file": raw_fname,
                    "filtered_dir": str(out_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                    "writer_backend": write_info["writer"],
                    "part_files": part_count,
                    "rows_before": rows_before,
                    "rows_after": rows_after,
                    "rows_removed_total": removed_total,
                    "rows_removed_before_q1": before_q1,
                    "rows_removed_after_q1": after_q1,
                    "rows_removed_null_pickup": null_pickup,
                    "size_before_bytes": int(raw_bytes),
                    "size_before_mb": round(raw_bytes / 1_048_576, 2),
                    "size_after_bytes": int(after_bytes),
                    "size_after_mb": round(after_bytes / 1_048_576, 2),
                    "min_pickup_datetime": str(verify_row["min_pickup"]),
                    "max_pickup_datetime": str(verify_row["max_pickup"]),
                }
            )

        elapsed = round(time.perf_counter() - t0, 2)
        total_removed = total_before_rows - total_after_rows

        payload = {
            "filtered_at_wib": datetime.now(WIB_TZ).isoformat(),
            "elapsed_sec": elapsed,
            "parquet_writer_note": (
                "Hadoop 3.5.0 bundled with PySpark 4.3.0 does not include winutils.exe on Windows; "
                "when HADOOP_HOME/bin/winutils.exe is absent, worker-side df.mapInArrow() streams "
                "50,000-row Arrow RecordBatches per Spark partition straight to pyarrow.parquet.ParquetWriter "
                "(O(1) driver memory), and outputs are verified immediately via spark.read.parquet()."
            ),
            "scope_criteria": {
                "pickup_datetime_min_inclusive": "2024-01-01 00:00:00",
                "pickup_datetime_max_exclusive": "2024-04-01 00:00:00",
                "columns_retained": CANONICAL_COLUMNS,
                "num_columns_retained": len(CANONICAL_COLUMNS),
                "schema_case_normalizations": renamed_columns_log,
            },
            "totals": {
                "rows_before": int(total_before_rows),
                "rows_after": int(total_after_rows),
                "rows_removed_total": int(total_removed),
                "rows_removed_pct": round(total_removed / total_before_rows * 100, 6)
                if total_before_rows
                else 0.0,
                "rows_removed_before_q1": int(total_removed_before_q1),
                "rows_removed_after_q1": int(total_removed_after_q1),
                "rows_removed_null_pickup": int(total_removed_null_pickup),
                "size_before_bytes": int(total_before_bytes),
                "size_before_mb": round(total_before_bytes / 1_048_576, 2),
                "size_after_bytes": int(total_after_bytes),
                "size_after_mb": round(total_after_bytes / 1_048_576, 2),
            },
            "per_month": per_month_results,
        }

        METRICS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print("\n=== INITIAL FILTERING SUMMARY ===")
        print(
            f"Before: {total_before_rows:,} rows ({payload['totals']['size_before_mb']} MB) | "
            f"After: {total_after_rows:,} rows ({payload['totals']['size_after_mb']} MB) | "
            f"Removed out-of-Q1: {total_removed:,} ({payload['totals']['rows_removed_pct']}%)"
        )
        print(f"Elapsed: {elapsed}s | Saved metrics to {METRICS_OUT}")
    finally:
        spark.stop()
        cleanup_spark_tmp()


if __name__ == "__main__":
    main()
