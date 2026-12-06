"""Reproducible dataset downloader and acquisition logger for NYC TLC Q1 2024."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
LOG_PATH = PROJECT_ROOT / "outputs" / "metrics" / "stage3_acquisition_log.json"
WIB_TZ = timezone(timedelta(hours=7))

DATASET_SPECS = [
    {
        "filename": "yellow_tripdata_2024-01.parquet",
        "month": "2024-01",
        "kind": "parquet",
        "url": "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet",
    },
    {
        "filename": "yellow_tripdata_2024-02.parquet",
        "month": "2024-02",
        "kind": "parquet",
        "url": "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-02.parquet",
    },
    {
        "filename": "yellow_tripdata_2024-03.parquet",
        "month": "2024-03",
        "kind": "parquet",
        "url": "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-03.parquet",
    },
    {
        "filename": "taxi_zone_lookup.csv",
        "month": "reference",
        "kind": "csv",
        "url": "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv",
    },
]


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest using streaming chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, target_path: Path, force: bool = False) -> dict:
    """Download a single URL atomically in 1 MiB chunks unless already present."""
    if target_path.exists() and target_path.stat().st_size > 0 and not force:
        mtime_utc = datetime.fromtimestamp(target_path.stat().st_mtime, tz=timezone.utc)
        return {
            "status": "skipped_existing",
            "http_status": None,
            "downloaded_at_utc": mtime_utc.isoformat(),
            "downloaded_at_wib": mtime_utc.astimezone(WIB_TZ).isoformat(),
            "download_duration_sec": 0.0,
        }

    tmp_path = target_path.with_suffix(target_path.suffix + ".part")
    if tmp_path.exists():
        tmp_path.unlink()

    start_ts = time.perf_counter()
    headers = {"User-Agent": "nyc-taxi-bigdata-analytics/1.0"}
    with requests.get(url, stream=True, timeout=180, headers=headers) as resp:
        resp.raise_for_status()
        http_status = resp.status_code
        with tmp_path.open("wb") as out_fh:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    out_fh.write(chunk)

    os.replace(tmp_path, target_path)
    elapsed = round(time.perf_counter() - start_ts, 3)
    now_utc = datetime.now(timezone.utc)
    return {
        "status": "downloaded",
        "http_status": http_status,
        "downloaded_at_utc": now_utc.isoformat(),
        "downloaded_at_wib": now_utc.astimezone(WIB_TZ).isoformat(),
        "download_duration_sec": elapsed,
    }


def inspect_parquet_footer(file_path: Path) -> dict:
    """Read Parquet footer metadata without loading row data into memory."""
    pf = pq.ParquetFile(file_path)
    meta = pf.metadata
    uncompressed_bytes = sum(
        meta.row_group(i).total_byte_size for i in range(meta.num_row_groups)
    )
    codecs = sorted(
        {
            meta.row_group(i).column(j).compression
            for i in range(meta.num_row_groups)
            for j in range(meta.num_columns)
        }
    )
    columns = [
        {"name": field.name, "arrow_type": str(field.type)}
        for field in pf.schema_arrow
    ]
    return {
        "num_rows": int(meta.num_rows),
        "num_row_groups": int(meta.num_row_groups),
        "num_columns": int(meta.num_columns),
        "uncompressed_bytes": int(uncompressed_bytes),
        "uncompressed_mb": round(uncompressed_bytes / 1_048_576, 2),
        "compression_codecs": codecs,
        "columns": columns,
    }


def inspect_csv_file(file_path: Path) -> dict:
    """Count data rows and extract header columns from a CSV file."""
    with file_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        row_count = sum(1 for _ in reader)
    return {
        "num_rows": int(row_count),
        "num_columns": len(header),
        "columns": [{"name": col, "csv_header_index": idx} for idx, col in enumerate(header)],
    }


def main(force: bool = False) -> None:
    """Download all NYC TLC Q1 2024 raw files and write acquisition log JSON."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    file_records = []
    total_trip_rows = 0
    total_parquet_size_bytes = 0
    total_parquet_uncompressed_bytes = 0
    total_all_files_size_bytes = 0
    lookup_rows = 0

    for spec in DATASET_SPECS:
        target = RAW_DIR / spec["filename"]
        print(f"Processing {spec['filename']}...")
        dl_info = download_file(spec["url"], target, force=force)
        size_bytes = target.stat().st_size
        size_mb = round(size_bytes / 1_048_576, 2)
        sha256 = compute_sha256(target)

        record = {
            "filename": spec["filename"],
            "month": spec["month"],
            "kind": spec["kind"],
            "url": spec["url"],
            "local_path": str(target.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            **dl_info,
            "size_bytes": int(size_bytes),
            "size_mb": size_mb,
            "sha256": sha256,
        }

        if spec["kind"] == "parquet":
            footer = inspect_parquet_footer(target)
            record.update(footer)
            total_trip_rows += footer["num_rows"]
            total_parquet_size_bytes += size_bytes
            total_parquet_uncompressed_bytes += footer["uncompressed_bytes"]
        else:
            csv_meta = inspect_csv_file(target)
            record.update(csv_meta)
            lookup_rows = csv_meta["num_rows"]

        total_all_files_size_bytes += size_bytes
        file_records.append(record)

    now_utc = datetime.now(timezone.utc)
    compression_ratio = (
        round(total_parquet_uncompressed_bytes / total_parquet_size_bytes, 2)
        if total_parquet_size_bytes > 0
        else 0.0
    )

    payload = {
        "generated_at_utc": now_utc.isoformat(),
        "generated_at_wib": now_utc.astimezone(WIB_TZ).isoformat(),
        "raw_directory": "data/raw",
        "files": file_records,
        "totals": {
            "total_files": len(file_records),
            "total_trip_rows": int(total_trip_rows),
            "total_parquet_size_bytes": int(total_parquet_size_bytes),
            "total_parquet_size_mb": round(total_parquet_size_bytes / 1_048_576, 2),
            "total_parquet_uncompressed_bytes": int(total_parquet_uncompressed_bytes),
            "total_parquet_uncompressed_mb": round(total_parquet_uncompressed_bytes / 1_048_576, 2),
            "compression_ratio": compression_ratio,
            "total_all_files_size_bytes": int(total_all_files_size_bytes),
            "total_all_files_size_mb": round(total_all_files_size_bytes / 1_048_576, 2),
            "lookup_rows": int(lookup_rows),
        },
    }

    LOG_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n=== ACQUISITION SUMMARY ===")
    for rec in file_records:
        print(
            f"- {rec['filename']}: status={rec['status']}, http={rec['http_status']}, "
            f"rows={rec['num_rows']:,}, size={rec['size_mb']} MB, sha256={rec['sha256'][:12]}..."
        )
    print(
        f"TOTAL TRIP ROWS: {total_trip_rows:,} | "
        f"PARQUET SIZE: {payload['totals']['total_parquet_size_mb']} MB | "
        f"UNCOMPRESSED: {payload['totals']['total_parquet_uncompressed_mb']} MB "
        f"({compression_ratio}x)"
    )
    print(f"Saved acquisition log to {LOG_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download NYC TLC Q1 2024 dataset.")
    parser.add_argument("--force", action="store_true", help="Re-download existing files.")
    args = parser.parse_args()
    main(force=args.force)
