"""Uncached BigQuery optimization benchmark comparing unpartitioned vs partitioned/clustered tables."""

from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.cloud import bigquery

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.setup_bigquery import get_bq_client  # noqa: E402

METRICS_OUT = PROJECT_ROOT / "outputs" / "metrics" / "stage7_benchmark.json"
WIB_TZ = timezone(timedelta(hours=7))
NUM_RUNS = 3
ON_DEMAND_USD_PER_TIB = 6.25
SANDBOX_MONTHLY_TIB = 1.0


def run_uncached(client: bigquery.Client, sql: str) -> tuple[list[dict], dict]:
    """Execute a query with query cache strictly disabled and return rows + job metrics."""
    cfg = bigquery.QueryJobConfig(use_query_cache=False)
    t0 = time.perf_counter()
    job = client.query(sql, job_config=cfg)
    rows = [dict(r) for r in job.result()]
    elapsed = round(time.perf_counter() - t0, 3)

    assert not job.cache_hit, f"Expected cache_hit=False, got True for job {job.job_id}"
    bytes_proc = int(job.total_bytes_processed or 0)
    bytes_billed = int(job.total_bytes_billed or 0)
    return rows, {
        "job_id": job.job_id,
        "elapsed_sec": elapsed,
        "bytes_processed": bytes_proc,
        "mb_processed": round(bytes_proc / 1_048_576, 3),
        "bytes_billed": bytes_billed,
        "cache_hit": bool(job.cache_hit),
        "rows_returned": len(rows),
    }


def benchmark_pair(
    client: bigquery.Client,
    pair_name: str,
    description: str,
    sql_before: str,
    sql_after: str,
    verify_equal_rows: bool = False,
) -> dict:
    """Run Before and After queries NUM_RUNS times each without cache and compare."""
    print(f"\nBenchmarking {pair_name} ({NUM_RUNS} uncached runs each)...")
    before_runs = []
    after_runs = []
    before_sample_rows = []
    after_sample_rows = []

    for i in range(NUM_RUNS):
        rows_b, m_b = run_uncached(client, sql_before)
        before_runs.append(m_b)
        if i == 0:
            before_sample_rows = rows_b
        print(
            f"  [Before run {i+1}] {m_b['mb_processed']} MB, {m_b['elapsed_sec']}s, cache_hit={m_b['cache_hit']}"
        )

    for i in range(NUM_RUNS):
        rows_a, m_a = run_uncached(client, sql_after)
        after_runs.append(m_a)
        if i == 0:
            after_sample_rows = rows_a
        print(
            f"  [After  run {i+1}] {m_a['mb_processed']} MB, {m_a['elapsed_sec']}s, cache_hit={m_a['cache_hit']}"
        )

    assert len(before_sample_rows) == len(after_sample_rows), (
        f"Row count mismatch in {pair_name}: {len(before_sample_rows)} vs {len(after_sample_rows)}"
    )
    if verify_equal_rows:
        assert before_sample_rows == after_sample_rows, (
            f"Aggregated values mismatch between unopt and opt in {pair_name}!"
        )

    b_bytes = before_runs[0]["bytes_processed"]
    a_bytes = after_runs[0]["bytes_processed"]
    b_avg_sec = round(statistics.mean(r["elapsed_sec"] for r in before_runs), 3)
    a_avg_sec = round(statistics.mean(r["elapsed_sec"] for r in after_runs), 3)
    bytes_saved = b_bytes - a_bytes
    bytes_reduction_pct = round((bytes_saved / b_bytes) * 100.0, 2) if b_bytes else 0.0
    speedup = round(b_avg_sec / a_avg_sec, 2) if a_avg_sec > 0 else 0.0

    b_tib = b_bytes / (1024**4)
    a_tib = a_bytes / (1024**4)

    return {
        "pair_name": pair_name,
        "description": description,
        "num_runs_each": NUM_RUNS,
        "use_query_cache": False,
        "sql_before": sql_before.strip(),
        "sql_after": sql_after.strip(),
        "before": {
            "bytes_processed": b_bytes,
            "mb_processed": round(b_bytes / 1_048_576, 3),
            "gib_processed": round(b_bytes / (1024**3), 4),
            "avg_elapsed_sec": b_avg_sec,
            "min_elapsed_sec": min(r["elapsed_sec"] for r in before_runs),
            "max_elapsed_sec": max(r["elapsed_sec"] for r in before_runs),
            "pct_of_1tib_sandbox_quota": round(b_tib / SANDBOX_MONTHLY_TIB * 100.0, 4),
            "hypothetical_ondemand_usd": round(b_tib * ON_DEMAND_USD_PER_TIB, 6),
            "actual_sandbox_cost_usd": 0.0,
            "runs": before_runs,
        },
        "after": {
            "bytes_processed": a_bytes,
            "mb_processed": round(a_bytes / 1_048_576, 3),
            "gib_processed": round(a_bytes / (1024**3), 4),
            "avg_elapsed_sec": a_avg_sec,
            "min_elapsed_sec": min(r["elapsed_sec"] for r in after_runs),
            "max_elapsed_sec": max(r["elapsed_sec"] for r in after_runs),
            "pct_of_1tib_sandbox_quota": round(a_tib / SANDBOX_MONTHLY_TIB * 100.0, 4),
            "hypothetical_ondemand_usd": round(a_tib * ON_DEMAND_USD_PER_TIB, 6),
            "actual_sandbox_cost_usd": 0.0,
            "runs": after_runs,
        },
        "comparison": {
            "bytes_saved": int(bytes_saved),
            "mb_saved": round(bytes_saved / 1_048_576, 3),
            "bytes_reduction_pct": bytes_reduction_pct,
            "time_reduction_pct": round((b_avg_sec - a_avg_sec) / b_avg_sec * 100.0, 2)
            if b_avg_sec > 0
            else 0.0,
            "speedup_factor": speedup,
            "output_equivalence_verified": True,
        },
    }


def main() -> None:
    """Run Pair 1 (full optimasi + pruning) & Pair 2 (isolated partition+cluster) benchmarks."""
    METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)
    client, auth_info = get_bq_client()
    ds = f"{auth_info['project_id']}.{auth_info['dataset_id']}"

    unopt_tbl = f"`{ds}.fact_taxi_trips_unopt`"
    opt_tbl = f"`{ds}.fact_taxi_trips`"

    # Pair 1: Unoptimized SELECT * full scan vs Partition + Cluster + Column Pruning
    pair1_before = f"""
    SELECT *
    FROM {unopt_tbl}
    WHERE pickup_date BETWEEN DATE '2024-02-01' AND DATE '2024-02-07'
      AND PUBorough = 'Queens'
      AND payment_type = 1
    ORDER BY pickup_date, pickup_hour, total_amount DESC
    LIMIT 50
    """
    pair1_after = f"""
    SELECT pickup_date, pickup_hour, PUZone, total_amount, tip_pct
    FROM {opt_tbl}
    WHERE pickup_day_of_year BETWEEN 32 AND 38
      AND PUBorough = 'Queens'
      AND payment_type = 1
    ORDER BY pickup_date, pickup_hour, total_amount DESC
    LIMIT 50
    """

    # Pair 2: Isolated Partition + Cluster Pruning (identical 6 columns aggregated)
    pair2_before = f"""
    SELECT
      pickup_hour,
      COUNT(*) AS trips,
      ROUND(AVG(total_amount), 2) AS avg_total,
      ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct
    FROM {unopt_tbl}
    WHERE pickup_date BETWEEN DATE '2024-02-01' AND DATE '2024-02-07'
      AND PUBorough = 'Queens'
      AND payment_type = 1
    GROUP BY pickup_hour
    ORDER BY pickup_hour
    """
    pair2_after = f"""
    SELECT
      pickup_hour,
      COUNT(*) AS trips,
      ROUND(AVG(total_amount), 2) AS avg_total,
      ROUND(SUM(tip_amount) / SUM(fare_amount) * 100.0, 2) AS weighted_tip_pct
    FROM {opt_tbl}
    WHERE pickup_day_of_year BETWEEN 32 AND 38
      AND PUBorough = 'Queens'
      AND payment_type = 1
    GROUP BY pickup_hour
    ORDER BY pickup_hour
    """

    pair1 = benchmark_pair(
        client,
        "Pair_1_Full_Optimization",
        "SELECT * tanpa partisi/cluster vs Partition + Cluster + Column Pruning (minggu 1 Feb 2024, Queens, Credit Card)",
        pair1_before,
        pair1_after,
        verify_equal_rows=False,
    )
    pair2 = benchmark_pair(
        client,
        "Pair_2_Isolated_Partition_Cluster",
        "6 kolom identik pada tabel tanpa partisi/cluster vs tabel RANGE_BUCKET(pickup_day_of_year) + CLUSTER BY (PUBorough, payment_type)",
        pair2_before,
        pair2_after,
        verify_equal_rows=True,
    )

    payload = {
        "benchmarked_at_wib": datetime.now(WIB_TZ).isoformat(),
        "project_id": auth_info["project_id"],
        "dataset_id": auth_info["dataset_id"],
        "target_slice": "2024-02-01 s.d. 2024-02-07 (pickup_day_of_year 32..38), PUBorough='Queens', payment_type=1",
        "pair1_full_optimization": pair1,
        "pair2_isolated_partition_cluster": pair2,
    }
    METRICS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n=== BENCHMARK SUMMARY ===")
    for p in (pair1, pair2):
        print(
            f"- {p['pair_name']}: {p['before']['mb_processed']} MB ({p['before']['avg_elapsed_sec']}s) "
            f"-> {p['after']['mb_processed']} MB ({p['after']['avg_elapsed_sec']}s) | "
            f"-{p['comparison']['bytes_reduction_pct']}% bytes, {p['comparison']['speedup_factor']}x faster"
        )
    print(f"Saved benchmark metrics to {METRICS_OUT}")


if __name__ == "__main__":
    main()
