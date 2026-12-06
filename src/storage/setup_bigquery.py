"""BigQuery Sandbox setup, GCS-free Parquet/CSV uploaders, and storage audit helpers."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq
from dotenv import load_dotenv
from google.auth.exceptions import DefaultCredentialsError
from google.cloud import bigquery
from google.oauth2 import service_account

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATA_DIR = PROJECT_ROOT / "data"
METRICS_DIR = PROJECT_ROOT / "outputs" / "metrics"
LOCAL_STORAGE_REPORT = METRICS_DIR / "stage4_local_storage.json"
BQ_STORAGE_REPORT = METRICS_DIR / "stage4_bq_storage.json"
DEFAULT_LOOKUP_CSV = DATA_DIR / "raw" / "taxi_zone_lookup.csv"
WIB_TZ = timezone(timedelta(hours=7))


def get_bq_config() -> dict:
    """Load BigQuery Sandbox settings from .env and environment variables."""
    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        load_dotenv(env_file, override=False)

    project_id = os.environ.get("GCP_PROJECT_ID", "acefile-481917").strip() or "acefile-481917"
    dataset_id = os.environ.get("BQ_DATASET_ID", "nyc_taxi_dw").strip() or "nyc_taxi_dw"
    location = os.environ.get("BQ_LOCATION", "US").strip() or "US"
    raw_cred = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()

    cred_path: Path | None = None
    if raw_cred:
        candidate = Path(raw_cred)
        cred_path = candidate if candidate.is_absolute() else (PROJECT_ROOT / candidate)
    elif (PROJECT_ROOT / "gcp-key.json").is_file():
        cred_path = PROJECT_ROOT / "gcp-key.json"

    return {
        "project_id": project_id,
        "dataset_id": dataset_id,
        "location": location,
        "credentials_path": cred_path,
        "env_file_present": env_file.is_file(),
    }


def get_bq_client() -> tuple[bigquery.Client, dict]:
    """Authenticate to BigQuery Sandbox via Service Account JSON key or local ADC."""
    cfg = get_bq_config()
    cred_path: Path | None = cfg["credentials_path"]

    if cred_path is not None:
        if not cred_path.is_file():
            raise RuntimeError(
                f"File kredensial tidak ditemukan di '{cred_path}'. "
                "Simpan kunci JSON Service Account dari Google Cloud Console sebagai "
                f"'{PROJECT_ROOT / 'gcp-key.json'}' atau atur GOOGLE_APPLICATION_CREDENTIALS di .env."
            )
        creds = service_account.Credentials.from_service_account_file(str(cred_path))
        client = bigquery.Client(
            project=cfg["project_id"],
            credentials=creds,
            location=cfg["location"],
        )
        return client, {
            **cfg,
            "auth_mode": "service_account_json",
            "credentials_path": str(cred_path),
            "service_account_email": getattr(creds, "service_account_email", None),
        }

    try:
        client = bigquery.Client(project=cfg["project_id"], location=cfg["location"])
        # Trigger lightweight validation call to ensure credentials actually exist
        _ = client.project
        list(client.list_datasets(max_results=1))
        return client, {
            **cfg,
            "auth_mode": "application_default_credentials",
            "credentials_path": None,
        }
    except DefaultCredentialsError as exc:
        raise RuntimeError(
            "Autentikasi Google Cloud BigQuery belum tersedia.\n"
            "Langkah cepat (100% gratis tanpa kartu kredit):\n"
            f"1. Buka https://console.cloud.google.com/iam-admin/serviceaccounts/create?project={cfg['project_id']}\n"
            "2. Buat Service Account 'nyc-taxi-pipeline' dengan role BigQuery Data Editor & BigQuery Job User.\n"
            "3. Buka tab Keys -> Add key -> Create new key -> JSON.\n"
            f"4. Simpan file JSON tersebut sebagai '{PROJECT_ROOT / 'gcp-key.json'}'."
        ) from exc


def ensure_dataset(
    client: bigquery.Client,
    project_id: str,
    dataset_id: str,
    location: str = "US",
) -> bigquery.Dataset:
    """Create the isolated BigQuery dataset if it does not already exist."""
    dataset_ref = bigquery.Dataset(f"{project_id}.{dataset_id}")
    dataset_ref.location = location
    dataset_ref.description = (
        "NYC Yellow Taxi Q1 2024 analytics data warehouse (Big Data Case Project)"
    )
    return client.create_dataset(dataset_ref, exists_ok=True)


def upload_taxi_zone_lookup(
    client: bigquery.Client,
    full_table_id: str,
    csv_path: Path = DEFAULT_LOOKUP_CSV,
) -> dict:
    """Upload taxi_zone_lookup.csv directly into BigQuery without GCS staging."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Lookup CSV tidak ditemukan: {csv_path}")

    schema = [
        bigquery.SchemaField("LocationID", "INT64"),
        bigquery.SchemaField("Borough", "STRING"),
        bigquery.SchemaField("Zone", "STRING"),
        bigquery.SchemaField("service_zone", "STRING"),
    ]
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,
        schema=schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    with csv_path.open("rb") as fh:
        load_job = client.load_table_from_file(fh, full_table_id, job_config=job_config)
    load_job.result()

    table = client.get_table(full_table_id)
    return {
        "table_id": full_table_id,
        "num_rows": int(table.num_rows or 0),
        "num_bytes": int(table.num_bytes or 0),
        "job_id": load_job.job_id,
    }


def load_parquet_dir_to_bigquery(
    client: bigquery.Client,
    parquet_dir: str | Path,
    full_table_id: str,
    schema: list[bigquery.SchemaField] | None = None,
    replace_first: bool = True,
) -> dict:
    """Stream local Parquet part files directly to BigQuery Sandbox (zero GCS needed)."""
    pdir = Path(parquet_dir)
    part_files = sorted(
        f for f in pdir.rglob("*.parquet") if not f.name.startswith(".")
    )
    if not part_files:
        raise FileNotFoundError(f"Tidak ada berkas .parquet di {pdir}")

    job_ids: list[str] = []
    for idx, part_file in enumerate(part_files):
        disposition = (
            bigquery.WriteDisposition.WRITE_TRUNCATE
            if (idx == 0 and replace_first)
            else bigquery.WriteDisposition.WRITE_APPEND
        )
        print(
            f"  Uploading [{idx + 1}/{len(part_files)}] {part_file.relative_to(PROJECT_ROOT)} "
            f"({round(part_file.stat().st_size / 1_048_576, 2)} MB, {disposition})..."
        )
        job_config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET,
            write_disposition=disposition,
        )
        if schema is not None:
            job_config.schema = schema
        with part_file.open("rb") as fh:
            job = client.load_table_from_file(fh, full_table_id, job_config=job_config)
        job.result()
        job_ids.append(job.job_id)

    table = client.get_table(full_table_id)
    return {
        "table_id": full_table_id,
        "files_uploaded": len(part_files),
        "num_rows": int(table.num_rows or 0),
        "num_bytes": int(table.num_bytes or 0),
        "size_mb": round((table.num_bytes or 0) / 1_048_576, 2),
        "job_ids": job_ids,
    }


def _count_csv_rows(csv_path: Path) -> int:
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        next(reader, None)
        return sum(1 for _ in reader)


def audit_local_storage() -> dict:
    """Inspect all four local data layers (raw, filtered, clean, analytics) and save JSON."""
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    layer_names = ["raw", "filtered", "clean", "analytics"]
    layers: dict[str, dict] = {}

    for layer in layer_names:
        layer_dir = DATA_DIR / layer
        parquet_files = sorted(
            f for f in layer_dir.rglob("*.parquet") if not f.name.startswith(".")
        ) if layer_dir.exists() else []
        csv_files = sorted(
            f for f in layer_dir.rglob("*.csv") if not f.name.startswith(".")
        ) if layer_dir.exists() else []

        parquet_bytes = sum(f.stat().st_size for f in parquet_files)
        csv_bytes = sum(f.stat().st_size for f in csv_files)
        total_bytes = parquet_bytes + csv_bytes

        parquet_rows = 0
        for pf_path in parquet_files:
            parquet_rows += int(pq.ParquetFile(pf_path).metadata.num_rows)

        csv_rows = sum(_count_csv_rows(c) for c in csv_files)

        file_details = [
            {
                "path": str(f.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "kind": "parquet",
                "size_bytes": int(f.stat().st_size),
                "size_mb": round(f.stat().st_size / 1_048_576, 2),
                "rows": int(pq.ParquetFile(f).metadata.num_rows),
            }
            for f in parquet_files
        ] + [
            {
                "path": str(f.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "kind": "csv",
                "size_bytes": int(f.stat().st_size),
                "size_mb": round(f.stat().st_size / 1_048_576, 4),
                "rows": _count_csv_rows(f),
            }
            for f in csv_files
        ]

        layers[layer] = {
            "directory": f"data/{layer}",
            "status": "populated" if file_details else "empty_pending",
            "parquet_file_count": len(parquet_files),
            "csv_file_count": len(csv_files),
            "parquet_rows": int(parquet_rows),
            "csv_rows": int(csv_rows),
            "parquet_bytes": int(parquet_bytes),
            "parquet_mb": round(parquet_bytes / 1_048_576, 2),
            "csv_bytes": int(csv_bytes),
            "total_bytes": int(total_bytes),
            "total_mb": round(total_bytes / 1_048_576, 2),
            "files": file_details,
        }

    payload = {
        "audited_at_wib": datetime.now(WIB_TZ).isoformat(),
        "layers": layers,
        "total_local_data_bytes": sum(v["total_bytes"] for v in layers.values()),
        "total_local_data_mb": round(
            sum(v["total_bytes"] for v in layers.values()) / 1_048_576, 2
        ),
    }
    LOCAL_STORAGE_REPORT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def export_bigquery_storage_report(
    client: bigquery.Client,
    project_id: str,
    dataset_id: str,
) -> dict:
    """Inspect all tables in the target BigQuery dataset and save metrics JSON."""
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    dataset_ref = f"{project_id}.{dataset_id}"
    tables_summary = []

    for tbl_item in client.list_tables(dataset_ref):
        tbl = client.get_table(tbl_item.reference)
        tp = tbl.time_partitioning
        rp = tbl.range_partitioning
        tables_summary.append(
            {
                "table_id": f"{tbl.project}.{tbl.dataset_id}.{tbl.table_id}",
                "table_name": tbl.table_id,
                "table_type": tbl.table_type,
                "num_rows": int(tbl.num_rows or 0),
                "num_bytes": int(tbl.num_bytes or 0),
                "size_mb": round((tbl.num_bytes or 0) / 1_048_576, 4),
                "num_columns": len(tbl.schema),
                "time_partitioning": (
                    {"type": tp.type_, "field": tp.field} if tp else None
                ),
                "range_partitioning": (
                    {
                        "field": rp.field,
                        "start": rp.range_.start,
                        "end": rp.range_.end,
                        "interval": rp.range_.interval,
                    }
                    if rp
                    else None
                ),
                "clustering_fields": list(tbl.clustering_fields or []),
                "created_utc": tbl.created.isoformat() if tbl.created else None,
                "expires_utc": tbl.expires.isoformat() if tbl.expires else None,
            }
        )

    payload = {
        "inspected_at_wib": datetime.now(WIB_TZ).isoformat(),
        "project_id": project_id,
        "dataset_id": dataset_id,
        "table_count": len(tables_summary),
        "total_rows": sum(t["num_rows"] for t in tables_summary),
        "total_bytes": sum(t["num_bytes"] for t in tables_summary),
        "total_mb": round(sum(t["num_bytes"] for t in tables_summary) / 1_048_576, 4),
        "tables": tables_summary,
    }
    BQ_STORAGE_REPORT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Setup and inspect Google BigQuery Sandbox and local multi-layer storage."
    )
    parser.add_argument(
        "--audit-local-only",
        action="store_true",
        help="Audit local data/{raw,filtered,clean,analytics} without connecting to GCP.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Verify BigQuery auth and list existing datasets/tables without modifying anything.",
    )
    parser.add_argument(
        "--upload-lookup",
        action="store_true",
        help="Ensure dataset exists, upload taxi_zone_lookup, and export BigQuery report.",
    )
    parser.add_argument(
        "--upload-clean",
        action="store_true",
        help="Upload data/clean/ Parquet chunks directly to BigQuery yellow_taxi_clean and verify count.",
    )
    args = parser.parse_args()

    local_report = audit_local_storage()
    print("=== LOCAL STORAGE AUDIT ===")
    for name, info in local_report["layers"].items():
        print(
            f"- data/{name}: status={info['status']}, "
            f"parquet_rows={info['parquet_rows']:,}, csv_rows={info['csv_rows']:,}, "
            f"total_mb={info['total_mb']}"
        )
    print(f"Saved local audit to {LOCAL_STORAGE_REPORT}")

    if args.audit_local_only:
        return

    client, auth_info = get_bq_client()
    project_id = auth_info["project_id"]
    dataset_id = auth_info["dataset_id"]
    location = auth_info["location"]
    print(f"\nAuthenticated to BigQuery project='{project_id}' via {auth_info['auth_mode']}.")

    if args.check_only:
        datasets = [d.dataset_id for d in client.list_datasets(project=project_id)]
        print(f"Existing datasets in '{project_id}': {datasets}")
        if dataset_id in datasets:
            bq_report = export_bigquery_storage_report(client, project_id, dataset_id)
            print(
                f"Dataset '{dataset_id}' tables: {bq_report['table_count']}, "
                f"total_rows={bq_report['total_rows']:,}"
            )
        return

    ensure_dataset(client, project_id, dataset_id, location=location)
    print(f"Dataset '{project_id}.{dataset_id}' ready (location={location}).")

    if args.upload_clean:
        clean_dir = DATA_DIR / "clean"
        clean_table_id = f"{project_id}.{dataset_id}.yellow_taxi_clean"
        clean_schema = [
            bigquery.SchemaField("VendorID", "INT64"),
            bigquery.SchemaField("tpep_pickup_datetime", "DATETIME"),
            bigquery.SchemaField("tpep_dropoff_datetime", "DATETIME"),
            bigquery.SchemaField("passenger_count", "INT64"),
            bigquery.SchemaField("trip_distance", "FLOAT64"),
            bigquery.SchemaField("RatecodeID", "INT64"),
            bigquery.SchemaField("store_and_fwd_flag", "STRING"),
            bigquery.SchemaField("PULocationID", "INT64"),
            bigquery.SchemaField("DOLocationID", "INT64"),
            bigquery.SchemaField("payment_type", "INT64"),
            bigquery.SchemaField("fare_amount", "FLOAT64"),
            bigquery.SchemaField("extra", "FLOAT64"),
            bigquery.SchemaField("mta_tax", "FLOAT64"),
            bigquery.SchemaField("tip_amount", "FLOAT64"),
            bigquery.SchemaField("tolls_amount", "FLOAT64"),
            bigquery.SchemaField("improvement_surcharge", "FLOAT64"),
            bigquery.SchemaField("total_amount", "FLOAT64"),
            bigquery.SchemaField("congestion_surcharge", "FLOAT64"),
            bigquery.SchemaField("Airport_fee", "FLOAT64"),
            bigquery.SchemaField("pickup_month", "STRING"),
        ]
        print(f"\nUploading clean Parquet chunks to {clean_table_id} (zero GCS)...")
        clean_res = load_parquet_dir_to_bigquery(
            client, clean_dir, clean_table_id, schema=clean_schema, replace_first=True
        )
        q_row = list(
            client.query(
                f"SELECT COUNT(*) AS cnt, COUNT(DISTINCT pickup_month) AS months "
                f"FROM `{clean_table_id}`"
            ).result()
        )[0]
        bq_cnt = int(q_row["cnt"])
        bq_months = int(q_row["months"])

        stage5_report = METRICS_DIR / "stage5_cleaning_report.json"
        if stage5_report.is_file():
            expected_cnt = json.loads(stage5_report.read_text(encoding="utf-8"))["after"]["row_count"]
            assert bq_cnt == expected_cnt, (
                f"BigQuery yellow_taxi_clean count ({bq_cnt}) != Stage 5 local count ({expected_cnt})"
            )
        print(
            f"Uploaded yellow_taxi_clean -> {clean_res['table_id']}: "
            f"{bq_cnt:,} rows across {bq_months} months, {clean_res['size_mb']} MB logical"
        )
    else:
        lookup_table_id = f"{project_id}.{dataset_id}.taxi_zone_lookup"
        upload_res = upload_taxi_zone_lookup(client, lookup_table_id, DEFAULT_LOOKUP_CSV)
        verify_cnt = list(
            client.query(f"SELECT COUNT(*) AS cnt FROM `{lookup_table_id}`").result()
        )[0]["cnt"]
        print(
            f"Uploaded taxi_zone_lookup -> {upload_res['table_id']}: "
            f"{upload_res['num_rows']} rows (verified COUNT(*)={verify_cnt})"
        )

    bq_report = export_bigquery_storage_report(client, project_id, dataset_id)
    print(f"Saved BigQuery storage report to {BQ_STORAGE_REPORT}")


if __name__ == "__main__":
    main()
