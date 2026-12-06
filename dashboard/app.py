"""Dashboard Interaktif NYC Yellow Taxi Q1 2024 (BigQuery Sandbox + Pre-Aggregated Parquet)."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="NYC Yellow Taxi Q1 2024 | Big Data Analytics",
    page_icon="🚕",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Palet warna konsisten dengan visualisasi Bab 7
NAVY = "#0F172A"
NAVY_MID = "#1E293B"
BLUE = "#2563EB"
TEAL = "#0D9488"
GOLD = "#F59E0B"
AMBER = "#D97706"
ROSE = "#E11D48"
SLATE = "#64748B"
GRID = "#E2E8F0"

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
TABLES_DIR = APP_DIR.parent / "outputs" / "tables"

MIN_DATE = date(2024, 1, 1)
MAX_DATE = date(2024, 3, 31)

BOROUGH_ORDER = [
    "Manhattan",
    "Queens",
    "Brooklyn",
    "Bronx",
    "Staten Island",
    "EWR",
    "Unknown",
    "N/A",
]

SLOT_ORDER = [
    "Pagi Sibuk (06-09)",
    "Siang (10-15)",
    "Sore Sibuk (16-19)",
    "Malam/Dini Hari (20-05)",
]

SLOT_HOURS = {
    "Pagi Sibuk (06-09)": 4,
    "Siang (10-15)": 6,
    "Sore Sibuk (16-19)": 4,
    "Malam/Dini Hari (20-05)": 10,
}

PAYMENT_LABELS = {
    1: "Credit Card",
    2: "Cash",
    0: "Flex Fare / Tidak Tercatat",
    4: "Dispute",
    3: "No Charge",
}

PAYMENT_ORDER = [1, 2, 0, 4, 3]

DAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

DAY_ID_MAP = {
    "Monday": "Senin",
    "Tuesday": "Selasa",
    "Wednesday": "Rabu",
    "Thursday": "Kamis",
    "Friday": "Jumat",
    "Saturday": "Sabtu",
    "Sunday": "Minggu",
}

US_HOLIDAY_NAMES = {
    date(2024, 1, 1): "New Year's Day (1 Jan)",
    date(2024, 1, 15): "MLK Jr. Day (15 Jan)",
    date(2024, 2, 19): "Presidents' Day (19 Feb)",
}

DIST_ORDER = [
    "1. <1 mil",
    "2. 1-3 mil",
    "3. 3-5 mil",
    "4. 5-10 mil",
    "5. 10-20 mil",
    "6. >20 mil",
]

CUSTOM_CSS = f"""
<style>
  .block-container {{
    padding-top: 1.15rem;
    padding-bottom: 2rem;
    max-width: 1420px;
  }}
  .hero-banner {{
    background: linear-gradient(135deg, {NAVY} 0%, {NAVY_MID} 70%, #334155 100%);
    border-left: 6px solid {GOLD};
    border-radius: 12px;
    padding: 1.15rem 1.45rem;
    margin-bottom: 1rem;
    color: #F8FAFC;
    box-shadow: 0 6px 18px rgba(15, 23, 42, 0.12);
  }}
  .hero-title {{
    font-size: 1.55rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0 0 0.25rem 0;
    color: #FFFFFF;
  }}
  .hero-sub {{
    font-size: 0.90rem;
    color: #CBD5E1;
    margin: 0;
    line-height: 1.45;
  }}
  .hero-pills {{
    margin-top: 0.6rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
  }}
  .pill {{
    display: inline-block;
    padding: 0.20rem 0.62rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    background: rgba(248, 250, 252, 0.12);
    color: #F8FAFC;
    border: 1px solid rgba(248, 250, 252, 0.18);
  }}
  .pill-gold {{
    background: rgba(245, 158, 11, 0.20);
    border-color: rgba(245, 158, 11, 0.55);
    color: #FDE68A;
  }}
  .kpi-card {{
    background: #FFFFFF;
    border: 1px solid {GRID};
    border-radius: 10px;
    padding: 0.90rem 1.05rem;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    height: 100%;
  }}
  .kpi-label {{
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: {SLATE};
    margin-bottom: 0.25rem;
  }}
  .kpi-val {{
    font-size: 1.65rem;
    font-weight: 800;
    color: {NAVY};
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
    margin-bottom: 0.25rem;
  }}
  .kpi-sub {{
    font-size: 0.80rem;
    color: #475569;
    line-height: 1.35;
  }}
  .insight-box {{
    background: #FFFFFF;
    border: 1px solid {GRID};
    border-left: 4px solid {BLUE};
    border-radius: 8px;
    padding: 0.80rem 1.05rem;
    margin-top: 0.45rem;
    margin-bottom: 0.85rem;
    font-size: 0.90rem;
    color: #1E293B;
    line-height: 1.5;
  }}
  .insight-amber {{
    border-left-color: {AMBER};
    background: #FFFBEB;
  }}
  .section-caption {{
    font-size: 0.84rem;
    color: {SLATE};
    margin-top: -0.35rem;
    margin-bottom: 0.65rem;
  }}
</style>
"""


def fmt_int_id(val: float | int) -> str:
    """Format bilangan bulat dengan pemisah ribuan titik ala Indonesia."""
    return f"{int(round(val)):,}".replace(",", ".")


def fmt_float_id(val: float, decimals: int = 2) -> str:
    """Format desimal dengan pemisah ribuan titik dan koma desimal."""
    raw = f"{val:,.{decimals}f}"
    return raw.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_usd_full(val: float, decimals: int = 2) -> str:
    """Format mata uang USD penuh dengan pemisah Indonesia."""
    return f"${fmt_float_id(val, decimals)}"


def fmt_usd_compact(val: float) -> str:
    """Format ringkas nilai USD jutaan/ribuan agar rapi di KPI card."""
    if abs(val) >= 1_000_000:
        return f"${fmt_float_id(val / 1_000_000, 2)} Jt"
    if abs(val) >= 1_000:
        return f"${fmt_float_id(val / 1_000, 1)} Rb"
    return fmt_usd_full(val, 2)


def safe_div(num: float | pd.Series, den: float | pd.Series, scale: float = 1.0) -> Any:
    """Pembagian aman yang menghindari ZeroDivisionError maupun NaN/inf."""
    if isinstance(num, pd.Series) or isinstance(den, pd.Series):
        den_s = pd.Series(den, dtype="float64").replace(0.0, np.nan)
        res = (pd.Series(num, dtype="float64") / den_s) * scale
        return res.fillna(0.0)
    if den == 0 or pd.isna(den):
        return 0.0
    return (float(num) / float(den)) * scale


def style_fig(fig: go.Figure, height: int = 390, legend_top: bool = True) -> go.Figure:
    """Terapkan tata letak bersih dan konsisten untuk seluruh grafik Plotly."""
    legend_cfg = (
        dict(orientation="h", yanchor="bottom", y=1.03, xanchor="right", x=1.0, bgcolor="rgba(255,255,255,0.85)")
        if legend_top
        else dict(bgcolor="rgba(255,255,255,0.85)")
    )
    fig.update_layout(
        height=height,
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", color=NAVY, size=12),
        margin=dict(l=46, r=24, t=48, b=42),
        legend=legend_cfg,
        hovermode="x unified" if len(fig.data) > 0 and getattr(fig.data[0], "orientation", "v") != "h" else "closest",
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1", zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor="#CBD5E1", zeroline=False)
    return fig


def kpi_card_html(title: str, value: str, subtitle: str, accent_color: str) -> str:
    """Render kartu KPI HTML bergaya editorial dengan aksen garis atas."""
    return (
        f'<div class="kpi-card" style="border-top: 4px solid {accent_color};">'
        f'<div class="kpi-label">{title}</div>'
        f'<div class="kpi-val">{value}</div>'
        f'<div class="kpi-sub">{subtitle}</div>'
        f"</div>"
    )


@st.cache_data(show_spinner=False)
def load_dashboard_data() -> dict[str, Any]:
    """Muat 5 kubus Parquet ringan, metadata JSON, dan opsional rincian A7 Bandara."""
    daily = pd.read_parquet(DATA_DIR / "daily_cube.parquet")
    daily["pickup_date"] = pd.to_datetime(daily["pickup_date"]).dt.date
    daily["payment_label"] = daily["payment_type"].map(PAYMENT_LABELS).fillna("Lainnya")

    hourly = pd.read_parquet(DATA_DIR / "hourly_cube.parquet")
    zones = pd.read_parquet(DATA_DIR / "zone_pickup_cube.parquet")
    dist_tip = pd.read_parquet(DATA_DIR / "distance_tip_cube.parquet")
    od_routes = pd.read_parquet(DATA_DIR / "od_top_routes.parquet")
    metadata = json.loads((DATA_DIR / "metadata.json").read_text(encoding="utf-8"))

    a7_detail = None
    a7_path = TABLES_DIR / "A7.csv"
    if a7_path.exists():
        a7_detail = pd.read_csv(a7_path)

    return {
        "daily": daily,
        "hourly": hourly,
        "zones": zones,
        "dist_tip": dist_tip,
        "od_routes": od_routes,
        "metadata": metadata,
        "a7_detail": a7_detail,
    }


def init_filter_state() -> None:
    """Inisialisasi state filter default bila belum ada di session_state."""
    defaults = {
        "f_date_range": (MIN_DATE, MAX_DATE),
        "f_boroughs": BOROUGH_ORDER.copy(),
        "f_day_type": "Semua",
        "f_time_slots": SLOT_ORDER.copy(),
        "f_route_type": "Semua",
        "f_payment_types": PAYMENT_ORDER.copy(),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def reset_filters() -> None:
    """Kembalikan seluruh filter sidebar ke cakupan penuh Q1 2024."""
    st.session_state["f_date_range"] = (MIN_DATE, MAX_DATE)
    st.session_state["f_boroughs"] = BOROUGH_ORDER.copy()
    st.session_state["f_day_type"] = "Semua"
    st.session_state["f_time_slots"] = SLOT_ORDER.copy()
    st.session_state["f_route_type"] = "Semua"
    st.session_state["f_payment_types"] = PAYMENT_ORDER.copy()


def months_between(start_d: date, end_d: date) -> list[str]:
    """Turunkan daftar string pickup_month (YYYY-MM) dari rentang tanggal."""
    months = []
    for m, label in [(1, "2024-01"), (2, "2024-02"), (3, "2024-03")]:
        m_start = date(2024, m, 1)
        m_end = date(2024, m, 31 if m in (1, 3) else 29)
        if not (end_d < m_start or start_d > m_end):
            months.append(label)
    return months


def is_full_month_span(start_d: date, end_d: date, selected_months: list[str]) -> bool:
    """Periksa apakah rentang tanggal mencakup hari awal hingga akhir tiap bulan terpilih."""
    if not selected_months:
        return False
    expected_start = date(2024, int(selected_months[0].split("-")[1]), 1)
    last_m = int(selected_months[-1].split("-")[1])
    expected_end = date(2024, last_m, 31 if last_m in (1, 3) else 29)
    return start_d == expected_start and end_d == expected_end


def show_empty_filter_notice(context: str) -> None:
    """Tampilkan pesan ramah saat kombinasi filter menghasilkan 0 baris."""
    st.info(
        f"Tidak ada data pada panel **{context}** untuk kombinasi filter saat ini. "
        "Silakan perluas pilihan di sidebar atau klik **Reset Semua Filter**."
    )


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    init_filter_state()
    bundle = load_dashboard_data()
    meta = bundle["metadata"]

    # ==================== SIDEBAR FILTERS ====================
    with st.sidebar:
        st.markdown("### Filter Eksplorasi Data")
        st.caption("Saring 9.075.541 perjalanan bersih Q1 2024 secara instan.")

        date_val = st.date_input(
            "1. Rentang Tanggal",
            min_value=MIN_DATE,
            max_value=MAX_DATE,
            key="f_date_range",
            help="Pilih rentang tanggal antara 1 Januari s.d. 31 Maret 2024.",
        )
        if isinstance(date_val, (tuple, list)):
            start_date = date_val[0] if len(date_val) >= 1 else MIN_DATE
            end_date = date_val[1] if len(date_val) >= 2 else start_date
        else:
            start_date = end_date = date_val
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        selected_months = months_between(start_date, end_date)

        sel_boroughs = st.multiselect(
            "2. Borough Penjemputan",
            options=BOROUGH_ORDER,
            key="f_boroughs",
            help="Pilih satu atau beberapa wilayah borough NYC TLC.",
        )

        sel_day_type = st.radio(
            "3. Tipe Hari Operasional",
            options=["Semua", "Weekday (Hari Kerja)", "Weekend (Akhir Pekan)"],
            key="f_day_type",
        )

        sel_slots = st.multiselect(
            "4. Kategori Slot Waktu (A1/A5/A6)",
            options=SLOT_ORDER,
            key="f_time_slots",
            help="Berlaku pada grafik berbasis jam/slot waktu & tip.",
        )

        sel_route_type = st.radio(
            "5. Tipe Rute",
            options=["Semua", "Bandara (JFK/LGA/EWR)", "Non-Bandara"],
            key="f_route_type",
        )

        sel_payments = st.multiselect(
            "6. Metode Pembayaran",
            options=PAYMENT_ORDER,
            format_func=lambda code: PAYMENT_LABELS.get(code, str(code)),
            key="f_payment_types",
            help="Berlaku pada KPI utama, tren harian, metode bayar, dan struktur biaya.",
        )

        st.button(
            "Reset Semua Filter",
            on_click=reset_filters,
            width="stretch",
            type="secondary",
        )

        st.divider()
        st.markdown(
            f"**Sumber Data:** NYC TLC Yellow Taxi Q1 2024  \n"
            f"**Gudang Cloud:** `{meta['project']['bq_project']}.{meta['project']['bq_dataset']}`  \n"
            f"**Kubus Dashboard:** `{meta['dashboard_cubes']['total_mb']:.4f} MB` (Apache Parquet)  \n"
            f"**Repositori:** [GitHub NYC Taxi Big Data](https://github.com/ariefff666/nyc-taxi-bigdata-analytics)"
        )

    # ==================== APPLY FILTERS TO CUBES ====================
    weekend_flag: bool | None = None
    if sel_day_type == "Weekday (Hari Kerja)":
        weekend_flag = False
    elif sel_day_type == "Weekend (Akhir Pekan)":
        weekend_flag = True

    airport_flag: bool | None = None
    if sel_route_type == "Bandara (JFK/LGA/EWR)":
        airport_flag = True
    elif sel_route_type == "Non-Bandara":
        airport_flag = False

    def filter_common(df: pd.DataFrame, *, use_months: bool = False, use_slots: bool = False) -> pd.DataFrame:
        mask = pd.Series(True, index=df.index)
        if use_months:
            mask &= df["pickup_month"].isin(selected_months)
        if "PUBorough" in df.columns:
            mask &= df["PUBorough"].isin(sel_boroughs)
        if weekend_flag is not None and "is_weekend" in df.columns:
            mask &= df["is_weekend"] == weekend_flag
        if airport_flag is not None and "is_airport_trip" in df.columns:
            mask &= df["is_airport_trip"] == airport_flag
        if use_slots and "time_slot" in df.columns:
            mask &= df["time_slot"].isin(sel_slots)
        return df.loc[mask].copy()

    daily_f = filter_common(bundle["daily"])
    daily_f = daily_f[
        (daily_f["pickup_date"] >= start_date)
        & (daily_f["pickup_date"] <= end_date)
        & (daily_f["payment_type"].isin(sel_payments))
    ].copy()

    hourly_f = filter_common(bundle["hourly"], use_months=True, use_slots=True)
    zones_f = filter_common(bundle["zones"], use_months=True)
    dist_tip_f = filter_common(bundle["dist_tip"], use_months=True, use_slots=True)
    od_f = filter_common(bundle["od_routes"])

    # ==================== HERO HEADER ====================
    st.markdown(
        f"""
        <div class="hero-banner">
          <div class="hero-title">Dashboard Analitik Mobilitas & Tarif NYC Yellow Taxi — Q1 2024</div>
          <p class="hero-sub">
            Muhammad Arief Pratama (NIM 09021182328020 • Kelas L1 Big Data) •
            Arsitektur Hibrida PySpark 4.3.0 + Apache Parquet + Google BigQuery Sandbox
            (<code>acefile-481917.nyc_taxi_dw</code>)
          </p>
          <div class="hero-pills">
            <span class="pill pill-gold">9.075.541 Trip Bersih (Retensi 94,98%)</span>
            <span class="pill">BigQuery Sandbox 6,52 / 10 GiB • Biaya Rp 0</span>
            <span class="pill">Rentang Aktif: {start_date.strftime('%d %b %Y')} – {end_date.strftime('%d %b %Y')}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Transparansi granularitas jika ada filter yang hanya aktif di sebagian kubus
    partial_notes: list[str] = []
    if not is_full_month_span(start_date, end_date, selected_months):
        partial_notes.append(
            "Filter **Rentang Tanggal parsial** diterapkan presisi per hari pada KPI Utama, Tren Harian (V8a), Metode Pembayaran (V4), dan Struktur Biaya (V7); "
            "sedangkan kubus bergranularitas bulanan (V1 per jam, V3 zona, V5 tip jarak, V6 kemacetan) otomatis mencakup penuh bulan yang bersinggungan "
            f"({', '.join(selected_months) if selected_months else '—'})."
        )
    if len(sel_slots) < len(SLOT_ORDER):
        partial_notes.append(
            "Filter **Slot Waktu** diterapkan langsung pada grafik V1, V5, dan V6; kubus harian/zona/OD menampilkan total seluruh jam."
        )
    if len(sel_payments) < len(PAYMENT_ORDER):
        partial_notes.append(
            "Filter **Metode Pembayaran** aktif pada KPI Utama, V2, V4, V7, dan Tren Harian (V8a); kubus V5 khusus transaksi Credit Card (`payment_type = 1`)."
        )
    if partial_notes:
        st.caption("ℹ️ **Catatan Granularitas Kubus:** " + " | ".join(partial_notes))

    # ==================== KPI CARDS ====================
    base_kpis = meta["overall_kpis"]
    total_trips = int(daily_f["trip_count"].sum()) if not daily_f.empty else 0
    total_rev = float(daily_f["sum_total_amount"].sum()) if not daily_f.empty else 0.0
    total_dist = float(daily_f["sum_distance"].sum()) if not daily_f.empty else 0.0
    total_dur = float(daily_f["sum_duration_min"].sum()) if not daily_f.empty else 0.0
    cc_trips = int(daily_f["cc_trip_count"].sum()) if not daily_f.empty else 0
    cc_fare = float(daily_f["cc_sum_fare"].sum()) if not daily_f.empty else 0.0
    cc_tip = float(daily_f["cc_sum_tip"].sum()) if not daily_f.empty else 0.0

    active_days = int(daily_f["pickup_date"].nunique()) if not daily_f.empty else 0
    pct_of_q1 = safe_div(total_trips, base_kpis["total_trips"], 100.0)
    avg_total = safe_div(total_rev, total_trips)
    avg_dist = safe_div(total_dist, total_trips)
    avg_dur = safe_div(total_dur, total_trips)
    weighted_tip_pct = safe_div(cc_tip, cc_fare, 100.0)
    rev_per_day = safe_div(total_rev, active_days)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            kpi_card_html(
                "Total Perjalanan Bersih",
                fmt_int_id(total_trips),
                f"<b>{fmt_float_id(pct_of_q1, 2)}%</b> dari populasi Q1 2024 • {active_days} hari aktif",
                BLUE,
            ),
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            kpi_card_html(
                "Total Pendapatan",
                fmt_usd_compact(total_rev),
                f"Exact: <b>{fmt_usd_full(total_rev)}</b> • Rata-rata {fmt_usd_compact(rev_per_day)}/hari",
                TEAL,
            ),
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            kpi_card_html(
                "Rata-Rata Tagihan / Trip",
                fmt_usd_full(avg_total),
                f"Jarak <b>{fmt_float_id(avg_dist, 2)} mil</b> • Durasi <b>{fmt_float_id(avg_dur, 2)} mnt</b>",
                GOLD,
            ),
            unsafe_allow_html=True,
        )
    with k4:
        cc_sub = (
            f"Dari <b>{fmt_int_id(cc_trips)}</b> trip Credit Card (Σ tip / Σ fare)"
            if cc_trips > 0
            else "Tidak ada transaksi Credit Card pada filter aktif"
        )
        tip_str = f"{fmt_float_id(weighted_tip_pct, 2)}%" if cc_trips > 0 else "—"
        st.markdown(
            kpi_card_html(
                "Tip Kartu Kredit (Tertimbang)",
                tip_str,
                cc_sub,
                ROSE,
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)

    # ==================== 4 NAVIGATION TABS ====================
    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "📊 Ringkasan & Mobilitas (V1, V2, V8a)",
            "🗺️ Spasial & Rute OD (V3, V8b)",
            "💳 Finansial, Tip & Kemacetan (V4–V7)",
            "⚡ Optimasi BigQuery & Model ML (7.3–7.4)",
        ]
    )

    # -------------------- TAB 1: MOBILITAS --------------------
    with tab1:
        st.subheader("V1. Distribusi Volume & Pendapatan per Jam Operasional (A1)")
        st.markdown(
            '<p class="section-caption">Memetakan ritme permintaan harian 00:00–23:00 beserta intensitas slot waktu.</p>',
            unsafe_allow_html=True,
        )
        if hourly_f.empty:
            show_empty_filter_notice("V1 Distribusi Jam Operasional")
        else:
            col_v1_left, col_v1_right = st.columns([1.85, 1.0])
            with col_v1_left:
                h_agg = (
                    hourly_f.groupby("pickup_hour", as_index=False)[["trip_count", "sum_total_amount"]]
                    .sum()
                    .sort_values("pickup_hour")
                )
                h_agg["rev_m"] = h_agg["sum_total_amount"] / 1e6
                peak_row = h_agg.loc[h_agg["trip_count"].idxmax()]
                bar_colors = [
                    AMBER if hr == int(peak_row["pickup_hour"]) else BLUE for hr in h_agg["pickup_hour"]
                ]
                fig_v1 = make_subplots(specs=[[{"secondary_y": True}]])
                fig_v1.add_trace(
                    go.Bar(
                        x=h_agg["pickup_hour"],
                        y=h_agg["trip_count"],
                        name="Jumlah Perjalanan",
                        marker_color=bar_colors,
                        hovertemplate="Jam %{x:02d}:00<br>Trip: %{y:,.0f}<extra></extra>",
                    ),
                    secondary_y=False,
                )
                fig_v1.add_trace(
                    go.Scatter(
                        x=h_agg["pickup_hour"],
                        y=h_agg["rev_m"],
                        name="Pendapatan (Juta USD)",
                        mode="lines+markers",
                        line=dict(color=ROSE, width=2.5),
                        marker=dict(size=6),
                        hovertemplate="Jam %{x:02d}:00<br>Pendapatan: $%{y:.2f} Jt<extra></extra>",
                    ),
                    secondary_y=True,
                )
                fig_v1.add_annotation(
                    x=int(peak_row["pickup_hour"]),
                    y=float(peak_row["trip_count"]),
                    text=f"Puncak Jam {int(peak_row['pickup_hour']):02d}:00 ({fmt_int_id(peak_row['trip_count'])})",
                    showarrow=True,
                    arrowhead=2,
                    ax=-55,
                    ay=-28,
                    bgcolor="#FEF3C7",
                    bordercolor=GOLD,
                    font=dict(size=11, color=NAVY),
                )
                style_fig(fig_v1, height=380)
                fig_v1.update_xaxes(title_text="Jam Penjemputan (00–23)", dtick=2)
                fig_v1.update_yaxes(title_text="Jumlah Perjalanan", secondary_y=False)
                fig_v1.update_yaxes(title_text="Pendapatan (Juta USD)", secondary_y=True, showgrid=False)
                st.plotly_chart(fig_v1, width="stretch")

            with col_v1_right:
                slot_agg = (
                    hourly_f.groupby("time_slot", as_index=False)[
                        ["trip_count", "sum_total_amount", "sum_distance", "sum_duration_min"]
                    ]
                    .sum()
                )
                slot_agg["hours"] = slot_agg["time_slot"].map(SLOT_HOURS).fillna(1)
                slot_agg["trips_per_hour"] = safe_div(slot_agg["trip_count"], slot_agg["hours"])
                slot_agg["pct_trips"] = safe_div(slot_agg["trip_count"], slot_agg["trip_count"].sum(), 100.0)
                slot_agg["sort_idx"] = slot_agg["time_slot"].map({s: i for i, s in enumerate(SLOT_ORDER)})
                slot_agg = slot_agg.sort_values("sort_idx")

                fig_slot = px.bar(
                    slot_agg,
                    x="trips_per_hour",
                    y="time_slot",
                    orientation="h",
                    text=slot_agg["pct_trips"].map(lambda v: f"{fmt_float_id(v, 1)}% vol"),
                    color="trips_per_hour",
                    color_continuous_scale=["#93C5FD", BLUE, NAVY],
                    labels={"trips_per_hour": "Rata-Rata Trip / Jam", "time_slot": ""},
                    title="Intensitas per Jam menurut Slot Waktu",
                )
                fig_slot.update_traces(textposition="outside", cliponaxis=False)
                fig_slot.update_coloraxes(showscale=False)
                style_fig(fig_slot, height=380, legend_top=False)
                fig_slot.update_yaxes(autorange="reversed")
                fig_slot.update_xaxes(range=[0, float(slot_agg["trips_per_hour"].max()) * 1.25])
                st.plotly_chart(fig_slot, width="stretch")

        st.divider()
        st.subheader("V2. Perbandingan Hari Kerja vs Akhir Pekan & Profil 7 Hari (A2)")
        if daily_f.empty:
            show_empty_filter_notice("V2 Aktivitas Weekday vs Weekend")
        else:
            col_v2_left, col_v2_right = st.columns(2)
            with col_v2_left:
                daytype_df = daily_f.copy()
                daytype_df["Tipe Hari"] = np.where(daytype_df["is_weekend"], "Weekend", "Weekday")
                dt_agg = daytype_df.groupby("Tipe Hari", as_index=False).agg(
                    days=("pickup_date", "nunique"),
                    trips=("trip_count", "sum"),
                    rev=("sum_total_amount", "sum"),
                    dur=("sum_duration_min", "sum"),
                )
                dt_agg["avg_trips_day"] = safe_div(dt_agg["trips"], dt_agg["days"])
                dt_agg["avg_rev_day_m"] = safe_div(dt_agg["rev"], dt_agg["days"]) / 1e6
                dt_agg["avg_dur_min"] = safe_div(dt_agg["dur"], dt_agg["trips"])

                fig_v2a = make_subplots(specs=[[{"secondary_y": True}]])
                fig_v2a.add_trace(
                    go.Bar(
                        x=dt_agg["Tipe Hari"],
                        y=dt_agg["avg_trips_day"],
                        name="Rata-Rata Trip / Hari",
                        marker_color=TEAL,
                        text=dt_agg["avg_trips_day"].map(lambda v: f"{fmt_int_id(v)}/hari"),
                        textposition="outside",
                        offsetgroup=0,
                    ),
                    secondary_y=False,
                )
                fig_v2a.add_trace(
                    go.Bar(
                        x=dt_agg["Tipe Hari"],
                        y=dt_agg["avg_rev_day_m"],
                        name="Pendapatan / Hari (Juta $)",
                        marker_color=GOLD,
                        text=dt_agg["avg_rev_day_m"].map(lambda v: f"${fmt_float_id(v, 2)} Jt"),
                        textposition="outside",
                        offsetgroup=1,
                    ),
                    secondary_y=True,
                )
                style_fig(fig_v2a, height=355)
                fig_v2a.update_layout(barmode="group", title="Normalisasi Harian: Weekday vs Weekend")
                fig_v2a.update_yaxes(
                    title_text="Rata-Rata Trip / Hari",
                    range=[0, max(float(dt_agg["avg_trips_day"].max()) * 1.22, 10)],
                    secondary_y=False,
                )
                fig_v2a.update_yaxes(
                    title_text="Pendapatan / Hari (Juta USD)",
                    range=[0, max(float(dt_agg["avg_rev_day_m"].max()) * 1.22, 0.5)],
                    secondary_y=True,
                    showgrid=False,
                )
                st.plotly_chart(fig_v2a, width="stretch")

            with col_v2_right:
                wd_agg = daily_f.groupby("day_name", as_index=False).agg(
                    days=("pickup_date", "nunique"),
                    trips=("trip_count", "sum"),
                    rev=("sum_total_amount", "sum"),
                )
                wd_agg["avg_trips_day"] = safe_div(wd_agg["trips"], wd_agg["days"])
                wd_agg["order"] = wd_agg["day_name"].map({d: i for i, d in enumerate(DAY_ORDER)})
                wd_agg["hari_id"] = wd_agg["day_name"].map(DAY_ID_MAP).fillna(wd_agg["day_name"])
                wd_agg = wd_agg.sort_values("order")
                top_day = wd_agg.loc[wd_agg["avg_trips_day"].idxmax(), "hari_id"]
                wd_colors = [AMBER if d == top_day else BLUE for d in wd_agg["hari_id"]]

                fig_v2b = go.Figure(
                    go.Bar(
                        x=wd_agg["hari_id"],
                        y=wd_agg["avg_trips_day"],
                        marker_color=wd_colors,
                        text=wd_agg["avg_trips_day"].map(lambda v: f"{fmt_float_id(v / 1000, 1)}k"),
                        textposition="outside",
                        hovertemplate="%{x}<br>Rata-Rata: %{y:,.1f} trip/hari<extra></extra>",
                    )
                )
                style_fig(fig_v2b, height=355, legend_top=False)
                fig_v2b.update_layout(title="Rata-Rata Trip Harian Senin–Minggu")
                fig_v2b.update_yaxes(
                    title_text="Trip / Hari",
                    range=[0, max(float(wd_agg["avg_trips_day"].max()) * 1.18, 10)],
                )
                st.plotly_chart(fig_v2b, width="stretch")

        st.divider()
        st.subheader("V8a. Tren Pergerakan Harian & 7-Day Moving Average (A8)")
        if daily_f.empty:
            show_empty_filter_notice("V8a Tren Harian & MA-7")
        else:
            tr = (
                daily_f.groupby("pickup_date", as_index=False)
                .agg(
                    daily_trips=("trip_count", "sum"),
                    daily_rev=("sum_total_amount", "sum"),
                    is_holiday=("is_us_federal_holiday", "max"),
                )
                .sort_values("pickup_date")
            )
            tr["ma7"] = tr["daily_trips"].rolling(window=7, min_periods=1).mean()
            tr_hol = tr[tr["is_holiday"] == True].copy()
            tr_hol["holiday_label"] = tr_hol["pickup_date"].map(
                lambda d: US_HOLIDAY_NAMES.get(d, d.strftime("%d %b"))
            )

            fig_v8a = go.Figure()
            fig_v8a.add_trace(
                go.Scatter(
                    x=tr["pickup_date"],
                    y=tr["daily_trips"],
                    name="Volume Harian",
                    mode="lines",
                    line=dict(color="#94A3B8", width=1.6),
                    hovertemplate="%{x}<br>Trip: %{y:,.0f}<extra></extra>",
                )
            )
            fig_v8a.add_trace(
                go.Scatter(
                    x=tr["pickup_date"],
                    y=tr["ma7"],
                    name="7-Day Moving Average (MA-7)",
                    mode="lines",
                    line=dict(color=NAVY, width=3.0),
                    hovertemplate="%{x}<br>MA-7: %{y:,.1f}<extra></extra>",
                )
            )
            if not tr_hol.empty:
                fig_v8a.add_trace(
                    go.Scatter(
                        x=tr_hol["pickup_date"],
                        y=tr_hol["daily_trips"],
                        name="Hari Libur Federal AS",
                        mode="markers+text",
                        text=tr_hol["holiday_label"],
                        textposition="bottom center",
                        marker=dict(color=ROSE, size=10, line=dict(color="#FFFFFF", width=1.5)),
                        textfont=dict(size=10, color=ROSE),
                        hovertemplate="%{text}<br>Trip: %{y:,.0f}<extra></extra>",
                    )
                )
            style_fig(fig_v8a, height=370)
            fig_v8a.update_xaxes(title_text="Tanggal Penjemputan")
            fig_v8a.update_yaxes(title_text="Jumlah Perjalanan / Hari")
            st.plotly_chart(fig_v8a, width="stretch")

            st.markdown(
                '<div class="insight-box">'
                "<b>Ringkasan Mobilitas:</b> Volume terpadat per jam terjadi pada <b>Sore Sibuk (16–19)</b> "
                "dengan puncak absolut pukul <b>18:00 (657.668 trip)</b>, sementara hari <b>Kamis</b> menjadi hari tersibuk. "
                "Secara kuartalan, permintaan harian tumbuh <b>+19,82%</b> dari Januari menuju Maret (puncak <b>14 Mar: 129.028 trip</b>), "
                "diselingi penurunan tajam pada tiga hari libur federal Senin (1 Jan, 15 Jan, 19 Feb)."
                "</div>",
                unsafe_allow_html=True,
            )

    # -------------------- TAB 2: SPASIAL & RUTE OD --------------------
    with tab2:
        st.subheader("V3. Konsentrasi Zona Penjemputan & Pangsa Borough (A3)")
        if zones_f.empty:
            show_empty_filter_notice("V3 Zona Penjemputan & Borough")
        else:
            ctrl1, ctrl2 = st.columns([1.2, 1.0])
            with ctrl1:
                top_n_zones = st.slider(
                    "Jumlah Zona Penjemputan Teratas",
                    min_value=5,
                    max_value=20,
                    value=10,
                    step=1,
                )
            with ctrl2:
                zone_metric = st.radio(
                    "Urutkan Zona Berdasarkan",
                    options=["Volume Trip", "Total Pendapatan ($)"],
                    horizontal=True,
                )

            col_z_left, col_z_right = st.columns([1.35, 1.0])
            with col_z_left:
                z_agg = (
                    zones_f.groupby(["PUZone", "PUBorough", "is_airport_trip"], as_index=False)[
                        ["trip_count", "sum_total_amount", "sum_distance"]
                    ]
                    .sum()
                )
                sort_col = "trip_count" if zone_metric == "Volume Trip" else "sum_total_amount"
                z_top = z_agg.sort_values(sort_col, ascending=False).head(top_n_zones).copy()
                z_top["label"] = z_top["PUZone"] + " (" + z_top["PUBorough"] + ")"
                z_top["Segmen"] = np.where(z_top["is_airport_trip"], "Bandara", "Non-Bandara")
                z_top["display_text"] = (
                    z_top["trip_count"].map(fmt_int_id)
                    if zone_metric == "Volume Trip"
                    else z_top["sum_total_amount"].map(fmt_usd_compact)
                )

                fig_v3a = px.bar(
                    z_top,
                    x=sort_col,
                    y="label",
                    color="Segmen",
                    orientation="h",
                    text="display_text",
                    color_discrete_map={"Bandara": GOLD, "Non-Bandara": BLUE},
                    labels={
                        "trip_count": "Jumlah Perjalanan",
                        "sum_total_amount": "Total Pendapatan (USD)",
                        "label": "",
                    },
                    title=f"Top {top_n_zones} Zona Penjemputan ({zone_metric})",
                )
                fig_v3a.update_traces(textposition="outside", cliponaxis=False)
                style_fig(fig_v3a, height=440)
                fig_v3a.update_yaxes(autorange="reversed")
                fig_v3a.update_xaxes(range=[0, float(z_top[sort_col].max()) * 1.24])
                st.plotly_chart(fig_v3a, width="stretch")

            with col_z_right:
                b_agg = (
                    zones_f.groupby("PUBorough", as_index=False)[["trip_count", "sum_total_amount"]]
                    .sum()
                    .sort_values("trip_count", ascending=False)
                )
                b_agg["Pangsa Volume (%)"] = safe_div(b_agg["trip_count"], b_agg["trip_count"].sum(), 100.0)
                b_agg["Pangsa Pendapatan (%)"] = safe_div(
                    b_agg["sum_total_amount"], b_agg["sum_total_amount"].sum(), 100.0
                )
                b_top = b_agg.head(6)
                fig_v3b = go.Figure()
                fig_v3b.add_trace(
                    go.Bar(
                        x=b_top["PUBorough"],
                        y=b_top["Pangsa Volume (%)"],
                        name="Pangsa Volume (%)",
                        marker_color=BLUE,
                        text=b_top["Pangsa Volume (%)"].map(lambda v: f"{fmt_float_id(v, 1)}%"),
                        textposition="outside",
                    )
                )
                fig_v3b.add_trace(
                    go.Bar(
                        x=b_top["PUBorough"],
                        y=b_top["Pangsa Pendapatan (%)"],
                        name="Pangsa Pendapatan (%)",
                        marker_color=TEAL,
                        text=b_top["Pangsa Pendapatan (%)"].map(lambda v: f"{fmt_float_id(v, 1)}%"),
                        textposition="outside",
                    )
                )
                style_fig(fig_v3b, height=440)
                fig_v3b.update_layout(barmode="group", title="Volume vs Pendapatan per Borough")
                fig_v3b.update_yaxes(title_text="Pangsa (%)", range=[0, 108])
                st.plotly_chart(fig_v3b, width="stretch")

        st.divider()
        st.subheader("V8b. Top Rute Origin–Destination (PUZone → DOZone) per Borough (A8)")
        if od_f.empty:
            show_empty_filter_notice("V8b Rute Origin–Destination")
        else:
            avail_od_b = [b for b in BOROUGH_ORDER if b in od_f["PUBorough"].unique()]
            od_c1, od_c2 = st.columns([1.0, 1.0])
            with od_c1:
                od_borough_choice = st.selectbox(
                    "Fokus Borough Asal Rute OD",
                    options=["Semua Borough Terfilter"] + avail_od_b,
                    index=0,
                )
            with od_c2:
                top_n_od = st.slider("Jumlah Rute OD Teratas", min_value=5, max_value=20, value=12, step=1)

            od_sub = od_f if od_borough_choice == "Semua Borough Terfilter" else od_f[od_f["PUBorough"] == od_borough_choice]
            od_agg = (
                od_sub.groupby(["PUBorough", "PUZone", "DOBorough", "DOZone"], as_index=False)[
                    ["trip_count", "sum_distance", "sum_duration_min", "sum_total_amount"]
                ]
                .sum()
                .sort_values("trip_count", ascending=False)
                .head(top_n_od)
                .copy()
            )
            od_agg["Rute"] = od_agg["PUZone"] + " → " + od_agg["DOZone"]
            od_agg["Rata2 Total ($)"] = safe_div(od_agg["sum_total_amount"], od_agg["trip_count"])
            od_agg["Rata2 Jarak (mil)"] = safe_div(od_agg["sum_distance"], od_agg["trip_count"])
            od_agg["Rata2 Durasi (mnt)"] = safe_div(od_agg["sum_duration_min"], od_agg["trip_count"])

            col_od_chart, col_od_tbl = st.columns([1.15, 1.0])
            with col_od_chart:
                fig_v8b = px.bar(
                    od_agg,
                    x="trip_count",
                    y="Rute",
                    color="PUBorough",
                    orientation="h",
                    text=od_agg["trip_count"].map(fmt_int_id),
                    labels={"trip_count": "Jumlah Trip", "Rute": "", "PUBorough": "Borough Asal"},
                    title=f"Top {len(od_agg)} Koridor Origin–Destination",
                )
                fig_v8b.update_traces(textposition="outside", cliponaxis=False)
                style_fig(fig_v8b, height=430)
                fig_v8b.update_yaxes(autorange="reversed")
                fig_v8b.update_xaxes(range=[0, float(od_agg["trip_count"].max()) * 1.24])
                st.plotly_chart(fig_v8b, width="stretch")

            with col_od_tbl:
                od_display = pd.DataFrame(
                    {
                        "Borough Asal": od_agg["PUBorough"],
                        "Koridor Rute": od_agg["Rute"],
                        "Jumlah Trip": od_agg["trip_count"].map(fmt_int_id),
                        "Jarak (mil)": od_agg["Rata2 Jarak (mil)"].map(lambda v: fmt_float_id(v, 2)),
                        "Rata2 Tagihan": od_agg["Rata2 Total ($)"].map(fmt_usd_full),
                        "Pendapatan": od_agg["sum_total_amount"].map(fmt_usd_compact),
                    }
                )
                st.dataframe(od_display, width="stretch", hide_index=True, height=370)
                csv_bytes = od_agg[
                    [
                        "PUBorough",
                        "PUZone",
                        "DOBorough",
                        "DOZone",
                        "trip_count",
                        "Rata2 Jarak (mil)",
                        "Rata2 Durasi (mnt)",
                        "Rata2 Total ($)",
                        "sum_total_amount",
                    ]
                ].to_csv(index=False).encode("utf-8")
                st.download_button(
                    "Unduh Tabel Rute OD (CSV)",
                    data=csv_bytes,
                    file_name="nyc_taxi_top_od_routes.csv",
                    mime="text/csv",
                    width="stretch",
                )

    # -------------------- TAB 3: FINANSIAL, TIP & KEMACETAN --------------------
    with tab3:
        st.subheader("V4. Distribusi Metode Pembayaran: Pangsa Volume vs Pendapatan (A4)")
        if daily_f.empty:
            show_empty_filter_notice("V4 Metode Pembayaran")
        else:
            p_agg = (
                daily_f.groupby(["payment_type", "payment_label"], as_index=False)[
                    ["trip_count", "sum_total_amount", "sum_fare", "sum_tip"]
                ]
                .sum()
                .sort_values("trip_count", ascending=False)
            )
            p_agg["pct_trips"] = safe_div(p_agg["trip_count"], p_agg["trip_count"].sum(), 100.0)
            p_agg["pct_rev"] = safe_div(p_agg["sum_total_amount"], p_agg["sum_total_amount"].sum(), 100.0)
            p_agg["avg_total"] = safe_div(p_agg["sum_total_amount"], p_agg["trip_count"])

            col_v4a, col_v4b = st.columns([0.95, 1.25])
            with col_v4a:
                fig_v4_donut = px.pie(
                    p_agg,
                    names="payment_label",
                    values="trip_count",
                    hole=0.52,
                    color="payment_label",
                    color_discrete_map={
                        "Credit Card": NAVY,
                        "Cash": TEAL,
                        "Flex Fare / Tidak Tercatat": GOLD,
                        "Dispute": ROSE,
                        "No Charge": SLATE,
                    },
                    title="Proporsi Volume per Metode Pembayaran",
                )
                fig_v4_donut.update_traces(textinfo="percent+label", textposition="inside")
                style_fig(fig_v4_donut, height=350, legend_top=False)
                st.plotly_chart(fig_v4_donut, width="stretch")

            with col_v4b:
                fig_v4_bar = go.Figure()
                fig_v4_bar.add_trace(
                    go.Bar(
                        y=p_agg["payment_label"],
                        x=p_agg["pct_trips"],
                        name="Pangsa Volume (%)",
                        orientation="h",
                        marker_color=NAVY,
                        text=p_agg.apply(
                            lambda r: f"{fmt_float_id(r['pct_trips'], 2)}% ({fmt_usd_full(r['avg_total'])})", axis=1
                        ),
                        textposition="outside",
                    )
                )
                fig_v4_bar.add_trace(
                    go.Bar(
                        y=p_agg["payment_label"],
                        x=p_agg["pct_rev"],
                        name="Pangsa Pendapatan (%)",
                        orientation="h",
                        marker_color=TEAL,
                        text=p_agg["pct_rev"].map(lambda v: f"{fmt_float_id(v, 2)}%"),
                        textposition="outside",
                    )
                )
                style_fig(fig_v4_bar, height=350)
                fig_v4_bar.update_layout(barmode="group", title="Pangsa Volume vs Kontribusi Pendapatan (%)")
                fig_v4_bar.update_yaxes(autorange="reversed")
                fig_v4_bar.update_xaxes(title_text="Persentase (%)", range=[0, 108])
                st.plotly_chart(fig_v4_bar, width="stretch")

            st.markdown(
                '<div class="insight-box insight-amber">'
                "<b>Catatan Pencatatan Argometer:</b> Pada Q1 2024 penuh, hanya <b>58 dari 1.250.402</b> trip tunai (Cash) yang mencatat tip positif "
                "karena tip uang tunai tidak terekam terminal TPEP. Oleh karena itu, seluruh evaluasi persentase tip (<b>V5</b>) difokuskan khusus pada transaksi <b>Credit Card</b>."
                "</div>",
                unsafe_allow_html=True,
            )

        st.divider()
        st.subheader("V5. Dinamika Persentase Tip Kartu Kredit: Jarak, Rute Bandara & Jam (A5)")
        col_v5a, col_v5b = st.columns(2)
        with col_v5a:
            if dist_tip_f.empty:
                show_empty_filter_notice("V5a Tip Kartu Kredit per Jarak")
            else:
                show_zero_tip = st.checkbox("Tampilkan Overlay Zero-Tip Rate (%)", value=False)
                dtip = dist_tip_f.copy()
                dtip["Rute"] = np.where(dtip["is_airport_trip"], "Bandara", "Non-Bandara")
                d_agg = dtip.groupby(["Rute", "distance_bucket"], as_index=False)[
                    ["trip_count", "sum_fare", "sum_tip", "zero_tip_count"]
                ].sum()
                d_agg["weighted_tip_pct"] = safe_div(d_agg["sum_tip"], d_agg["sum_fare"], 100.0)
                d_agg["zero_tip_pct"] = safe_div(d_agg["zero_tip_count"], d_agg["trip_count"], 100.0)
                d_agg["order"] = d_agg["distance_bucket"].map({b: i for i, b in enumerate(DIST_ORDER)})
                d_agg = d_agg.sort_values(["order", "Rute"])

                fig_v5a = px.bar(
                    d_agg,
                    x="distance_bucket",
                    y="weighted_tip_pct",
                    color="Rute",
                    barmode="group",
                    text=d_agg["weighted_tip_pct"].map(lambda v: f"{fmt_float_id(v, 1)}%"),
                    color_discrete_map={"Bandara": ROSE, "Non-Bandara": BLUE},
                    labels={"distance_bucket": "Kategori Jarak", "weighted_tip_pct": "Weighted Tip % (Σ tip / Σ fare)"},
                    title="Persentase Tip Tertimbang per Jarak (Credit Card)",
                )
                fig_v5a.update_traces(textposition="outside", cliponaxis=False)
                if show_zero_tip:
                    for rute_name, clr in [("Bandara", AMBER), ("Non-Bandara", NAVY)]:
                        sub_z = d_agg[d_agg["Rute"] == rute_name]
                        if not sub_z.empty:
                            fig_v5a.add_trace(
                                go.Scatter(
                                    x=sub_z["distance_bucket"],
                                    y=sub_z["zero_tip_pct"],
                                    name=f"Zero-Tip % ({rute_name})",
                                    mode="lines+markers",
                                    line=dict(color=clr, width=2.2, dash="dash"),
                                )
                            )
                style_fig(fig_v5a, height=380)
                max_y5 = max(float(d_agg["weighted_tip_pct"].max()), float(d_agg["zero_tip_pct"].max()) if show_zero_tip else 0.0)
                fig_v5a.update_yaxes(range=[0, max(max_y5 * 1.22, 10)])
                st.plotly_chart(fig_v5a, width="stretch")

        with col_v5b:
            if hourly_f.empty or int(hourly_f["cc_trip_count"].sum()) == 0:
                show_empty_filter_notice("V5b Tip Kartu Kredit per Jam")
            else:
                htip = hourly_f.copy()
                htip["Rute"] = np.where(htip["is_airport_trip"], "Bandara", "Non-Bandara")
                ht_agg = (
                    htip.groupby(["Rute", "pickup_hour"], as_index=False)[
                        ["cc_trip_count", "cc_sum_fare", "cc_sum_tip", "cc_zero_tip_count"]
                    ]
                    .sum()
                    .sort_values(["Rute", "pickup_hour"])
                )
                ht_agg["weighted_tip_pct"] = safe_div(ht_agg["cc_sum_tip"], ht_agg["cc_sum_fare"], 100.0)
                fig_v5b = px.line(
                    ht_agg,
                    x="pickup_hour",
                    y="weighted_tip_pct",
                    color="Rute",
                    markers=True,
                    color_discrete_map={"Bandara": ROSE, "Non-Bandara": BLUE},
                    labels={"pickup_hour": "Jam Penjemputan (00–23)", "weighted_tip_pct": "Weighted Tip %"},
                    title="Tren Tip Kartu Kredit per Jam: Bandara vs Non-Bandara",
                )
                style_fig(fig_v5b, height=415)
                fig_v5b.update_xaxes(dtick=2)
                st.plotly_chart(fig_v5b, width="stretch")

        st.divider()
        col_v6, col_v7 = st.columns([1.05, 1.0])
        with col_v6:
            st.subheader("V6. Dampak Kemacetan: Kecepatan vs Tarif/Mil (A6)")
            if hourly_f.empty:
                show_empty_filter_notice("V6 Kemacetan vs Tarif Efektif")
            else:
                stable_mode = st.radio(
                    "Basis Jarak Perhitungan V6",
                    options=["Stabil (Jarak >= 0,5 mil)", "Semua Trip"],
                    horizontal=True,
                )
                use_ge05 = stable_mode.startswith("Stabil")
                dist_col = "ge05_sum_distance" if use_ge05 else "sum_distance"
                dur_col = "ge05_sum_duration_min" if use_ge05 else "sum_duration_min"
                fare_col = "ge05_sum_fare" if use_ge05 else "sum_fare"

                c_agg = (
                    hourly_f.groupby("pickup_hour", as_index=False)[[dist_col, dur_col, fare_col]]
                    .sum()
                    .sort_values("pickup_hour")
                )
                c_agg["speed_mph"] = safe_div(c_agg[dist_col], c_agg[dur_col] / 60.0)
                c_agg["fare_per_mile"] = safe_div(c_agg[fare_col], c_agg[dist_col])

                fig_v6 = make_subplots(specs=[[{"secondary_y": True}]])
                fig_v6.add_trace(
                    go.Scatter(
                        x=c_agg["pickup_hour"],
                        y=c_agg["speed_mph"],
                        name="Kecepatan Tertimbang (mph)",
                        mode="lines+markers",
                        line=dict(color=TEAL, width=2.8),
                    ),
                    secondary_y=False,
                )
                fig_v6.add_trace(
                    go.Scatter(
                        x=c_agg["pickup_hour"],
                        y=c_agg["fare_per_mile"],
                        name="Tarif Efektif ($/mil)",
                        mode="lines+markers",
                        line=dict(color=ROSE, width=2.6),
                        marker=dict(symbol="triangle-up", size=7),
                    ),
                    secondary_y=True,
                )
                style_fig(fig_v6, height=370)
                fig_v6.update_xaxes(title_text="Jam Penjemputan (00–23)", dtick=2)
                fig_v6.update_yaxes(title_text="Kecepatan (mph)", secondary_y=False)
                fig_v6.update_yaxes(title_text="Tarif Efektif ($/mil)", secondary_y=True, showgrid=False)
                st.plotly_chart(fig_v6, width="stretch")
                st.caption(
                    f"Korelasi Pearson Q1 2024 pada trip >= 0,5 mil (`n = 8.744.695`): "
                    f"**r = {fmt_float_id(meta['a6_correlations']['corr_dist_ge05'], 4)}** (makin macet, makin mahal per mil)."
                )

        with col_v7:
            st.subheader("V7. Struktur Komponen Biaya: Bandara vs Non-Bandara (A7)")
            if daily_f.empty:
                show_empty_filter_notice("V7 Struktur Komponen Biaya")
            else:
                show_sub_airports = False
                if bundle["a7_detail"] is not None:
                    show_sub_airports = st.checkbox(
                        "Tampilkan Rincian JFK, LaGuardia & Newark EWR (Baseline Q1 Penuh)",
                        value=False,
                    )

                if show_sub_airports and bundle["a7_detail"] is not None:
                    a7_df = bundle["a7_detail"].copy()
                    plot_df = pd.DataFrame(
                        {
                            "Segmen": a7_df["segment"],
                            "Tarif Dasar": a7_df["avg_fare_usd"],
                            "Tip": a7_df["avg_tip_usd"],
                            "Tol": a7_df["avg_tolls_usd"],
                            "Biaya Kemacetan": a7_df["avg_congestion_usd"],
                            "Biaya Bandara": a7_df["avg_airport_fee_usd"],
                            "Ekstra & Pajak": (
                                a7_df["avg_extra_usd"] + a7_df["avg_mta_tax_usd"] + a7_df["avg_improvement_usd"]
                            ),
                            "Total ($)": a7_df["avg_total_usd"],
                        }
                    ).sort_values("Total ($)", ascending=True)
                else:
                    cost_df = daily_f.copy()
                    cost_df["Segmen"] = np.where(cost_df["is_airport_trip"], "Bandara", "Non-Bandara")
                    c_sum = cost_df.groupby("Segmen", as_index=False)[
                        [
                            "trip_count",
                            "sum_fare",
                            "sum_tip",
                            "sum_tolls",
                            "sum_congestion",
                            "sum_airport_fee",
                            "sum_extra",
                            "sum_mta_tax",
                            "sum_improvement",
                            "sum_total_amount",
                        ]
                    ].sum()
                    plot_df = pd.DataFrame(
                        {
                            "Segmen": c_sum["Segmen"],
                            "Tarif Dasar": safe_div(c_sum["sum_fare"], c_sum["trip_count"]),
                            "Tip": safe_div(c_sum["sum_tip"], c_sum["trip_count"]),
                            "Tol": safe_div(c_sum["sum_tolls"], c_sum["trip_count"]),
                            "Biaya Kemacetan": safe_div(c_sum["sum_congestion"], c_sum["trip_count"]),
                            "Biaya Bandara": safe_div(c_sum["sum_airport_fee"], c_sum["trip_count"]),
                            "Ekstra & Pajak": safe_div(
                                c_sum["sum_extra"] + c_sum["sum_mta_tax"] + c_sum["sum_improvement"],
                                c_sum["trip_count"],
                            ),
                            "Total ($)": safe_div(c_sum["sum_total_amount"], c_sum["trip_count"]),
                        }
                    ).sort_values("Total ($)", ascending=True)

                comp_colors = [
                    ("Tarif Dasar", NAVY),
                    ("Tip", TEAL),
                    ("Tol", GOLD),
                    ("Biaya Kemacetan", BLUE),
                    ("Biaya Bandara", ROSE),
                    ("Ekstra & Pajak", "#94A3B8"),
                ]
                fig_v7 = go.Figure()
                for comp_name, clr in comp_colors:
                    fig_v7.add_trace(
                        go.Bar(
                            y=plot_df["Segmen"],
                            x=plot_df[comp_name],
                            name=comp_name,
                            orientation="h",
                            marker_color=clr,
                        )
                    )
                for _, r in plot_df.iterrows():
                    fig_v7.add_annotation(
                        x=float(r["Total ($)"]),
                        y=r["Segmen"],
                        text=f" {fmt_usd_full(r['Total ($)'])}",
                        showarrow=False,
                        xanchor="left",
                        font=dict(size=11, color=NAVY),
                    )
                style_fig(fig_v7, height=370)
                fig_v7.update_layout(barmode="stack")
                fig_v7.update_xaxes(
                    title_text="Rata-Rata Komponen Biaya / Trip (USD)",
                    range=[0, max(float(plot_df["Total ($)"].max()) * 1.18, 10)],
                )
                st.plotly_chart(fig_v7, width="stretch")

    # -------------------- TAB 4: OPTIMASI BIGQUERY & ML --------------------
    with tab4:
        st.subheader("Ringkasan Pipeline Kualitas Data & Gudang Data BigQuery Sandbox")
        pipe = meta["pipeline_counts"]
        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Baris Mentah (Raw)", fmt_int_id(pipe["raw_rows"]))
        p2.metric("Tersaring Q1 2024", fmt_int_id(pipe["filtered_q1_rows"]), "-21 baris luar cakupan")
        p3.metric("Baris Bersih (Clean)", fmt_int_id(pipe["clean_rows"]), f"Retensi {pipe['retention_pct']}%")
        p4.metric("Penyimpanan BigQuery", f"{fmt_float_id(pipe['bq_total_gib'], 4)} GiB", "Kuota gratis 10 GiB (Rp 0)")

        st.divider()
        col_opt, col_ml = st.columns(2)
        with col_opt:
            st.subheader("Benchmark Optimasi BigQuery (Sub-bab 7.3)")
            b1 = meta["benchmark_summary"]["pair1"]
            b2 = meta["benchmark_summary"]["pair2"]
            bench_df = pd.DataFrame(
                [
                    {"Skenario": "Pair 1: Full Opt (SELECT * vs 5 Kolom)", "Kondisi": "Sebelum Optimasi", "MB": 2662.889},
                    {"Skenario": "Pair 1: Full Opt (SELECT * vs 5 Kolom)", "Kondisi": "Sesudah (Partisi+Cluster)", "MB": 36.292},
                    {"Skenario": "Pair 2: Isolasi Partisi+Cluster (6 Kolom)", "Kondisi": "Sebelum Optimasi", "MB": 508.207},
                    {"Skenario": "Pair 2: Isolasi Partisi+Cluster (6 Kolom)", "Kondisi": "Sesudah (Partisi+Cluster)", "MB": 28.287},
                ]
            )
            fig_bench = px.bar(
                bench_df,
                x="MB",
                y="Skenario",
                color="Kondisi",
                barmode="group",
                orientation="h",
                text=bench_df["MB"].map(lambda v: f"{fmt_float_id(v, 1)} MB"),
                color_discrete_map={"Sebelum Optimasi": ROSE, "Sesudah (Partisi+Cluster)": TEAL},
                labels={"MB": "Data Dipindai Tanpa Cache (MB)", "Skenario": ""},
                title="Reduksi Data Terproses (use_query_cache = False, 3 Run)",
            )
            fig_bench.update_traces(textposition="outside", cliponaxis=False)
            style_fig(fig_bench, height=340)
            fig_bench.update_yaxes(autorange="reversed")
            fig_bench.update_xaxes(range=[0, 3250])
            st.plotly_chart(fig_bench, width="stretch")
            st.markdown(
                f"- **Pair 1:** hemat **{fmt_float_id(b1['mb_saved'], 2)} MB ({b1['bytes_reduction_pct']}%)** per query.\n"
                f"- **Pair 2 (6 kolom identik):** hemat **{fmt_float_id(b2['mb_saved'], 2)} MB ({b2['bytes_reduction_pct']}%)** dengan 24 baris output identik."
            )

        with col_ml:
            st.subheader("Pemodelan Prediksi Tarif PySpark MLlib (Sub-bab 7.4)")
            ml = meta["ml_summary"]
            lr = ml["models"]["LinearRegression"]
            gbt = ml["models"]["GBTRegressor"]
            fi_df = pd.DataFrame(ml["feature_importances"]).sort_values("importance_pct", ascending=True)

            fig_fi = px.bar(
                fi_df,
                x="importance_pct",
                y="feature",
                orientation="h",
                text=fi_df["importance_pct"].map(lambda v: f"{fmt_float_id(v, 2)}%"),
                color_discrete_sequence=[BLUE],
                labels={"importance_pct": "Kontribusi Fitur (%)", "feature": "Fitur Non-Leakage"},
                title="Feature Importance GBTRegressor (Target: total_amount)",
            )
            fig_fi.update_traces(textposition="outside", cliponaxis=False)
            style_fig(fig_fi, height=340, legend_top=False)
            fig_fi.update_xaxes(range=[0, 102])
            st.plotly_chart(fig_fi, width="stretch")

            ml_tbl = pd.DataFrame(
                [
                    {
                        "Model (Sampel 6% = 544.352)": "LinearRegression",
                        "RMSE ($)": fmt_float_id(lr["rmse_usd"], 4),
                        "MAE ($)": fmt_float_id(lr["mae_usd"], 4),
                        "R² Test": fmt_float_id(lr["r2"], 4),
                        "Latih (dtk)": fmt_float_id(lr["train_sec"], 2),
                    },
                    {
                        "Model (Sampel 6% = 544.352)": "GBTRegressor",
                        "RMSE ($)": fmt_float_id(gbt["rmse_usd"], 4),
                        "MAE ($)": fmt_float_id(gbt["mae_usd"], 4),
                        "R² Test": fmt_float_id(gbt["r2"], 4),
                        "Latih (dtk)": fmt_float_id(gbt["train_sec"], 2),
                    },
                ]
            )
            st.dataframe(ml_tbl, width="stretch", hide_index=True)
            st.caption(
                f"GBTRegressor menurunkan MAE sebesar **{ml['gbt_vs_lr']['mae_reduction_pct']}%** (dari `USD 3,36` menjadi `USD 2,93`) "
                "dengan R² > 0,90 menggunakan hanya 7 fitur tanpa kebocoran komponen tagihan."
            )


if __name__ == "__main__":
    main()
