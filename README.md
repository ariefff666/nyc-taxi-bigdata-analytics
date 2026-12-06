# Analisis Pola Mobilitas Perkotaan, Dinamika Tarif, dan Perilaku Pemberian Tip pada NYC Yellow Taxi Trip Records Menggunakan Arsitektur Hibrida PySpark, Google BigQuery, dan Streamlit

Proyek Individu Mata Kuliah **Analisis Big Data** — mengikuti 9 Tahap Siklus Analitik Big Data dari identifikasi masalah hingga pemanfaatan hasil.

## Informasi Proyek

| Atribut | Keterangan |
| :--- | :--- |
| **Nama & NIM** | Muhammad Arief Pratama (`09021182328020`) |
| **Program Studi / Kelas** | Teknik Informatika / Kelas L1 Big Data |
| **Dosen Pengampu** | Mukhlis Febriady |
| **Tanggal Pengumpulan** | 13 Desember 2026 |
| **Jalur Teknologi** | Jalur C (Hibrida): PySpark + Apache Parquet + Google BigQuery Sandbox + Streamlit & Plotly |
| **Dataset** | NYC Yellow Taxi Trip Records Q1 2024 (Jan–Mar 2024) + Taxi Zone Lookup (NYC TLC Public Data) |
| **Tautan Dashboard** | [https://nyc-taxi-bigdata-analytics.streamlit.app/](https://nyc-taxi-bigdata-analytics.streamlit.app/) |
| **Tautan Video Demo** | _Akan diisi setelah Fase 11_ |

## Ringkasan Arsitektur

```text
NYC TLC Source (Parquet + Zone CSV)
   └──► Raw Layer (data/raw/ — utuh tidak diubah)
           └──► Processing (PySpark: Initial Filter, Validation & Cleaning)
                   └──► Clean & Analytics Layer (Parquet + BigQuery Sandbox Partitioned/Clustered)
                           └──► Interactive Dashboard (Streamlit & Plotly)
```

## Struktur Folder Repository

```text
nyc-taxi-bigdata-analytics/
├── data/
│   ├── raw/                 # Data mentah NYC TLC (di-ignore Git)
│   ├── filtered/            # Data hasil penyaringan awal Q1 2024 (di-ignore Git)
│   ├── clean/               # Data bersih hasil PySpark (di-ignore Git)
│   └── analytics/           # Tabel analitik lokal (di-ignore Git)
├── src/
│   ├── acquisition/         # Skrip unduh, profiling awal, & filter cakupan
│   ├── storage/             # Setup BigQuery Sandbox & unggah lapisan data
│   ├── cleaning/            # Pipeline validasi & pembersihan PySpark
│   ├── aggregation/         # Feature engineering, JOIN zona/kalender, partisi
│   ├── analysis/            # Query A1–A8 & benchmark optimasi BigQuery
│   └── ml/                  # Pemodelan regresi tarif PySpark MLlib
├── dashboard/
│   ├── app.py               # Aplikasi Streamlit + Plotly interaktif (Fase 8)
│   ├── data/                # Agregasi ringan (< 10 MB) untuk deployment cepat
│   └── requirements.txt     # Dependensi ringan khusus Streamlit Cloud
├── outputs/
│   ├── metrics/             # Log metrik JSON per tahap
│   ├── figures/             # Diagram arsitektur & grafik statis
│   ├── screenshots/         # Bukti BigQuery & dashboard
│   └── tables/              # Tabel hasil query A1–A8 (CSV)
├── report/
│   └── drafts/              # Draf terstruktur Bab 1–9 (JSON) & laporan Word final
├── scripts/                 # Utilitas otomasi (mis. generate_report.py)
├── deliverables/
│   ├── presentasi/          # Catatan desain presentasi lokal (di-ignore Git)
│   ├── video_demo/          # Naskah panduan video demo lokal (di-ignore Git)
│   └── viva/                # Catatan latihan Viva lokal (di-ignore Git)
├── .gitignore
├── requirements.txt         # Dependensi penuh pipeline lokal
└── README.md
```

## Peta Progres Tahapan (Fase 0 – Fase 11)

| Fase | Cakupan & Artefak Utama | Status |
| :--- | :--- | :--- |
| **Fase 0** | Inisialisasi workspace, `.gitignore`, dependensi, `README.md`, & repo Git | Selesai |
| **Fase 1** | Tahap 1 — Evaluasi Kasus & Definisi Masalah (Bab 1) | Selesai |
| **Fase 2** | Tahap 2 — Identifikasi Data, Bukti 5V, & Data Dictionary Awal (Bab 2) | Selesai |
| **Fase 3** | Tahap 3 — Akuisisi Data & Penyaringan Awal (Bab 3) | Selesai |
| **Fase 4** | Tahap 4 — Ekstraksi, Penyimpanan Multi-Layer, BigQuery & Diagram (Bab 4) | Selesai |
| **Fase 5** | Tahap 5 — Validasi & Pembersihan Data PySpark (Bab 5) | Selesai |
| **Fase 6** | Tahap 6 — Agregasi, Fitur Turunan, JOIN & Desain Partisi (Bab 6) | Selesai |
| **Fase 7** | Tahap 7 — 8 Analisis BigQuery, Benchmark Optimasi & Model ML (Bab 7) | Selesai |
| **Fase 8** | Tahap 8 — Dashboard Interaktif Streamlit & Plotly + Deploy Streamlit Cloud (Bab 8) | Selesai |
| **Fase 9** | Tahap 9 — Insight, Ringkasan Eksekutif, Pustaka IEEE & Lampiran (Bab 9) | Selesai |
| **Fase 10** | Pembuatan & Pemolesan Laporan Microsoft Word (`.docx`) dari Template | Selesai |
| **Fase 11** | Paket Persiapan Presentasi, Narasi Video Demo 3 Menit, Viva Cheat Sheet & `README` Final | Selesai (catatan persiapan disimpan lokal) |

## Catatan Environment & Instalasi

- **Runtime lokal target:** Python `3.13` + Oracle JDK `21` (membutuhkan `pyspark>=4.0.0` pada `requirements.txt`).
- **Target BigQuery Sandbox:** Project `acefile-481917` (dataset terisolasi `nyc_taxi_dw`, lokasi `US`). Salin `.env.example` menjadi `.env` dan simpan kunci Service Account JSON lokal sebagai `gcp-key.json` (otomatis diabaikan `.gitignore`).
- **Instalasi penuh (pipeline lokal):**
  ```bash
  pip install -r requirements.txt
  ```
- **Instalasi ringan (khusus dashboard Streamlit):**
  ```bash
  pip install -r dashboard/requirements.txt
  streamlit run dashboard/app.py
  ```

## Highlight Hasil Utama (Q1 2024)

| Dimensi | Temuan Terverifikasi |
| :--- | :--- |
| **Skala & Retensi Data** | `9.554.778` baris mentah (`152,96 MB` ZSTD) → `9.554.757` Q1 (`-21`) → **`9.075.541` baris bersih** (`94,9845%` retensi, `0` sel NULL) |
| **Pendapatan & Mobilitas** | Total pendapatan **`$249.504.323,43`** (`$27,49/trip`, `3,31 mil`, `15,57 menit`); puncak jam `18:00` (`657.668` trip) & hari Kamis (`113.079,8/hari`) |
| **Asimetri Bandara vs Kota** | Rute Bandara (`9,97%` volume) menyumbang **`28,12%` pendapatan (`$70,17 Jt`)**; tagihan `$77,53` vs `$21,95`; EWR termahal `$122,50/trip` |
| **Kemacetan & Tip** | Siang Weekday paling lambat (**`9,50 mph`**, `$6,02/mil`; `r = -0,5921` pada trip `>= 0,5` mil); Non-Bandara `> 10` mil mencatat *zero-tip* `50,60%–59,01%` |
| **Optimasi BigQuery Sandbox** | Penyimpanan fisik Capacitor **`169,39 MB`** (dari `2,6 GB` logis); partisi `RANGE_BUCKET` + clustering memangkas scan **`-98,64%`** (Pair 1) dan **`-94,43%`** (Pair 2) tanpa cache |
| **Pemodelan PySpark MLlib** | Sampel 6% (`544.352` baris, 7 fitur non-leakage): `LinearRegression` `R² = 0,9036` (`RMSE $6,5777`), `GBTRegressor` menurunkan **MAE `-12,77%`** ke **`$2,9334`** (`trip_distance 84,83%`) |
| **Dashboard Publik** | 5 kubus Parquet + `metadata.json` hanya **`0,4894 MB`** di [`https://nyc-taxi-bigdata-analytics.streamlit.app/`](https://nyc-taxi-bigdata-analytics.streamlit.app/) |

## Urutan Reproduksi Pipeline

```bash
# 1. Pasang dependensi & siapkan .env / gcp-key.json (lihat .env.example)
pip install -r requirements.txt

# 2. Tahap 2–3: Akuisisi data resmi NYC TLC, profiling 5V, dan filter awal Q1 2024
python src/acquisition/download_data.py
python src/acquisition/profile_raw.py
python src/acquisition/initial_filter.py

# 3. Tahap 5: Validasi & pembersihan PySpark (menghasilkan 9.075.541 baris bersih)
python src/cleaning/clean_taxi_data.py
python src/cleaning/plot_cleaning_funnel.py

# 4. Tahap 4 & 6: Setup BigQuery Sandbox, muat Clean Parquet, & bangun fact_taxi_trips (RANGE_BUCKET)
python src/storage/setup_bigquery.py
python src/storage/generate_architecture_diagram.py
python src/aggregation/build_analytics_table.py

# 5. Tahap 7: Eksekusi 8 query A1–A8, benchmark optimasi, MLlib, grafik & metadata dashboard
python src/analysis/run_analyses.py
python src/analysis/benchmark_optimization.py
python src/ml/train_fare_model.py
python src/analysis/plot_stage7_figures.py
python src/analysis/build_dashboard_metadata.py

# 6. Tahap 8 & 10: Jalankan dashboard lokal (tanpa gcp-key.json) & susun laporan Word
streamlit run dashboard/app.py
python scripts/generate_report.py
python scripts/audit_report.py
```

## Lisensi & Atribusi Data

- **Kode Sumber & Dokumentasi:** Seluruh skrip pipeline, dashboard, dan dokumentasi proyek di repository ini dilisensikan di bawah **MIT License** (lihat [LICENSE](LICENSE)).
- **Dataset:** Dataset bersumber dari **NYC Taxi and Limousine Commission (TLC)** Trip Record Data (`https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page`) di bawah ketentuan **NYC Open Data Terms of Use** (data publik terbuka untuk kepentingan analitik dan edukasi tanpa informasi identitas pribadi penumpang/pengemudi).
