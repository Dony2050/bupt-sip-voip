#!/usr/bin/env python3
"""Create the editable lab report from the adjacent Markdown and repository figures.

Use --page-source first-pass.pdf after the first render to cache the actual TOC
page numbers for Word readers that do not recalculate fields on opening.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

REPORT_DIR = Path(__file__).resolve().parent
MD_PATH = REPORT_DIR / "实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md"
DOCX_PATH = REPORT_DIR / "实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx"

# Strict monochrome academic palette
BLACK_HEX = "000000"
CODE_RULE_HEX = "999999"
CODE_BG_HEX = "FAFAFA"
C_BLACK = RGBColor(0x00, 0x00, 0x00)

# Classic Chinese university thesis fonts (macOS native + LibreOffice fontconfig verified)
FONT_BODY_CN = "Songti SC" if sys.platform == "darwin" else ("SimSun" if sys.platform == "win32" else "Noto Serif CJK SC")
FONT_HEAD_CN = "Heiti SC" if sys.platform == "darwin" else ("SimHei" if sys.platform == "win32" else "Noto Sans CJK SC")
FONT_LATIN = "Times New Roman"
FONT_MONO = "Menlo" if sys.platform == "darwin" else ("Consolas" if sys.platform == "win32" else "DejaVu Sans Mono")

# A4 geometry: 8.27" - 2 * 0.90" = 6.47" printable width (comfortably fits 6.20" figures & 9-col tables)
PAGE_W_IN = 8.27
PAGE_H_IN = 11.69
MARGIN_LR_IN = 0.90
MARGIN_TOP_IN = 0.72
MARGIN_BOT_IN = 0.72
PRINT_WIDTH_IN = PAGE_W_IN - 2.0 * MARGIN_LR_IN  # 6.47 in

# ---------------------------------------------------------------------------
# Low-Level OOXML Typography & Table Helpers
# ---------------------------------------------------------------------------

def set_run_font(
    run,
    east_asia: str = FONT_BODY_CN,
    latin: str = FONT_LATIN,
    size_pt: Optional[float] = None,
    bold: Optional[bool] = None,
    italic: Optional[bool] = None,
    color: RGBColor = C_BLACK,
) -> None:
    run.font.name = latin
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), latin)
    rFonts.set(qn("w:hAnsi"), latin)
    rFonts.set(qn("w:eastAsia"), east_asia)
    rFonts.set(qn("w:cs"), latin)
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    run.font.color.rgb = color


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in tcPr.findall(qn("w:shd")):
        tcPr.remove(existing)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=60, bottom=60, left=80, right=80) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in tcPr.findall(qn("w:tcMar")):
        tcPr.remove(existing)
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_cell_borders(
    cell,
    top: Optional[Tuple[str, int, str]] = None,
    bottom: Optional[Tuple[str, int, str]] = None,
    left: Optional[Tuple[str, int, str]] = None,
    right: Optional[Tuple[str, int, str]] = None,
) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in tcPr.findall(qn("w:tcBorders")):
        tcPr.remove(existing)
    tcBorders = OxmlElement("w:tcBorders")
    for side, spec in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if spec is None:
            continue
        val, sz, color = spec
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        if val != "none":
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        tcBorders.append(el)
    tcPr.append(tcBorders)


def set_table_no_borders(table) -> None:
    tblPr = table._tbl.tblPr
    for existing in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="none"/><w:bottom w:val="none"/>'
        f'  <w:left w:val="none"/><w:right w:val="none"/>'
        f'  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_table_three_line_borders(table) -> None:
    """Apply standard Chinese academic three-line table (三线表) rules at table level."""
    tblPr = table._tbl.tblPr
    for existing in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="12" w:space="0" w:color="{BLACK_HEX}"/>'
        f'  <w:bottom w:val="single" w:sz="12" w:space="0" w:color="{BLACK_HEX}"/>'
        f'  <w:left w:val="none"/><w:right w:val="none"/>'
        f'  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_paragraph_bottom_border(paragraph, color: str = BLACK_HEX, sz: int = 4) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="3" w:color="{color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def set_table_fixed_layout(table, total_width_in: float) -> None:
    tblPr = table._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(round(total_width_in * 1440))))
    tblW.set(qn("w:type"), "dxa")
    tblLayout = tblPr.find(qn("w:tblLayout"))
    if tblLayout is None:
        tblLayout = OxmlElement("w:tblLayout")
        tblPr.append(tblLayout)
    tblLayout.set(qn("w:type"), "fixed")


def apply_col_widths(table, widths_in: List[float]) -> None:
    """Update BOTH w:tblGrid/w:gridCol AND every cell w:tcW so LibreOffice & Word obey widths."""
    dxa_widths = [max(360, int(round(w * 1440))) for w in widths_in]
    set_table_fixed_layout(table, sum(widths_in))

    tbl = table._tbl
    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    for w_dxa in dxa_widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w_dxa))
        new_grid.append(gc)
    tbl.tblPr.addnext(new_grid)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            if idx >= len(dxa_widths):
                break
            tcPr = cell._tc.get_or_add_tcPr()
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.insert(0, tcW)
            tcW.set(qn("w:w"), str(dxa_widths[idx]))
            tcW.set(qn("w:type"), "dxa")


def add_page_field(paragraph, field_name: str = "PAGE", size_pt: float = 9.0, cached: str = "1") -> None:
    r1 = paragraph.add_run()
    set_run_font(r1, FONT_BODY_CN, FONT_LATIN, size_pt=size_pt)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r1._r.append(fld_begin)

    r2 = paragraph.add_run()
    set_run_font(r2, FONT_BODY_CN, FONT_LATIN, size_pt=size_pt)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    r2._r.append(instr)

    r3 = paragraph.add_run()
    set_run_font(r3, FONT_BODY_CN, FONT_LATIN, size_pt=size_pt)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r3._r.append(fld_sep)

    r4 = paragraph.add_run(cached)
    set_run_font(r4, FONT_BODY_CN, FONT_LATIN, size_pt=size_pt)

    r5 = paragraph.add_run()
    set_run_font(r5, FONT_BODY_CN, FONT_LATIN, size_pt=size_pt)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r5._r.append(fld_end)


# ---------------------------------------------------------------------------
# Inline Markdown & Math Helpers
# ---------------------------------------------------------------------------

def clean_latex_math(expr: str) -> str:
    """Convert light LaTeX math into clean Unicode notation without raw TeX macros."""
    s = expr.strip()
    s = s.replace(r"\quad", "    ")
    s = s.replace(r"\Delta", "Δ")
    s = s.replace(r"\times", "×")
    s = s.replace(r"\cdot", "·")
    s = re.sub(r"\\text\{([^}]+)\}", r"\1", s)
    # Replace subscripts BEFORE \frac so nested braces never split prematurely
    for k, v in (("_{i-1}", "ᵢ₋₁"), ("_{i}", "ᵢ"), ("_i", "ᵢ")):
        s = s.replace(k, v)
    s = re.sub(r"\\frac\{([^}]+)\}\{([^}]+)\}", r"( \1 ) / \2", s)
    s = s.replace(" - ", " − ")
    return s


INLINE_PATTERN = re.compile(
    r"(\*\*[^*]+\*\*|`[^`]+`|\$[^$]+\$|\*[^*\n]+\*|\[\d+(?:[,–-]\d+)*\])"
)


def append_inline_formatted(
    paragraph,
    text: str,
    base_size: float = 12.0,
    base_bold: bool = False,
    base_italic: bool = False,
    east_asia: str = FONT_BODY_CN,
    latin: str = FONT_LATIN,
    code_size: Optional[float] = None,
) -> None:
    """Render **bold**, `code`, *italic*, $math$, and <br> in strict black ink."""
    mono_sz = code_size if code_size is not None else max(base_size - 1.5, 8.0)
    parts_br = re.split(r"<br\s*/?>", text)
    for br_idx, segment in enumerate(parts_br):
        if br_idx > 0:
            paragraph.add_run().add_break()
        pos = 0
        for m in INLINE_PATTERN.finditer(segment):
            if m.start() > pos:
                r = paragraph.add_run(segment[pos : m.start()])
                set_run_font(
                    r, east_asia, latin, size_pt=base_size,
                    bold=base_bold, italic=base_italic, color=C_BLACK,
                )
            tok = m.group(0)
            if tok.startswith("**") and tok.endswith("**"):
                inner = tok[2:-2]
                if "`" in inner or "$" in inner:
                    append_inline_formatted(
                        paragraph, inner, base_size=base_size,
                        base_bold=True, base_italic=base_italic,
                        east_asia=east_asia, latin=latin, code_size=mono_sz,
                    )
                else:
                    r = paragraph.add_run(inner)
                    set_run_font(
                        r, east_asia, latin, size_pt=base_size,
                        bold=True, italic=base_italic, color=C_BLACK,
                    )
            elif tok.startswith("`") and tok.endswith("`"):
                code_txt = tok[1:-1]
                # Keep short numeric values + units together, allow long paths to break cleanly after '/'
                code_txt = re.sub(r"(\d)\s+(s|ms|B|MB|MiB|KB|kbps|fps|Hz|kHz)\b", "\\1\u00a0\\2", code_txt)
                if len(code_txt) > 18 and "/" in code_txt:
                    code_txt = code_txt.replace("/", "/\u200b")
                r = paragraph.add_run(code_txt)
                set_run_font(
                    r, FONT_BODY_CN, FONT_MONO, size_pt=mono_sz,
                    bold=base_bold, italic=False, color=C_BLACK,
                )
            elif tok.startswith("$") and tok.endswith("$"):
                r = paragraph.add_run(clean_latex_math(tok[1:-1]))
                set_run_font(
                    r, FONT_BODY_CN, FONT_LATIN, size_pt=base_size,
                    bold=base_bold, italic=True, color=C_BLACK,
                )
            elif tok.startswith("*") and tok.endswith("*"):
                r = paragraph.add_run(tok[1:-1])
                set_run_font(
                    r, east_asia, latin, size_pt=base_size,
                    bold=base_bold, italic=True, color=C_BLACK,
                )
            elif tok.startswith("[") and tok.endswith("]"):
                r = paragraph.add_run(tok)
                set_run_font(
                    r, FONT_BODY_CN, FONT_LATIN, size_pt=base_size,
                    bold=base_bold, italic=False, color=C_BLACK,
                )
                r.font.superscript = True
            pos = m.end()
        if pos < len(segment):
            r = paragraph.add_run(segment[pos:])
            set_run_font(
                r, east_asia, latin, size_pt=base_size,
                bold=base_bold, italic=base_italic, color=C_BLACK,
            )


def display_width(text: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def wrap_code_line(line: str, max_cols: int = 86) -> List[str]:
    """Soft-wrap long code lines so zero horizontal clipping occurs."""
    if display_width(line) <= max_cols:
        return [line]
    indent_len = len(line) - len(line.lstrip(" "))
    cont_indent = " " * min(indent_len + 4, 16)
    out: List[str] = []
    remaining = line
    first = True
    while display_width(remaining) > max_cols:
        limit = max_cols if first else max_cols - len(cont_indent)
        acc = 0
        cut = 0
        last_break = -1
        for i, ch in enumerate(remaining):
            acc += 2 if ord(ch) > 127 else 1
            if ch in (" ", ",", ";", "|", "/") and i > 12:
                last_break = i + 1
            if acc > limit:
                cut = last_break if last_break > 10 else i
                break
        if cut <= 0:
            cut = min(len(remaining), max_cols)
        piece = remaining[:cut].rstrip()
        out.append(piece if first else cont_indent + piece.lstrip())
        remaining = remaining[cut:].lstrip()
        first = False
    if remaining:
        out.append(remaining if first else cont_indent + remaining)
    return out


# ---------------------------------------------------------------------------
# Page Setup, Cover Page, TOC
# ---------------------------------------------------------------------------

def configure_document(doc: Document) -> None:
    doc.core_properties.title = "基于 PJSIP 的音视频 SIP 通信系统设计与实现"
    doc.core_properties.author = "李宇星、林艺翔"
    doc.core_properties.subject = "北京邮电大学《计算机网络实验》"
    doc.core_properties.keywords = "SIP, PJSIP, RTP, P2P, NAT, ICE, TURN, VPS, Qt"
    doc.core_properties.comments = ""
    sec = doc.sections[0]
    sec.page_width = Inches(PAGE_W_IN)
    sec.page_height = Inches(PAGE_H_IN)
    sec.top_margin = Inches(MARGIN_TOP_IN)
    sec.bottom_margin = Inches(MARGIN_BOT_IN)
    sec.left_margin = Inches(MARGIN_LR_IN)
    sec.right_margin = Inches(MARGIN_LR_IN)
    sec.header_distance = Inches(0.45)
    sec.footer_distance = Inches(0.45)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = FONT_LATIN
    normal.font.size = Pt(12.0)
    normal.font.color.rgb = C_BLACK
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), FONT_LATIN)
    rFonts.set(qn("w:hAnsi"), FONT_LATIN)
    rFonts.set(qn("w:eastAsia"), FONT_BODY_CN)
    rFonts.set(qn("w:cs"), FONT_LATIN)

    # Running header (pages 2+) 9pt (小五) pure black centered + 0.5pt black rule
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(2)
    hrun = hp.add_run("北京邮电大学《计算机网络实验》实验报告")
    set_run_font(hrun, FONT_BODY_CN, FONT_LATIN, size_pt=9.0, color=C_BLACK)
    set_paragraph_bottom_border(hp, color=BLACK_HEX, sz=4)

    # Running Footer (pages 2+): 9pt (小五) pure black centered "- N -"
    ftr = sec.footer
    fp = ftr.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(2)
    fp.paragraph_format.space_after = Pt(0)
    r_pre = fp.add_run("- ")
    set_run_font(r_pre, FONT_BODY_CN, FONT_LATIN, size_pt=9.0, color=C_BLACK)
    add_page_field(fp, "PAGE", size_pt=9.0)
    r_post = fp.add_run(" -")
    set_run_font(r_post, FONT_BODY_CN, FONT_LATIN, size_pt=9.0, color=C_BLACK)


def build_cover_page(doc: Document) -> None:
    """Classic standard Chinese university pure black-and-white cover page."""
    p_univ = doc.add_paragraph()
    p_univ.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_univ.paragraph_format.space_before = Pt(42)
    p_univ.paragraph_format.space_after = Pt(14)
    r_u = p_univ.add_run("北京邮电大学计算机学院（国家示范性软件学院）")
    set_run_font(r_u, FONT_HEAD_CN, FONT_LATIN, size_pt=16.0, bold=True, color=C_BLACK)

    p_course = doc.add_paragraph()
    p_course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_course.paragraph_format.space_before = Pt(6)
    p_course.paragraph_format.space_after = Pt(48)
    r_c = p_course.add_run("《计算机网络实验》课程实验报告")
    set_run_font(r_c, FONT_HEAD_CN, FONT_LATIN, size_pt=22.0, bold=True, color=C_BLACK)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(10)
    p_title.paragraph_format.space_after = Pt(14)
    p_title.paragraph_format.line_spacing = 1.35
    r_t = p_title.add_run("基于 PJSIP 的音视频 SIP 通信系统设计与实现")
    set_run_font(r_t, FONT_HEAD_CN, FONT_LATIN, size_pt=18.0, bold=True, color=C_BLACK)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_before = Pt(0)
    p_sub.paragraph_format.space_after = Pt(68)
    r_sub = p_sub.add_run(
        "Design and Implementation of an Audio/Video SIP Communication System Based on PJSIP"
    )
    set_run_font(r_sub, FONT_BODY_CN, FONT_LATIN, size_pt=11.0, italic=False, color=C_BLACK)

    # Clean borderless 2-column info grid with thin black bottom underlines on value column only
    meta_rows = [
        ("小组成员", "李宇星　2026110864"),
        ("小组成员", "林艺翔　2026110865"),
        ("指导教师", "张海旸"),
        ("完成日期", "2026 年 12 月"),
    ]
    mtbl = doc.add_table(rows=len(meta_rows), cols=2)
    mtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(mtbl)
    apply_col_widths(mtbl, [1.50, 3.85])

    for idx, (label, val) in enumerate(meta_rows):
        row = mtbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells
        c0.vertical_alignment = WD_ALIGN_VERTICAL.BOTTOM
        c1.vertical_alignment = WD_ALIGN_VERTICAL.BOTTOM
        set_cell_margins(c0, top=140, bottom=65, left=40, right=40)
        set_cell_margins(c1, top=140, bottom=65, left=60, right=60)
        set_cell_borders(c1, bottom=("single", 6, BLACK_HEX))

        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        r0 = p0.add_run(label)
        set_run_font(r0, FONT_HEAD_CN, FONT_LATIN, size_pt=12.5, bold=False, color=C_BLACK)

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        r1 = p1.add_run(val)
        set_run_font(r1, FONT_BODY_CN, FONT_LATIN, size_pt=12.5, bold=False, color=C_BLACK)

    p_loc = doc.add_paragraph()
    p_loc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_loc.paragraph_format.space_before = Pt(105)
    p_loc.paragraph_format.space_after = Pt(0)
    r_loc = p_loc.add_run("北京邮电大学")
    set_run_font(r_loc, FONT_BODY_CN, FONT_LATIN, size_pt=12.0, color=C_BLACK)

    doc.add_page_break()


def anchor(title):
    return "Lab_" + hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]


def read_pages(path, headings):
    if not path:
        return {}
    from pypdf import PdfReader
    compact = lambda s: re.sub(r"\s+", "", s.replace("\u200b", ""))
    pages = [compact(p.extract_text()) for p in PdfReader(path).pages]
    located = {}
    for _, title in headings:
        key = title.replace("`", "")
        hits = [i+1 for i, p in enumerate(pages) if i > 1 and compact(key) in p]
        if not hits:
            raise ValueError(f"Cannot find heading in the rendered PDF: {title}")
        located[key] = str(hits[0])
    return located


def build_toc_page(doc: Document, headings: List[Tuple[int, str]], pages) -> None:
    """Clean classic monochrome TOC page guaranteed to fit on Page 2."""
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(2)
    p_title.paragraph_format.space_after = Pt(10)
    p_title.paragraph_format.keep_with_next = True
    rt = p_title.add_run("目  录")
    set_run_font(rt, FONT_HEAD_CN, FONT_LATIN, size_pt=16.0, bold=True, color=C_BLACK)

    for lvl, raw_title in headings:
        if lvl > 2:
            continue
        title = raw_title.replace("`", "")
        is_major = lvl == 1 or title in ("摘  要", "参考文献")
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(6 if is_major else 1)
        pf.space_after = Pt(1.5 if is_major else 0.5)
        pf.line_spacing = Pt(19 if is_major else 17)
        if is_major:
            pf.left_indent = Pt(0)
            r = p.add_run(title)
            set_run_font(r, FONT_HEAD_CN, FONT_LATIN, size_pt=11.0, bold=True, color=C_BLACK)
        else:
            pf.left_indent = Pt(20)
            r = p.add_run(title)
            set_run_font(r, FONT_BODY_CN, FONT_LATIN, size_pt=10.5, color=C_BLACK)
        # Keep the cached page field and let the entire title work as a
        # navigation target in both Word and a PDF exported by LibreOffice.
        link = OxmlElement("w:hyperlink")
        link.set(qn("w:anchor"), anchor(title))
        link.append(r._r)
        p._p.append(link)
        pf.tab_stops.add_tab_stop(Inches(PRINT_WIDTH_IN - .07), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        p.add_run("\t")
        add_page_field(p, "PAGEREF " + anchor(title) + " \\h", 10.5, pages.get(title, "—"))


# ---------------------------------------------------------------------------
# Block Renderers
# ---------------------------------------------------------------------------

def add_heading(doc: Document, level: int, text: str, force_page_break: bool = False) -> None:
    p = doc.add_paragraph(style=f"Heading {min(level,3)}")
    pf = p.paragraph_format
    pf.keep_with_next = True
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.12
    clean_text = text.replace("`", "")
    book_id = str(len(doc.element.xpath("//w:bookmarkStart")) + 1)
    bm = OxmlElement("w:bookmarkStart")
    bm.set(qn("w:id"), book_id)
    bm.set(qn("w:name"), anchor(clean_text))
    p._p.append(bm)

    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.page_break_before = force_page_break
        pf.space_before = Pt(4 if force_page_break else 14)
        pf.space_after = Pt(10)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_HEAD_CN, FONT_LATIN, size_pt=16.0, bold=True, color=C_BLACK)
        outline = "0"
    elif level == 2:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.space_before = Pt(9)
        pf.space_after = Pt(4)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_HEAD_CN, FONT_LATIN, size_pt=14.0, bold=True, color=C_BLACK)
        outline = "1"
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.space_before = Pt(8)
        pf.space_after = Pt(3.5)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_HEAD_CN, FONT_LATIN, size_pt=12.0, bold=True, color=C_BLACK)
        outline = "2"

    pPr = p._p.get_or_add_pPr()
    ol = OxmlElement("w:outlineLvl")
    ol.set(qn("w:val"), outline)
    pPr.append(ol)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), book_id)
    p._p.append(end)


def add_body_paragraph(
    doc: Document,
    text: str,
    indent: bool = True,
    keep_with_next: bool = False,
    space_before: float = 0.0,
    space_after: float = 1.8,
    align: int = WD_ALIGN_PARAGRAPH.JUSTIFY,
) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.first_line_indent = Pt(24.0 if indent else 0.0)
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    # Chinese course report fixed 18pt line spacing for 小四 (12pt) Songti SC
    pf.line_spacing = Pt(18.0)
    pf.widow_control = True
    pf.keep_with_next = keep_with_next
    append_inline_formatted(p, text, base_size=12.0, code_size=10.5)


def add_table_caption(doc: Document, text: str) -> None:
    """Table caption placed ABOVE three-line tables: centered 10.5pt (五号) bold black."""
    clean = text.strip()
    if clean.startswith("**") and clean.endswith("**"):
        clean = clean[2:-2].strip()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(2)
    pf.line_spacing = Pt(15.0)
    pf.keep_with_next = True
    append_inline_formatted(p, clean, base_size=10.5, base_bold=True, code_size=9.5)


def add_numbered_paragraph(doc: Document, num_marker: str, text: str) -> None:
    """Standard Chinese thesis numbered paragraph (2-char first-line indent, fixed 20pt leading)."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.first_line_indent = Pt(24.0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(3.0)
    pf.line_spacing = Pt(18.0)
    rm = p.add_run(num_marker + " ")
    set_run_font(rm, FONT_BODY_CN, FONT_LATIN, size_pt=12.0, bold=False, color=C_BLACK)
    append_inline_formatted(p, text, base_size=12.0, code_size=10.5)


def add_reference_item(doc: Document, ref_tag: str, text: str) -> None:
    """Hanging indent and a live reference URL that also works in print."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.left_indent = Pt(24.0)
    pf.first_line_indent = Pt(-24.0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(2.5)
    pf.line_spacing = Pt(16.0)
    pf.keep_together = True
    rt = p.add_run(ref_tag + " ")
    set_run_font(rt, FONT_BODY_CN, FONT_LATIN, size_pt=10.5, bold=False, color=C_BLACK)
    description, sep, suffix = text.partition("https://")
    append_inline_formatted(p, description, base_size=10.5, code_size=9.5)
    if sep:
        url = sep + suffix
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
        run = p.add_run(url)
        set_run_font(run, FONT_BODY_CN, FONT_LATIN, size_pt=10.5, color=C_BLACK)
        link.append(run._r)
        p._p.append(link)


def add_math_block(doc: Document, expr: str) -> None:
    """Plain centered academic math display paragraph (no box, no fill)."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.25
    r = p.add_run(clean_latex_math(expr))
    set_run_font(r, FONT_BODY_CN, FONT_LATIN, size_pt=11.5, bold=False, italic=True, color=C_BLACK)


def add_code_block(doc: Document, raw_lines: List[str]) -> None:
    """Ultra-clean thesis code listing: Menlo 8.2pt pure black, 0.5pt top/bottom rules only."""
    wrapped: List[str] = []
    for ln in raw_lines:
        wrapped.extend(wrap_code_line(ln.rstrip("\r\n"), max_cols=86))

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(tbl)
    apply_col_widths(tbl, [PRINT_WIDTH_IN])
    row = tbl.rows[0]
    if len(wrapped) <= 34:
        set_row_cant_split(row)

    cell = row.cells[0]
    set_cell_shading(cell, CODE_BG_HEX)
    set_cell_margins(cell, top=80, bottom=80, left=110, right=110)
    set_cell_borders(
        cell,
        top=("single", 4, CODE_RULE_HEX),
        bottom=("single", 4, CODE_RULE_HEX),
        left=("none", 0, BLACK_HEX),
        right=("none", 0, BLACK_HEX),
    )
    for idx, ln in enumerate(wrapped):
        cp = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cp.paragraph_format.first_line_indent = Pt(0)
        cp.paragraph_format.space_before = Pt(0)
        cp.paragraph_format.space_after = Pt(0)
        cp.paragraph_format.line_spacing = 1.15
        cr = cp.add_run(ln if ln else " ")
        set_run_font(cr, FONT_BODY_CN, FONT_MONO, size_pt=8.2, bold=False, color=C_BLACK)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(3)
    sp.paragraph_format.line_spacing = Pt(2)


def compute_col_widths(rows: List[List[str]], total_w: float) -> List[float]:
    ncols = len(rows[0])
    scores = [0.0] * ncols
    for r_idx, row in enumerate(rows):
        for c_idx in range(min(ncols, len(row))):
            txt = re.sub(r"\*\*|`|</?br\s*/?>", "", row[c_idx])
            w = float(display_width(txt))
            if r_idx == 0:
                scores[c_idx] = max(scores[c_idx], w * 1.15)
            else:
                scores[c_idx] = max(scores[c_idx], min(w, 66.0))
    weights = [max(s, 6.0) ** 0.72 for s in scores]
    wsum = sum(weights)
    widths = [total_w * (wt / wsum) for wt in weights]
    min_w = 0.44 if ncols >= 7 else (0.50 if ncols >= 5 else 0.78)
    deficit = 0.0
    for i in range(ncols):
        if widths[i] < min_w:
            deficit += min_w - widths[i]
            widths[i] = min_w
    if deficit > 0:
        adjustable = [i for i in range(ncols) if widths[i] > min_w + 0.15]
        if adjustable:
            adj_sum = sum(widths[i] for i in adjustable)
            for i in adjustable:
                widths[i] -= deficit * (widths[i] / adj_sum)
    return widths


def add_three_line_table(doc: Document, table_lines: List[str]) -> None:
    """Strict Chinese academic three-line table (三线表): 1.5pt / 0.75pt / 1.5pt, pure white fill."""
    parsed_rows: List[List[str]] = []
    aligns: List[str] = []
    for idx, raw in enumerate(table_lines):
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if idx == 1 and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells):
            for c in cells:
                c = c.replace(" ", "")
                if c.startswith(":") and c.endswith(":"):
                    aligns.append("center")
                elif c.endswith(":"):
                    aligns.append("right")
                else:
                    aligns.append("left")
            continue
        parsed_rows.append(cells)

    if not parsed_rows:
        return

    ncols = len(parsed_rows[0])
    if any(len(row) != ncols for row in parsed_rows):
        raise ValueError(f"Inconsistent table: {parsed_rows[0]}")
    while len(aligns) < ncols:
        aligns.append("left")

    # Avoid abutting numerals at a right-aligned/left-aligned boundary.
    for i in range(ncols - 1):
        if aligns[i] == "right" and aligns[i + 1] == "left":
            aligns[i] = "center"
    col_widths = compute_col_widths(parsed_rows, PRINT_WIDTH_IN)
    font_sz = 7.5 if ncols >= 8 else (8.2 if ncols >= 6 else (9.0 if ncols >= 5 else 9.5))
    code_sz = max(font_sz - 0.3, 7.1)
    cell_pad_lr = 42 if ncols >= 8 else (62 if ncols >= 6 else 78)
    cell_pad_tb = 28 if ncols >= 8 else 30

    tbl = doc.add_table(rows=len(parsed_rows), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_three_line_borders(tbl)
    apply_col_widths(tbl, col_widths)

    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }

    last_row_idx = len(parsed_rows) - 1
    keep_whole_table = len(parsed_rows) <= 7
    for r_idx, row_vals in enumerate(parsed_rows):
        row = tbl.rows[r_idx]
        set_row_cant_split(row)
        if r_idx == 0:
            set_row_header(row)
        for c_idx in range(ncols):
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            # Allow long .pcapng filenames in tables to wrap cleanly at underscores if tight
            if ".pcapng" in val and ncols >= 7:
                val = val.replace("_", "_\u200b")
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top=cell_pad_tb, bottom=cell_pad_tb, left=cell_pad_lr, right=cell_pad_lr)

            # Enforce explicit three-line rules on header row and final row
            if r_idx == 0:
                set_cell_borders(
                    cell,
                    top=("single", 12, BLACK_HEX),     # 1.5pt
                    bottom=("single", 6, BLACK_HEX),   # 0.75pt
                    left=("none", 0, BLACK_HEX),
                    right=("none", 0, BLACK_HEX),
                )
            elif r_idx == last_row_idx:
                set_cell_borders(
                    cell,
                    top=("none", 0, BLACK_HEX),
                    bottom=("single", 12, BLACK_HEX),  # 1.5pt
                    left=("none", 0, BLACK_HEX),
                    right=("none", 0, BLACK_HEX),
                )
            else:
                set_cell_borders(
                    cell,
                    top=("none", 0, BLACK_HEX),
                    bottom=("none", 0, BLACK_HEX),
                    left=("none", 0, BLACK_HEX),
                    right=("none", 0, BLACK_HEX),
                )

            p = cell.paragraphs[0]
            p.alignment = align_map[aligns[c_idx]]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = Pt(12.0 if ncols >= 7 else 13.0)
            if keep_whole_table and r_idx < last_row_idx:
                p.paragraph_format.keep_with_next = True
            append_inline_formatted(
                p, val, base_size=font_sz, base_bold=(r_idx == 0), code_size=code_sz
            )

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(3)
    sp.paragraph_format.line_spacing = Pt(2)


def add_figure(doc: Document, rel_path: str, alt: str, caption: Optional[str]) -> None:
    """Embed lossless image at compact thesis scale with orphan-proof 10.5pt black caption."""
    abs_path = (MD_PATH.parent / rel_path).resolve()
    if not abs_path.exists():
        raise FileNotFoundError(f"Missing report image: {abs_path}")

    with Image.open(abs_path) as im:
        w_px, h_px = im.size
    ratio = w_px / float(h_px)

    # Scale wide path and call-flow figures to the text column.
    max_height = 3.95 if "diagrams/" in rel_path else 4.05
    disp_w = min(PRINT_WIDTH_IN - 0.08, max_height * ratio)

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.first_line_indent = Pt(0)
    p_img.paragraph_format.space_before = Pt(3)
    p_img.paragraph_format.space_after = Pt(1)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    shape = run.add_picture(str(abs_path), width=Inches(disp_w))
    shape._inline.docPr.set("descr", alt)

    cap_text = caption.strip() if caption else alt.strip()
    if cap_text.startswith("*") and cap_text.endswith("*"):
        cap_text = cap_text[1:-1].strip()
    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.first_line_indent = Pt(0)
    p_cap.paragraph_format.space_before = Pt(1)
    p_cap.paragraph_format.space_after = Pt(4)
    p_cap.paragraph_format.line_spacing = Pt(14.0)
    p_cap.paragraph_format.keep_together = True
    append_inline_formatted(
        p_cap, cap_text, base_size=10.5, base_bold=False, base_italic=False, code_size=9.5
    )


# ---------------------------------------------------------------------------
# Main Markdown Parser & Builder
# ---------------------------------------------------------------------------

def extract_toc_headings(lines: List[str]) -> List[Tuple[int, str]]:
    headings: List[Tuple[int, str]] = []
    in_code = False
    started = False
    for ln in lines:
        s = ln.rstrip("\r\n")
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if s.strip() == "## 摘  要":
            started = True
        if not started:
            continue
        if s.startswith("# "):
            headings.append((1, s[2:].strip()))
        elif s.startswith("## "):
            title = s[3:].strip()
            lvl = 1 if title in ("摘  要", "参考文献") else 2
            headings.append((lvl, title))
        elif s.startswith("### "):
            headings.append((3, s[4:].strip()))
    return headings


def build_report(page_source=None) -> None:
    md_text = MD_PATH.read_text(encoding="utf-8")

    raw_lines = md_text.splitlines()
    headings = extract_toc_headings(raw_lines)

    doc = Document()
    configure_document(doc)
    build_cover_page(doc)
    if not headings or headings[0][1] != "摘  要" or len(set(h for _,h in headings)) != len(headings):
        raise ValueError("The report must have an abstract and unique heading names")
    build_toc_page(doc, headings, read_pages(page_source, headings))

    start_idx = 0
    for idx, ln in enumerate(raw_lines):
        if ln.strip() == "## 摘  要":
            start_idx = idx
            break

    i = start_idx
    n = len(raw_lines)
    fig_count = 0
    tbl_count = 0
    code_count = 0

    while i < n:
        stripped = raw_lines[i].strip()
        if not stripped or stripped == "---":
            i += 1
            continue

        if stripped == "<!-- page -->":
            doc.add_page_break()
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            code_lines: List[str] = []
            i += 1
            while i < n and not raw_lines[i].strip().startswith("```"):
                code_lines.append(raw_lines[i])
                i += 1
            i += 1
            add_code_block(doc, code_lines)
            code_count += 1
            continue

        # Display math block $$ ... $$
        if stripped.startswith("$$") and stripped.endswith("$$") and len(stripped) > 4:
            add_math_block(doc, stripped[2:-2])
            i += 1
            continue

        # Headings
        if stripped.startswith("# "):
            add_heading(doc, 1, stripped[2:].strip(), force_page_break=not stripped.startswith("# 第 1 章"))
            i += 1
            continue
        if stripped.startswith("## "):
            title = stripped[3:].strip()
            if title in ("摘  要", "参考文献"):
                add_heading(doc, 1, title, force_page_break=True)
            else:
                add_heading(doc, 2, title)
            i += 1
            continue
        if stripped.startswith("### "):
            add_heading(doc, 3, stripped[4:].strip())
            i += 1
            continue

        # Markdown table -> Three-line table (三线表)
        if stripped.startswith("|") and stripped.endswith("|"):
            t_lines: List[str] = []
            while i < n and raw_lines[i].strip().startswith("|") and raw_lines[i].strip().endswith("|"):
                t_lines.append(raw_lines[i].strip())
                i += 1
            add_three_line_table(doc, t_lines)
            tbl_count += 1
            continue

        # Image with optional italic caption below
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            alt, rel = img_m.group(1), img_m.group(2)
            caption = None
            j = i + 1
            while j < n and not raw_lines[j].strip():
                j += 1
            if (
                j < n
                and raw_lines[j].strip().startswith("*")
                and raw_lines[j].strip().endswith("*")
                and not raw_lines[j].strip().startswith("**")
            ):
                caption = raw_lines[j].strip()
                i = j + 1
            else:
                i += 1
            add_figure(doc, rel, alt, caption)
            fig_count += 1
            continue

        # Bibliography entry: [1] ...
        ref_m = re.match(r"^(\[\d+\])\s+(.*)$", stripped)
        if ref_m:
            add_reference_item(doc, ref_m.group(1), ref_m.group(2))
            i += 1
            continue

        # Numbered paragraph: 1. ...
        ol_m = re.match(r"^(\d+\.)\s+(.*)$", stripped)
        if ol_m:
            add_numbered_paragraph(doc, ol_m.group(1), ol_m.group(2))
            i += 1
            continue

        # Table caption right above table: **表 X-Y  ...**
        if stripped.startswith("**表 ") and stripped.endswith("**"):
            add_table_caption(doc, stripped)
            i += 1
            continue

        # Keywords line in Abstract (flush left, non-justified so characters never stretch)
        if stripped.startswith("**关键词**"):
            add_body_paragraph(
                doc, stripped, indent=False, space_before=8.0, space_after=4.0,
                align=WD_ALIGN_PARAGRAPH.LEFT,
            )
            i += 1
            continue

        # Standard body paragraph (2-char first-line indent)
        add_body_paragraph(doc, stripped, indent=True)
        i += 1

    temporary = DOCX_PATH.with_suffix(".tmp")
    doc.save(str(temporary))
    temporary.replace(DOCX_PATH)
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", md_text))
    print(f"Generated DOCX: {DOCX_PATH} ({DOCX_PATH.stat().st_size:,} bytes)")
    print(f"Stats: CJK={cjk_chars}, figures={fig_count}, tables={tbl_count}, code_blocks={code_count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page-source", type=Path, help="PDF rendered from the same report")
    build_report(parser.parse_args().page_source)
