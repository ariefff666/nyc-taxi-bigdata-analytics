"""Generator Laporan Individu Microsoft Word (.docx) dari Draf JSON Bab 1–9.

Menghasilkan `report/Laporan_Individu_BigData_Muhammad_Arief_Pratama.docx`
dengan tata letak korporat akademik (Navy #0F172A & NYC Taxi Amber #D97706),
8 gambar tertanam, 0 teks petunjuk template, dan batas isi utama <= 20 halaman.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DRAFTS_DIR = ROOT / "report" / "drafts"
OUT_DOCX = ROOT / "report" / "Laporan_Individu_BigData_Muhammad_Arief_Pratama.docx"

# Palet warna akademik modern (Navy + NYC Taxi Amber)
HEX_NAVY = "0F172A"
HEX_BLUE = "1E3A8A"
HEX_AMBER = "D97706"
HEX_ZEBRA = "F8FAFC"
HEX_CODE_BG = "F1F5F9"
HEX_CALLOUT_BG = "FFFBEB"
HEX_WARN_BG = "FEF08A"
HEX_BORDER = "CBD5E1"
HEX_TEAL = "0F766E"

RGB_NAVY = RGBColor(0x0F, 0x17, 0x2A)
RGB_BLUE = RGBColor(0x1E, 0x3A, 0x8A)
RGB_AMBER = RGBColor(0xD9, 0x77, 0x06)
RGB_TEXT = RGBColor(0x1E, 0x29, 0x3B)
RGB_MUTED = RGBColor(0x47, 0x55, 0x69)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RGB_WARN_RED = RGBColor(0x99, 0x1B, 0x1B)

CONTENT_WIDTH_IN = 7.17  # A4 8.27 in - left 0.55 - right 0.55


# ==================== XML & STYLING HELPERS ====================
def set_cell_shading(cell: Any, fill_hex: str) -> None:
    """Beri warna latar sel tabel melalui XML w:shd."""
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def set_cell_margins(
    cell: Any, top: int = 28, bottom: int = 28, left: int = 55, right: int = 55
) -> None:
    """Atur padding dalam sel dalam satuan dxa (twips)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(
    table: Any,
    color: str = HEX_BORDER,
    sz: str = "4",
    inside_v: bool = True,
) -> None:
    """Terapkan border tabel tipis dan profesional."""
    tblPr = table._tbl.tblPr
    v_rule = f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>' if inside_v else '<w:insideV w:val="none"/>'
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{HEX_NAVY}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{HEX_NAVY}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"{v_rule}"
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_table_borderless(table: Any) -> None:
    """Hapus seluruh garis tepi pada tabel tata letak."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:bottom w:val="none"/>'
        '<w:left w:val="none"/><w:right w:val="none"/>'
        '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def set_row_cant_split(row: Any) -> None:
    """Cegah baris tabel terpotong melintasi batas halaman."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row: Any) -> None:
    """Ulangi baris header tabel otomatis jika tabel bersambung ke halaman berikutnya."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def set_fixed_table_widths(table: Any, widths_in: list[float]) -> None:
    """Kunci layout kolom tetap agar Word menghormati proporsi lebar."""
    table.autofit = False
    tblPr = table._tbl.tblPr
    tblLayout = parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>')
    tblPr.append(tblLayout)
    for row in table.rows:
        for idx, width in enumerate(widths_in):
            row.cells[idx].width = Inches(width)


def add_p_bottom_border(paragraph: Any, color: str = HEX_AMBER, sz: str = "10") -> None:
    """Tambahkan garis aksen di bawah paragraf (mis. judul bab)."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="2" w:color="{color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_p_shading(paragraph: Any, fill_hex: str) -> None:
    """Beri latar warna pada seluruh paragraf."""
    pPr = paragraph._p.get_or_add_pPr()
    pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def add_field(run: Any, field_name: str) -> None:
    """Sisipkan field XML Word asli seperti PAGE atau NUMPAGES."""
    fld1 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> {field_name} </w:instrText>')
    fld2 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fld3 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run._r.append(fld3)


def format_run(
    run: Any,
    *,
    size: float = 8.0,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = RGB_TEXT,
    font_name: str = "Calibri",
) -> Any:
    """Atur tipografi run teks secara seragam."""
    run.font.name = font_name
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    return run


# ==================== PARAGRAPH & BLOCK BUILDERS ====================
def add_body_p(
    doc: Document,
    text: str,
    *,
    bold_prefix: str = "",
    size: float = 7.8,
    space_after: float = 1.4,
    justify: bool = True,
) -> Any:
    """Tambahkan paragraf isi berjarak rapat namun nyaman dibaca."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if justify else WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.02
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        format_run(r_pre, size=size, bold=True, color=RGB_NAVY)
    r = p.add_run(text)
    format_run(r, size=size, color=RGB_TEXT)
    return p


def add_bullet_p(
    doc: Document,
    text: str,
    *,
    bold_prefix: str = "",
    size: float = 7.7,
    space_after: float = 1.1,
) -> Any:
    """Tambahkan poin ber-indentasi bersih."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Inches(0.16)
    pf.first_line_indent = Inches(-0.10)
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.02
    format_run(p.add_run("• "), size=size, bold=True, color=RGB_AMBER)
    if bold_prefix:
        format_run(p.add_run(bold_prefix), size=size, bold=True, color=RGB_NAVY)
    format_run(p.add_run(text), size=size, color=RGB_TEXT)
    return p


def add_chapter_heading(doc: Document, title: str, *, level: int = 1) -> Any:
    """Tambahkan heading Bab utama bergaris bawah Taxi Amber."""
    p = doc.add_paragraph(style=f"Heading {level}")
    pf = p.paragraph_format
    pf.space_before = Pt(4 if level == 1 else 3)
    pf.space_after = Pt(1.5)
    pf.keep_with_next = True
    r = p.add_run(title)
    format_run(r, size=10.5 if level == 1 else 9.5, bold=True, color=RGB_NAVY)
    add_p_bottom_border(p, color=HEX_AMBER, sz="10")
    return p


def add_sub_heading(doc: Document, title: str) -> Any:
    """Tambahkan subjudul bernuansa biru akademik dengan keep_with_next."""
    p = doc.add_paragraph(style="Heading 2")
    pf = p.paragraph_format
    pf.space_before = Pt(2.5)
    pf.space_after = Pt(1.0)
    pf.keep_with_next = True
    r = p.add_run(title)
    format_run(r, size=8.8, bold=True, color=RGB_BLUE)
    return p


def add_callout(doc: Document, label: str, text: str, *, fill_hex: str = HEX_CALLOUT_BG, accent_hex: str = HEX_AMBER) -> None:
    """Buat kotak callout berbatas garis tebal kiri untuk temuan/catatan kunci."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(CONTENT_WIDTH_IN)
    set_cell_shading(cell, fill_hex)
    set_cell_margins(cell, top=40, bottom=40, left=80, right=70)
    tblPr = tbl._tbl.tblPr
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            f'<w:left w:val="single" w:sz="20" w:space="0" w:color="{accent_hex}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            "</w:tblBorders>"
        )
    )
    set_row_cant_split(tbl.rows[0])
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.07
    if label:
        format_run(p.add_run(f"{label} "), size=8.0, bold=True, color=RGB_NAVY)
    format_run(p.add_run(text), size=8.0, color=RGB_TEXT)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(1.5)


def add_code_block(doc: Document, code: str, *, title: str = "", compact: bool = False) -> None:
    """Render cuplikan SQL/PySpark ringkas dalam kotak abu-abu monospace."""
    if title:
        pt = doc.add_paragraph()
        pt.paragraph_format.space_before = Pt(1.5)
        pt.paragraph_format.space_after = Pt(0.5)
        pt.paragraph_format.keep_with_next = True
        format_run(pt.add_run(title), size=7.2, bold=True, color=RGB_MUTED)
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(CONTENT_WIDTH_IN)
    set_cell_shading(cell, HEX_CODE_BG)
    set_cell_margins(cell, top=22, bottom=22, left=55, right=50)
    tbl._tbl.tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            f'<w:left w:val="single" w:sz="14" w:space="0" w:color="{HEX_BLUE}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>'
            "</w:tblBorders>"
        )
    )
    set_row_cant_split(tbl.rows[0])
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.00
    txt = " ".join(line.strip() for line in code.splitlines() if line.strip()) if compact else code.strip()
    format_run(p.add_run(txt), size=5.9 if compact else 6.1, font_name="Consolas", color=RGB_NAVY)


def add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[Any]],
    widths: list[float] | None = None,
    *,
    title: str = "",
    font_size: float = 6.4,
    right_align_cols: set[int] | None = None,
    highlight_placeholder_text: str = "",
) -> Any:
    """Bangun tabel ber-header Navy, zebra stripe, cantSplit, dan padding ringkas."""
    if title:
        tp = doc.add_paragraph()
        tp.paragraph_format.space_before = Pt(2)
        tp.paragraph_format.space_after = Pt(1)
        tp.paragraph_format.keep_with_next = True
        format_run(tp.add_run(title), size=7.4, bold=True, color=RGB_NAVY)

    ncols = len(headers)
    if widths is None:
        widths = [CONTENT_WIDTH_IN / ncols] * ncols
    else:
        scale = CONTENT_WIDTH_IN / sum(widths)
        widths = [w * scale for w in widths]

    tbl = doc.add_table(rows=len(rows) + 1, cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    # Header row
    hdr_row = tbl.rows[0]
    set_row_cant_split(hdr_row)
    set_row_header(hdr_row)
    for j, h_txt in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, HEX_NAVY)
        set_cell_margins(cell, top=22, bottom=22, left=40, right=40)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if (right_align_cols and j in right_align_cols) else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.00
        format_run(p.add_run(str(h_txt)), size=font_size, bold=True, color=RGB_WHITE)

    # Data rows
    for i, r_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        set_row_cant_split(row)
        bg = HEX_ZEBRA if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(r_vals):
            cell = row.cells[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            val_str = str(val)
            is_warn = bool(highlight_placeholder_text and highlight_placeholder_text in val_str)
            set_cell_shading(cell, HEX_WARN_BG if is_warn else bg)
            set_cell_margins(cell, top=16, bottom=16, left=40, right=40)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if (right_align_cols and j in right_align_cols) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.01
            format_run(
                p.add_run(val_str),
                size=font_size,
                bold=(j == 0 or is_warn),
                color=RGB_WARN_RED if is_warn else RGB_TEXT,
            )

    set_fixed_table_widths(tbl, widths)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(1.2)
    return tbl


def add_figure(
    doc: Document,
    rel_path: str,
    caption: str,
    *,
    width_in: float | None = None,
    height_in: float | None = None,
) -> None:
    """Sisipkan gambar terpusat beserta caption yang menempel di bawahnya."""
    img_path = ROOT / rel_path
    assert img_path.exists(), f"Gambar tidak ditemukan: {img_path}"
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(3)
    p_img.paragraph_format.space_after = Pt(1.5)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    if height_in is not None:
        run.add_picture(str(img_path), height=Inches(height_in))
    else:
        run.add_picture(str(img_path), width=Inches(width_in or 5.95))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(3.5)
    format_run(p_cap.add_run(caption), size=7.5, italic=True, color=RGB_MUTED)


def add_side_by_side_figures(
    doc: Document,
    left_path: str,
    left_cap: str,
    right_path: str,
    right_cap: str,
    *,
    each_width_in: float = 3.38,
) -> None:
    """Sisipkan dua gambar berdampingan dalam tabel 2 kolom tanpa border."""
    tbl = doc.add_table(rows=2, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borderless(tbl)
    set_row_cant_split(tbl.rows[0])
    set_row_cant_split(tbl.rows[1])
    for col_idx, (rpath, cap) in enumerate(((left_path, left_cap), (right_path, right_cap))):
        p_img = tbl.rows[0].cells[col_idx].paragraphs[0]
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(2)
        p_img.paragraph_format.space_after = Pt(1)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(str(ROOT / rpath), width=Inches(each_width_in))
        set_cell_margins(tbl.rows[0].cells[col_idx], top=15, bottom=15, left=30, right=30)

        p_cap = tbl.rows[1].cells[col_idx].paragraphs[0]
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(0)
        p_cap.paragraph_format.space_after = Pt(2)
        format_run(p_cap.add_run(cap), size=7.1, italic=True, color=RGB_MUTED)
        set_cell_margins(tbl.rows[1].cells[col_idx], top=10, bottom=20, left=30, right=30)
    set_fixed_table_widths(tbl, [CONTENT_WIDTH_IN / 2, CONTENT_WIDTH_IN / 2])


def dict_rows_to_matrix(rows: list[dict[str, Any]], expected_keys: list[str] | None = None) -> list[list[Any]]:
    """Konversi daftar dict JSON ke matriks nilai tabel secara deterministik."""
    if not rows:
        return []
    keys = expected_keys or list(rows[0].keys())
    return [[r.get(k, "") for k in keys] for r in rows]


def load_git_log_rows() -> list[list[str]]:
    """Ambil log commit aktual dari git log untuk Lampiran B."""
    try:
        out = subprocess.check_output(
            ["git", "log", "--reverse", "--date=short", "--pretty=format:%ad|%h|%s"],
            cwd=str(ROOT),
            text=True,
            encoding="utf-8",
        )
        rows = []
        for idx, line in enumerate(out.strip().splitlines(), start=1):
            parts = line.split("|", 2)
            if len(parts) == 3:
                dt, h, msg = parts
                stage = "Commit Awal"
                if "init" in msg or "license" in msg:
                    stage = "Fase 0 (Inisialisasi)"
                elif "stage-" in msg:
                    num = msg.split("stage-")[1].split(")")[0]
                    stage = f"Tahap {num}"
                elif "dashboard" in msg:
                    stage = "Tahap 8 (Dashboard)"
                elif "report" in msg:
                    stage = "Tahap 10 (Laporan)"
                rows.append([dt, stage, msg, f"Commit {h} (#{idx})"])
        if rows:
            return rows
    except Exception:
        pass
    return []


# ==================== SECTION BUILDERS ====================
def build_cover_and_exec_summary(doc: Document, bab1: dict[str, Any], bab8: dict[str, Any], bab9: dict[str, Any]) -> None:
    """Bangun Halaman Judul (Cover) dan Ringkasan Eksekutif + Daftar Isi."""
    meta1 = bab1["metadata"]

    # Banner Cover Navy + strip Amber
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bcell = banner.cell(0, 0)
    bcell.width = Inches(CONTENT_WIDTH_IN)
    set_cell_shading(bcell, HEX_NAVY)
    set_cell_margins(bcell, top=180, bottom=180, left=160, right=160)
    banner._tbl.tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="24" w:space="0" w:color="{HEX_AMBER}"/>'
            f'<w:bottom w:val="single" w:sz="24" w:space="0" w:color="{HEX_AMBER}"/>'
            '<w:left w:val="none"/><w:right w:val="none"/></w:tblBorders>'
        )
    )
    p0 = bcell.paragraphs[0]
    p0.paragraph_format.space_after = Pt(6)
    format_run(
        p0.add_run("LAPORAN INDIVIDU CASE PROJECT  •  MATA KULIAH ANALISIS BIG DATA"),
        size=9.5,
        bold=True,
        color=RGBColor(0xFB, 0xBF, 0x24),
    )
    p1 = bcell.add_paragraph()
    p1.paragraph_format.space_before = Pt(2)
    p1.paragraph_format.space_after = Pt(8)
    p1.paragraph_format.line_spacing = 1.15
    format_run(p1.add_run(meta1["project_title"]), size=16.5, bold=True, color=RGB_WHITE)

    p2 = bcell.add_paragraph()
    p2.paragraph_format.space_before = Pt(0)
    p2.paragraph_format.space_after = Pt(6)
    format_run(
        p2.add_run("Mengikuti 9 Tahap Siklus Analitik Big Data: dari Identifikasi Data hingga Pemanfaatan Hasil"),
        size=10.5,
        italic=True,
        color=RGBColor(0xCB, 0xD5, 0xE1),
    )

    p3 = bcell.add_paragraph()
    p3.paragraph_format.space_before = Pt(4)
    p3.paragraph_format.space_after = Pt(0)
    format_run(
        p3.add_run("JALUR C (HIBRIDA)  |  9.554.778 BARIS RAW -> 9.075.541 BARIS BERSIH  |  BIAYA INFRASTRUKTUR RP 0"),
        size=8.6,
        bold=True,
        color=RGBColor(0x6E, 0xE7, 0xB7),
    )

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(10)

    ident_rows = [
        ["Nama Mahasiswa", meta1["author"]],
        ["Nomor Induk Mahasiswa (NIM)", meta1["nim"]],
        ["Program Studi / Kelas", "Teknik Informatika / Kelas L1 Big Data"],
        ["Dosen Pengampu", "Mukhlis Febriady"],
        ["Dataset Individu", meta1["dataset"]],
        ["Jalur Teknologi", "Jalur C (Hibrida): PySpark 4.3.0 + Apache Parquet + Google BigQuery Sandbox + Streamlit & Plotly"],
        ["Project & Dataset BigQuery", "acefile-481917.nyc_taxi_dw (wilayah US, retensi Sandbox 60 hari s.d. 4 Feb 2027)"],
        ["Repository GitHub", bab8["metadata"]["repo_url"]],
        ["Dashboard Interaktif Publik", bab8["metadata"]["public_url"]],
        ["Tanggal Pengumpulan", "13 Desember 2026"],
    ]
    add_styled_table(
        doc,
        ["Atribut Identitas Proyek", "Keterangan"],
        ident_rows,
        [2.25, 4.82],
        title="Identitas Mahasiswa & Spesifikasi Infrastruktur Proyek",
        font_size=8.4,
    )

    sp2 = doc.add_paragraph()
    sp2.paragraph_format.space_before = Pt(8)
    sp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    format_run(
        sp2.add_run("Disusun secara mandiri dan reproducible dengan dukungan pipeline analitik terbuka (MIT License)."),
        size=8.0,
        color=RGB_MUTED,
    )

    doc.add_page_break()

    # Halaman 2: Ringkasan Eksekutif & Peta Daftar Isi (maks 1 halaman)
    re_sec = bab9["ringkasan_eksekutif"]
    add_chapter_heading(doc, re_sec["heading"])

    # 4 KPI Cards baris ringkasan
    kpi_tbl = doc.add_table(rows=2, cols=4)
    kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    kpis = [
        ("9.075.541 Trip", "Baris Bersih (Retensi 94,98%)", HEX_NAVY),
        ("$249,50 Juta", "Total Pendapatan ($27,49/trip)", HEX_TEAL),
        ("-98,64% Scan", "Optimasi Partisi RANGE_BUCKET", HEX_BLUE),
        ("R² 0,9036", "Model ML (GBT MAE $2,93 / -12,8%)", HEX_AMBER),
    ]
    set_row_cant_split(kpi_tbl.rows[0])
    set_row_cant_split(kpi_tbl.rows[1])
    for idx, (val, lbl, hx) in enumerate(kpis):
        c_top = kpi_tbl.rows[0].cells[idx]
        c_bot = kpi_tbl.rows[1].cells[idx]
        set_cell_shading(c_top, hx)
        set_cell_shading(c_bot, HEX_ZEBRA)
        set_cell_margins(c_top, top=24, bottom=18, left=40, right=40)
        set_cell_margins(c_bot, top=18, bottom=20, left=40, right=40)
        p_v = c_top.paragraphs[0]
        p_v.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_v.paragraph_format.space_after = Pt(0)
        format_run(p_v.add_run(val), size=10.0, bold=True, color=RGB_WHITE)
        p_l = c_bot.paragraphs[0]
        p_l.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_l.paragraph_format.space_after = Pt(0)
        format_run(p_l.add_run(lbl), size=6.8, bold=True, color=RGB_TEXT)
    set_table_borders(kpi_tbl, color=HEX_BORDER, sz="4")
    set_fixed_table_widths(kpi_tbl, [CONTENT_WIDTH_IN / 4] * 4)

    sp_k = doc.add_paragraph()
    sp_k.paragraph_format.space_after = Pt(1)

    for para in re_sec["paragraphs"]:
        add_body_p(doc, para, size=7.7, space_after=1.5)

    for t in re_sec["tiga_temuan_utama"]:
        add_callout(doc, t["judul"] + ":", t["ringkasan"], fill_hex=HEX_CALLOUT_BG, accent_hex=HEX_AMBER)

    # Peta Daftar Isi ringkas (4 baris agar Ringkasan Eksekutif tepat 1 halaman penuh di Hal. 2)
    toc_rows = [
        ["Bab 1 – Bab 3", "Rumusan Q1–Q3, bukti 5V & Data Dictionary, akuisisi 9,55 juta baris (-21 luar Q1)"],
        ["Bab 4 – Bab 6", "Arsitektur multi-lapis, BigQuery Sandbox (169,39 MB Capacitor), PySpark cleaning, JOIN & RANGE_BUCKET"],
        ["Bab 7", "8 query A1–A8, uji benchmark optimasi (-98,64%/-94,43%), & pemodelan MLlib (R² > 0,90)"],
        ["Bab 8 – Bab 9 & Lampiran", "Dashboard dark Streamlit+Plotly, 6 insight, rekomendasi, 9 pustaka IEEE, & Lampiran A–D"],
    ]
    add_styled_table(
        doc,
        ["Bagian Laporan", "Ringkasan Cakupan"],
        toc_rows,
        [1.75, 5.42],
        title="Peta Struktur Laporan",
        font_size=6.2,
    )

    doc.add_page_break()


def build_bab1(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_1_1_latar_belakang"]
    add_sub_heading(doc, s1["heading"])
    for p in s1["paragraphs"]:
        add_body_p(doc, p)
    add_callout(doc, "Rumusan Masalah:", s1["rumusan_masalah"])

    s2 = d["section_1_2_pertanyaan_dan_indikator"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["no", "pertanyaan", "kpi_metrik", "jenis_analisis"]),
        [0.45, 2.75, 2.95, 0.92],
    )

    s3 = d["section_1_3_tujuan_dan_manfaat"]
    add_sub_heading(doc, s3["heading"])
    for t in s3["tujuan"]:
        add_bullet_p(doc, t)
    add_styled_table(
        doc,
        ["Pihak Berkepentingan", "Manfaat Operasional & Strategis"],
        dict_rows_to_matrix(s3["manfaat"], ["pihak", "uraian"]),
        [1.80, 5.27],
        title="Manfaat Proyek bagi Pemangku Kepentingan",
    )

    s4 = d["section_1_4_justifikasi_big_data"]
    add_sub_heading(doc, s4["heading"])
    add_body_p(doc, s4["intro"])
    add_styled_table(
        doc,
        s4["columns"],
        dict_rows_to_matrix(s4["rows"], ["pertimbangan", "penjelasan"]),
        [1.65, 5.42],
    )


def build_bab2(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_2_1_sumber_data"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_styled_table(doc, s1["columns"], dict_rows_to_matrix(s1["rows"], ["aspek", "keterangan"]), [1.80, 5.27])

    s2 = d["section_2_2_bukti_5v"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    add_styled_table(doc, s2["columns"], dict_rows_to_matrix(s2["rows"], ["v", "bukti", "memenuhi"]), [1.15, 4.92, 1.00])

    s3 = d["section_2_3_data_dictionary"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"])
    yt = s3["yellow_taxi_columns"]
    paired_yt = []
    half = (len(yt) + 1) // 2
    for i in range(half):
        l_col = yt[i]
        l_txt = f"{l_col['tipe_data']} — {l_col['deskripsi']} (cth: {l_col['contoh_nilai']})"
        if i + half < len(yt):
            r_col = yt[i + half]
            r_name = r_col["nama_kolom"]
            r_txt = f"{r_col['tipe_data']} — {r_col['deskripsi']} (cth: {r_col['contoh_nilai']})"
        else:
            r_name, r_txt = "—", "—"
        paired_yt.append([l_col["nama_kolom"], l_txt, r_name, r_txt])
    add_styled_table(
        doc,
        ["Kolom (1–10)", "Tipe & Deskripsi Ringkas", "Kolom (11–19)", "Tipe & Deskripsi Ringkas"],
        paired_yt,
        [1.15, 2.43, 1.15, 2.44],
        title="Data Dictionary Awal — Tabel Transaksi Yellow Taxi (Seluruh 19 Kolom)",
        font_size=6.0,
    )
    add_styled_table(
        doc,
        s3["columns"],
        dict_rows_to_matrix(s3["taxi_zone_lookup_columns"], ["nama_kolom", "tipe_data", "deskripsi", "contoh_nilai"]),
        [1.30, 1.10, 3.37, 1.40],
        title="Data Dictionary Awal — Tabel Referensi Taxi Zone Lookup (4 Kolom)",
        font_size=6.2,
    )

    s4 = d["section_2_4_aspek_legal_etika"]
    add_sub_heading(doc, s4["heading"])
    for p in s4["paragraphs"]:
        add_body_p(doc, p)
    sv = d["summary_veracity_table"]
    add_styled_table(
        doc,
        sv["columns"],
        dict_rows_to_matrix(sv["rows"], ["kategori", "indikator", "jumlah_baris", "persentase"]),
        [1.30, 3.35, 1.25, 1.17],
        title=sv["title"],
        font_size=6.7,
        right_align_cols={2, 3},
    )


def build_bab3(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_3_1_cara_akuisisi"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_styled_table(doc, s1["columns"], dict_rows_to_matrix(s1["rows"], ["aspek", "keterangan"]), [1.70, 5.37])

    s2 = d["section_3_2_log_akuisisi"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["no", "langkah", "perintah_atau_skrip", "hasil"]),
        [0.40, 1.65, 2.30, 2.72],
    )
    fc = s2["file_checksums"]
    fc_rows = []
    for r in fc["rows"]:
        sha_short = str(r["sha256"])[:16] + "..."
        fc_rows.append([r["nama_berkas"], r["baris"], r["ukuran_terkompresi"], r["uncompressed"], r["codec"], sha_short])
    add_styled_table(
        doc,
        fc["columns"],
        fc_rows,
        [1.80, 0.85, 1.10, 1.10, 0.72, 1.50],
        title="Ringkasan Integritas Berkas Raw & Checksum SHA-256 (hash lengkap pada stage3_acquisition_log.json)",
        font_size=6.6,
        right_align_cols={1, 2, 3},
    )

    s3 = d["section_3_3_penyaringan_awal"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"])
    add_styled_table(
        doc,
        s3["columns"],
        dict_rows_to_matrix(s3["rows"], ["filter", "alasan", "sebelum", "sesudah"]),
        [1.90, 2.67, 1.25, 1.25],
    )
    pm_rows = [
        [
            r["month"],
            f"{r['rows_before']:,}".replace(",", "."),
            f"{r['rows_after']:,}".replace(",", "."),
            f"{r['removed_before_q1']} / {r['removed_after_q1']}",
            f"{r['size_before_mb']} MB -> {r['size_after_mb']} MB",
            f"{r['min_pickup']} s.d. {r['max_pickup']}",
        ]
        for r in s3["per_month_summary"]
    ]
    add_styled_table(
        doc,
        ["Bulan", "Baris Awal", "Baris Q1", "Dibuang (<Q1 / >=Q2)", "Ukuran (Raw -> Filtered)", "Rentang Waktu Pickup"],
        pm_rows,
        [0.65, 0.90, 0.90, 1.05, 1.52, 2.05],
        title="Rincian Penyaringan Cakupan Awal per Bulan",
        font_size=6.7,
    )
    add_callout(doc, "Integritas Data Mentah:", s3["raw_integrity_note"])


def build_bab4(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_4_1_arsitektur_penyimpanan"]
    add_sub_heading(doc, s1["heading"])
    for p in s1["paragraphs"]:
        add_body_p(doc, p)
    add_figure(doc, s1["figure_path"], s1["figure_caption"], width_in=4.65)

    s2 = d["section_4_2_lapisan_penyimpanan"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["lapisan", "lokasi", "format", "ukuran", "partisi_cluster"]),
        [0.85, 1.65, 1.05, 1.65, 1.87],
        font_size=6.7,
    )

    s3 = d["section_4_3_skema_dan_bukti_penyimpanan"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"])
    for p in s3["paragraphs"]:
        add_body_p(doc, p)
    bqt = s3["bigquery_tables_design"]
    add_styled_table(
        doc,
        bqt["columns"],
        dict_rows_to_matrix(bqt["rows"], ["nama_tabel", "peran", "jumlah_kolom", "partisi_clustering", "metode_retensi"]),
        [1.20, 1.75, 0.65, 1.87, 1.60],
        title="Daftar Lima Tabel Gudang Data pada BigQuery Sandbox (acefile-481917.nyc_taxi_dw)",
        font_size=6.7,
    )
    add_side_by_side_figures(
        doc,
        s3["screenshot_path"],
        s3["screenshot_caption"],
        s3["secondary_screenshot_path"],
        s3["secondary_screenshot_caption"],
        each_width_in=2.95,
    )

    s4 = d["section_4_4_alasan_pemilihan_format_platform"]
    add_sub_heading(doc, s4["heading"])
    add_body_p(doc, s4["intro"])
    add_styled_table(
        doc,
        ["Aspek Arsitektur", "Justifikasi Teknis & Efisiensi"],
        dict_rows_to_matrix(s4["comparisons"], ["aspek", "alasan"]),
        [1.70, 5.47],
        font_size=6.1,
    )


def build_bab5(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_5_1_profiling_data"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_styled_table(
        doc,
        s1["columns"],
        dict_rows_to_matrix(
            s1["descriptive_comparison_rows"],
            ["kolom", "mean_sebelum", "min_sebelum", "median_sebelum", "max_sebelum", "mean_sesudah", "min_sesudah", "median_sesudah", "max_sesudah"],
        ),
        [1.22, 0.72, 0.72, 0.72, 0.85, 0.72, 0.70, 0.72, 0.80],
        font_size=5.9,
        right_align_cols={1, 2, 3, 4, 5, 6, 7, 8},
    )
    for kf in s1["key_findings"]:
        add_bullet_p(doc, kf)

    s2 = d["section_5_2_aturan_validasi"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["no", "aturan", "dimensi", "pelanggaran", "penanganan", "alasan", "dampak"]),
        [0.30, 1.35, 0.75, 0.90, 1.35, 1.50, 1.02],
        font_size=5.9,
    )
    add_figure(doc, s2["figure_path"], s2["figure_caption"], width_in=4.55)
    add_callout(doc, "Audit Aturan Domain Tip Tunai:", s2["domain_tip_note"])

    s3 = d["section_5_3_metrik_kualitas"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"])
    add_styled_table(
        doc,
        s3["columns"],
        dict_rows_to_matrix(s3["rows"], ["indikator", "sebelum", "sesudah"]),
        [1.45, 2.81, 2.81],
    )
    pm_rows = [
        [
            r["month"],
            f"{r['input']:,}".replace(",", "."),
            f"{r['clean']:,}".replace(",", "."),
            str(r["removed_dup"]),
            f"{r['removed_num']:,}".replace(",", "."),
            f"{r['removed_temp']:,}".replace(",", "."),
            str(r["removed_phys"]),
            f"{r['size_mb']} MB",
        ]
        for r in s3["per_month_breakdown"]
    ]
    add_styled_table(
        doc,
        ["Bulan", "Input", "Bersih", "Dup", "Validasi Num", "Temporal", "Fisik >80mph", "Parquet Lokal"],
        pm_rows,
        [0.72, 0.95, 0.95, 0.45, 1.00, 0.95, 0.90, 1.15],
        title="Rincian Hasil Pembersihan per Bulan (PySpark)",
        font_size=6.7,
        right_align_cols={1, 2, 3, 4, 5, 6, 7},
    )

    s4 = d["section_5_4_kode_pembersihan"]
    add_sub_heading(doc, s4["heading"])
    add_body_p(doc, s4["intro"])
    add_code_block(doc, s4["code_excerpt"], title=f"Cuplikan Inti Pipeline Cleaning ({s4['script_path']})")

    s5 = d["section_5_5_skalabilitas"]
    add_sub_heading(doc, s5["heading"])
    add_body_p(doc, s5["intro"])
    add_styled_table(doc, s5["columns"], dict_rows_to_matrix(s5["rows"], ["aspek", "hasil"]), [1.75, 5.32])


def build_bab6(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_6_1_fitur_turunan"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_styled_table(doc, s1["columns"], dict_rows_to_matrix(s1["rows"], ["fitur", "rumus", "tujuan"]), [1.55, 2.75, 2.77], font_size=6.7)
    obs = s1["derived_feature_observations"]
    add_callout(
        doc,
        "Ringkasan Observasi Fitur Turunan:",
        f"Bandara vs Non-Bandara: {obs['airport_trips']} | Hari: {obs['weekend_vs_weekday']} | "
        f"Slot Waktu: {obs['time_slot_summary']} | Rasio Tip & Tarif/Mil: {obs['tip_pct_and_fare_per_mile_note']}",
    )

    s2 = d["section_6_2_integrasi_data"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"])
    for p in s2["paragraphs"]:
        add_body_p(doc, p)
    jvt = s2["join_verification_table"]
    add_styled_table(
        doc,
        jvt["columns"],
        dict_rows_to_matrix(jvt["rows"], ["tabel", "kunci", "jenis", "hasil"]),
        [1.55, 1.95, 1.05, 2.52],
        title="Verifikasi Integrasi Star Schema BigQuery",
        font_size=6.7,
    )

    s3 = d["section_6_3_desain_tabel_analitik"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"])
    add_styled_table(doc, s3["columns"], dict_rows_to_matrix(s3["rows"], ["aspek", "keterangan"]), [1.60, 5.57], font_size=6.2)
    cubes_txt = " • ".join(
        f"{r['filename']} ({r['rows']:,}x{r['columns']}, {r['size_kb']} KB)".replace(",", ".")
        for r in s3["local_analytics_cubes"]
    )
    add_body_p(doc, f"{cubes_txt} (total 1,44 MB di data/analytics/).", bold_prefix="Kubus Analitik Lokal (4 Parquet Snappy): ", size=7.6)


def build_bab7(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_7_1_daftar_analisis"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_styled_table(
        doc,
        s1["columns"],
        dict_rows_to_matrix(s1["rows"], ["kode", "judul", "jenis", "pertanyaan", "sampel_n", "teknik_artefak"]),
        [0.42, 1.75, 0.90, 0.70, 1.45, 1.85],
        font_size=6.5,
    )

    s2 = d["section_7_2_hasil_dan_interpretasi"]
    add_sub_heading(doc, s2["heading"])
    figs = s2["overview_figures"]
    analyses = s2["analyses"]

    # Kelompok A1–A4 didahului Gambar 7.1
    add_figure(doc, figs[0]["path"], figs[0]["caption"], width_in=4.55)
    for idx, a in enumerate(analyses):
        if idx == 4:
            # Kelompok A5–A8 didahului Gambar 7.2
            add_figure(doc, figs[1]["path"], figs[1]["caption"], width_in=4.55)
        p_t = doc.add_paragraph()
        p_t.paragraph_format.space_before = Pt(2.5)
        p_t.paragraph_format.space_after = Pt(0.8)
        p_t.paragraph_format.keep_with_next = True
        format_run(p_t.add_run(a["title"]), size=8.4, bold=True, color=RGB_NAVY)

        p_meta = doc.add_paragraph()
        p_meta.paragraph_format.space_before = Pt(0)
        p_meta.paragraph_format.space_after = Pt(0.8)
        p_meta.paragraph_format.keep_with_next = True
        format_run(p_meta.add_run(f"Pertanyaan: {a['business_question']}  |  Cakupan: {a['sample_size_n']}"), size=7.0, italic=True, color=RGB_MUTED)

        p_sql = doc.add_paragraph()
        p_sql.paragraph_format.space_before = Pt(0)
        p_sql.paragraph_format.space_after = Pt(1.5)
        p_sql.paragraph_format.line_spacing = 1.00
        p_sql.paragraph_format.keep_with_next = True
        add_p_shading(p_sql, HEX_CODE_BG)
        sql_flat = " ".join(line.strip() for line in a["sql_excerpt"].splitlines() if line.strip())
        format_run(p_sql.add_run("SQL: "), size=6.0, bold=True, font_name="Consolas", color=RGB_BLUE)
        format_run(p_sql.add_run(sql_flat), size=5.8, font_name="Consolas", color=RGB_NAVY)
        # Untuk menjaga batas <= 20 halaman tanpa menghilangkan angka bukti (seluruh angka tetap ada di interpretasi & outputs/tables/*.csv)
        tables_to_render = a["tables"]
        if a["id"] in ("A1", "A2"):
            tables_to_render = a["tables"][:1]
        for t_idx, tbl in enumerate(tables_to_render):
            rows_m = [list(r.values()) for r in tbl["rows"]]
            t_title = tbl["table_title"]
            if a["id"] == "A3" and t_idx == 0 and len(rows_m) > 6:
                rows_m = rows_m[:6]
                t_title = "Top 6 Zona Penjemputan Utama (A3.csv; Peringkat #7–#10 lengkap pada A3.csv & Gambar 7.1)"
            elif a["id"] == "A3" and t_idx == 1 and len(rows_m) > 5:
                rows_m = rows_m[:5]
                t_title = "Top 5 Konsentrasi Wilayah Borough (A3_borough.csv)"
            elif a["id"] == "A5" and t_idx == 1 and len(rows_m) > 8:
                # Fokus pada ekstrem jarak <1 mil & jarak jauh >5 mil Bandara vs Non-Bandara
                rows_m = [r for r in rows_m if r[1].startswith(("1.", "4.", "5.", "6."))]
                t_title = "Matriks Interaksi Kunci Bandara x Jarak (<1 mil dan >=5 mil; lengkap 12 baris pada A5.csv)"
            elif a["id"] == "A8" and t_idx == 0 and len(rows_m) > 8:
                # Tampilkan Manhattan #1-#2, Queens #1-#2, dan #1 untuk Brooklyn, Bronx, Staten Island, EWR
                rows_m = [r for r in rows_m if (r[0] in ("Manhattan", "Queens") and r[1] in ("1", "2")) or r[1] == "1"][:8]
                t_title = "Koridor Origin–Destination Teratas per Borough (Top 1–2 Kunci; lengkap 25 baris pada A8.csv)"
            elif a["id"] == "A8" and t_idx == 1 and len(rows_m) > 4:
                rows_m = rows_m[:4]
            add_styled_table(
                doc,
                tbl["columns"],
                rows_m,
                title=t_title,
                font_size=6.0,
            )
        add_body_p(doc, a["interpretation"], bold_prefix="Interpretasi: ", size=7.6, space_after=1.5)

    # 7.3 Benchmark Optimasi BigQuery
    s3 = d["section_7_3_performa_dan_optimasi"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["methodology"], size=7.7)
    ct = s3["comparison_table"]
    add_styled_table(
        doc,
        ct["columns"],
        dict_rows_to_matrix(ct["rows"], ["skenario", "before", "after", "reduksi", "waktu", "kuota"]),
        [1.45, 1.15, 1.05, 1.02, 1.20, 1.30],
        title="Hasil Uji Benchmark Tanpa Cache (use_query_cache = False, Rata-Rata 3 Eksekusi)",
        font_size=6.2,
    )
    pair_notes = " | ".join(
        f"{p['pair_id'].split('—')[0].strip()}: {p['rows_returned']} baris identik, "
        f"run sebelum ({', '.join(str(x)+'s' for x in p['runs_summary']['before_runs_sec'])}) vs sesudah ({', '.join(str(x)+'s' for x in p['runs_summary']['after_runs_sec'])})"
        for p in s3["pairs"]
    )
    add_body_p(doc, f"{s3['interpretation']} (Detail 3-run: {pair_notes}.)", bold_prefix="Evaluasi Performa: ", size=7.6)

    # Gambar 7.3 mencakup 7.3 & 7.4
    add_figure(doc, s3["figure_path"], s3["figure_caption"], width_in=4.50)

    # 7.4 Pemodelan ML
    s4 = d["section_7_4_pemodelan_ml"]
    add_sub_heading(doc, s4["heading"])
    add_body_p(
        doc,
        f"{s4['non_leakage_policy']} Sampel acak terkontrol 6% (seed=42, n = 544.352: 435.355 latih / 108.997 uji) merepresentasikan populasi 9.075.541 trip dengan selisih rata-rata total_amount hanya $0,0312 ($27,5232 vs $27,4920; jarak 3,3158 vs 3,3090 mil).",
        bold_prefix="Kebijakan Non-Leakage & Sampel 6%: ",
        size=7.6,
    )
    mtbl = s4["model_comparison_table"]
    add_styled_table(
        doc,
        mtbl["columns"],
        dict_rows_to_matrix(mtbl["rows"], ["model", "params", "rmse", "mae", "r2", "time"]),
        [1.55, 2.42, 0.85, 0.85, 0.70, 0.80],
        title="Perbandingan Kinerja Model Prediksi total_amount pada Set Uji 20% (n = 108.997)",
        font_size=6.2,
        right_align_cols={2, 3, 4, 5},
    )
    ftbl = s4["feature_importance_table"]
    fi_compact = " • ".join(f"#{r['rk']} {r['feat']} ({r['pct']})" for r in ftbl["rows"])
    add_body_p(doc, f"{s4['interpretation']} Peringkat kontribusi fitur GBTRegressor: {fi_compact}.", bold_prefix="Analisis Model ML & Feature Importance: ", size=7.6)

    s5 = d["section_7_5_artefak_dashboard"]
    add_sub_heading(doc, s5["heading"])
    cubes_75 = " • ".join(f"{r['file']} ({r['dim']}, {r['size']})" for r in s5["rows"])
    add_body_p(doc, f"{s5['intro']} Rincian berkas: {cubes_75}.", size=7.6)


def build_bab8(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_8_1_rancangan_dashboard"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"])
    add_callout(
        doc,
        "Tautan Dashboard Publik (Streamlit Community Cloud):",
        f"{s1['public_url']}  |  KPI Baseline Utama: "
        + " • ".join(f"{k['title']}: {k['baseline_value']}" for k in s1["kpi_cards"]),
    )
    # Portrait screenshot: batasi tinggi 2.65 in agar rapi di halaman A4
    add_figure(doc, s1["screenshot_path"], s1["screenshot_caption"], height_in=2.65)
    vt = s1["visuals_table"]
    add_styled_table(
        doc,
        vt["columns"],
        dict_rows_to_matrix(vt["rows"], ["no", "visual", "jenis_grafik", "alasan_pemilihan", "sumber_analisis"]),
        [0.35, 1.45, 1.35, 2.82, 1.20],
        title="Pemetaan Delapan Visualisasi Interaktif Dashboard (V1–V8) ke Analisis Bab 7",
        font_size=6.0,
    )
    add_body_p(doc, s1["technical_panel_note"], bold_prefix="Panel Evaluasi Teknis (Tab 4): ", size=7.6)

    s2 = d["section_8_2_filter_dan_interaktivitas"]
    add_sub_heading(doc, s2["heading"])
    add_body_p(doc, s2["intro"], size=7.7)
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["kode", "kontrol", "cakupan", "manfaat"]),
        [0.55, 1.45, 2.32, 2.85],
        font_size=6.0,
    )

    s3 = d["section_8_3_arsitektur_penyajian_dan_deployment"]
    add_sub_heading(doc, s3["heading"])
    for p in s3["paragraphs"]:
        add_body_p(doc, p)


def build_bab9(doc: Document, d: dict[str, Any]) -> None:
    add_chapter_heading(doc, d["metadata"]["title"])
    s1 = d["section_9_1_insight_utama"]
    add_sub_heading(doc, s1["heading"])
    add_body_p(doc, s1["intro"], size=7.7)
    add_styled_table(
        doc,
        s1["columns"],
        dict_rows_to_matrix(s1["rows"], ["no", "temuan", "bukti", "makna_penyebab", "rekomendasi", "sumber"]),
        [0.28, 1.15, 2.05, 1.42, 1.55, 0.72],
        font_size=5.9,
    )

    s2 = d["section_9_2_jawaban_pertanyaan"]
    add_sub_heading(doc, s2["heading"])
    add_styled_table(
        doc,
        s2["columns"],
        dict_rows_to_matrix(s2["rows"], ["no", "pertanyaan", "jawaban"]),
        [0.38, 2.15, 4.64],
        font_size=6.1,
    )

    s3 = d["section_9_3_rekomendasi_tindakan"]
    add_sub_heading(doc, s3["heading"])
    add_body_p(doc, s3["intro"], size=7.7)
    add_styled_table(
        doc,
        s3["columns"],
        dict_rows_to_matrix(s3["rows"], ["pihak", "tindakan", "target", "dampak"]),
        [1.30, 2.32, 1.45, 2.10],
        font_size=6.0,
    )

    s4 = d["section_9_4_keterbatasan_dan_pengembangan"]
    add_sub_heading(doc, s4["heading"])
    add_styled_table(
        doc,
        ["Aspek Keterbatasan", "Batasan Teridentifikasi", "Saran Pengembangan Lanjutan"],
        dict_rows_to_matrix(s4["items"], ["aspek", "keterbatasan", "saran_pengembangan"]),
        [1.55, 2.87, 2.75],
        font_size=6.0,
    )

    s5 = d["section_9_5_refleksi_etika"]
    add_sub_heading(doc, s5["heading"])
    add_styled_table(
        doc,
        ["Dimensi Etika & Tata Kelola", "Implementasi & Refleksi"],
        dict_rows_to_matrix(s5["aspects"], ["aspek", "uraian"]),
        [1.80, 5.37],
        font_size=6.1,
    )


def build_references_and_appendices(doc: Document, bab9: dict[str, Any]) -> None:
    """Bangun Daftar Pustaka IEEE dan Lampiran A–D di luar batas 20 halaman."""
    doc.add_page_break()

    dp = bab9["daftar_pustaka_ieee"]
    add_chapter_heading(doc, dp["heading"])
    for ref in dp["references"]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p.paragraph_format
        pf.left_indent = Inches(0.35)
        pf.first_line_indent = Inches(-0.35)
        pf.space_before = Pt(0)
        pf.space_after = Pt(2.5)
        pf.line_spacing = 1.08
        format_run(p.add_run(f"{ref['key']} "), size=8.3, bold=True, color=RGB_NAVY)
        format_run(p.add_run(ref["citation"]), size=8.3, color=RGB_TEXT)

    add_chapter_heading(doc, "Lampiran")

    la = bab9["lampiran_a_tautan_dan_reproduksi"]
    add_sub_heading(doc, la["heading"])
    add_styled_table(
        doc,
        ["Item Lampiran", "Keterangan & Tautan"],
        dict_rows_to_matrix(la["items"], ["item", "isi"]),
        [1.75, 5.32],
        font_size=7.4,
        highlight_placeholder_text="[ISI TAUTAN VIDEO DEMO 3 MENIT SEBELUM SUBMIT]",
    )

    lb = bab9["lampiran_b_log_pengerjaan"]
    add_sub_heading(doc, lb["heading"])
    git_rows = load_git_log_rows()
    if not git_rows:
        git_rows = dict_rows_to_matrix(lb["rows"], ["tanggal", "tahap", "aktivitas", "bukti"])
    add_styled_table(
        doc,
        lb["columns"],
        git_rows,
        [0.85, 1.35, 3.22, 1.65],
        font_size=6.9,
    )

    lc = bab9["lampiran_c_integritas_akademik"]
    add_sub_heading(doc, lc["heading"])
    add_callout(doc, "Pernyataan Kejujuran Akademik:", lc["declaration"], fill_hex=HEX_ZEBRA, accent_hex=HEX_NAVY)
    add_body_p(doc, lc["ai_usage"], bold_prefix="Penggunaan Alat Bantu AI: ", size=8.2)
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(8)
    p_sig.paragraph_format.space_after = Pt(6)
    format_run(p_sig.add_run(f"Tanda tangan:   {lc['signature']}   |   Tanggal: 13 Desember 2026"), size=8.6, bold=True, color=RGB_NAVY)

    ld = bab9["lampiran_d_checklist"]
    add_sub_heading(doc, ld["heading"])
    chk_rows = [["☑" if it["status"] else "☐", it["item"], it["bukti"]] for it in ld["items"]]
    add_styled_table(
        doc,
        ["Status", "Kriteria Verifikasi Sebelum Pengumpulan", "Bukti Aktual pada Proyek"],
        chk_rows,
        [0.45, 2.80, 3.82],
        font_size=7.0,
    )


def configure_page_and_header_footer(doc: Document) -> None:
    """Setel ukuran kertas A4, margin kompak, serta header & footer berjalan."""
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.45)
    sec.bottom_margin = Inches(0.45)
    sec.left_margin = Inches(0.55)
    sec.right_margin = Inches(0.55)
    sec.header_distance = Inches(0.22)
    sec.footer_distance = Inches(0.22)
    sec.different_first_page_header_footer = True

    # Running header (halaman >= 2)
    hp = sec.header.paragraphs[0]
    hp.paragraph_format.space_after = Pt(2)
    format_run(
        hp.add_run("Laporan Individu Analisis Big Data — NYC Yellow Taxi Q1 2024\tMuhammad Arief Pratama (09021182328020)"),
        size=7.4,
        color=RGB_MUTED,
    )
    add_p_bottom_border(hp, color=HEX_BORDER, sz="4")
    tab_stops = hp.paragraph_format.tab_stops
    tab_stops.add_tab_stop(Inches(CONTENT_WIDTH_IN), 2)  # 2 = RIGHT tab alignment

    # Running footer (halaman >= 2)
    fp = sec.footer.paragraphs[0]
    fp.paragraph_format.space_before = Pt(2)
    fp.paragraph_format.tab_stops.add_tab_stop(Inches(CONTENT_WIDTH_IN), 2)
    format_run(
        fp.add_run("Jalur C Hibrida: PySpark 4.3.0 • BigQuery Sandbox • Streamlit & Plotly\tHalaman "),
        size=7.4,
        color=RGB_MUTED,
    )
    r_pg = fp.add_run()
    format_run(r_pg, size=7.4, bold=True, color=RGB_NAVY)
    add_field(r_pg, "PAGE")
    format_run(fp.add_run(" dari "), size=7.4, color=RGB_MUTED)
    r_num = fp.add_run()
    format_run(r_num, size=7.4, bold=True, color=RGB_NAVY)
    add_field(r_num, "NUMPAGES")


def main() -> None:
    babs = {
        i: json.loads((DRAFTS_DIR / f"bab{i}.json").read_text(encoding="utf-8"))
        for i in range(1, 10)
    }

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(8.4)
    normal.font.color.rgb = RGB_TEXT

    configure_page_and_header_footer(doc)

    build_cover_and_exec_summary(doc, babs[1], babs[8], babs[9])
    build_bab1(doc, babs[1])
    build_bab2(doc, babs[2])
    build_bab3(doc, babs[3])
    build_bab4(doc, babs[4])
    build_bab5(doc, babs[5])
    build_bab6(doc, babs[6])
    build_bab7(doc, babs[7])
    build_bab8(doc, babs[8])
    build_bab9(doc, babs[9])
    build_references_and_appendices(doc, babs[9])

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"SAVED REPORT: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} B)")


if __name__ == "__main__":
    main()
