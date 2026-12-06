"""Bangun berkas metadata dashboard/data/metadata.json dan ringkasan statistik Stage 7."""

from __future__ import annotations

import csv
import json
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    analyses_path = root / "outputs" / "metrics" / "stage7_analyses.json"
    bench_path = root / "outputs" / "metrics" / "stage7_benchmark.json"
    ml_path = root / "outputs" / "metrics" / "stage7_ml_metrics.json"
    clean_path = root / "outputs" / "metrics" / "stage5_cleaning_report.json"
    filt_path = root / "outputs" / "metrics" / "stage3_filtering.json"
    bq_path = root / "outputs" / "metrics" / "stage4_bq_storage.json"

    analyses = json.loads(analyses_path.read_text(encoding="utf-8"))
    bench = json.loads(bench_path.read_text(encoding="utf-8"))
    ml = json.loads(ml_path.read_text(encoding="utf-8"))
    clean = json.loads(clean_path.read_text(encoding="utf-8"))
    filt = json.loads(filt_path.read_text(encoding="utf-8"))
    bq = json.loads(bq_path.read_text(encoding="utf-8"))

    dash_dir = root / "dashboard" / "data"
    cube_files = sorted(p for p in dash_dir.glob("*.parquet"))
    cubes_info = [
        {"file": p.name, "size_bytes": p.stat().st_size, "size_kb": round(p.stat().st_size / 1024, 2)}
        for p in cube_files
    ]
    total_cube_bytes = sum(c["size_bytes"] for c in cubes_info)

    metadata = {
        "generated_at_wib": analyses["executed_at_wib"],
        "project": {
            "title": "NYC Yellow Taxi Q1 2024 Big Data Analytics",
            "author": "Muhammad Arief Pratama",
            "nim": "09021182328020",
            "class": "Teknik Informatika L1",
            "bq_project": "acefile-481917",
            "bq_dataset": "nyc_taxi_dw",
        },
        "pipeline_counts": {
            "raw_rows": filt["totals"]["rows_before"],
            "filtered_q1_rows": filt["totals"]["rows_after"],
            "clean_rows": clean["after"]["row_count"],
            "retention_pct": clean["after"]["retention_pct_from_filtered"],
            "bq_total_gib": round(bq["total_bytes"] / (1024**3), 4),
        },
        "overall_kpis": analyses["overall_kpis"],
        "sample_sizes": analyses["sample_sizes"],
        "a5_airport_overall": analyses["analyses"]["A5"]["airport_vs_non_airport_overall"],
        "a6_correlations": analyses["analyses"]["A6"]["correlations"],
        "benchmark_summary": {
            "pair1": bench["pair1_full_optimization"]["comparison"],
            "pair2": bench["pair2_isolated_partition_cluster"]["comparison"],
        },
        "ml_summary": {
            "sample_rows": ml["sampling_and_split"]["sample_rows"],
            "sample_fraction": ml["sampling_and_split"]["sample_fraction"],
            "train_rows": ml["sampling_and_split"]["train_rows"],
            "test_rows": ml["sampling_and_split"]["test_rows"],
            "models": ml["models"],
            "gbt_vs_lr": ml["gbt_vs_lr_improvement"],
            "feature_importances": ml["feature_importances"],
        },
        "dashboard_cubes": {
            "files": cubes_info,
            "total_bytes": total_cube_bytes,
            "total_mb": round(total_cube_bytes / (1024**2), 4),
            "under_10mb_limit": total_cube_bytes < 10 * 1024 * 1024,
        },
    }

    meta_out = dash_dir / "metadata.json"
    meta_out.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Cetak ringkasan terobservasi untuk keperluan laporan Bab 7
    print("WROTE:", meta_out)
    print("DASHBOARD_CUBES_TOTAL_MB:", metadata["dashboard_cubes"]["total_mb"])
    print("OVERALL_KPIS:", json.dumps(metadata["overall_kpis"]))
    print("A5_AIRPORT_OVERALL:", json.dumps(metadata["a5_airport_overall"]))
    print("A6_CORRELATIONS:", json.dumps(metadata["a6_correlations"]))

    # A5 by hour summary
    with (root / "outputs" / "tables" / "A5_by_hour.csv").open(encoding="utf-8") as f:
        a5h = list(csv.DictReader(f))
    for cat in ("Bandara", "Non-Bandara"):
        sub = [r for r in a5h if r["route_category"] == cat]
        hi = max(sub, key=lambda r: float(r["weighted_tip_pct"]))
        lo = min(sub, key=lambda r: float(r["weighted_tip_pct"]))
        print(
            f"A5_HOUR_{cat}: max=hour {hi['pickup_hour']} ({hi['weighted_tip_pct']}% weighted, med {hi['median_tip_pct']}%), "
            f"min=hour {lo['pickup_hour']} ({lo['weighted_tip_pct']}% weighted, zero_tip {lo['zero_tip_rate_pct']}%)"
        )

    # A8 daily MA7 summary
    with (root / "outputs" / "tables" / "A8_daily_ma7.csv").open(encoding="utf-8") as f:
        a8d = list(csv.DictReader(f))
    lo_d = min(a8d, key=lambda r: int(r["daily_trips"]))
    hi_d = max(a8d, key=lambda r: int(r["daily_trips"]))
    jan_avg = sum(int(r["daily_trips"]) for r in a8d if r["pickup_date"].startswith("2024-01")) / sum(
        1 for r in a8d if r["pickup_date"].startswith("2024-01")
    )
    feb_avg = sum(int(r["daily_trips"]) for r in a8d if r["pickup_date"].startswith("2024-02")) / sum(
        1 for r in a8d if r["pickup_date"].startswith("2024-02")
    )
    mar_avg = sum(int(r["daily_trips"]) for r in a8d if r["pickup_date"].startswith("2024-03")) / sum(
        1 for r in a8d if r["pickup_date"].startswith("2024-03")
    )
    holidays = [r for r in a8d if r["is_us_federal_holiday"] in ("True", "true", "1")]
    ma7_max = max(a8d[6:], key=lambda r: float(r["ma7_trips"]))
    ma7_min = min(a8d[6:], key=lambda r: float(r["ma7_trips"]))
    print(f"A8_DAILY_DAYS: {len(a8d)}, min={lo_d['pickup_date']} ({lo_d['daily_trips']} trips, ${lo_d['daily_revenue_usd']}), max={hi_d['pickup_date']} ({hi_d['daily_trips']} trips, ${hi_d['daily_revenue_usd']})")
    print(f"A8_MONTHLY_AVG_TRIPS: Jan={jan_avg:.1f}, Feb={feb_avg:.1f}, Mar={mar_avg:.1f}, Jan->Mar pct={(mar_avg/jan_avg - 1)*100:.2f}%")
    print(f"A8_MA7: min={ma7_min['pickup_date']} ({ma7_min['ma7_trips']}), max={ma7_max['pickup_date']} ({ma7_max['ma7_trips']})")
    for h in holidays:
        print(f"A8_HOLIDAY: {h['pickup_date']} ({h['day_name']}) trips={h['daily_trips']} rev=${h['daily_revenue_usd']}")


if __name__ == "__main__":
    main()
