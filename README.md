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
| **Tautan Dashboard** | _Menunggu deploy Streamlit Community Cloud (siap dijalankan lokal via `streamlit run dashboard/app.py`)_ |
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
│   ├── presentasi/          # blueprint_desain_slide_ppt.md & slide_beamer.tex
│   ├── video_demo/          # panduan_narasi_video_dan_presentasi.md
│   └── viva/                # viva_cheat_sheet.md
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
| **Fase 8** | Tahap 8 — Dashboard Interaktif Streamlit & Plotly + Konfigurasi Cloud (Bab 8) | Selesai (Lokal — Menunggu URL Cloud) |
| **Fase 9** | Tahap 9 — Insight, Ringkasan Eksekutif, Pustaka IEEE & Lampiran (Bab 9) | Menunggu |
| **Fase 10** | Pembuatan & Pemolesan Laporan Microsoft Word (`.docx`) dari Template | Menunggu |
| **Fase 11** | Paket Presentasi (`blueprint_desain_slide_ppt.md`, `slide_beamer.tex`), `panduan_narasi_video_dan_presentasi.md`, & `viva_cheat_sheet.md` | Menunggu |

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

## Lisensi & Atribusi Data

- **Kode Sumber & Dokumentasi:** Seluruh skrip pipeline, dashboard, dan dokumentasi proyek di repository ini dilisensikan di bawah **MIT License** (lihat [LICENSE](LICENSE)).
- **Dataset:** Dataset bersumber dari **NYC Taxi and Limousine Commission (TLC)** Trip Record Data (`https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page`) di bawah ketentuan **NYC Open Data Terms of Use** (data publik terbuka untuk kepentingan analitik dan edukasi tanpa informasi identitas pribadi penumpang/pengemudi).
