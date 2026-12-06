"""Generate Stage 5 data cleaning funnel and independent violation summary figure."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
REPORT_PATH = PROJECT_ROOT / "outputs" / "metrics" / "stage5_cleaning_report.json"
OUT_FIG = PROJECT_ROOT / "outputs" / "figures" / "stage5_cleaning_funnel.png"


def _fmt_int_id(val: int) -> str:
    return f"{val:,}".replace(",", ".")


def _fmt_pct_id(val: float, dec: int = 2) -> str:
    return f"{val:.{dec}f}".replace(".", ",") + "%"


def main() -> None:
    """Plot left: sequential cleaning retention; right: top independent issues."""
    data = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    raw_rows = data["before_raw"]["row_count"]
    flt_rows = data["before_filtered"]["row_count"]
    seq = data["sequential_totals"]
    after_rows = data["after"]["row_count"]
    indep = data["independent_violations"]
    rows_imputed = data["before_filtered"]["rows_with_any_null"]

    r2_rows = seq["input_filtered"] - seq["removed_r2_duplicates"]
    r3_rows = r2_rows - seq["removed_r3_numeric_total"]
    r4_rows = r3_rows - seq["removed_r4_temporal_total"]
    r5_rows = after_rows

    OUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(15.5, 6.8), dpi=300, gridspec_kw={"width_ratios": [1.05, 1.15]}
    )
    fig.patch.set_facecolor("#F8FAFC")

    # Left panel: Sequential volume progression
    stages = [
        "Data Mentah\n(Raw Q1 2024)",
        "Filter Awal\n(Cakupan Q1)",
        "Rule 2:\nDeduplikasi",
        "Rule 3:\nValid. Numerik",
        "Rule 4:\nKonsist. Temporal",
        "Rule 5 & 6:\nData Bersih",
    ]
    counts = [raw_rows, flt_rows, r2_rows, r3_rows, r4_rows, r5_rows]
    bar_colors = ["#334155", "#475569", "#2563EB", "#0D9488", "#0F766E", "#F7B500"]

    ax1.set_facecolor("#FFFFFF")
    y_pos = np.arange(len(stages))
    bars = ax1.barh(y_pos, [c / 1e6 for c in counts], color=bar_colors, height=0.62, edgecolor="#0F172A", linewidth=0.5)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 11.9)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(stages, fontsize=9.2, fontweight="bold", color="#0F172A")
    ax1.set_xlabel("Volume Perjalanan (Juta Baris)", fontsize=9.5, fontweight="bold", color="#334155")
    ax1.set_title(
        "A. Alur Retensi Volume Pembersihan Sekuensial",
        fontsize=11.5,
        fontweight="bold",
        color="#0F172A",
        pad=12,
    )
    ax1.grid(axis="x", linestyle="--", alpha=0.45, color="#CBD5E1")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    for idx, (bar, cnt) in enumerate(zip(bars, counts)):
        pct = cnt / raw_rows * 100
        delta_txt = ""
        if idx > 0:
            diff = cnt - counts[idx - 1]
            delta_txt = f" (-{_fmt_int_id(abs(diff))})" if diff < 0 else " (0)"
        label = f"{_fmt_int_id(cnt)} ({_fmt_pct_id(pct)}){delta_txt}"
        ax1.text(
            bar.get_width() + 0.14,
            bar.get_y() + bar.get_height() / 2,
            label,
            va="center",
            ha="left",
            fontsize=8.2,
            fontweight="bold" if idx in (0, len(counts) - 1) else "normal",
            color="#0F172A",
        )

    # Right panel: Top independent anomalies (imputation vs removal clearly separated)
    issue_items = [
        ("NULL 5 Kolom (Diimputasi / Ditandai)", rows_imputed, "imputasi"),
        ("Jarak Tempuh <= 0 mil (Dihapus)", indep["trip_distance_le_0"], "hapus"),
        ("Tarif Dasar <= $0 (Dihapus)", indep["fare_amount_le_0"], "hapus"),
        ("Total Tagihan <= $0 (Dihapus)", indep["total_amount_le_0"], "hapus"),
        ("Durasi < 1 Menit (Dihapus)", indep["duration_lt_1min"], "hapus"),
        ("Penumpang = 0 (Dihapus)", indep["passenger_count_eq_0"], "hapus"),
        ("Biaya Tambahan Negatif (Dihapus)", indep["component_surcharge_lt_0"], "hapus"),
        ("Kecepatan > 80 mph (Dihapus)", indep["avg_speed_gt_80mph"], "hapus"),
        ("Durasi > 180 Menit (Dihapus)", indep["duration_gt_180min"], "hapus"),
        ("Dropoff <= Pickup (Dihapus)", indep["dropoff_le_pickup"], "hapus"),
    ]
    issue_items.sort(key=lambda x: x[1], reverse=True)

    labels_r = [it[0] for it in issue_items]
    vals_r = [it[1] for it in issue_items]
    colors_r = ["#2563EB" if it[2] == "imputasi" else "#E11D48" for it in issue_items]

    ax2.set_facecolor("#FFFFFF")
    y_r = np.arange(len(issue_items))
    bars_r = ax2.barh(y_r, [v / 1000.0 for v in vals_r], color=colors_r, height=0.64, edgecolor="#0F172A", linewidth=0.4)
    ax2.invert_yaxis()
    max_k = max(vals_r) / 1000.0
    ax2.set_xlim(0, max_k * 1.36)
    ax2.set_yticks(y_r)
    ax2.set_yticklabels(labels_r, fontsize=8.8, color="#0F172A")
    ax2.set_xlabel("Jumlah Baris Terdampak (Ribu Baris)", fontsize=9.5, fontweight="bold", color="#334155")
    ax2.set_title(
        "B. Temuan Masalah Kualitas Independen (Sebelum Cleaning)",
        fontsize=11.5,
        fontweight="bold",
        color="#0F172A",
        pad=12,
    )
    ax2.grid(axis="x", linestyle="--", alpha=0.45, color="#CBD5E1")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    for bar, val in zip(bars_r, vals_r):
        pct = val / flt_rows * 100
        ax2.text(
            bar.get_width() + max_k * 0.018,
            bar.get_y() + bar.get_height() / 2,
            f"{_fmt_int_id(val)} ({_fmt_pct_id(pct)})",
            va="center",
            ha="left",
            fontsize=8.2,
            color="#0F172A",
            fontweight="bold" if val == rows_imputed else "normal",
        )

    from matplotlib.patches import Patch

    legend_handles = [
        Patch(facecolor="#2563EB", edgecolor="#0F172A", label="Diimputasi / Ditandai (0 baris dibuang)"),
        Patch(facecolor="#E11D48", edgecolor="#0F172A", label="Dihapus pada Validasi Kualitas (dapat saling tumpang tindih)"),
    ]
    ax2.legend(handles=legend_handles, loc="lower right", fontsize=8.0, frameon=True, facecolor="#F8FAFC")

    fig.suptitle(
        "Ringkasan Validasi & Pembersihan Data PySpark — NYC Yellow Taxi Q1 2024",
        fontsize=14,
        fontweight="bold",
        color="#0F172A",
        y=0.97,
    )
    plt.tight_layout(rect=[0, 0.01, 1, 0.93])
    fig.savefig(OUT_FIG, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved cleaning funnel figure to {OUT_FIG}")


if __name__ == "__main__":
    main()
