"""Shared PySpark configuration and lifecycle utilities for NYC Taxi analytics."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_TMP_DIR = PROJECT_ROOT / ".spark_tmp"
DEFAULT_JDK_21_HOME = Path(r"C:\Program Files\Java\jdk-21")


def configure_java_and_python_env() -> str:
    """Configure JAVA_HOME, PATH, and PySpark Python executables deterministically."""
    current_java_home = os.environ.get("JAVA_HOME", "").strip()
    java_home_path = Path(current_java_home) if current_java_home else None

    if not (java_home_path and (java_home_path / "bin" / "java.exe").is_file()):
        if (DEFAULT_JDK_21_HOME / "bin" / "java.exe").is_file():
            os.environ["JAVA_HOME"] = str(DEFAULT_JDK_21_HOME)
            java_home_path = DEFAULT_JDK_21_HOME

    if java_home_path and (java_home_path / "bin").is_dir():
        java_bin = str(java_home_path / "bin")
        current_path = os.environ.get("PATH", "")
        if java_bin.lower() not in current_path.lower():
            os.environ["PATH"] = f"{java_bin}{os.pathsep}{current_path}"

    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    return os.environ.get("JAVA_HOME", "")


def create_spark_session(
    app_name: str,
    driver_memory: str = "2g",
    shuffle_partitions: int = 16,
):
    """Create a local PySpark session tuned for Windows and UTC timestamp stability."""
    configure_java_and_python_env()
    SPARK_TMP_DIR.mkdir(parents=True, exist_ok=True)

    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.appName(app_name)
        .master("local[2]")
        .config("spark.driver.memory", driver_memory)
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.local.dir", str(SPARK_TMP_DIR))
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.inferTimestampNTZ.enabled", "true")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.sql.execution.arrow.maxRecordsPerBatch", "50000")
        .config("spark.ui.enabled", "false")
        .config("spark.hadoop.fs.file.impl.disable.cache", "true")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def has_winutils() -> bool:
    """Return True on POSIX or when HADOOP_HOME/bin/winutils.exe exists on Windows."""
    if os.name != "nt":
        return True
    hh = os.environ.get("HADOOP_HOME", "").strip()
    return bool(hh and (Path(hh) / "bin" / "winutils.exe").is_file())


def read_parquet_safe(spark, path: str | Path):
    """Read Parquet file or directory safely on Windows even when hadoop.dll is absent."""
    p = Path(path)
    if p.is_file() or has_winutils():
        return spark.read.parquet(str(p))

    part_files = sorted(
        f for f in p.rglob("*.parquet") if not f.name.startswith(".")
    )
    if not part_files:
        raise FileNotFoundError(f"No .parquet files found under {p}")

    has_subdirs = any(f.parent != p for f in part_files)
    reader = spark.read
    if has_subdirs:
        reader = reader.option("basePath", str(p))
    return reader.parquet(*[str(f) for f in part_files])


def write_parquet_safe(
    df,
    out_dir: str | Path,
    compression: str = "snappy",
    max_rows_per_file: int = 1_500_000,
) -> dict:
    """Write Spark DataFrame to Parquet, streaming worker-side via mapInArrow if winutils is absent."""
    out_path = Path(out_dir)
    shutil.rmtree(out_path, ignore_errors=True)

    if has_winutils():
        (
            df.write.mode("overwrite")
            .option("compression", compression)
            .parquet(str(out_path))
        )
        return {
            "writer": "spark_hadoop_native",
            "compression": compression,
            "part_files": len(list(out_path.glob("*.parquet"))),
        }

    import pyarrow as pa
    import pyarrow.parquet as pq
    from pyspark.sql.pandas.types import to_arrow_schema

    out_path.mkdir(parents=True, exist_ok=True)
    out_dir_str = str(out_path)
    codec = str(compression)
    row_cap = int(max_rows_per_file)

    def _write_partition(iterator):
        import os
        import uuid

        writer = None
        tmp_path = None
        rows_in_file = 0
        emitted: list[tuple[str, int]] = []

        def _close_and_commit() -> None:
            nonlocal writer, tmp_path, rows_in_file
            if writer is not None:
                writer.close()
                writer = None
            if tmp_path is not None:
                final_name = f"raw-{uuid.uuid4().hex}.parquet"
                os.replace(tmp_path, os.path.join(out_dir_str, final_name))
                emitted.append((final_name, int(rows_in_file)))
                tmp_path = None
                rows_in_file = 0

        try:
            for batch in iterator:
                if batch.num_rows == 0:
                    continue
                if writer is not None and rows_in_file >= row_cap:
                    _close_and_commit()
                if writer is None:
                    tmp_path = os.path.join(out_dir_str, f".tmp-{uuid.uuid4().hex}.parquet")
                    writer = pq.ParquetWriter(
                        tmp_path,
                        batch.schema,
                        compression=codec,
                        use_dictionary=True,
                    )
                writer.write_batch(batch)
                rows_in_file += batch.num_rows

            if writer is not None:
                _close_and_commit()
        except Exception:
            if writer is not None:
                writer.close()
                writer = None
            if tmp_path is not None and os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

        if emitted:
            yield pa.RecordBatch.from_pydict(
                {
                    "file_name": [item[0] for item in emitted],
                    "row_count": [item[1] for item in emitted],
                },
                schema=pa.schema(
                    [("file_name", pa.string()), ("row_count", pa.int64())]
                ),
            )

    meta_rows = df.mapInArrow(
        _write_partition, "file_name string, row_count long"
    ).collect()
    meta_rows_sorted = sorted(meta_rows, key=lambda r: r["file_name"])

    for idx, row in enumerate(meta_rows_sorted):
        src_file = out_path / row["file_name"]
        dst_file = out_path / f"part-{idx:05d}.parquet"
        os.replace(src_file, dst_file)

    total_rows = sum(int(row["row_count"]) for row in meta_rows_sorted)

    if not meta_rows_sorted:
        empty_path = out_path / "part-00000.parquet"
        arrow_schema = to_arrow_schema(df.schema)
        with pq.ParquetWriter(
            empty_path,
            arrow_schema,
            compression=codec,
            use_dictionary=True,
        ):
            pass

    return {
        "writer": "pyspark_mapInArrow_pyarrow",
        "compression": codec,
        "part_files": max(len(meta_rows_sorted), 1),
        "rows_streamed": int(total_rows),
    }


def cleanup_spark_tmp() -> None:
    """Safely remove temporary Spark shuffle/scratch files inside .spark_tmp."""
    if SPARK_TMP_DIR.exists():
        shutil.rmtree(SPARK_TMP_DIR, ignore_errors=True)
