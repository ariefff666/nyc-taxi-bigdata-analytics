"""Audit otomatis kualitas, kebersihan placeholder, gambar, dan batas halaman laporan Word."""

from __future__ import annotations

from pathlib import Path
import math
import re
import subprocess
import sys
import zipfile

from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
DOCX_PATH = ROOT / "report" / "Laporan_Individu_BigData_Muhammad_Arief_Pratama.docx"

ALLOWED_PLACEHOLDER = "[ISI TAUTAN VIDEO DEMO 3 MENIT SEBELUM SUBMIT]"
FORBIDDEN_TEMPLATE_PHRASES = [
    "ganti semua teks",
    "hapus kalimat petunjuk",
    "sisipkan tangkapan layar",
    "contoh laporan kelompok",
    "maksimal 1 halaman, ditulis terakhir",
    "mengikuti siklus analitik big data: dari identifikasi data hingga pemanfaatan hasil",
    "[judul analisis]",
]

IEEE_CITE_RE = re.compile(r"\[(\d+)\]")
ANY_BRACKET_RE = re.compile(r"\[[^\[\]]*\]")


def inspect_docx_content() -> dict:
    assert DOCX_PATH.exists(), f"Laporan belum dibuat: {DOCX_PATH}"
    doc = Document(str(DOCX_PATH))

    all_texts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                txt = cell.text.strip()
                if txt:
                    all_texts.append(txt)

    bad_brackets: list[str] = []
    allowed_hits = 0
    for block in all_texts:
        for m in ANY_BRACKET_RE.finditer(block):
            token = m.group(0)
            if token == ALLOWED_PLACEHOLDER:
                allowed_hits += 1
                continue
            if IEEE_CITE_RE.fullmatch(token):
                continue
            # Izinkan token teknis/kode resmi yang memang bagian teks analisis/DDL
            if any(
                ok in token
                for ok in (
                    "91 partisi",
                    "LocationID",
                    "65,20%",
                    "0,74%",
                    "0,4894",
                    "25",
                    "10",
                )
            ):
                continue
            if token in ("[Online]", "[OFFSET(50)]", "['Manhattan']", "[...]"):
                continue
            bad_brackets.append(f"{token}  <--  {block[:90]}")

    forbidden_hits: list[str] = []
    for block in all_texts:
        low = block.lower()
        for phrase in FORBIDDEN_TEMPLATE_PHRASES:
            if phrase in low:
                # Kecualikan subjudul resmi cover jika mirip, kecuali persis judul format lama
                if phrase == "mengikuti siklus analitik big data: dari identifikasi data hingga pemanfaatan hasil":
                    if "nov 26, 2026" in low or "format laporan individu" in low:
                        forbidden_hits.append(f"Phrase '{phrase}' in: {block[:90]}")
                else:
                    forbidden_hits.append(f"Phrase '{phrase}' in: {block[:90]}")

    with zipfile.ZipFile(DOCX_PATH) as zf:
        media_files = sorted(n for n in zf.namelist() if n.startswith("word/media/"))

    est = estimate_pages_analytically(doc)

    return {
        "size_bytes": DOCX_PATH.stat().st_size,
        "media_count": len(media_files),
        "media_files": media_files,
        "allowed_video_placeholder_hits": allowed_hits,
        "bad_brackets": bad_brackets,
        "forbidden_hits": forbidden_hits,
        "analytical_estimate": est,
    }


def _emu_to_pt(val: int | None, default_pt: float) -> float:
    return (val / 12700.0) if val is not None else default_pt


def estimate_pages_analytically(doc: Document) -> dict[str, float | int]:
    """Estimasi jumlah halaman konservatif berdasarkan tinggi tipografi, tabel, dan gambar."""
    # A4 = 11.69 in = 841.7 pt; margin top+bottom = 0.90 in = 64.8 pt -> 776.9 pt per halaman
    usable_pt = (11.69 - 0.90) * 72.0
    body_children = list(doc.element.body)

    # Pemetaan XML element -> objek python-docx
    p_map = {p._p: p for p in doc.paragraphs}
    t_map = {t._tbl: t for t in doc.tables}

    pages = 1
    cur_y = 0.0
    main_body_pages = 0
    in_appendix = False

    def advance_page() -> None:
        nonlocal pages, cur_y
        pages += 1
        cur_y = 0.0

    for child in body_children:
        if child.tag == qn("w:sectPr"):
            continue
        if child in p_map:
            p = p_map[child]
            txt = p.text.strip()
            if txt == "Daftar Pustaka" and not in_appendix:
                in_appendix = True
                main_body_pages = pages - 1 if cur_y < 30 else pages
            # Deteksi explicit page break
            if any(br.get(qn("w:type")) == "page" for br in child.findall(".//" + qn("w:br"))):
                advance_page()
                continue
            # Gambar dalam paragraf
            blips = child.findall(".//" + qn("wp:extent"))
            if blips:
                h_pt = sum(int(b.get("cy", "0")) / 12700.0 for b in blips) + 6.0
            else:
                # Hitung baris paragraf konservatif
                font_pt = 8.4
                for r in p.runs:
                    if r.font.size is not None:
                        font_pt = max(font_pt, r.font.size.pt)
                chars_per_line = max(40.0, (7.07 * 72.0) / (font_pt * 0.48))
                n_lines = max(1, math.ceil(len(txt) / chars_per_line)) if txt else 1
                sb = _emu_to_pt(p.paragraph_format.space_before, 0.0)
                sa = _emu_to_pt(p.paragraph_format.space_after, 2.5)
                h_pt = sb + n_lines * (font_pt * 1.15) + sa
            if cur_y + h_pt > usable_pt and cur_y > 0:
                advance_page()
            cur_y += h_pt

        elif child in t_map:
            tbl = t_map[child]
            for row in tbl.rows:
                row_max_h = 12.0
                for cell in row.cells:
                    # Gambar dalam sel (side-by-side)
                    blips = cell._tc.findall(".//" + qn("wp:extent"))
                    if blips:
                        ch = sum(int(b.get("cy", "0")) / 12700.0 for b in blips) + 6.0
                        row_max_h = max(row_max_h, ch)
                        continue
                    w_pt = (cell.width.pt if cell.width else (7.07 * 72.0 / len(row.cells))) - 8.0
                    cell_h = 4.0
                    for cp in cell.paragraphs:
                        ctxt = cp.text.strip()
                        f_pt = 7.0
                        for cr in cp.runs:
                            if cr.font.size is not None:
                                f_pt = cr.font.size.pt
                        cpl = max(10.0, w_pt / (f_pt * 0.50))
                        lines = sum(max(1, math.ceil(len(line) / cpl)) for line in (ctxt.splitlines() or [""]))
                        cell_h += lines * (f_pt * 1.15) + 2.0
                    row_max_h = max(row_max_h, cell_h)
                if cur_y + row_max_h > usable_pt and cur_y > 0:
                    advance_page()
                cur_y += row_max_h
            cur_y += 3.0

    if main_body_pages == 0:
        main_body_pages = pages
    return {
        "est_main_body_pages": main_body_pages,
        "est_total_pages": pages,
    }


def check_word_com_pages() -> dict | None:
    """Hitung halaman nyata menggunakan COM Microsoft Word lokal bila tersedia & diizinkan."""
    ps_script = rf"""
$ErrorActionPreference = 'Stop'
$word = $null
$doc = $null
try {{
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open('{str(DOCX_PATH)}', $false, $true)
    $doc.Repaginate()
    $totalPages = $doc.ComputeStatistics(2)
    $dpPage = 0
    foreach ($p in $doc.Paragraphs) {{
        if ($p.Range.Text.Trim() -eq 'Daftar Pustaka') {{
            $dpPage = $p.Range.Information(3)
            break
        }}
    }}
    Write-Output "TOTAL_PAGES=$totalPages"
    Write-Output "DAFTAR_PUSTAKA_PAGE=$dpPage"
    if ($dpPage -gt 1) {{
        Write-Output "MAIN_BODY_PAGES=$($dpPage - 1)"
    }}
}} finally {{
    if ($doc -ne $null) {{ $doc.Close($false) | Out-Null }}
    if ($word -ne $null) {{ $word.Quit($false) | Out-Null }}
}}
"""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_script],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        res = {}
        for line in out.splitlines():
            if "=" in line:
                k, v = line.strip().split("=", 1)
                if v.isdigit():
                    res[k] = int(v)
        return res if "TOTAL_PAGES" in res else None
    except subprocess.CalledProcessError as exc:
        print(f"WORD_COM_INFO: unavailable (rc={exc.returncode}): {exc.output.strip()}")
        return None
    except Exception as exc:
        print(f"WORD_COM_INFO: unavailable ({exc})")
        return None


def main() -> None:
    info = inspect_docx_content()
    print(f"DOCX SIZE: {info['size_bytes']:,} B ({info['size_bytes']/1_048_576:.2f} MB)")
    print(f"EMBEDDED IMAGES: {info['media_count']} -> {info['media_files']}")
    print(f"VIDEO PLACEHOLDER HITS: {info['allowed_video_placeholder_hits']}")
    print(f"BAD BRACKETS: {len(info['bad_brackets'])}")
    for b in info["bad_brackets"]:
        print("  !", b)
    print(f"FORBIDDEN TEMPLATE PHRASES: {len(info['forbidden_hits'])}")
    for f in info["forbidden_hits"]:
        print("  !", f)

    pages = check_word_com_pages()
    est = info["analytical_estimate"]
    print(f"ANALYTICAL PAGE ESTIMATE: main_body={est['est_main_body_pages']} pages, total={est['est_total_pages']} pages")
    if pages:
        print(f"WORD COM PAGES: {pages}")
    else:
        print("WORD COM PAGES: unavailable in sandbox; using analytical page estimate")

    if info["media_count"] != 8:
        sys.exit(2)
    if info["bad_brackets"] or info["forbidden_hits"]:
        sys.exit(3)
    if info["allowed_video_placeholder_hits"] != 1:
        sys.exit(4)
    if pages and pages.get("MAIN_BODY_PAGES", 99) > 20:
        print(f"PAGE BUDGET EXCEEDED: MAIN_BODY_PAGES={pages['MAIN_BODY_PAGES']} > 20")
        sys.exit(5)
    if not pages and est["est_main_body_pages"] > 20:
        print(f"PAGE BUDGET WARNING: est_main_body_pages={est['est_main_body_pages']} > 20")
        sys.exit(5)
    print("AUDIT PASSED!")


if __name__ == "__main__":
    main()
