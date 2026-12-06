"""Dashboard Interaktif NYC Yellow Taxi Q1 2024 — Tema Dark 'Manhattan Night'."""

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

# ==================== DARK 'MANHATTAN NIGHT' PALETTE ====================
BG = "#070B14"
SURFACE = "#0E1525"
CARD = "#111A2E"
TEXT = "#F8FAFC"
TEXT_SUB = "#CBD5E1"
MUTED = "#94A3B8"
GRID = "rgba(148, 163, 184, 0.12)"
AXIS_LINE = "rgba(148, 163, 184, 0.24)"

GOLD = "#FBBF24"
AMBER = "#F59E0B"
SKY = "#38BDF8"
TEAL = "#2DD4BF"
ROSE = "#FB7185"
VIOLET = "#A78BFA"
SLATE = "#64748B"
EMERALD = "#34D399"

PLOTLY_CONFIG = {
    "displayModeBar": "hover",
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
}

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

SVG_TRIPS = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M5 17h14v-5l-2-5H7l-2 5z"/><circle cx="7.5" cy="17.5" r="1.5"/>'
    '<circle cx="16.5" cy="17.5" r="1.5"/></svg>'
)
SVG_REV = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<line x1="12" y1="2" x2="12" y2="22"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>'
)
SVG_FARE = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>'
)
SVG_TIP = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>'
)
SVG_TAXI_LOGO = (
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#070B14" '
    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M9 3h6l1 4h3l2 5v5h-2v2h-3v-2H8v2H5v-2H3v-5l2-5h3z"/>'
    '<circle cx="7" cy="14" r="1"/><circle cx="17" cy="14" r="1"/></svg>'
)

CUSTOM_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {{
  font-family: 'Plus Jakarta Sans', 'Inter', 'Segoe UI', Arial, sans-serif;
  color: {TEXT};
}}
code, pre, .mono-val {{
  font-family: 'JetBrains Mono', monospace;
}}
#MainMenu, footer, [data-testid="stDecoration"] {{
  visibility: hidden;
  height: 0;
}}
header[data-testid="stHeader"] {{
  background: transparent;
}}
[data-testid="stAppViewContainer"] {{
  background-color: {BG};
  background-image:
    radial-gradient(ellipse 68% 45% at 8% -5%, rgba(245, 158, 11, 0.10), transparent 65%),
    radial-gradient(ellipse 60% 42% at 94% 0%, rgba(56, 189, 248, 0.09), transparent 60%);
  background-attachment: fixed;
}}
.block-container {{
  padding-top: 1.0rem;
  padding-bottom: 2.0rem;
  max-width: 1460px;
}}

/* Sidebar Dark Glass */
[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #0B1120 0%, {BG} 100%);
  border-right: 1px solid rgba(148, 163, 184, 0.14);
}}
[data-testid="stSidebar"] [data-baseweb="tag"] {{
  background: rgba(245, 158, 11, 0.16) !important;
  border: 1px solid rgba(251, 191, 36, 0.42) !important;
  color: #FEF3C7 !important;
  border-radius: 6px !important;
}}
[data-testid="stSidebar"] [data-baseweb="tag"] span {{
  color: #FEF3C7 !important;
  font-size: 0.77rem !important;
}}

.sb-brand {{
  display: flex;
  align-items: center;
  gap: 0.70rem;
  padding: 0.55rem 0.70rem;
  border-radius: 12px;
  background: rgba(17, 26, 46, 0.85);
  border: 1px solid rgba(251, 191, 36, 0.25);
  margin-bottom: 0.75rem;
}}
.sb-logo {{
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: linear-gradient(135deg, {GOLD} 0%, {AMBER} 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(245, 158, 11, 0.28);
}}
.sb-brand-title {{
  font-weight: 800;
  font-size: 0.96rem;
  letter-spacing: 0.03em;
  color: {TEXT};
  line-height: 1.15;
}}
.sb-brand-sub {{
  font-size: 0.74rem;
  color: {GOLD};
  font-weight: 600;
}}
.sb-status {{
  background: rgba(14, 21, 37, 0.9);
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 8px;
  padding: 0.45rem 0.65rem;
  font-size: 0.76rem;
  color: {TEXT_SUB};
  margin: 0.45rem 0 0.70rem 0;
}}
.sb-source-card {{
  background: rgba(17, 26, 46, 0.72);
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 10px;
  padding: 0.75rem 0.85rem;
  font-size: 0.78rem;
  color: {TEXT_SUB};
  line-height: 1.5;
}}

/* Hero Banner Eksekutif */
.hero-shell {{
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, rgba(17, 26, 46, 0.94) 0%, rgba(11, 17, 32, 0.96) 100%);
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 16px;
  padding: 1.20rem 1.45rem 1.15rem 1.45rem;
  margin-bottom: 1.0rem;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.36);
}}
.hero-top-bar {{
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 3px;
  background: linear-gradient(90deg, {AMBER} 0%, {GOLD} 48%, {SKY} 100%);
}}
.hero-flex {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 1rem;
}}
.hero-eyebrow {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.10em;
  color: {GOLD};
  text-transform: uppercase;
  margin-bottom: 0.25rem;
}}
.hero-title {{
  font-size: 1.62rem;
  font-weight: 800;
  letter-spacing: -0.025em;
  color: {TEXT};
  margin: 0 0 0.30rem 0;
  line-height: 1.2;
}}
.hero-accent {{
  background: linear-gradient(90deg, {GOLD} 0%, #FDE68A 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}}
.hero-sub {{
  font-size: 0.86rem;
  color: {TEXT_SUB};
  margin: 0;
  line-height: 1.45;
}}
.hero-pills {{
  margin-top: 0.65rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}}
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.22rem 0.65rem;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 600;
  background: rgba(148, 163, 184, 0.10);
  color: {TEXT_SUB};
  border: 1px solid rgba(148, 163, 184, 0.22);
}}
.pill-amber {{
  background: rgba(245, 158, 11, 0.16);
  border-color: rgba(251, 191, 36, 0.42);
  color: #FDE68A;
}}
.hero-status-box {{
  background: rgba(7, 11, 20, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.20);
  border-radius: 12px;
  padding: 0.75rem 1.0rem;
  min-width: 215px;
}}
.status-lbl {{
  font-size: 0.71rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: {MUTED};
  font-weight: 700;
}}
.status-main {{
  font-size: 1.32rem;
  font-weight: 800;
  color: {TEXT};
  font-variant-numeric: tabular-nums;
  margin: 0.12rem 0;
}}
.status-live {{
  display: flex;
  align-items: center;
  gap: 0.40rem;
  font-size: 0.74rem;
  color: {EMERALD};
  font-weight: 600;
}}
.live-dot {{
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: {EMERALD};
  box-shadow: 0 0 8px {EMERALD};
  display: inline-block;
}}

/* Modern KPI Cards */
.kpi-card {{
  position: relative;
  overflow: hidden;
  background: linear-gradient(160deg, rgba(17, 26, 46, 0.92) 0%, rgba(12, 19, 34, 0.96) 100%);
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 14px;
  padding: 0.95rem 1.05rem;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
  transition: transform 0.18s ease, border-color 0.18s ease;
  height: 100%;
}}
.kpi-card:hover {{
  transform: translateY(-2px);
  border-color: rgba(251, 191, 36, 0.38);
}}
.kpi-top-line {{
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 3px;
}}
.kpi-hdr {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.45rem;
}}
.kpi-label {{
  font-size: 0.74rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: {MUTED};
}}
.kpi-icon {{
  width: 30px;
  height: 30px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.kpi-val {{
  font-size: 1.78rem;
  font-weight: 800;
  color: {TEXT};
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  line-height: 1.15;
  margin-bottom: 0.35rem;
}}
.kpi-meta {{
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.40rem;
  font-size: 0.77rem;
  color: {TEXT_SUB};
}}
.delta-chip {{
  display: inline-block;
  padding: 0.12rem 0.48rem;
  border-radius: 999px;
  font-size: 0.71rem;
  font-weight: 700;
  font-family: 'JetBrains Mono', monospace;
}}
.delta-up {{ background: rgba(52, 211, 153, 0.16); color: {EMERALD}; border: 1px solid rgba(52, 211, 153, 0.35); }}
.delta-down {{ background: rgba(251, 113, 133, 0.16); color: {ROSE}; border: 1px solid rgba(251, 113, 133, 0.35); }}
.delta-flat {{ background: rgba(148, 163, 184, 0.14); color: {TEXT_SUB}; border: 1px solid rgba(148, 163, 184, 0.25); }}
.kpi-bar-bg {{
  margin-top: 0.55rem;
  height: 4px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.14);
  overflow: hidden;
}}
.kpi-bar-fill {{
  height: 100%;
  border-radius: 999px;
}}

/* Segmented Pill Tabs */
[data-testid="stTabs"] [role="tablist"] {{
  background: {SURFACE};
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 12px;
  padding: 5px;
  gap: 6px;
}}
[data-testid="stTabs"] [role="tab"] {{
  border-radius: 8px;
  padding: 0.46rem 0.92rem;
  color: {MUTED};
  font-weight: 600;
  font-size: 0.87rem;
  border: 1px solid transparent;
}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
  background: rgba(245, 158, 11, 0.16) !important;
  color: #FEF3C7 !important;
  border: 1px solid rgba(251, 191, 36, 0.45) !important;
}}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
  display: none !important;
}}

/* Glass Chart Card Containers */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: rgba(14, 21, 37, 0.78);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(148, 163, 184, 0.16) !important;
  border-radius: 14px !important;
  padding: 0.35rem 0.55rem !important;
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.30);
}}
.chart-hdr {{
  display: flex;
  align-items: center;
  gap: 0.55rem;
  margin-bottom: 0.15rem;
}}
.v-badge {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.70rem;
  font-weight: 700;
  padding: 0.16rem 0.50rem;
  border-radius: 6px;
  background: rgba(245, 158, 11, 0.16);
  color: {GOLD};
  border: 1px solid rgba(251, 191, 36, 0.38);
}}
.chart-title {{
  font-size: 1.03rem;
  font-weight: 700;
  color: {TEXT};
}}
.chart-sub {{
  font-size: 0.80rem;
  color: {MUTED};
  margin-bottom: 0.50rem;
}}

/* Dynamic Insight Banner */
.insight-card {{
  background: rgba(17, 26, 46, 0.88);
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-left: 4px solid {SKY};
  border-radius: 10px;
  padding: 0.80rem 1.05rem;
  margin-top: 0.55rem;
  font-size: 0.88rem;
  color: {TEXT_SUB};
  line-height: 1.55;
}}
.insight-card b {{
  color: {TEXT};
}}
.insight-amber {{
  border-left-color: {GOLD};
  background: rgba(245, 158, 11, 0.08);
}}
.dash-footer {{
  margin-top: 1.5rem;
  padding-top: 0.85rem;
  border-top: 1px solid rgba(148, 163, 184, 0.14);
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  font-size: 0.77rem;
  color: {MUTED};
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
    """Format mata uang USD penuh."""
    return f"${fmt_float_id(val, decimals)}"


def fmt_usd_compact(val: float) -> str:
    """Format ringkas USD jutaan/ribuan untuk KPI card."""
    if abs(val) >= 1_000_000:
        return f"${fmt_float_id(val / 1_000_000, 2)} Jt"
    if abs(val) >= 1_000:
        return f"${fmt_float_id(val / 1_000, 1)} Rb"
    return fmt_usd_full(val, 2)


def safe_div(num: float | pd.Series, den: float | pd.Series, scale: float = 1.0) -> Any:
    """Pembagian aman anti ZeroDivisionError dan NaN (mendukung Series/skalar & Series/Series)."""
    if isinstance(num, pd.Series) or isinstance(den, pd.Series):
        if isinstance(den, pd.Series):
            den_v: Any = den.astype("float64").replace(0.0, np.nan)
        else:
            if den == 0 or pd.isna(den):
                if isinstance(num, pd.Series):
                    return pd.Series(0.0, index=num.index, dtype="float64")
                return 0.0
            den_v = float(den)
        num_v: Any = num.astype("float64") if isinstance(num, pd.Series) else float(num)
        return ((num_v / den_v) * scale).fillna(0.0)
    if den == 0 or pd.isna(den):
        return 0.0
    return (float(num) / float(den)) * scale


def style_fig(fig: go.Figure, height: int = 385, legend_top: bool = True, title: str = "") -> go.Figure:
    """Terapkan tata letak gelap berkelas tinggi untuk seluruh grafik Plotly."""
    top_margin = 72 if (title and legend_top) else (52 if (title or legend_top) else 28)
    legend_cfg = (
        dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(14, 21, 37, 0.72)",
            font=dict(color=TEXT_SUB, size=11),
        )
        if legend_top
        else dict(bgcolor="rgba(14, 21, 37, 0.72)", font=dict(color=TEXT_SUB, size=11))
    )
    layout_kw: dict[str, Any] = dict(
        height=height,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(7, 11, 20, 0.38)",
        font=dict(family="Plus Jakarta Sans, Inter, Segoe UI, sans-serif", color=TEXT_SUB, size=12),
        margin=dict(l=46, r=24, t=top_margin, b=40),
        legend=legend_cfg,
        hoverlabel=dict(bgcolor="#0B1120", bordercolor="#334155", font=dict(color=TEXT, size=12)),
        hovermode="x unified"
        if len(fig.data) > 0 and getattr(fig.data[0], "orientation", "v") != "h" and getattr(fig.data[0], "type", "") != "pie"
        else "closest",
    )
    if title:
        layout_kw["title"] = dict(
            text=title,
            font=dict(size=14, color=TEXT),
            x=0.01,
            y=0.96,
            yanchor="top",
        )
    fig.update_layout(**layout_kw)
    fig.update_xaxes(showgrid=False, linecolor=AXIS_LINE, tickfont=dict(color=MUTED), zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS_LINE, tickfont=dict(color=MUTED), zeroline=False)
    return fig


def chart_header(badge: str, title: str, subtitle: str) -> None:
    """Render header panel grafik terstruktur dengan badge kode analisis."""
    st.markdown(
        f'<div class="chart-hdr"><span class="v-badge">{badge}</span>'
        f'<span class="chart-title">{title}</span></div>'
        f'<div class="chart-sub">{subtitle}</div>',
        unsafe_allow_html=True,
    )


def delta_chip_html(diff: float, suffix: str, ref_label: str, prefix: str = "") -> str:
    """Format delta chip HTML perbandingan metrik terfilter terhadap baseline Q1."""
    if abs(diff) < 0.005:
        return f'<span class="delta-chip delta-flat">= baseline Q1</span> {ref_label}'
    cls = "delta-up" if diff > 0 else "delta-down"
    sign = "+" if diff > 0 else "-"
    return f'<span class="delta-chip {cls}">{sign}{prefix}{fmt_float_id(abs(diff), 2)}{suffix}</span> {ref_label}'


def kpi_card_html(
    title: str,
    value: str,
    meta_html: str,
    accent: str,
    icon_svg: str,
    progress_pct: float | None = None,
) -> str:
    """Render kartu KPI dark-glass dengan ikon SVG, delta chip, dan mini progress bar."""
    bar_html = ""
    if progress_pct is not None:
        clamped = max(0.0, min(100.0, progress_pct))
        bar_html = (
            f'<div class="kpi-bar-bg">'
            f'<div class="kpi-bar-fill" style="width:{clamped:.2f}%; background:{accent};"></div>'
            f"</div>"
        )
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-top-line" style="background: linear-gradient(90deg, {accent}, rgba(255,255,255,0.22));"></div>'
        f'<div class="kpi-hdr"><span class="kpi-label">{title}</span>'
        f'<span class="kpi-icon" style="background: rgba(148,163,184,0.12); color: {accent};">{icon_svg}</span></div>'
        f'<div class="kpi-val">{value}</div>'
        f'<div class="kpi-meta">{meta_html}</div>'
        f"{bar_html}"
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
    """Inisialisasi state filter default bila belum ada."""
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
    """Kembalikan semua filter ke cakupan penuh Q1 2024."""
    st.session_state["f_date_range"] = (MIN_DATE, MAX_DATE)
    st.session_state["f_boroughs"] = BOROUGH_ORDER.copy()
    st.session_state["f_day_type"] = "Semua"
    st.session_state["f_time_slots"] = SLOT_ORDER.copy()
    st.session_state["f_route_type"] = "Semua"
    st.session_state["f_payment_types"] = PAYMENT_ORDER.copy()


def apply_preset(preset_name: str) -> None:
    """Terapkan skenario filter cepat (selalu mereset dimensi lain dulu)."""
    reset_filters()
    if preset_name == "airport":
        st.session_state["f_route_type"] = "Bandara (JFK/LGA/EWR)"
    elif preset_name == "manhattan":
        st.session_state["f_boroughs"] = ["Manhattan"]
    elif preset_name == "weekend":
        st.session_state["f_day_type"] = "Weekend (Akhir Pekan)"


def months_between(start_d: date, end_d: date) -> list[str]:
    """Turunkan daftar string pickup_month dari rentang tanggal."""
    months = []
    for m, label in [(1, "2024-01"), (2, "2024-02"), (3, "2024-03")]:
        m_start = date(2024, m, 1)
        m_end = date(2024, m, 31 if m in (1, 3) else 29)
        if not (end_d < m_start or start_d > m_end):
            months.append(label)
    return months


def is_full_month_span(start_d: date, end_d: date, selected_months: list[str]) -> bool:
    """Periksa apakah rentang tanggal mencakup awal hingga akhir bulan terpilih."""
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
    base_kpis = meta["overall_kpis"]

    # ==================== SIDEBAR NAVIGASI & FILTER ====================
    with st.sidebar:
        st.markdown(
            f'<div class="sb-brand">'
            f'<div class="sb-logo">{SVG_TAXI_LOGO}</div>'
            f'<div><div class="sb-brand-title">NYC TAXI ANALYTICS</div>'
            f'<div class="sb-brand-sub">Q1 2024 • Manhattan Night</div></div></div>',
            unsafe_allow_html=True,
        )

        st.markdown("**Skenario Cepat (Preset)**")
        pr1, pr2 = st.columns(2)
        pr1.button("Full Q1", key="preset_full", on_click=apply_preset, args=("full",), width="stretch")
        pr2.button("Bandara", key="preset_airport", on_click=apply_preset, args=("airport",), width="stretch")
        pr3, pr4 = st.columns(2)
        pr3.button("Manhattan", key="preset_manhattan", on_click=apply_preset, args=("manhattan",), width="stretch")
        pr4.button("Akhir Pekan", key="preset_weekend", on_click=apply_preset, args=("weekend",), width="stretch")

        date_val = st.date_input(
            "1. Rentang Tanggal",
            min_value=MIN_DATE,
            max_value=MAX_DATE,
            key="f_date_range",
            help="Pilih tanggal antara 1 Jan s.d. 31 Mar 2024.",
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
        )
        sel_day_type = st.radio(
            "3. Tipe Hari Operasional",
            options=["Semua", "Weekday (Hari Kerja)", "Weekend (Akhir Pekan)"],
            key="f_day_type",
        )
        sel_slots = st.multiselect(
            "4. Slot Waktu (V1, V5, V6)",
            options=SLOT_ORDER,
            key="f_time_slots",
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
        )

        active_tags: list[str] = []
        if start_date != MIN_DATE or end_date != MAX_DATE:
            active_tags.append("Tanggal")
        if len(sel_boroughs) < len(BOROUGH_ORDER):
            active_tags.append(f"{len(sel_boroughs)} Borough")
        if sel_day_type != "Semua":
            active_tags.append("Weekday" if sel_day_type.startswith("Weekday") else "Weekend")
        if len(sel_slots) < len(SLOT_ORDER):
            active_tags.append(f"{len(sel_slots)} Slot")
        if sel_route_type != "Semua":
            active_tags.append("Bandara" if sel_route_type.startswith("Bandara") else "Non-Bandara")
        if len(sel_payments) < len(PAYMENT_ORDER):
            active_tags.append(f"{len(sel_payments)} Bayar")

        status_text = (
            "Status: <b>Cakupan Penuh Q1 2024</b> (6/6 dimensi)"
            if not active_tags
            else f"Filter Aktif: <b>{', '.join(active_tags)}</b>"
        )
        st.markdown(f'<div class="sb-status">{status_text}</div>', unsafe_allow_html=True)

        st.button(
            "Reset Semua Filter",
            key="btn_reset_all",
            on_click=reset_filters,
            width="stretch",
            type="secondary",
        )

        st.markdown(
            f'<div class="sb-source-card">'
            f"<b>Arsitektur Data</b><br>"
            f"Sumber: NYC TLC Yellow Taxi Q1 2024<br>"
            f"Warehouse: <code>{meta['project']['bq_project']}.{meta['project']['bq_dataset']}</code><br>"
            f"Kubus Lokal: <code>{meta['dashboard_cubes']['total_mb']:.4f} MB</code> Parquet<br>"
            f'Repo: <a href="https://github.com/ariefff666/nyc-taxi-bigdata-analytics" style="color:{GOLD}; text-decoration:none;">ariefff666/nyc-taxi-bigdata-analytics</a>'
            f"</div>",
            unsafe_allow_html=True,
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

    # ==================== HITUNG KPI UTAMA ====================
    total_trips = int(daily_f["trip_count"].sum()) if not daily_f.empty else 0
    total_rev = float(daily_f["sum_total_amount"].sum()) if not daily_f.empty else 0.0
    total_dist = float(daily_f["sum_distance"].sum()) if not daily_f.empty else 0.0
    total_dur = float(daily_f["sum_duration_min"].sum()) if not daily_f.empty else 0.0
    cc_trips = int(daily_f["cc_trip_count"].sum()) if not daily_f.empty else 0
    cc_fare = float(daily_f["cc_sum_fare"].sum()) if not daily_f.empty else 0.0
    cc_tip = float(daily_f["cc_sum_tip"].sum()) if not daily_f.empty else 0.0

    active_days = int(daily_f["pickup_date"].nunique()) if not daily_f.empty else 0
    pct_of_q1 = safe_div(total_trips, base_kpis["total_trips"], 100.0)
    pct_rev_q1 = safe_div(total_rev, base_kpis["total_revenue_usd"], 100.0)
    avg_total = safe_div(total_rev, total_trips)
    avg_dist = safe_div(total_dist, total_trips)
    avg_dur = safe_div(total_dur, total_trips)
    weighted_tip_pct = safe_div(cc_tip, cc_fare, 100.0)
    rev_per_day = safe_div(total_rev, active_days)

    # ==================== HERO HEADER EKSEKUTIF ====================
    st.markdown(
        f'<div class="hero-shell">'
        f'<div class="hero-top-bar"></div>'
        f'<div class="hero-flex">'
        f'<div>'
        f'<div class="hero-eyebrow">BIG DATA ANALYTICS LIFECYCLE • NYC TLC OPEN DATA</div>'
        f'<h1 class="hero-title">Mobilitas & Dinamika Tarif <span class="hero-accent">NYC Yellow Taxi</span> Q1 2024</h1>'
        f'<p class="hero-sub">Muhammad Arief Pratama (NIM 09021182328020 • Kelas L1) • '
        f'Arsitektur Hibrida PySpark 4.3.0 + Apache Parquet + Google BigQuery Sandbox</p>'
        f'<div class="hero-pills">'
        f'<span class="pill pill-amber">9.075.541 Trip Bersih (Retensi 94,98%)</span>'
        f'<span class="pill">BigQuery Sandbox 6,52 / 10 GiB • Rp 0</span>'
        f'<span class="pill">{start_date.strftime("%d %b %Y")} – {end_date.strftime("%d %b %Y")}</span>'
        f"</div></div>"
        f'<div class="hero-status-box">'
        f'<div class="status-lbl">Cakupan Irisan Aktif</div>'
        f'<div class="status-main">{fmt_float_id(pct_of_q1, 2)}% Populasi</div>'
        f'<div class="status-live"><span class="live-dot"></span><span>{active_days} hari aktif • OLAP Parquet</span></div>'
        f"</div></div></div>",
        unsafe_allow_html=True,
    )

    # Transparansi granularitas kubus
    partial_notes: list[str] = []
    if not is_full_month_span(start_date, end_date, selected_months):
        partial_notes.append(
            "Rentang tanggal parsial memfilter presisi harian pada **KPI Utama, V2, V4, V7, dan V8a**; "
            f"kubus bulanan (V1, V3, V5, V6) mencakup bulan {', '.join(selected_months) if selected_months else '—'}."
        )
    if len(sel_slots) < len(SLOT_ORDER):
        partial_notes.append("Slot Waktu aktif pada **V1, V5, dan V6**.")
    if len(sel_payments) < len(PAYMENT_ORDER):
        partial_notes.append("Metode Pembayaran aktif pada **KPI, V2, V4, V7, dan V8a** (V5 khusus Credit Card).")
    if partial_notes:
        st.caption("ℹ️ **Catatan Granularitas Kubus:** " + " | ".join(partial_notes))

    # ==================== 4 KPI CARDS MODERN ====================
    diff_avg_total = (avg_total - base_kpis["avg_total_usd"]) if total_trips > 0 else 0.0
    diff_tip_pct = (weighted_tip_pct - base_kpis["cc_weighted_tip_pct"]) if cc_trips > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            kpi_card_html(
                "Total Perjalanan Bersih",
                fmt_int_id(total_trips),
                f'<span class="delta-chip delta-flat">{fmt_float_id(pct_of_q1, 2)}%</span> porsi Q1 • {active_days} hari',
                SKY,
                SVG_TRIPS,
                progress_pct=pct_of_q1,
            ),
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            kpi_card_html(
                "Total Pendapatan",
                fmt_usd_compact(total_rev),
                f'<span class="delta-chip delta-flat">{fmt_float_id(pct_rev_q1, 2)}%</span> {fmt_usd_compact(rev_per_day)}/hari',
                TEAL,
                SVG_REV,
                progress_pct=pct_rev_q1,
            ),
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            kpi_card_html(
                "Rata-Rata Tagihan / Trip",
                fmt_usd_full(avg_total),
                f"{delta_chip_html(diff_avg_total, '', f'{fmt_float_id(avg_dist, 2)} mil • {fmt_float_id(avg_dur, 1)} mnt', prefix='$')}",
                GOLD,
                SVG_FARE,
            ),
            unsafe_allow_html=True,
        )
    with k4:
        tip_display = f"{fmt_float_id(weighted_tip_pct, 2)}%" if cc_trips > 0 else "—"
        tip_meta = (
            delta_chip_html(diff_tip_pct, " pp", f"{fmt_int_id(cc_trips)} trip CC")
            if cc_trips > 0
            else "Tidak ada transaksi Credit Card"
        )
        st.markdown(
            kpi_card_html(
                "Tip Kartu Kredit (Tertimbang)",
                tip_display,
                tip_meta,
                ROSE,
                SVG_TIP,
            ),
            unsafe_allow_html=True,
        )

    st.markdown('<div style="height: 0.65rem"></div>', unsafe_allow_html=True)

    # ==================== 4 TAB NAVIGASI ====================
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
        with st.container(border=True):
            chart_header(
                "V1 • A1",
                "Distribusi Volume & Pendapatan per Jam serta Intensitas Slot Waktu",
                "Mengidentifikasi jam sibuk operasional (00:00–23:00) dan produktivitas rata-rata trip per jam tiap slot.",
            )
            if hourly_f.empty:
                show_empty_filter_notice("V1 Distribusi Jam Operasional")
            else:
                col_v1_left, col_v1_right = st.columns([1.82, 1.0])
                with col_v1_left:
                    h_agg = (
                        hourly_f.groupby("pickup_hour", as_index=False)[["trip_count", "sum_total_amount"]]
                        .sum()
                        .sort_values("pickup_hour")
                    )
                    h_agg["rev_m"] = h_agg["sum_total_amount"] / 1e6
                    peak_row = h_agg.loc[h_agg["trip_count"].idxmax()]
                    peak_hr = int(peak_row["pickup_hour"])
                    bar_colors = [GOLD if hr == peak_hr else SKY for hr in h_agg["pickup_hour"]]

                    fig_v1 = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_v1.add_trace(
                        go.Bar(
                            x=h_agg["pickup_hour"],
                            y=h_agg["trip_count"],
                            name="Volume Perjalanan",
                            marker=dict(color=bar_colors, cornerradius=5),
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
                            line=dict(color=ROSE, width=2.6),
                            marker=dict(size=6, color=ROSE),
                            fill="tozeroy",
                            fillcolor="rgba(251, 113, 133, 0.08)",
                            hovertemplate="Jam %{x:02d}:00<br>Pendapatan: $%{y:.2f} Jt<extra></extra>",
                        ),
                        secondary_y=True,
                    )
                    fig_v1.add_annotation(
                        x=peak_hr,
                        y=float(peak_row["trip_count"]),
                        text=f"Puncak Jam {peak_hr:02d}:00 ({fmt_int_id(peak_row['trip_count'])})",
                        showarrow=True,
                        arrowhead=2,
                        arrowcolor=GOLD,
                        ax=-68,
                        ay=-44,
                        bgcolor="rgba(245, 158, 11, 0.22)",
                        bordercolor=GOLD,
                        font=dict(size=11, color="#FEF3C7"),
                    )
                    style_fig(fig_v1, height=375)
                    fig_v1.update_xaxes(title_text="Jam Penjemputan (00–23)", dtick=2)
                    fig_v1.update_yaxes(
                        title_text="Jumlah Trip",
                        range=[0, max(float(h_agg["trip_count"].max()) * 1.22, 10)],
                        secondary_y=False,
                    )
                    fig_v1.update_yaxes(title_text="Pendapatan (Juta USD)", secondary_y=True, showgrid=False)
                    st.plotly_chart(fig_v1, width="stretch", config=PLOTLY_CONFIG)

                with col_v1_right:
                    slot_agg = (
                        hourly_f.groupby("time_slot", as_index=False)[["trip_count", "sum_total_amount"]]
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
                        color_continuous_scale=["#1E3A5F", "#0284C7", SKY, GOLD],
                        labels={"trips_per_hour": "Rata-Rata Trip / Jam", "time_slot": ""},
                        title="Intensitas per Jam (4 Slot)",
                    )
                    fig_slot.update_traces(
                        textposition="outside",
                        cliponaxis=False,
                        marker_cornerradius=6,
                        textfont=dict(color=TEXT),
                    )
                    fig_slot.update_coloraxes(showscale=False)
                    style_fig(fig_slot, height=375, legend_top=False, title="Intensitas per Jam (4 Slot)")
                    fig_slot.update_yaxes(autorange="reversed")
                    fig_slot.update_xaxes(range=[0, float(slot_agg["trips_per_hour"].max()) * 1.28])
                    st.plotly_chart(fig_slot, width="stretch", config=PLOTLY_CONFIG)

        with st.container(border=True):
            chart_header(
                "V2 • A2",
                "Perbandingan Hari Kerja vs Akhir Pekan & Profil 7 Hari",
                "Menormalkan total perjalanan dan pendapatan dengan jumlah hari kalender agar bebas bias jumlah hari.",
            )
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
                    )
                    dt_agg["avg_trips_day"] = safe_div(dt_agg["trips"], dt_agg["days"])
                    dt_agg["avg_rev_day_m"] = safe_div(dt_agg["rev"], dt_agg["days"]) / 1e6

                    fig_v2a = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_v2a.add_trace(
                        go.Bar(
                            x=dt_agg["Tipe Hari"],
                            y=dt_agg["avg_trips_day"],
                            name="Rata-Rata Trip / Hari",
                            marker=dict(color=TEAL, cornerradius=6),
                            text=dt_agg["avg_trips_day"].map(lambda v: f"{fmt_int_id(v)}/hr"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                            offsetgroup=0,
                        ),
                        secondary_y=False,
                    )
                    fig_v2a.add_trace(
                        go.Bar(
                            x=dt_agg["Tipe Hari"],
                            y=dt_agg["avg_rev_day_m"],
                            name="Pendapatan / Hari (Juta $)",
                            marker=dict(color=GOLD, cornerradius=6),
                            text=dt_agg["avg_rev_day_m"].map(lambda v: f"${fmt_float_id(v, 2)} Jt"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                            offsetgroup=1,
                        ),
                        secondary_y=True,
                    )
                    style_fig(fig_v2a, height=345, title="Normalisasi Harian: Weekday vs Weekend")
                    fig_v2a.update_layout(barmode="group")
                    fig_v2a.update_yaxes(
                        title_text="Trip / Hari",
                        range=[0, max(float(dt_agg["avg_trips_day"].max()) * 1.24, 10)],
                        secondary_y=False,
                    )
                    fig_v2a.update_yaxes(
                        title_text="Pendapatan / Hari (Juta USD)",
                        range=[0, max(float(dt_agg["avg_rev_day_m"].max()) * 1.24, 0.5)],
                        secondary_y=True,
                        showgrid=False,
                    )
                    st.plotly_chart(fig_v2a, width="stretch", config=PLOTLY_CONFIG)

                with col_v2_right:
                    wd_agg = daily_f.groupby("day_name", as_index=False).agg(
                        days=("pickup_date", "nunique"),
                        trips=("trip_count", "sum"),
                    )
                    wd_agg["avg_trips_day"] = safe_div(wd_agg["trips"], wd_agg["days"])
                    wd_agg["order"] = wd_agg["day_name"].map({d: i for i, d in enumerate(DAY_ORDER)})
                    wd_agg["hari_id"] = wd_agg["day_name"].map(DAY_ID_MAP).fillna(wd_agg["day_name"])
                    wd_agg = wd_agg.sort_values("order")
                    top_day = wd_agg.loc[wd_agg["avg_trips_day"].idxmax(), "hari_id"]
                    wd_colors = [GOLD if d == top_day else SKY for d in wd_agg["hari_id"]]

                    fig_v2b = go.Figure(
                        go.Bar(
                            x=wd_agg["hari_id"],
                            y=wd_agg["avg_trips_day"],
                            marker=dict(color=wd_colors, cornerradius=6),
                            text=wd_agg["avg_trips_day"].map(lambda v: f"{fmt_float_id(v / 1000, 1)}k"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                            hovertemplate="%{x}<br>Rata-Rata: %{y:,.1f} trip/hari<extra></extra>",
                        )
                    )
                    style_fig(fig_v2b, height=345, legend_top=False, title="Rata-Rata Trip Harian Senin–Minggu")
                    fig_v2b.update_yaxes(
                        title_text="Trip / Hari",
                        range=[0, max(float(wd_agg["avg_trips_day"].max()) * 1.20, 10)],
                    )
                    st.plotly_chart(fig_v2b, width="stretch", config=PLOTLY_CONFIG)

        with st.container(border=True):
            chart_header(
                "V8a • A8",
                "Tren Pergerakan Harian & 7-Day Moving Average (MA-7)",
                "Melacak ekspansi kuartalan dan efek penurunan perjalanan pada tiga hari libur federal Senin.",
            )
            if daily_f.empty:
                show_empty_filter_notice("V8a Tren Harian & MA-7")
            else:
                tr = (
                    daily_f.groupby("pickup_date", as_index=False)
                    .agg(
                        daily_trips=("trip_count", "sum"),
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
                        line=dict(color="rgba(148, 163, 184, 0.55)", width=1.6),
                        hovertemplate="%{x}<br>Trip: %{y:,.0f}<extra></extra>",
                    )
                )
                fig_v8a.add_trace(
                    go.Scatter(
                        x=tr["pickup_date"],
                        y=tr["ma7"],
                        name="7-Day Moving Average (MA-7)",
                        mode="lines",
                        line=dict(color=GOLD, width=3.2),
                        fill="tozeroy",
                        fillcolor="rgba(251, 191, 36, 0.07)",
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
                            marker=dict(color=ROSE, size=11, line=dict(color=BG, width=2)),
                            textfont=dict(size=10, color=ROSE),
                            hovertemplate="%{text}<br>Trip: %{y:,.0f}<extra></extra>",
                        )
                    )
                style_fig(fig_v8a, height=350)
                fig_v8a.update_xaxes(title_text="Tanggal Penjemputan")
                fig_v8a.update_yaxes(title_text="Perjalanan / Hari")
                st.plotly_chart(fig_v8a, width="stretch", config=PLOTLY_CONFIG)

        if not hourly_f.empty and not daily_f.empty:
            h_sum = hourly_f.groupby("pickup_hour", as_index=False)["trip_count"].sum()
            pk_hr = h_sum.loc[h_sum["trip_count"].idxmax()]
            d_sum = daily_f.groupby("day_name", as_index=False).agg(days=("pickup_date", "nunique"), trips=("trip_count", "sum"))
            d_sum["avg_d"] = safe_div(d_sum["trips"], d_sum["days"])
            pk_d = d_sum.loc[d_sum["avg_d"].idxmax()]
            day_id = DAY_ID_MAP.get(str(pk_d["day_name"]), str(pk_d["day_name"]))
            max_day = tr.loc[tr["daily_trips"].idxmax()]
            st.markdown(
                f'<div class="insight-card">'
                f"<b>Insight Dinamis Mobilitas:</b> Pada irisan filter aktif, volume perjalanan per jam memuncak di pukul "
                f"<b>{int(pk_hr['pickup_hour']):02d}:00</b> (<b>{fmt_int_id(pk_hr['trip_count'])}</b> trip) dan hari paling sibuk "
                f"adalah <b>{day_id}</b> (<b>{fmt_int_id(pk_d['avg_d'])}</b> trip/hari). Tanggal terpadat dalam rentang aktif "
                f"tercatat pada <b>{max_day['pickup_date'].strftime('%d %b %Y')}</b> dengan <b>{fmt_int_id(max_day['daily_trips'])}</b> trip."
                f"</div>",
                unsafe_allow_html=True,
            )

    # -------------------- TAB 2: SPASIAL & RUTE OD --------------------
    with tab2:
        with st.container(border=True):
            chart_header(
                "V3 • A3",
                "Konsentrasi Zona Penjemputan & Pangsa Borough",
                "Membandingkan pusat permintaan mikro di Manhattan dengan kekuatan pendapatan tinggi dari koridor bandara Queens.",
            )
            if zones_f.empty:
                show_empty_filter_notice("V3 Zona Penjemputan & Borough")
            else:
                ctrl1, ctrl2 = st.columns([1.2, 1.0])
                with ctrl1:
                    top_n_zones = st.slider("Jumlah Zona Penjemputan Teratas", min_value=5, max_value=20, value=10, step=1)
                with ctrl2:
                    zone_metric = st.radio("Urutkan Zona Berdasarkan", options=["Volume Trip", "Total Pendapatan ($)"], horizontal=True)

                col_z_left, col_z_right = st.columns([1.35, 1.0])
                with col_z_left:
                    z_agg = (
                        zones_f.groupby(["PUZone", "PUBorough", "is_airport_trip"], as_index=False)[
                            ["trip_count", "sum_total_amount"]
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
                        color_discrete_map={"Bandara": GOLD, "Non-Bandara": SKY},
                        labels={"trip_count": "Jumlah Perjalanan", "sum_total_amount": "Pendapatan (USD)", "label": ""},
                        title=f"Top {top_n_zones} Zona Penjemputan ({zone_metric})",
                    )
                    fig_v3a.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=5, textfont=dict(color=TEXT))
                    style_fig(fig_v3a, height=430, title=f"Top {top_n_zones} Zona Penjemputan ({zone_metric})")
                    fig_v3a.update_yaxes(autorange="reversed")
                    fig_v3a.update_xaxes(range=[0, float(z_top[sort_col].max()) * 1.25])
                    st.plotly_chart(fig_v3a, width="stretch", config=PLOTLY_CONFIG)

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
                            marker=dict(color=SKY, cornerradius=5),
                            text=b_top["Pangsa Volume (%)"].map(lambda v: f"{fmt_float_id(v, 1)}%"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                        )
                    )
                    fig_v3b.add_trace(
                        go.Bar(
                            x=b_top["PUBorough"],
                            y=b_top["Pangsa Pendapatan (%)"],
                            name="Pangsa Pendapatan (%)",
                            marker=dict(color=TEAL, cornerradius=5),
                            text=b_top["Pangsa Pendapatan (%)"].map(lambda v: f"{fmt_float_id(v, 1)}%"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                        )
                    )
                    style_fig(fig_v3b, height=430, title="Pangsa Volume vs Pendapatan per Borough")
                    fig_v3b.update_layout(barmode="group")
                    fig_v3b.update_yaxes(title_text="Pangsa (%)", range=[0, 112])
                    st.plotly_chart(fig_v3b, width="stretch", config=PLOTLY_CONFIG)

        with st.container(border=True):
            chart_header(
                "V8b • A8",
                "Top Koridor Origin–Destination (PUZone → DOZone)",
                "Menelusuri rute perjalanan antarzona terpopuler lengkap dengan tarif rata-rata dan unduhan CSV.",
            )
            if od_f.empty:
                show_empty_filter_notice("V8b Rute Origin–Destination")
            else:
                avail_od_b = [b for b in BOROUGH_ORDER if b in od_f["PUBorough"].unique()]
                od_c1, od_c2 = st.columns(2)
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

                borough_color_map = {
                    "Manhattan": SKY,
                    "Queens": GOLD,
                    "Brooklyn": TEAL,
                    "Bronx": VIOLET,
                    "Staten Island": ROSE,
                    "EWR": "#F472B6",
                }
                col_od_chart, col_od_tbl = st.columns([1.15, 1.0])
                with col_od_chart:
                    fig_v8b = px.bar(
                        od_agg,
                        x="trip_count",
                        y="Rute",
                        color="PUBorough",
                        orientation="h",
                        text=od_agg["trip_count"].map(fmt_int_id),
                        color_discrete_map=borough_color_map,
                        labels={"trip_count": "Jumlah Trip", "Rute": "", "PUBorough": "Borough Asal"},
                        title=f"Top {len(od_agg)} Koridor Rute Teramai",
                    )
                    fig_v8b.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=5, textfont=dict(color=TEXT))
                    style_fig(fig_v8b, height=430, title=f"Top {len(od_agg)} Koridor Rute Teramai")
                    fig_v8b.update_yaxes(autorange="reversed")
                    fig_v8b.update_xaxes(range=[0, float(od_agg["trip_count"].max()) * 1.25])
                    st.plotly_chart(fig_v8b, width="stretch", config=PLOTLY_CONFIG)

                with col_od_tbl:
                    od_display = pd.DataFrame(
                        {
                            "Borough": od_agg["PUBorough"],
                            "Koridor Rute": od_agg["Rute"],
                            "Trip": od_agg["trip_count"].map(fmt_int_id),
                            "Jarak": od_agg["Rata2 Jarak (mil)"].map(lambda v: f"{fmt_float_id(v, 2)} mil"),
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

        if not zones_f.empty:
            z_all = zones_f.groupby(["PUZone", "PUBorough"], as_index=False)[["trip_count", "sum_total_amount"]].sum()
            top_v = z_all.loc[z_all["trip_count"].idxmax()]
            top_r = z_all.loc[z_all["sum_total_amount"].idxmax()]
            st.markdown(
                f'<div class="insight-card">'
                f"<b>Insight Dinamis Spasial:</b> Pada irisan filter aktif, zona penjemputan teramai secara volume adalah "
                f"<b>{top_v['PUZone']} ({top_v['PUBorough']})</b> sebanyak <b>{fmt_int_id(top_v['trip_count'])}</b> trip, "
                f"sedangkan penyumbang pendapatan tertinggi adalah <b>{top_r['PUZone']} ({top_r['PUBorough']})</b> sebesar "
                f"<b>{fmt_usd_full(top_r['sum_total_amount'])}</b>."
                f"</div>",
                unsafe_allow_html=True,
            )

    # -------------------- TAB 3: FINANSIAL, TIP & KEMACETAN --------------------
    with tab3:
        with st.container(border=True):
            chart_header(
                "V4 • A4",
                "Distribusi Metode Pembayaran: Pangsa Volume vs Pendapatan",
                "Membandingkan kontribusi tiap kanal pembayaran beserta alasan tip tunai tidak terekam argometer TPEP.",
            )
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
                total_p_trips = int(p_agg["trip_count"].sum())

                col_v4a, col_v4b = st.columns([0.95, 1.25])
                with col_v4a:
                    fig_v4_donut = px.pie(
                        p_agg,
                        names="payment_label",
                        values="trip_count",
                        hole=0.58,
                        color="payment_label",
                        color_discrete_map={
                            "Credit Card": SKY,
                            "Cash": TEAL,
                            "Flex Fare / Tidak Tercatat": GOLD,
                            "Dispute": ROSE,
                            "No Charge": VIOLET,
                        },
                        title="Proporsi Volume Pembayaran",
                    )
                    fig_v4_donut.update_traces(
                        textinfo="percent",
                        textposition="inside",
                        marker=dict(line=dict(color=BG, width=2)),
                    )
                    fig_v4_donut.add_annotation(
                        text=f"<b>{fmt_int_id(total_p_trips)}</b><br><span style='font-size:11px;color:#94A3B8'>Total Trip</span>",
                        x=0.5,
                        y=0.5,
                        showarrow=False,
                        font=dict(size=14, color=TEXT),
                    )
                    style_fig(fig_v4_donut, height=350, legend_top=True, title="Proporsi Volume Pembayaran")
                    st.plotly_chart(fig_v4_donut, width="stretch", config=PLOTLY_CONFIG)

                with col_v4b:
                    fig_v4_bar = go.Figure()
                    fig_v4_bar.add_trace(
                        go.Bar(
                            y=p_agg["payment_label"],
                            x=p_agg["pct_trips"],
                            name="Pangsa Volume (%)",
                            orientation="h",
                            marker=dict(color=SKY, cornerradius=5),
                            text=p_agg.apply(
                                lambda r: f"{fmt_float_id(r['pct_trips'], 2)}% ({fmt_usd_full(r['avg_total'])})", axis=1
                            ),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                        )
                    )
                    fig_v4_bar.add_trace(
                        go.Bar(
                            y=p_agg["payment_label"],
                            x=p_agg["pct_rev"],
                            name="Pangsa Pendapatan (%)",
                            orientation="h",
                            marker=dict(color=TEAL, cornerradius=5),
                            text=p_agg["pct_rev"].map(lambda v: f"{fmt_float_id(v, 2)}%"),
                            textposition="outside",
                            textfont=dict(color=TEXT),
                        )
                    )
                    style_fig(fig_v4_bar, height=350, title="Pangsa Volume vs Kontribusi Pendapatan (%)")
                    fig_v4_bar.update_layout(barmode="group")
                    fig_v4_bar.update_yaxes(autorange="reversed")
                    fig_v4_bar.update_xaxes(title_text="Persentase (%)", range=[0, 114])
                    st.plotly_chart(fig_v4_bar, width="stretch", config=PLOTLY_CONFIG)

                st.markdown(
                    '<div class="insight-card insight-amber">'
                    "<b>Catatan Pencatatan Argometer:</b> Pada Q1 2024 penuh, hanya <b>58 dari 1.250.402</b> trip tunai (Cash) yang mencatat tip positif "
                    "karena tip uang tunai tidak terekam terminal TPEP. Oleh karena itu, seluruh analisis persentase tip (<b>V5</b>) difokuskan khusus pada transaksi <b>Credit Card</b>."
                    "</div>",
                    unsafe_allow_html=True,
                )

        with st.container(border=True):
            chart_header(
                "V5 • A5",
                "Dinamika Persentase Tip Kartu Kredit: Jarak, Rute Bandara & Jam",
                "Mengungkap alasan mengapa perjalanan > 10 mil Non-Bandara memiliki tingkat tanpa-tip > 50% sedangkan rute Bandara stabil ~20%.",
            )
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
                        color_discrete_map={"Bandara": ROSE, "Non-Bandara": SKY},
                        labels={"distance_bucket": "Kategori Jarak", "weighted_tip_pct": "Weighted Tip %"},
                        title="Tip Tertimbang per Jarak (Credit Card)",
                    )
                    fig_v5a.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=5, textfont=dict(color=TEXT))
                    if show_zero_tip:
                        for rute_name, clr in [("Bandara", GOLD), ("Non-Bandara", TEXT)]:
                            sub_z = d_agg[d_agg["Rute"] == rute_name]
                            if not sub_z.empty:
                                fig_v5a.add_trace(
                                    go.Scatter(
                                        x=sub_z["distance_bucket"],
                                        y=sub_z["zero_tip_pct"],
                                        name=f"Zero-Tip % ({rute_name})",
                                        mode="lines+markers",
                                        line=dict(color=clr, width=2.4, dash="dash"),
                                    )
                                )
                    style_fig(fig_v5a, height=375, title="Tip Tertimbang per Jarak (Credit Card)")
                    max_y5 = max(
                        float(d_agg["weighted_tip_pct"].max()),
                        float(d_agg["zero_tip_pct"].max()) if show_zero_tip else 0.0,
                    )
                    fig_v5a.update_yaxes(range=[0, max(max_y5 * 1.24, 10)])
                    st.plotly_chart(fig_v5a, width="stretch", config=PLOTLY_CONFIG)

            with col_v5b:
                if hourly_f.empty or int(hourly_f["cc_trip_count"].sum()) == 0:
                    show_empty_filter_notice("V5b Tip Kartu Kredit per Jam")
                else:
                    htip = hourly_f.copy()
                    htip["Rute"] = np.where(htip["is_airport_trip"], "Bandara", "Non-Bandara")
                    ht_agg = (
                        htip.groupby(["Rute", "pickup_hour"], as_index=False)[
                            ["cc_trip_count", "cc_sum_fare", "cc_sum_tip"]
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
                        color_discrete_map={"Bandara": ROSE, "Non-Bandara": SKY},
                        labels={"pickup_hour": "Jam Penjemputan (00–23)", "weighted_tip_pct": "Weighted Tip %"},
                        title="Tren Tip Kartu Kredit per Jam (00–23)",
                    )
                    fig_v5b.update_traces(line=dict(width=2.8), marker=dict(size=6))
                    style_fig(fig_v5b, height=410, title="Tren Tip Kartu Kredit per Jam (00–23)")
                    fig_v5b.update_xaxes(dtick=2)
                    st.plotly_chart(fig_v5b, width="stretch", config=PLOTLY_CONFIG)

        col_v6, col_v7 = st.columns([1.05, 1.0])
        with col_v6:
            with st.container(border=True):
                chart_header(
                    "V6 • A6",
                    "Dampak Kemacetan: Kecepatan vs Tarif/Mil",
                    "Hubungan berbalik arah antara kecepatan rata-rata (mph) dan biaya argometer per mil ($/mil).",
                )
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
                            name="Kecepatan (mph)",
                            mode="lines+markers",
                            line=dict(color=TEAL, width=2.8),
                            marker=dict(size=6),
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
                    style_fig(fig_v6, height=360)
                    fig_v6.update_xaxes(title_text="Jam Penjemputan (00–23)", dtick=2)
                    fig_v6.update_yaxes(title_text="Kecepatan (mph)", secondary_y=False)
                    fig_v6.update_yaxes(title_text="Tarif Efektif ($/mil)", secondary_y=True, showgrid=False)
                    st.plotly_chart(fig_v6, width="stretch", config=PLOTLY_CONFIG)
                    st.caption(
                        f"Korelasi Pearson Q1 2024 pada trip >= 0,5 mil (`n = 8.744.695`): "
                        f"**r = {fmt_float_id(meta['a6_correlations']['corr_dist_ge05'], 4)}** (makin macet, makin mahal per mil)."
                    )

        with col_v7:
            with st.container(border=True):
                chart_header(
                    "V7 • A7",
                    "Struktur Komponen Tagihan: Bandara vs Non-Bandara",
                    "Dekomposisi aditif komponen pembentuk total tagihan rata-rata per perjalanan (USD).",
                )
                if daily_f.empty:
                    show_empty_filter_notice("V7 Struktur Komponen Biaya")
                else:
                    show_sub_airports = False
                    if bundle["a7_detail"] is not None:
                        show_sub_airports = st.checkbox(
                            "Rincian JFK, LaGuardia & Newark EWR (Baseline Q1 Penuh)",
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
                        ("Tarif Dasar", SKY),
                        ("Tip", TEAL),
                        ("Tol", GOLD),
                        ("Biaya Kemacetan", VIOLET),
                        ("Biaya Bandara", ROSE),
                        ("Ekstra & Pajak", SLATE),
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
                            text=f"  {fmt_usd_full(r['Total ($)'])}",
                            showarrow=False,
                            xanchor="left",
                            font=dict(size=11, color=TEXT),
                        )
                    style_fig(fig_v7, height=385)
                    fig_v7.update_layout(barmode="stack")
                    fig_v7.update_xaxes(
                        title_text="Rata-Rata Komponen / Trip (USD)",
                        range=[0, max(float(plot_df["Total ($)"].max()) * 1.20, 10)],
                    )
                    st.plotly_chart(fig_v7, width="stretch", config=PLOTLY_CONFIG)

        if not daily_f.empty:
            top_pay = p_agg.iloc[0]
            seg_c = daily_f.groupby("is_airport_trip", as_index=False)[["trip_count", "sum_total_amount"]].sum()
            seg_c["avg_t"] = safe_div(seg_c["sum_total_amount"], seg_c["trip_count"])
            air_row = seg_c[seg_c["is_airport_trip"] == True]
            non_row = seg_c[seg_c["is_airport_trip"] == False]
            gap_txt = ""
            if not air_row.empty and not non_row.empty:
                a_val = float(air_row["avg_t"].iloc[0])
                n_val = float(non_row["avg_t"].iloc[0])
                ratio = safe_div(a_val, n_val)
                gap_txt = (
                    f" Tagihan rata-rata rute Bandara (<b>{fmt_usd_full(a_val)}</b>) mencapai "
                    f"<b>{fmt_float_id(ratio, 2)}x</b> lipat Non-Bandara (<b>{fmt_usd_full(n_val)}</b>)."
                )
            st.markdown(
                f'<div class="insight-card">'
                f"<b>Insight Dinamis Finansial:</b> Kanal <b>{top_pay['payment_label']}</b> menyumbang "
                f"<b>{fmt_float_id(top_pay['pct_rev'], 2)}%</b> pendapatan ({fmt_usd_compact(top_pay['sum_total_amount'])}) "
                f"dengan rata-rata tagihan <b>{fmt_usd_full(top_pay['avg_total'])}/trip</b>.{gap_txt}"
                f"</div>",
                unsafe_allow_html=True,
            )

    # -------------------- TAB 4: OPTIMASI BIGQUERY & ML --------------------
    with tab4:
        pipe = meta["pipeline_counts"]
        st.markdown("#### Ringkasan Pipeline Kualitas Data & Gudang Data BigQuery Sandbox")
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            st.markdown(
                kpi_card_html("Lapisan Raw (TLC)", fmt_int_id(pipe["raw_rows"]), "3 berkas Parquet ZSTD • Read-only", SKY, SVG_TRIPS),
                unsafe_allow_html=True,
            )
        with f2:
            st.markdown(
                kpi_card_html("Tersaring Q1 2024", fmt_int_id(pipe["filtered_q1_rows"]), "-21 baris di luar jendela Q1", GOLD, SVG_FARE),
                unsafe_allow_html=True,
            )
        with f3:
            st.markdown(
                kpi_card_html("Lapisan Bersih (Clean)", fmt_int_id(pipe["clean_rows"]), f"Retensi {fmt_float_id(pipe['retention_pct'], 2)}% • 0 NULL", TEAL, SVG_TIP),
                unsafe_allow_html=True,
            )
        with f4:
            st.markdown(
                kpi_card_html("BigQuery Sandbox", f"{fmt_float_id(pipe['bq_total_gib'], 4)} GiB", "Dari kuota gratis 10 GiB • Rp 0", ROSE, SVG_REV),
                unsafe_allow_html=True,
            )

        st.markdown('<div style="height: 0.75rem"></div>', unsafe_allow_html=True)
        col_opt, col_ml = st.columns(2)
        with col_opt:
            with st.container(border=True):
                chart_header(
                    "7.3 • BENCHMARK",
                    "Efisiensi Partisi RANGE_BUCKET & Clustering BigQuery",
                    "Perbandingan pemindaian tanpa cache (use_query_cache = False, rata-rata 3 run) pada fact_taxi_trips vs baseline unoptimized.",
                )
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
                )
                fig_bench.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=5, textfont=dict(color=TEXT))
                style_fig(fig_bench, height=330)
                fig_bench.update_yaxes(autorange="reversed")
                fig_bench.update_xaxes(range=[0, 3350])
                st.plotly_chart(fig_bench, width="stretch", config=PLOTLY_CONFIG)
                st.markdown(
                    f"- **Pair 1 (Full Optimization):** hemat **{fmt_float_id(b1['mb_saved'], 2)} MB ({b1['bytes_reduction_pct']}%)** per query.\n"
                    f"- **Pair 2 (6 kolom identik):** hemat **{fmt_float_id(b2['mb_saved'], 2)} MB ({b2['bytes_reduction_pct']}%)** dengan 24 baris output identik."
                )

        with col_ml:
            with st.container(border=True):
                chart_header(
                    "7.4 • MLLIB",
                    "Prediksi Tarif Total PySpark MLlib (7 Fitur Non-Leakage)",
                    "Evaluasi pada sampel acak terkontrol 6% (n = 544.352: 435.355 latih / 108.997 uji) tanpa fitur bocoran harga.",
                )
                ml = meta["ml_summary"]
                lr = ml["models"]["LinearRegression"]
                gbt = ml["models"]["GBTRegressor"]
                fi_df = pd.DataFrame(ml["feature_importances"]).sort_values("importance_pct", ascending=True)
                fi_colors = [GOLD if f == "trip_distance" else SKY for f in fi_df["feature"]]

                fig_fi = go.Figure(
                    go.Bar(
                        x=fi_df["importance_pct"],
                        y=fi_df["feature"],
                        orientation="h",
                        marker=dict(color=fi_colors, cornerradius=5),
                        text=fi_df["importance_pct"].map(lambda v: f"{fmt_float_id(v, 2)}%"),
                        textposition="outside",
                        textfont=dict(color=TEXT),
                    )
                )
                style_fig(fig_fi, height=280, legend_top=False, title="Feature Importance GBTRegressor (%)")
                fig_fi.update_xaxes(title_text="Kontribusi (%)", range=[0, 102])
                st.plotly_chart(fig_fi, width="stretch", config=PLOTLY_CONFIG)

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

    st.markdown(
        '<div class="dash-footer">'
        "<span>NYC TLC Trip Record Data (Q1 2024) • Google BigQuery Sandbox (Rp 0) • PySpark 4.3.0 & Plotly</span>"
        "<span>Muhammad Arief Pratama (09021182328020) • MIT License</span>"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
