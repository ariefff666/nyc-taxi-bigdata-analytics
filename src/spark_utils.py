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
        .config("spark.ui.enabled", "false")
        .config("spark.hadoop.fs.file.impl.disable.cache", "true")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def cleanup_spark_tmp() -> None:
    """Safely remove temporary Spark shuffle/scratch files inside .spark_tmp."""
    if SPARK_TMP_DIR.exists():
        shutil.rmtree(SPARK_TMP_DIR, ignore_errors=True)
