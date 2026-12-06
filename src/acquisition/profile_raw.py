"""PySpark raw data profiler for NYC TLC Q1 2024 Yellow Taxi and Zone Lookup."""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq
from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import NumericType

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.spark_utils import cleanup_spark_tmp, create_spark_session  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROFILE_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage2_raw_profile.json"
WIB_TZ = timezone(timedelta(hours=7))

TRIP_FILES = [
    ("2024-01", RAW_DIR / "yellow_tripdata_2024-01.parquet"),
    ("2024-02", RAW_DIR / "yellow_tripdata_2024-02.parquet"),
    ("2024-03", RAW_DIR / "yellow_tripdata_2024-03.parquet"),
]
LOOKUP_FILE = RAW_DIR / "taxi_zone_lookup.csv"

CANONICAL_CASE_MAP = {
    "vendorid": "VendorID",
    "tpep_pickup_datetime": "tpep_pickup_datetime",
    "tpep_dropoff_datetime": "tpep_dropoff_datetime",
    "passenger_count": "passenger_count",
    "trip_distance": "trip_distance",
    "ratecodeid": "RatecodeID",
    "store_and_fwd_flag": "store_and_fwd_flag",
    "pulocationid": "PULocationID",
    "dolocationid": "DOLocationID",
    "payment_type": "payment_type",
    "fare_amount": "fare_amount",
    "extra": "extra",
    "mta_tax": "mta_tax",
    "tip_amount": "tip_amount",
    "tolls_amount": "tolls_amount",
    "improvement_surcharge": "improvement_surcharge",
    "total_amount": "total_amount",
    "congestion_surcharge": "congestion_surcharge",
    "airport_fee": "Airport_fee",
}


def format_sample_val(val) -> str:
    """Format a Python/Spark scalar value concisely for JSON and tables."""
    if val is None:
        return "NULL"
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, float):
        return f"{val:.2f}" if abs(val) < 10000 else f"{val:.1f}"
    return str(val)


def read_and_align_monthly_trips(spark) -> tuple[DataFrame, dict]:
    """Read each monthly Parquet file, record exact schemas, and union safely."""
    per_file_schemas = {}
    per_month_metrics = []
    dfs = []

    for month_label, path in TRIP_FILES:
        df_m = spark.read.parquet(str(path))
        schema_list = [
            {
                "name": field.name,
                "spark_type": field.dataType.simpleString(),
                "nullable": bool(field.nullable),
            }
            for field in df_m.schema.fields
        ]
        per_file_schemas[path.name] = schema_list

        pf = pq.ParquetFile(path)
        meta = pf.metadata
        uncomp_bytes = sum(
            meta.row_group(i).total_byte_size for i in range(meta.num_row_groups)
        )
        size_bytes = path.stat().st_size
        per_month_metrics.append(
            {
                "month": month_label,
                "filename": path.name,
                "row_count": int(meta.num_rows),
                "compressed_bytes": int(size_bytes),
                "compressed_mb": round(size_bytes / 1_048_576, 2),
                "uncompressed_bytes": int(uncomp_bytes),
                "uncompressed_mb": round(uncomp_bytes / 1_048_576, 2),
                "num_columns": len(schema_list),
            }
        )

        # Harmonize case differences (e.g., airport_fee vs Airport_fee) in-memory only
        rename_exprs = [
            F.col(f.name).alias(CANONICAL_CASE_MAP.get(f.name.lower(), f.name))
            for f in df_m.schema.fields
        ]
        dfs.append(df_m.select(*rename_exprs))

    # Compare schemas across files
    base_name = TRIP_FILES[0][1].name
    base_exact = [(c["name"], c["spark_type"]) for c in per_file_schemas[base_name]]
    base_lower = [(c["name"].lower(), c["spark_type"]) for c in per_file_schemas[base_name]]

    exact_identical = True
    case_differences = []
    type_differences = []

    for fname, slist in per_file_schemas.items():
        if fname == base_name:
            continue
        cur_exact = [(c["name"], c["spark_type"]) for c in slist]
        if cur_exact != base_exact:
            exact_identical = False
            base_by_low = {c["name"].lower(): (c["name"], c["spark_type"]) for c in per_file_schemas[base_name]}
            for c in slist:
                low = c["name"].lower()
                if low in base_by_low:
                    b_name, b_type = base_by_low[low]
                    if b_name != c["name"]:
                        case_differences.append(f"{fname}: {c['name']} vs {base_name}: {b_name}")
                    if b_type != c["spark_type"]:
                        type_differences.append(f"{fname}.{c['name']} ({c['spark_type']}) vs {base_name}.{b_name} ({b_type})")
                else:
                    type_differences.append(f"{fname} extra column {c['name']} ({c['spark_type']})")

    # Unify minor numeric type differences if any without modifying raw files
    if type_differences:
        target_types = {}
        for df_item in dfs:
            for f in df_item.schema.fields:
                cur_t = f.dataType
                prev_t = target_types.get(f.name)
                if prev_t is None:
                    target_types[f.name] = cur_t
                elif prev_t != cur_t and isinstance(prev_t, NumericType) and isinstance(cur_t, NumericType):
                    if "double" in (prev_t.simpleString(), cur_t.simpleString()):
                        target_types[f.name] = "double"
                    elif "bigint" in (prev_t.simpleString(), cur_t.simpleString()):
                        target_types[f.name] = "bigint"
        aligned_dfs = [
            df_item.select([F.col(f.name).cast(target_types[f.name]).alias(f.name) for f in df_item.schema.fields])
            for df_item in dfs
        ]
    else:
        aligned_dfs = dfs

    union_df = aligned_dfs[0]
    for nxt in aligned_dfs[1:]:
        union_df = union_df.unionByName(nxt)

    schema_consistency = {
        "exact_identical": exact_identical,
        "case_differences": case_differences,
        "type_differences": type_differences,
        "per_file_schemas": per_file_schemas,
        "per_month_metrics": per_month_metrics,
    }
    return union_df, schema_consistency


def collect_sample_values(df: DataFrame) -> dict[str, list[str]]:
    """Collect up to 3 distinct real non-null sample values for every column."""
    sample_slice = df.limit(5000).collect()
    samples: dict[str, list[str]] = {}

    for col_name in df.columns:
        seen = []
        for row in sample_slice:
            val = row[col_name]
            if val is not None:
                s = format_sample_val(val)
                if s not in seen:
                    seen.append(s)
                if len(seen) == 3:
                    break
        if len(seen) < 3:
            extra_rows = (
                df.filter(F.col(col_name).isNotNull())
                .select(col_name)
                .distinct()
                .limit(5)
                .collect()
            )
            for r in extra_rows:
                s = format_sample_val(r[col_name])
                if s not in seen:
                    seen.append(s)
                if len(seen) == 3:
                    break
        samples[col_name] = seen
    return samples


def main() -> None:
    """Execute PySpark profiling on raw NYC Yellow Taxi Q1 2024 and lookup data."""
    t0 = time.perf_counter()
    spark = create_spark_session(
        "NYC_Taxi_Raw_Profiling", driver_memory="1536m", shuffle_partitions=8
    )

    try:
        df, schema_info = read_and_align_monthly_trips(spark)
        columns = df.columns

        duration_min_expr = (
            F.col("tpep_dropoff_datetime").cast("timestamp").cast("double")
            - F.col("tpep_pickup_datetime").cast("timestamp").cast("double")
        ) / 60.0

        agg_exprs = [F.count(F.lit(1)).alias("total_rows")]
        for col_name in columns:
            agg_exprs.append(
                F.sum(F.when(F.col(col_name).isNull(), 1).otherwise(0)).alias(
                    f"null__{col_name}"
                )
            )

        agg_exprs.extend(
            [
                F.min("tpep_pickup_datetime").alias("min_pickup_dt"),
                F.max("tpep_pickup_datetime").alias("max_pickup_dt"),
                F.min("tpep_dropoff_datetime").alias("min_dropoff_dt"),
                F.max("tpep_dropoff_datetime").alias("max_dropoff_dt"),
                F.sum(
                    F.when(
                        F.col("tpep_pickup_datetime") < F.lit("2024-01-01 00:00:00").cast("timestamp"),
                        1,
                    ).otherwise(0)
                ).alias("pickup_before_2024_q1"),
                F.sum(
                    F.when(
                        F.col("tpep_pickup_datetime") >= F.lit("2024-04-01 00:00:00").cast("timestamp"),
                        1,
                    ).otherwise(0)
                ).alias("pickup_after_2024_q1"),
                F.sum(F.when(F.col("fare_amount") <= 0, 1).otherwise(0)).alias("fare_amount_le_0"),
                F.sum(F.when(F.col("fare_amount") > 500, 1).otherwise(0)).alias("fare_amount_gt_500"),
                F.sum(F.when(F.col("total_amount") <= 0, 1).otherwise(0)).alias("total_amount_le_0"),
                F.sum(F.when(F.col("total_amount") > 600, 1).otherwise(0)).alias("total_amount_gt_600"),
                F.sum(F.when(F.col("trip_distance") <= 0, 1).otherwise(0)).alias("trip_distance_le_0"),
                F.sum(F.when(F.col("trip_distance") > 100, 1).otherwise(0)).alias("trip_distance_gt_100"),
                F.sum(F.when(F.col("passenger_count") == 0, 1).otherwise(0)).alias("passenger_count_eq_0"),
                F.sum(F.when(F.col("passenger_count") < 0, 1).otherwise(0)).alias("passenger_count_lt_0"),
                F.sum(F.when(F.col("passenger_count") > 6, 1).otherwise(0)).alias("passenger_count_gt_6"),
                F.sum(F.when(F.col("tip_amount") < 0, 1).otherwise(0)).alias("tip_amount_lt_0"),
                F.sum(
                    F.when(
                        F.col("tpep_dropoff_datetime") <= F.col("tpep_pickup_datetime"),
                        1,
                    ).otherwise(0)
                ).alias("dropoff_le_pickup"),
                F.sum(
                    F.when(
                        (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
                        & (duration_min_expr < 1.0),
                        1,
                    ).otherwise(0)
                ).alias("duration_lt_1min"),
                F.sum(F.when(duration_min_expr > 180.0, 1).otherwise(0)).alias("duration_gt_180min"),
                F.sum(
                    F.when(
                        F.col("RatecodeID").isNotNull()
                        & (~F.col("RatecodeID").isin([1, 2, 3, 4, 5, 6])),
                        1,
                    ).otherwise(0)
                ).alias("ratecode_invalid"),
            ]
        )

        print("Running single-pass PySpark aggregation across all Q1 2024 raw rows...")
        agg_row = df.agg(*agg_exprs).collect()[0].asDict()
        total_rows = int(agg_row["total_rows"])

        null_summary = {}
        for col_name in columns:
            n_null = int(agg_row[f"null__{col_name}"] or 0)
            null_summary[col_name] = {
                "null_count": n_null,
                "null_pct": round(n_null / total_rows * 100, 4) if total_rows else 0.0,
            }

        samples = collect_sample_values(df)

        spark_schema = [
            {
                "name": field.name,
                "spark_type": field.dataType.simpleString(),
                "nullable": bool(field.nullable),
                "null_count": null_summary[field.name]["null_count"],
                "null_pct": null_summary[field.name]["null_pct"],
                "sample_values": samples.get(field.name, []),
            }
            for field in df.schema.fields
        ]

        # Payment type distribution & cash tip rule proof
        payment_rows = (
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
        payment_distribution = [
            {
                "payment_type": int(r["payment_type"]) if r["payment_type"] is not None else None,
                "trip_count": int(r["trip_count"]),
                "pct": round(int(r["trip_count"]) / total_rows * 100, 4),
                "avg_tip": round(float(r["avg_tip"]), 4) if r["avg_tip"] is not None else 0.0,
                "zero_tip_count": int(r["zero_tip_count"] or 0),
                "positive_tip_count": int(r["positive_tip_count"] or 0),
            }
            for r in payment_rows
        ]

        # Profile taxi_zone_lookup.csv
        df_lookup = (
            spark.read.option("header", True)
            .option("inferSchema", True)
            .csv(str(LOOKUP_FILE))
        )
        lookup_count = df_lookup.count()
        lookup_samples = collect_sample_values(df_lookup)
        lookup_nulls = df_lookup.agg(
            *[
                F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(f"null__{c}")
                for c in df_lookup.columns
            ]
        ).collect()[0].asDict()
        lookup_boroughs = [
            {
                "Borough": r["Borough"],
                "zone_count": int(r["zone_count"]),
            }
            for r in df_lookup.groupBy("Borough")
            .agg(F.count(F.lit(1)).alias("zone_count"))
            .orderBy(F.desc("zone_count"))
            .collect()
        ]
        lookup_unknown_na = df_lookup.filter(
            F.col("Borough").isin(["Unknown", "N/A"])
            | F.col("Zone").isin(["Unknown", "N/A"])
            | F.col("service_zone").isin(["Unknown", "N/A"])
        ).count()

        lookup_profile = {
            "filename": LOOKUP_FILE.name,
            "size_bytes": int(LOOKUP_FILE.stat().st_size),
            "size_mb": round(LOOKUP_FILE.stat().st_size / 1_048_576, 4),
            "row_count": int(lookup_count),
            "num_columns": len(df_lookup.columns),
            "schema": [
                {
                    "name": f.name,
                    "spark_type": f.dataType.simpleString(),
                    "nullable": bool(f.nullable),
                    "null_count": int(lookup_nulls[f"null__{f.name}"] or 0),
                    "sample_values": lookup_samples.get(f.name, []),
                }
                for f in df_lookup.schema.fields
            ],
            "borough_counts": lookup_boroughs,
            "unknown_or_na_rows": int(lookup_unknown_na),
            "sample_rows": [r.asDict() for r in df_lookup.limit(5).collect()],
        }

        total_compressed_bytes = sum(m["compressed_bytes"] for m in schema_info["per_month_metrics"])
        total_uncompressed_bytes = sum(m["uncompressed_bytes"] for m in schema_info["per_month_metrics"])
        elapsed = round(time.perf_counter() - t0, 2)
        java_ver = spark.sparkContext._jvm.System.getProperty("java.version")

        payload = {
            "profiled_at_wib": datetime.now(WIB_TZ).isoformat(),
            "runtime": {
                "elapsed_sec": elapsed,
                "spark_version": spark.version,
                "python_version": platform.python_version(),
                "java_version": str(java_ver),
            },
            "volume_summary": {
                "total_trip_rows": total_rows,
                "total_compressed_bytes": int(total_compressed_bytes),
                "total_compressed_mb": round(total_compressed_bytes / 1_048_576, 2),
                "total_uncompressed_bytes": int(total_uncompressed_bytes),
                "total_uncompressed_mb": round(total_uncompressed_bytes / 1_048_576, 2),
                "compression_ratio": round(total_uncompressed_bytes / total_compressed_bytes, 2),
                "min_required_rows": 500000,
                "multiple_over_min_rows": round(total_rows / 500000, 2),
                "per_month": schema_info["per_month_metrics"],
            },
            "schema_consistency": {
                "exact_identical": schema_info["exact_identical"],
                "case_differences": schema_info["case_differences"],
                "type_differences": schema_info["type_differences"],
            },
            "yellow_taxi_schema": spark_schema,
            "temporal_bounds": {
                "min_pickup_datetime": format_sample_val(agg_row["min_pickup_dt"]),
                "max_pickup_datetime": format_sample_val(agg_row["max_pickup_dt"]),
                "min_dropoff_datetime": format_sample_val(agg_row["min_dropoff_dt"]),
                "max_dropoff_datetime": format_sample_val(agg_row["max_dropoff_dt"]),
                "pickup_before_2024_q1": int(agg_row["pickup_before_2024_q1"] or 0),
                "pickup_after_2024_q1": int(agg_row["pickup_after_2024_q1"] or 0),
                "total_pickup_outside_q1": int(
                    (agg_row["pickup_before_2024_q1"] or 0)
                    + (agg_row["pickup_after_2024_q1"] or 0)
                ),
            },
            "veracity_preliminary_counts": {
                "fare_amount_le_0": int(agg_row["fare_amount_le_0"] or 0),
                "fare_amount_gt_500": int(agg_row["fare_amount_gt_500"] or 0),
                "total_amount_le_0": int(agg_row["total_amount_le_0"] or 0),
                "total_amount_gt_600": int(agg_row["total_amount_gt_600"] or 0),
                "trip_distance_le_0": int(agg_row["trip_distance_le_0"] or 0),
                "trip_distance_gt_100": int(agg_row["trip_distance_gt_100"] or 0),
                "passenger_count_eq_0": int(agg_row["passenger_count_eq_0"] or 0),
                "passenger_count_lt_0": int(agg_row["passenger_count_lt_0"] or 0),
                "passenger_count_gt_6": int(agg_row["passenger_count_gt_6"] or 0),
                "tip_amount_lt_0": int(agg_row["tip_amount_lt_0"] or 0),
                "dropoff_le_pickup": int(agg_row["dropoff_le_pickup"] or 0),
                "duration_lt_1min": int(agg_row["duration_lt_1min"] or 0),
                "duration_gt_180min": int(agg_row["duration_gt_180min"] or 0),
                "ratecode_invalid": int(agg_row["ratecode_invalid"] or 0),
                "full_duplicate_audit_note": "Full-row deduplication requires shuffle and is executed in Stage 5 (clean_taxi_data.py).",
            },
            "payment_type_distribution": payment_distribution,
            "taxi_zone_lookup": lookup_profile,
        }

        PROFILE_OUT.parent.mkdir(parents=True, exist_ok=True)
        PROFILE_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print("\n=== RAW PROFILING SUMMARY ===")
        print(
            f"Total Rows: {total_rows:,} ({payload['volume_summary']['multiple_over_min_rows']}x min 500k) | "
            f"Compressed: {payload['volume_summary']['total_compressed_mb']} MB | "
            f"Uncompressed: {payload['volume_summary']['total_uncompressed_mb']} MB"
        )
        print(
            f"Pickup Range: {payload['temporal_bounds']['min_pickup_datetime']} .. "
            f"{payload['temporal_bounds']['max_pickup_datetime']} | "
            f"Outside Q1 2024: {payload['temporal_bounds']['total_pickup_outside_q1']:,}"
        )
        print(f"Elapsed: {elapsed}s | Saved to {PROFILE_OUT}")
    finally:
        spark.stop()
        cleanup_spark_tmp()


if __name__ == "__main__":
    main()
