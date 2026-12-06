"""Generate 3 publication-grade (300 DPI) summary figures for Bab 7."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
METRICS_DIR = PROJECT_ROOT / "outputs" / "metrics"
FIGURES_DIR = PROJECT_ROOT / "outputs" / "figures"

NAVY = "#0F172A"
GOLD = "#F7B500"
BLUE = "#2563EB"
TEAL = "#0D9488"
ROSE = "#E11D48"
SLATE = "#64748B"
BG = "#F8FAFC"


def _fmt_int_id(val: float | int) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


def plot_mobility_overview() -> None:
    """Create 2x2 figure covering A1 (Hourly), A2 (Weekday/Weekend), A3 (Top 10 Zones), A4 (Payment)."""
    a1 = pd.read_csv(TABLES_DIR / "A1.csv")
    a2 = pd.read_csv(TABLES_DIR / "A2.csv")
    a3 = pd.read_csv(TABLES_DIR / "A3.csv")
    a4 = pd.read_csv(TABLES_DIR / "A4.csv")

    fig, axes = plt.subplots(2, 2, figsize=(16, 10.5), dpi=300)
    fig.patch.set_facecolor(BG)

    # A1: Hourly volume & revenue
    ax1 = axes[0, 0]
    ax1.set_facecolor("#FFFFFF")
    bars = ax1.bar(a1["pickup_hour"], a1["trip_count"] / 1e3, color=BLUE, alpha=0.85, label="Volume (Ribu Trip)")
    ax1.set_title("A1. Distribusi Volume & Pendapatan per Jam Operasional", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xlabel("Jam Penjemputan (00–23)", fontsize=9.5, fontweight="bold", color="#334155")
    ax1.set_ylabel("Volume Perjalanan (Ribu Trip)", fontsize=9.5, fontweight="bold", color=BLUE)
    ax1.set_xticks(range(0, 24, 2))
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.spines["top"].set_visible(False)

    ax1_r = ax1.twinx()
    ax1_r.plot(a1["pickup_hour"], a1["total_revenue_usd"] / 1e6, color=ROSE, marker="o", markersize=4, linewidth=2.2, label="Pendapatan ($ Juta)")
    ax1_r.set_ylabel("Total Pendapatan (Juta USD)", fontsize=9.5, fontweight="bold", color=ROSE)
    ax1_r.spines["top"].set_visible(False)

    peak_row = a1.loc[a1["trip_count"].idxmax()]
    ax1.set_ylim(0, max(a1["trip_count"] / 1e3) * 1.15)
    ax1.annotate(
        f"Puncak: Jam {int(peak_row['pickup_hour']):02d}\n({_fmt_int_id(peak_row['trip_count'])} trip)",
        xy=(peak_row["pickup_hour"], peak_row["trip_count"] / 1e3),
        xytext=(peak_row["pickup_hour"] - 8.5, peak_row["trip_count"] / 1e3 * 1.01),
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1.2},
        fontsize=8.3,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.25", "fc": "#FEF3C7", "ec": GOLD},
    )

    # A2: Weekday vs Weekend normalized per day
    ax2 = axes[0, 1]
    ax2.set_facecolor("#FFFFFF")
    x2 = np.arange(len(a2))
    w2 = 0.36
    b_trips = ax2.bar(x2 - w2 / 2, a2["avg_trips_per_day"] / 1e3, width=w2, color=TEAL, label="Rata-Rata Trip / Hari (Ribu)")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(
        [f"{r['day_type']}\n({int(r['num_days'])} hari)" for _, r in a2.iterrows()],
        fontsize=9.5,
        fontweight="bold",
        color=NAVY,
    )
    ax2.set_ylabel("Rata-Rata Trip per Hari (Ribu)", fontsize=9.5, fontweight="bold", color=TEAL)
    ax2.set_ylim(0, max(a2["avg_trips_per_day"] / 1e3) * 1.25)
    ax2.set_title("A2. Perbandingan Aktivitas Harian: Hari Kerja vs Akhir Pekan", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.spines["top"].set_visible(False)

    ax2_r = ax2.twinx()
    b_rev = ax2_r.bar(x2 + w2 / 2, a2["avg_revenue_per_day_usd"] / 1e6, width=w2, color=GOLD, edgecolor=NAVY, linewidth=0.5, label="Pendapatan / Hari ($ Juta)")
    ax2_r.set_ylabel("Rata-Rata Pendapatan / Hari (Juta USD)", fontsize=9.5, fontweight="bold", color="#B45309")
    ax2_r.set_ylim(0, max(a2["avg_revenue_per_day_usd"] / 1e6) * 1.25)
    ax2_r.spines["top"].set_visible(False)

    for b, row in zip(b_trips, a2.itertuples()):
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.8, f"{_fmt_int_id(row.avg_trips_per_day)}\n({row.avg_duration_min:.1f} mnt)", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=NAVY)
    for b, row in zip(b_rev, a2.itertuples()):
        ax2_r.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.05, f"${row.avg_revenue_per_day_usd/1e6:.2f}M", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#92400E")

    # A3: Top 10 Pickup Zones
    ax3 = axes[1, 0]
    ax3.set_facecolor("#FFFFFF")
    a3_s = a3.sort_values("trip_count", ascending=True)
    colors_z = [GOLD if b == "Queens" else BLUE for b in a3_s["PUBorough"]]
    labels_z = [f"{r['PUZone']} ({r['PUBorough']})" for _, r in a3_s.iterrows()]
    bars3 = ax3.barh(labels_z, a3_s["trip_count"] / 1e3, color=colors_z, height=0.65, edgecolor=NAVY, linewidth=0.4)
    ax3.set_xlim(0, max(a3_s["trip_count"] / 1e3) * 1.28)
    ax3.set_title("A3. Top 10 Zona Penjemputan Teramai (NYC TLC Zones)", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax3.set_xlabel("Volume Penjemputan (Ribu Trip)", fontsize=9.5, fontweight="bold", color="#334155")
    ax3.tick_params(axis="y", labelsize=8.6)
    ax3.grid(axis="x", linestyle="--", alpha=0.4)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    for bar, r in zip(bars3, a3_s.itertuples()):
        ax3.text(bar.get_width() + 6, bar.get_y() + bar.get_height() / 2, f"{_fmt_int_id(r.trip_count)} ({r.pct_trips:.2f}%)", va="center", ha="left", fontsize=8.1, color=NAVY)

    # A4: Payment Type Volume vs Revenue Share
    ax4 = axes[1, 1]
    ax4.set_facecolor("#FFFFFF")
    a4_s = a4.sort_values("trip_count", ascending=True)
    y4 = np.arange(len(a4_s))
    h4 = 0.36
    b4_v = ax4.barh(y4 + h4 / 2, a4_s["pct_trips"], height=h4, color=NAVY, label="Pangsa Volume (%)")
    b4_r = ax4.barh(y4 - h4 / 2, a4_s["pct_revenue"], height=h4, color=TEAL, label="Pangsa Pendapatan (%)")
    ax4.set_yticks(y4)
    ax4.set_yticklabels(a4_s["payment_label"], fontsize=9.0, fontweight="bold", color=NAVY)
    ax4.set_xlim(0, 96)
    ax4.set_xlabel("Persentase Pangsa (%)", fontsize=9.5, fontweight="bold", color="#334155")
    ax4.set_title("A4. Distribusi Metode Pembayaran: Volume vs Kontribusi Pendapatan", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax4.grid(axis="x", linestyle="--", alpha=0.4)
    ax4.spines["top"].set_visible(False)
    ax4.spines["right"].set_visible(False)
    ax4.legend(loc="lower right", fontsize=8.5, frameon=True)
    for bv, br, r in zip(b4_v, b4_r, a4_s.itertuples()):
        ax4.text(bv.get_width() + 1.0, bv.get_y() + bv.get_height() / 2, f"{r.pct_trips:.2f}% (${r.avg_total_usd:.2f}/trip)", va="center", ha="left", fontsize=7.9, color=NAVY)
        ax4.text(br.get_width() + 1.0, br.get_y() + br.get_height() / 2, f"{r.pct_revenue:.2f}% (${r.total_revenue_usd/1e6:.2f}M)", va="center", ha="left", fontsize=7.9, color=TEAL)

    fig.suptitle("Analisis Deskriptif Mobilitas NYC Yellow Taxi Q1 2024 (n = 9.075.541 Trip Bersih)", fontsize=14.5, fontweight="bold", color=NAVY, y=0.98)
    plt.tight_layout(rect=[0, 0.01, 1, 0.95])
    out = FIGURES_DIR / "stage7_mobility_overview.png"
    fig.savefig(out, dpi=300, facecolor=BG)
    plt.close(fig)
    print(f"Saved {out}")


def plot_diagnostics_trends() -> None:
    """Create 2x2 figure covering A5 (Tip %), A6 (Congestion), A7 (Airport Cost), A8 (MA-7)."""
    a5_h = pd.read_csv(TABLES_DIR / "A5_by_hour.csv")
    a6_h = pd.read_csv(TABLES_DIR / "A6_by_hour.csv")
    a7 = pd.read_csv(TABLES_DIR / "A7.csv")
    a8_d = pd.read_csv(TABLES_DIR / "A8_daily_ma7.csv")
    a8_d["pickup_date"] = pd.to_datetime(a8_d["pickup_date"])

    fig, axes = plt.subplots(2, 2, figsize=(16, 10.5), dpi=300)
    fig.patch.set_facecolor(BG)

    # A5: Credit Card Tip % by Hour (Airport vs Non-Airport)
    ax1 = axes[0, 0]
    ax1.set_facecolor("#FFFFFF")
    for cat, col in [("Non-Bandara", BLUE), ("Bandara", ROSE)]:
        sub = a5_h[a5_h["route_category"] == cat].sort_values("pickup_hour")
        ax1.plot(sub["pickup_hour"], sub["weighted_tip_pct"], color=col, marker="o", markersize=3.8, linewidth=2.1, label=f"{cat} — Weighted Tip %")
        ax1.plot(sub["pickup_hour"], sub["median_tip_pct"], color=col, linestyle="--", alpha=0.75, linewidth=1.6, label=f"{cat} — Median Tip %")
    ax1.set_title("A5. Persentase Tip Kartu Kredit per Jam: Bandara vs Non-Bandara", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xlabel("Jam Penjemputan (00–23) | Khusus payment_type = 1 (n = 7.097.497)", fontsize=9.0, fontweight="bold", color="#334155")
    ax1.set_ylabel("Persentase Tip atas Fare (%)", fontsize=9.5, fontweight="bold", color=NAVY)
    ax1.set_xticks(range(0, 24, 2))
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", fontsize=8.0, ncol=2, frameon=True)

    # A6: Speed vs Fare per Mile across Hours
    ax2 = axes[0, 1]
    ax2.set_facecolor("#FFFFFF")
    l1 = ax2.plot(a6_h["pickup_hour"], a6_h["avg_speed_mph"], color=TEAL, marker="s", markersize=4, linewidth=2.2, label="Kecepatan Rata-Rata (mph)")
    ax2.set_title("A6. Dampak Kemacetan: Kecepatan vs Tarif Efektif per Mil (00–23)", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xlabel("Jam Penjemputan (00–23)", fontsize=9.5, fontweight="bold", color="#334155")
    ax2.set_ylabel("Kecepatan Rata-Rata (mph)", fontsize=9.5, fontweight="bold", color=TEAL)
    ax2.set_xticks(range(0, 24, 2))
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.spines["top"].set_visible(False)

    ax2_r = ax2.twinx()
    l2 = ax2_r.plot(a6_h["pickup_hour"], a6_h["weighted_fare_per_mile"], color=ROSE, marker="^", markersize=4.5, linewidth=2.2, label="Tarif Efektif Tertimbang ($/mil)")
    ax2_r.set_ylabel("Tarif Efektif ($/mil)", fontsize=9.5, fontweight="bold", color=ROSE)
    ax2_r.spines["top"].set_visible(False)
    ax2.set_ylim(9.0, 22.0)
    ax2_r.set_ylim(4.2, 6.6)
    lines = l1 + l2
    labels = [l.get_label() for l in lines]
    ax2.legend(lines, labels, loc="upper right", fontsize=8.5, frameon=True)

    # A7: Airport vs Non-Airport Cost Structure (Stacked Horizontal Bar)
    ax3 = axes[1, 0]
    ax3.set_facecolor("#FFFFFF")
    a7_plot = a7[a7["segment"].isin(["Non-Bandara", "Bandara (Total)", "LaGuardia Airport", "JFK Airport", "Newark Airport (EWR)"])].copy()
    a7_plot = a7_plot.sort_values("avg_total_usd", ascending=True)
    a7_plot["avg_other_usd"] = a7_plot["avg_extra_usd"] + a7_plot["avg_mta_tax_usd"] + a7_plot["avg_improvement_usd"]

    segs = a7_plot["segment"].tolist()
    y3 = np.arange(len(segs))
    comps = [
        ("avg_fare_usd", "Tarif Dasar", NAVY),
        ("avg_tip_usd", "Tip", TEAL),
        ("avg_tolls_usd", "Tol", GOLD),
        ("avg_congestion_usd", "Biaya Kemacetan", BLUE),
        ("avg_airport_fee_usd", "Biaya Bandara", ROSE),
        ("avg_other_usd", "Ekstra/Pajak/Lain", "#94A3B8"),
    ]
    left = np.zeros(len(segs))
    for col, lbl, clr in comps:
        vals = a7_plot[col].values
        ax3.barh(y3, vals, left=left, height=0.58, color=clr, label=lbl, edgecolor="#FFFFFF", linewidth=0.5)
        left += vals
    ax3.set_yticks(y3)
    ax3.set_yticklabels(segs, fontsize=9.0, fontweight="bold", color=NAVY)
    ax3.set_xlim(0, max(left) * 1.24)
    ax3.set_xlabel("Rata-Rata Komponen Tagihan per Perjalanan (USD)", fontsize=9.5, fontweight="bold", color="#334155")
    ax3.set_title("A7. Struktur Komponen Biaya: Non-Bandara vs Rute Bandara", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax3.grid(axis="x", linestyle="--", alpha=0.4)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    ax3.legend(loc="lower right", fontsize=7.8, ncol=2, frameon=True)
    for idx, tot in enumerate(a7_plot["avg_total_usd"].values):
        ax3.text(left[idx] + 1.5, y3[idx], f"${tot:.2f}", va="center", ha="left", fontsize=8.8, fontweight="bold", color=NAVY)

    # A8: Daily volume + 7-day moving average
    ax4 = axes[1, 1]
    ax4.set_facecolor("#FFFFFF")
    ax4.plot(a8_d["pickup_date"], a8_d["daily_trips"] / 1e3, color="#94A3B8", linewidth=1.2, alpha=0.85, label="Volume Harian (Ribu Trip)")
    ax4.plot(a8_d["pickup_date"], a8_d["ma7_trips"] / 1e3, color=NAVY, linewidth=2.4, label="7-Day Moving Average (MA-7)")
    hols = a8_d[a8_d["is_us_federal_holiday"] == True]
    ax4.scatter(hols["pickup_date"], hols["daily_trips"] / 1e3, color=ROSE, s=42, zorder=5, label="Hari Libur Federal AS")
    for h_row in hols.itertuples():
        ax4.annotate(
            h_row.pickup_date.strftime("%d %b"),
            xy=(h_row.pickup_date, h_row.daily_trips / 1e3),
            xytext=(0, -14),
            textcoords="offset points",
            ha="center",
            fontsize=7.8,
            fontweight="bold",
            color=ROSE,
        )
    ax4.set_title("A8. Tren Pergerakan Harian & 7-Day Moving Average (Q1 2024)", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax4.set_xlabel("Tanggal Penjemputan (1 Jan – 31 Mar 2024)", fontsize=9.5, fontweight="bold", color="#334155")
    ax4.set_ylabel("Volume Harian (Ribu Trip)", fontsize=9.5, fontweight="bold", color=NAVY)
    ax4.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax4.xaxis.set_major_locator(mdates.DayLocator(interval=14))
    ax4.grid(True, linestyle="--", alpha=0.4)
    ax4.spines["top"].set_visible(False)
    ax4.spines["right"].set_visible(False)
    ax4.legend(loc="upper left", fontsize=8.3, frameon=True)

    fig.suptitle("Analisis Diagnostik & Tren Spasial-Temporal NYC Yellow Taxi Q1 2024", fontsize=14.5, fontweight="bold", color=NAVY, y=0.98)
    plt.tight_layout(rect=[0, 0.01, 1, 0.95])
    out = FIGURES_DIR / "stage7_diagnostics_trends.png"
    fig.savefig(out, dpi=300, facecolor=BG)
    plt.close(fig)
    print(f"Saved {out}")


def plot_benchmark_and_ml() -> None:
    """Create 1x2 figure covering 7.3 BigQuery Benchmark & 7.4 ML Feature Importances."""
    bench = json.loads((METRICS_DIR / "stage7_benchmark.json").read_text(encoding="utf-8"))
    ml = json.loads((METRICS_DIR / "stage7_ml_metrics.json").read_text(encoding="utf-8"))

    p1 = bench["pair1_full_optimization"]
    p2 = bench["pair2_isolated_partition_cluster"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2), dpi=300)
    fig.patch.set_facecolor(BG)

    # Left: BigQuery bytes processed before vs after
    ax1.set_facecolor("#FFFFFF")
    groups = [
        "Pair 1: Full Optimization\n(SELECT * vs Partisi+Cluster+Pruning)",
        "Pair 2: Isolasi Partisi & Cluster\n(6 Kolom Identik Tanpa SELECT *)",
    ]
    y1 = np.arange(len(groups))
    h1 = 0.32
    before_mb = [p1["before"]["mb_processed"], p2["before"]["mb_processed"]]
    after_mb = [p1["after"]["mb_processed"], p2["after"]["mb_processed"]]

    b_bef = ax1.barh(y1 + h1 / 2, before_mb, height=h1, color=ROSE, label="Sebelum Optimasi (Unpartitioned)")
    b_aft = ax1.barh(y1 - h1 / 2, after_mb, height=h1, color=TEAL, label="Sesudah Optimasi (RANGE_BUCKET + Cluster)")
    ax1.invert_yaxis()
    ax1.set_yticks(y1)
    ax1.set_yticklabels(groups, fontsize=9.2, fontweight="bold", color=NAVY)
    ax1.set_xlim(0, max(before_mb) * 1.32)
    ax1.set_xlabel("Data Diproses per Eksekusi Tanpa Cache (MB)", fontsize=9.5, fontweight="bold", color="#334155")
    ax1.set_title("7.3 Benchmark BigQuery (use_query_cache = False, Rata-Rata 3 Run)", fontsize=11.3, fontweight="bold", color=NAVY, pad=12)
    ax1.grid(axis="x", linestyle="--", alpha=0.4)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", fontsize=8.3, frameon=True)

    red_pcts = [p1["comparison"]["bytes_reduction_pct"], p2["comparison"]["bytes_reduction_pct"]]
    b_secs = [p1["before"]["avg_elapsed_sec"], p2["before"]["avg_elapsed_sec"]]
    a_secs = [p1["after"]["avg_elapsed_sec"], p2["after"]["avg_elapsed_sec"]]
    for bb, ba, bm, am, red, bs, as_ in zip(b_bef, b_aft, before_mb, after_mb, red_pcts, b_secs, a_secs):
        ax1.text(bb.get_width() + 35, bb.get_y() + bb.get_height() / 2, f"{bm:,.1f} MB ({bs:.2f}s)", va="center", ha="left", fontsize=8.5, fontweight="bold", color=ROSE)
        ax1.text(ba.get_width() + 35, ba.get_y() + ba.get_height() / 2, f"{am:,.1f} MB ({as_:.2f}s) | -{red:.2f}% byte", va="center", ha="left", fontsize=8.5, fontweight="bold", color="#0F766E")

    # Right: ML Feature Importances + model metrics inset
    ax2.set_facecolor("#FFFFFF")
    fi = pd.DataFrame(ml["feature_importances"]).sort_values("importance_pct", ascending=True)
    bars_fi = ax2.barh(fi["feature"], fi["importance_pct"], color=BLUE, height=0.58, edgecolor=NAVY, linewidth=0.4)
    ax2.set_xlim(0, max(fi["importance_pct"]) * 1.25)
    ax2.set_xlabel("Kontribusi Kepentingan Fitur GBTRegressor (%)", fontsize=9.5, fontweight="bold", color="#334155")
    ax2.set_title("7.4 Prediksi total_amount PySpark MLlib (7 Fitur Non-Leakage)", fontsize=11.3, fontweight="bold", color=NAVY, pad=12)
    ax2.grid(axis="x", linestyle="--", alpha=0.4)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    for bar, r in zip(bars_fi, fi.itertuples()):
        ax2.text(bar.get_width() + 1.0, bar.get_y() + bar.get_height() / 2, f"{r.importance_pct:.2f}%", va="center", ha="left", fontsize=8.6, fontweight="bold", color=NAVY)

    lr_m = ml["models"]["LinearRegression"]
    gbt_m = ml["models"]["GBTRegressor"]
    sp = ml["sampling_and_split"]
    inset_txt = (
        f"Sampel 6% (n={_fmt_int_id(sp['sample_rows'])} | Uji={_fmt_int_id(sp['test_rows'])})\n"
        f"LinearReg : RMSE=${lr_m['rmse_usd']:.2f} | MAE=${lr_m['mae_usd']:.2f} | R²={lr_m['r2']:.4f}\n"
        f"GBTReg    : RMSE=${gbt_m['rmse_usd']:.2f} | MAE=${gbt_m['mae_usd']:.2f} | R²={gbt_m['r2']:.4f}\n"
        f"GBT vs LR : MAE -{ml['gbt_vs_lr_improvement']['mae_reduction_pct']:.2f}%"
    )
    ax2.text(
        0.97,
        0.06,
        inset_txt,
        transform=ax2.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.2,
        family="monospace",
        color=NAVY,
        parse_math=False,
        bbox={"boxstyle": "round,pad=0.4", "fc": "#FEF3C7", "ec": GOLD, "lw": 1.1},
    )

    fig.suptitle("Evaluasi Optimasi BigQuery Sandbox & Pemodelan Prediksi Tarif PySpark MLlib", fontsize=14, fontweight="bold", color=NAVY, y=0.98)
    plt.tight_layout(rect=[0, 0.01, 1, 0.94])
    out = FIGURES_DIR / "stage7_benchmark_and_ml.png"
    fig.savefig(out, dpi=300, facecolor=BG)
    plt.close(fig)
    print(f"Saved {out}")


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]
    plot_mobility_overview()
    plot_diagnostics_trends()
    plot_benchmark_and_ml()


if __name__ == "__main__":
    main()
