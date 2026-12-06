"""Generate high-resolution (300 DPI) multi-layer architecture diagram for Bab 4."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
METRICS_DIR = PROJECT_ROOT / "outputs" / "metrics"
OUT_PATH = PROJECT_ROOT / "outputs" / "figures" / "architecture_diagram.png"


def _load_json_optional(path: Path) -> dict | None:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def _fmt_id_int(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _fmt_id_float(value: float, decimals: int = 2) -> str:
    return f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def draw_card(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    facecolor: str = "#FFFFFF",
    edgecolor: str = "#CBD5E1",
    lw: float = 1.2,
    radius: float = 0.14,
    shadow: bool = True,
    zorder: int = 2,
) -> None:
    """Draw a rounded card with an optional subtle drop shadow."""
    if shadow:
        sh = FancyBboxPatch(
            (x + 0.04, y - 0.04),
            w,
            h,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            facecolor="#E2E8F0",
            edgecolor="none",
            alpha=0.65,
            zorder=zorder - 1,
        )
        ax.add_patch(sh)

    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=lw,
        zorder=zorder,
    )
    ax.add_patch(box)


def draw_header_pill(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    bg_color: str,
    text_color: str = "#FFFFFF",
) -> None:
    """Draw a colored stage header banner inside the top of a column card."""
    pill = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0,rounding_size=0.12",
        facecolor=bg_color,
        edgecolor="none",
        zorder=4,
    )
    ax.add_patch(pill)
    ax.text(
        x + w / 2,
        y + h / 2,
        title,
        ha="center",
        va="center",
        fontsize=10.3,
        fontweight="bold",
        color=text_color,
        zorder=5,
    )


def draw_arrow(
    ax,
    start: tuple[float, float],
    end: tuple[float, float],
    color: str = "#475569",
    lw: float = 1.9,
) -> None:
    """Draw a crisp directional connector arrow."""
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>,head_length=6,head_width=3.8",
        color=color,
        linewidth=lw,
        zorder=6,
    )
    ax.add_patch(arrow)


def write_lines(
    ax,
    x: float,
    top_y: float,
    lines: list[tuple[str, str, str]],
    line_step: float = 0.235,
) -> None:
    """Render styled text lines top-down. Each tuple: (text, weight, color)."""
    cur_y = top_y
    for text, weight, color in lines:
        ax.text(
            x,
            cur_y,
            text,
            ha="left",
            va="top",
            fontsize=8.3,
            fontweight=weight,
            color=color,
            zorder=5,
        )
        cur_y -= line_step


def main() -> None:
    """Build and export outputs/figures/architecture_diagram.png at 300 DPI."""
    acq = _load_json_optional(METRICS_DIR / "stage3_acquisition_log.json")
    flt = _load_json_optional(METRICS_DIR / "stage3_filtering.json")
    cln = _load_json_optional(METRICS_DIR / "stage5_cleaning_report.json")
    ana = _load_json_optional(METRICS_DIR / "stage6_analytics_meta.json")

    raw_rows_str = (
        _fmt_id_int(acq["totals"]["total_trip_rows"]) if acq else "9.554.778"
    )
    raw_mb_str = (
        _fmt_id_float(acq["totals"]["total_parquet_size_mb"]) if acq else "152,96"
    )
    lookup_rows_str = (
        _fmt_id_int(acq["totals"]["lookup_rows"]) if acq else "265"
    )

    flt_rows_str = (
        _fmt_id_int(flt["totals"]["rows_after"]) if flt else "9.554.757"
    )
    flt_mb_str = (
        _fmt_id_float(flt["totals"]["size_after_mb"]) if flt else "190,71"
    )
    flt_removed_str = (
        _fmt_id_int(flt["totals"]["rows_removed_total"]) if flt else "21"
    )

    if cln and "after" in cln:
        clean_status = (
            f"Status: {_fmt_id_int(cln['after']['row_count'])} baris "
            f"({_fmt_id_float(cln['after']['size_mb'])} MB)"
        )
    elif cln and "summary" in cln and "rows_after" in cln["summary"]:
        clean_status = f"Status: {_fmt_id_int(cln['summary']['rows_after'])} baris"
    else:
        clean_status = "Status: Tahap 5 (Menunggu eksekusi)"

    if ana and "row_count" in ana:
        ana_status = (
            f"Status: {_fmt_id_int(ana['row_count'])} baris, "
            f"{ana.get('column_count', '-')} kolom"
        )
    else:
        ana_status = "Status: Tahap 6 (Menunggu eksekusi)"

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]

    fig, ax = plt.subplots(figsize=(16, 8.8), dpi=300)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.8)
    ax.axis("off")

    # Top banner
    draw_card(
        ax, 0.35, 7.42, 15.30, 1.13,
        facecolor="#0F172A", edgecolor="#0F172A", lw=0, radius=0.16, shadow=True, zorder=2
    )
    accent = FancyBboxPatch(
        (0.35, 7.42),
        0.16,
        1.13,
        boxstyle="round,pad=0,rounding_size=0.08",
        facecolor="#F7B500",
        edgecolor="none",
        zorder=3,
    )
    ax.add_patch(accent)
    ax.text(
        0.72,
        8.23,
        "Arsitektur Penyimpanan Multi-Lapis & Pipeline Big Data — Jalur C (Hibrida)",
        ha="left",
        va="center",
        fontsize=15.5,
        fontweight="bold",
        color="#FFFFFF",
        zorder=4,
    )
    ax.text(
        0.72,
        7.74,
        "NYC Yellow Taxi Trip Records Q1 2024  |  PySpark 4.3.0  •  Apache Parquet  •  Google BigQuery Sandbox  •  Streamlit & Plotly  (Rp 0 / Free Tier)",
        ha="left",
        va="center",
        fontsize=9.8,
        color="#CBD5E1",
        zorder=4,
    )

    # 5 Column geometry
    cols = [
        {"x": 0.35, "w": 2.35, "title": "1. Sumber Data", "color": "#F7B500", "tcolor": "#0F172A"},
        {"x": 3.08, "w": 2.65, "title": "2. Raw & Filtered", "color": "#334155", "tcolor": "#FFFFFF"},
        {"x": 6.11, "w": 2.75, "title": "3. Pemrosesan PySpark", "color": "#0D9488", "tcolor": "#FFFFFF"},
        {"x": 9.24, "w": 3.16, "title": "4. Clean & Analytics", "color": "#2563EB", "tcolor": "#FFFFFF"},
        {"x": 12.78, "w": 2.87, "title": "5. Analitik & Visualisasi", "color": "#E11D48", "tcolor": "#FFFFFF"},
    ]

    for c in cols:
        draw_card(
            ax, c["x"], 1.25, c["w"], 5.85,
            facecolor="#FFFFFF", edgecolor=c["color"], lw=1.6, radius=0.14, shadow=True, zorder=2
        )
        draw_header_pill(
            ax, c["x"] + 0.08, 6.46, c["w"] - 0.16, 0.56,
            c["title"], c["color"], c["tcolor"]
        )

    # Col 1: Sumber Data
    draw_card(
        ax, 0.49, 1.42, 2.07, 4.88,
        facecolor="#FFFBEB", edgecolor="#FDE68A", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        0.59,
        6.14,
        [
            ("NYC TLC Open Data", "bold", "#0F172A"),
            ("CloudFront HTTPS Resmi", "normal", "#475569"),
            ("", "normal", "#475569"),
            ("3 Berkas Parquet Q1 2024:", "bold", "#0F172A"),
            ("• 2024-01 (2.964.624)", "normal", "#1E293B"),
            ("• 2024-02 (3.007.526)", "normal", "#1E293B"),
            ("• 2024-03 (3.582.628)", "normal", "#1E293B"),
            ("", "normal", "#475569"),
            ("Referensi Spasial:", "bold", "#0F172A"),
            ("• taxi_zone_lookup.csv", "normal", "#1E293B"),
            (f"  ({lookup_rows_str} zona taksi)", "normal", "#475569"),
            ("", "normal", "#475569"),
            ("Skrip Akuisisi:", "bold", "#0F172A"),
            ("• download_data.py", "normal", "#1E293B"),
            ("• Stream 1 MiB + SHA-256", "normal", "#475569"),
            ("• Lisensi Terbuka (Non-PII)", "normal", "#475569"),
        ],
        line_step=0.265,
    )

    # Col 2: Raw & Filtered
    draw_card(
        ax, 3.22, 3.98, 2.37, 2.32,
        facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        3.32,
        6.16,
        [
            ("Lapisan Raw (Utuh)", "bold", "#0F172A"),
            ("• Lokasi: data/raw/", "normal", "#1E293B"),
            ("• Format: Parquet ZSTD + CSV", "normal", "#1E293B"),
            (f"• Volume: {raw_rows_str} baris", "bold", "#0F172A"),
            (f"  + {lookup_rows_str} zona lookup", "normal", "#475569"),
            (f"• Ukuran: {raw_mb_str} MB (+0,01 MB)", "normal", "#1E293B"),
            ("• Status: Read-only (utuh)", "normal", "#0D9488"),
        ],
        line_step=0.275,
    )

    draw_card(
        ax, 3.22, 1.42, 2.37, 2.24,
        facecolor="#F1F5F9", edgecolor="#CBD5E1", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        3.32,
        3.52,
        [
            ("Lapisan Filtered (Q1 2024)", "bold", "#0F172A"),
            ("• Lokasi: data/filtered/", "normal", "#1E293B"),
            ("• Format: Parquet Snappy", "normal", "#1E293B"),
            (f"• Volume: {flt_rows_str} baris", "bold", "#0F172A"),
            (f"• Ukuran: {flt_mb_str} MB (9 part)", "normal", "#1E293B"),
            (f"• Filter: -{flt_removed_str} di luar Q1", "normal", "#475569"),
            ("• Skema: 19 kolom identik", "normal", "#475569"),
        ],
        line_step=0.27,
    )
    draw_arrow(ax, (4.405, 3.98), (4.405, 3.66), color="#334155", lw=1.7)

    # Col 3: PySpark Processing
    draw_card(
        ax, 6.25, 1.42, 2.47, 4.88,
        facecolor="#F0FDFA", edgecolor="#99F6E4", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        6.35,
        6.14,
        [
            ("Engine Terdistribusi Lokal", "bold", "#0F172A"),
            ("• PySpark 4.3.0 (local[2])", "normal", "#1E293B"),
            ("• JDK 21 & Arrow Streaming:", "normal", "#1E293B"),
            ("  mapInArrow (50k/batch)", "normal", "#0F766E"),
            ("", "normal", "#1E293B"),
            ("Tahap 2 & 3 (Selesai):", "bold", "#0F172A"),
            ("• Profiling 5V & Scope Q1", "normal", "#1E293B"),
            ("", "normal", "#1E293B"),
            ("Tahap 5 (Validasi & Clean):", "bold", "#0F172A"),
            ("• Audit NULL (7,87% / 751.962)", "normal", "#1E293B"),
            ("• Deduplikasi Penuh", "normal", "#1E293B"),
            ("• Validitas Tarif, Jarak, Waktu", "normal", "#1E293B"),
            ("• Kecepatan <= 80 mph & Tip", "normal", "#1E293B"),
            ("", "normal", "#1E293B"),
            ("Tahap 7.4 (PySpark MLlib):", "bold", "#0F172A"),
            ("• Regresi Prediksi total_amount", "normal", "#1E293B"),
        ],
        line_step=0.265,
    )

    # Col 4: Clean & Analytics
    draw_card(
        ax, 9.38, 4.06, 2.88, 2.24,
        facecolor="#EFF6FF", edgecolor="#BFDBFE", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        9.48,
        6.16,
        [
            ("Lapisan Clean (Lokal + BQ)", "bold", "#0F172A"),
            ("• Lokal: data/clean/ (Snappy)", "normal", "#1E293B"),
            ("  partisi pickup_month", "normal", "#475569"),
            ("• BigQuery: acefile-481917", "bold", "#1D4ED8"),
            ("  .nyc_taxi_dw.yellow_taxi_clean", "normal", "#1E293B"),
            ("• Muat: load_table_from_file()", "normal", "#1E293B"),
            ("  (Parquet chunked, tanpa GCS)", "normal", "#475569"),
            (f"• {clean_status}", "bold", "#0F172A"),
        ],
        line_step=0.245,
    )

    draw_card(
        ax, 9.38, 1.42, 2.88, 2.32,
        facecolor="#DBEAFE", edgecolor="#93C5FD", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        9.48,
        3.60,
        [
            ("Lapisan Analytics (Star Schema)", "bold", "#0F172A"),
            ("• Lokal: data/analytics/", "normal", "#1E293B"),
            ("• BigQuery: fact_taxi_trips", "bold", "#1D4ED8"),
            ("  PARTITION BY day_of_year (1–91)", "normal", "#1E3A8A"),
            ("  CLUSTER BY PUBorough, payment", "normal", "#1E3A8A"),
            ("• JOIN: taxi_zone_lookup (2x)", "normal", "#1E293B"),
            ("  & dim_calendar (91 hari)", "normal", "#1E293B"),
            (f"• {ana_status}", "bold", "#0F172A"),
        ],
        line_step=0.255,
    )
    draw_arrow(ax, (10.82, 4.06), (10.82, 3.74), color="#2563EB", lw=1.7)

    # Col 5: Analitik & Visualisasi
    draw_card(
        ax, 12.92, 3.98, 2.59, 2.32,
        facecolor="#FFF1F2", edgecolor="#FECDD3", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        13.02,
        6.16,
        [
            ("Analitik SQL & Benchmark", "bold", "#0F172A"),
            ("• 8 Query BigQuery (A1–A8):", "normal", "#1E293B"),
            ("  4 Deskriptif, 3 Diagnostik,", "normal", "#475569"),
            ("  1 Window Func & OD-Rank", "normal", "#475569"),
            ("• Uji Optimasi (Tahap 7.3):", "bold", "#0F172A"),
            ("  use_query_cache = False", "normal", "#1E293B"),
            ("• Ekspor: outputs/tables/*.csv", "normal", "#1E293B"),
        ],
        line_step=0.275,
    )

    draw_card(
        ax, 12.92, 1.42, 2.59, 2.24,
        facecolor="#FFE4E6", edgecolor="#FDA4AF", lw=1.0, radius=0.10, shadow=False, zorder=3
    )
    write_lines(
        ax,
        13.02,
        3.52,
        [
            ("Dashboard Publik (Tahap 8)", "bold", "#0F172A"),
            ("• Streamlit + Plotly Interaktif", "normal", "#1E293B"),
            ("• Sumber: dashboard/data/", "normal", "#1E293B"),
            ("  (agregasi ringan < 10 MB)", "normal", "#475569"),
            ("• 7 Visual + 4 Filter Sidebar", "bold", "#9F1239"),
            ("• Deploy Gratis:", "normal", "#1E293B"),
            ("  Streamlit Community Cloud", "normal", "#475569"),
        ],
        line_step=0.27,
    )
    draw_arrow(ax, (14.215, 3.98), (14.215, 3.66), color="#E11D48", lw=1.7)

    # Inter-column flow arrows
    draw_arrow(ax, (2.70, 5.14), (3.08, 5.14), color="#B45309", lw=2.0)
    draw_arrow(ax, (5.73, 5.14), (6.11, 5.14), color="#334155", lw=1.7)
    draw_arrow(ax, (5.73, 2.54), (6.11, 2.54), color="#334155", lw=2.0)
    draw_arrow(ax, (8.86, 5.18), (9.24, 5.18), color="#0D9488", lw=2.0)
    draw_arrow(ax, (8.86, 2.58), (9.24, 2.58), color="#0D9488", lw=1.7)
    draw_arrow(ax, (12.40, 5.14), (12.78, 5.14), color="#2563EB", lw=2.0)
    draw_arrow(ax, (12.40, 2.54), (12.78, 2.54), color="#2563EB", lw=2.0)

    # Bottom governance bar
    draw_card(
        ax, 0.35, 0.28, 15.30, 0.68,
        facecolor="#E2E8F0", edgecolor="#CBD5E1", lw=1.1, radius=0.10, shadow=False, zorder=2
    )
    ax.text(
        8.0,
        0.62,
        "Tata Kelola & Jaminan:   .gitignore Kredensial & Data Besar   |   BigQuery Sandbox (10 GiB Storage & 1 TiB/bln Query, Retensi 60 Hari)   |   Tanpa DML di Cloud   |   Repo: ariefff666/nyc-taxi-bigdata-analytics",
        ha="center",
        va="center",
        fontsize=8.5,
        fontweight="bold",
        color="#1E293B",
        zorder=4,
    )

    plt.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    fig.savefig(OUT_PATH, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved architecture diagram to {OUT_PATH}")


if __name__ == "__main__":
    main()
