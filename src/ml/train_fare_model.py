"""PySpark MLlib regression pipeline predicting NYC Yellow Taxi total_amount (Stage 7.4)."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor, LinearRegression
from pyspark.sql import functions as F

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.spark_utils import cleanup_spark_tmp, create_spark_session  # noqa: E402

CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
LOOKUP_CSV = PROJECT_ROOT / "data" / "raw" / "taxi_zone_lookup.csv"
METRICS_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage7_ml_metrics.json"
SAMPLE_PREDS_OUT = PROJECT_ROOT / "outputs" / "tables" / "ml_predictions_sample.csv"
WIB_TZ = timezone(timedelta(hours=7))

SAMPLE_FRACTION = 0.06
SEED = 42


def main() -> None:
    """Train and evaluate LinearRegression vs GBTRegressor on non-leakage pre-trip features."""
    t_total = time.perf_counter()
    METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE_PREDS_OUT.parent.mkdir(parents=True, exist_ok=True)

    spark = create_spark_session(
        "NYC_Taxi_ML_Fare_Prediction", driver_memory="1536m", shuffle_partitions=16
    )

    try:
        clean_files = sorted(
            str(f) for f in CLEAN_DIR.rglob("*.parquet") if not f.name.startswith(".")
        )
        df_clean = spark.read.parquet(*clean_files)
        df_lookup = (
            spark.read.option("header", True)
            .option("inferSchema", True)
            .csv(str(LOOKUP_CSV))
            .select(
                F.col("LocationID").cast("bigint").alias("LocationID"),
                F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("PUBorough"),
            )
        )

        # Attach PUBorough via broadcast join and engineer 7 strictly NON-LEAKAGE features
        # Note: is_airport_trip uses ONLY route LocationIDs (1, 132, 138) so Airport_fee/RatecodeID never leak.
        duration_min = (
            F.col("tpep_dropoff_datetime").cast("timestamp").cast("double")
            - F.col("tpep_pickup_datetime").cast("timestamp").cast("double")
        ) / 60.0

        df_feat = (
            df_clean.join(
                F.broadcast(df_lookup),
                df_clean["PULocationID"] == df_lookup["LocationID"],
                how="left",
            )
            .select(
                F.col("trip_distance").cast("double").alias("trip_distance"),
                duration_min.cast("double").alias("trip_duration_min"),
                F.hour("tpep_pickup_datetime").cast("double").alias("pickup_hour"),
                F.when(F.dayofweek("tpep_pickup_datetime").isin(1, 7), 1.0)
                .otherwise(0.0)
                .cast("double")
                .alias("is_weekend"),
                F.when(
                    F.col("PULocationID").isin(1, 132, 138)
                    | F.col("DOLocationID").isin(1, 132, 138),
                    1.0,
                )
                .otherwise(0.0)
                .cast("double")
                .alias("is_airport_trip"),
                F.coalesce(F.col("PUBorough"), F.lit("Unknown")).alias("PUBorough"),
                F.col("passenger_count").cast("double").alias("passenger_count"),
                F.col("total_amount").cast("double").alias("total_amount"),
            )
        )

        print("Computing full-population baseline stats (9,075,541 rows)...")
        pop_stats = df_feat.agg(
            F.count(F.lit(1)).alias("n"),
            F.mean("total_amount").alias("total_mean"),
            F.stddev("total_amount").alias("total_std"),
            F.mean("trip_distance").alias("dist_mean"),
            F.stddev("trip_distance").alias("dist_std"),
        ).collect()[0]

        df_sample = df_feat.sample(withReplacement=False, fraction=SAMPLE_FRACTION, seed=SEED)
        sample_stats = df_sample.agg(
            F.count(F.lit(1)).alias("n"),
            F.mean("total_amount").alias("total_mean"),
            F.stddev("total_amount").alias("total_std"),
            F.mean("trip_distance").alias("dist_mean"),
            F.stddev("trip_distance").alias("dist_std"),
        ).collect()[0]

        n_pop = int(pop_stats["n"])
        n_sample = int(sample_stats["n"])
        print(
            f"Population n={n_pop:,} (mean total=${pop_stats['total_mean']:.2f}) | "
            f"6% Sample n={n_sample:,} (mean total=${sample_stats['total_mean']:.2f})"
        )

        train_df, test_df = df_sample.randomSplit([0.8, 0.2], seed=SEED)
        # Materialize compact train/test counts once
        n_train = train_df.count()
        n_test = test_df.count()
        print(f"Train/Test split (80/20): train={n_train:,}, test={n_test:,}")

        numeric_features = [
            "trip_distance",
            "trip_duration_min",
            "pickup_hour",
            "is_weekend",
            "is_airport_trip",
            "passenger_count",
        ]

        # Pipeline 1: Baseline LinearRegression (StringIndexer + OneHotEncoder)
        indexer_lr = StringIndexer(
            inputCol="PUBorough", outputCol="PUBorough_idx", handleInvalid="keep"
        )
        ohe_lr = OneHotEncoder(
            inputCols=["PUBorough_idx"], outputCols=["PUBorough_vec"], dropLast=True
        )
        assembler_lr = VectorAssembler(
            inputCols=numeric_features + ["PUBorough_vec"],
            outputCol="features",
        )
        lr = LinearRegression(
            featuresCol="features",
            labelCol="total_amount",
            predictionCol="pred_lr",
            maxIter=50,
            regParam=0.01,
        )
        pipe_lr = Pipeline(stages=[indexer_lr, ohe_lr, assembler_lr, lr])

        t0 = time.perf_counter()
        model_lr = pipe_lr.fit(train_df)
        lr_train_sec = round(time.perf_counter() - t0, 2)
        pred_lr_df = model_lr.transform(test_df)

        # Pipeline 2: GBTRegressor (StringIndexer directly as categorical index; 8 boroughs < maxBins=32)
        indexer_gbt = StringIndexer(
            inputCol="PUBorough", outputCol="PUBorough_idx", handleInvalid="keep"
        )
        gbt_feature_names = numeric_features + ["PUBorough_idx"]
        assembler_gbt = VectorAssembler(
            inputCols=gbt_feature_names,
            outputCol="features_gbt",
        )
        gbt = GBTRegressor(
            featuresCol="features_gbt",
            labelCol="total_amount",
            predictionCol="pred_gbt",
            maxIter=25,
            maxDepth=6,
            stepSize=0.1,
            maxBins=32,
            seed=SEED,
        )
        pipe_gbt = Pipeline(stages=[indexer_gbt, assembler_gbt, gbt])

        t1 = time.perf_counter()
        model_gbt = pipe_gbt.fit(train_df)
        gbt_train_sec = round(time.perf_counter() - t1, 2)
        pred_both_df = model_gbt.transform(pred_lr_df.drop("PUBorough_idx"))

        eval_rmse_lr = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_lr", metricName="rmse"
        )
        eval_mae_lr = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_lr", metricName="mae"
        )
        eval_r2_lr = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_lr", metricName="r2"
        )

        eval_rmse_gbt = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_gbt", metricName="rmse"
        )
        eval_mae_gbt = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_gbt", metricName="mae"
        )
        eval_r2_gbt = RegressionEvaluator(
            labelCol="total_amount", predictionCol="pred_gbt", metricName="r2"
        )

        rmse_lr = round(float(eval_rmse_lr.evaluate(pred_both_df)), 4)
        mae_lr = round(float(eval_mae_lr.evaluate(pred_both_df)), 4)
        r2_lr = round(float(eval_r2_lr.evaluate(pred_both_df)), 4)

        rmse_gbt = round(float(eval_rmse_gbt.evaluate(pred_both_df)), 4)
        mae_gbt = round(float(eval_mae_gbt.evaluate(pred_both_df)), 4)
        r2_gbt = round(float(eval_r2_gbt.evaluate(pred_both_df)), 4)

        rmse_imp_pct = round((rmse_lr - rmse_gbt) / rmse_lr * 100.0, 2)
        mae_imp_pct = round((mae_lr - mae_gbt) / mae_lr * 100.0, 2)

        # Extract GBTRegressor normalized feature importances
        gbt_stage = model_gbt.stages[-1]
        raw_imp = [float(x) for x in gbt_stage.featureImportances.toArray()]
        pretty_names = [
            "trip_distance",
            "trip_duration_min",
            "pickup_hour",
            "is_weekend",
            "is_airport_trip",
            "passenger_count",
            "PUBorough",
        ]
        imp_total = sum(raw_imp) or 1.0
        feature_importances = sorted(
            [
                {
                    "feature": fname,
                    "importance": round(val / imp_total, 4),
                    "importance_pct": round(val / imp_total * 100.0, 2),
                }
                for fname, val in zip(pretty_names, raw_imp)
            ],
            key=lambda x: x["importance"],
            reverse=True,
        )

        # Save 500 sample predictions for dashboard/inspection
        sample_preds_pd = (
            pred_both_df.select(
                F.round("total_amount", 2).alias("actual_total"),
                F.round("pred_lr", 2).alias("pred_lr"),
                F.round("pred_gbt", 2).alias("pred_gbt"),
                F.round("trip_distance", 2).alias("trip_distance"),
                F.round("trip_duration_min", 2).alias("trip_duration_min"),
                F.col("is_airport_trip").cast("int").alias("is_airport_trip"),
                "PUBorough",
            )
            .limit(500)
            .toPandas()
        )
        sample_preds_pd.to_csv(SAMPLE_PREDS_OUT, index=False)

        elapsed_total = round(time.perf_counter() - t_total, 2)
        payload = {
            "trained_at_wib": datetime.now(WIB_TZ).isoformat(),
            "elapsed_total_sec": elapsed_total,
            "target_column": "total_amount",
            "non_leakage_features": [
                "trip_distance",
                "trip_duration_min",
                "pickup_hour",
                "is_weekend",
                "is_airport_trip (route LocationID 1/132/138 only)",
                "PUBorough",
                "passenger_count",
            ],
            "sampling_and_split": {
                "population_rows": n_pop,
                "sample_fraction": SAMPLE_FRACTION,
                "seed": SEED,
                "sample_rows": n_sample,
                "train_rows": n_train,
                "test_rows": n_test,
                "population_total_amount_mean": round(float(pop_stats["total_mean"]), 4),
                "population_total_amount_std": round(float(pop_stats["total_std"]), 4),
                "sample_total_amount_mean": round(float(sample_stats["total_mean"]), 4),
                "sample_total_amount_std": round(float(sample_stats["total_std"]), 4),
                "population_distance_mean": round(float(pop_stats["dist_mean"]), 4),
                "sample_distance_mean": round(float(sample_stats["dist_mean"]), 4),
            },
            "models": {
                "LinearRegression": {
                    "rmse_usd": rmse_lr,
                    "mae_usd": mae_lr,
                    "r2": r2_lr,
                    "train_sec": lr_train_sec,
                    "params": {"maxIter": 50, "regParam": 0.01},
                },
                "GBTRegressor": {
                    "rmse_usd": rmse_gbt,
                    "mae_usd": mae_gbt,
                    "r2": r2_gbt,
                    "train_sec": gbt_train_sec,
                    "params": {"maxIter": 25, "maxDepth": 6, "stepSize": 0.1, "maxBins": 32},
                },
            },
            "gbt_vs_lr_improvement": {
                "rmse_reduction_pct": rmse_imp_pct,
                "mae_reduction_pct": mae_imp_pct,
                "r2_gain": round(r2_gbt - r2_lr, 4),
            },
            "feature_importances": feature_importances,
            "sample_predictions_csv": str(SAMPLE_PREDS_OUT.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        }

        METRICS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print("\n=== ML MODELING COMPLETE ===")
        print(f"LinearRegression -> RMSE=${rmse_lr:.2f}, MAE=${mae_lr:.2f}, R2={r2_lr:.4f} ({lr_train_sec}s)")
        print(f"GBTRegressor     -> RMSE=${rmse_gbt:.2f}, MAE=${mae_gbt:.2f}, R2={r2_gbt:.4f} ({gbt_train_sec}s)")
        print(f"GBT improvement  -> RMSE -{rmse_imp_pct}%, MAE -{mae_imp_pct}%")
        print(f"Saved ML metrics to {METRICS_OUT}")
    finally:
        spark.stop()
        cleanup_spark_tmp()


if __name__ == "__main__":
    main()
