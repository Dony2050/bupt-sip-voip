#!/usr/bin/env python3
"""
BUPT Computer Networks Lab Report — Publication-Grade Word (.docx) Generator
Reads `/Users/dony/Project/计网/report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md`
and builds an academic Word document with BUPT Navy styling, formal cover page,
table of contents, shaded Menlo code blocks, styled zebra tables, aspect-ratio-safe
embedded figures with orphan-proof captions, and page-numbered running headers/footers.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image
import docx
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

REPORT_DIR = Path("/Users/dony/Project/计网/report")
MD_PATH = REPORT_DIR / "实验报告_基于PJSIP的音视频SIP通信系统设计与实现.md"
DOCX_PATH = REPORT_DIR / "实验报告_基于PJSIP的音视频SIP通信系统设计与实现.docx"

# Palette — BUPT Academic Navy
NAVY_HEX = "1B365D"
BLUE_HEX = "234E82"
ACCENT_HEX = "2B6CB0"
CODE_BG_HEX = "F1F5F9"
CODE_HDR_HEX = "E2E8F0"
CALLOUT_BG_HEX = "EFF6FF"
ZEBRA_HEX = "F8FAFC"
BORDER_HEX = "CBD5E1"
PLACEHOLDER_BG_HEX = "FEF3C7"

C_NAVY = RGBColor(0x1B, 0x36, 0x5D)
C_BLUE = RGBColor(0x23, 0x4E, 0x82)
C_ACCENT = RGBColor(0x2B, 0x6C, 0xB0)
C_BODY = RGBColor(0x1F, 0x29, 0x37)
C_MUTED = RGBColor(0x47, 0x55, 0x69)
C_LIGHT_MUTED = RGBColor(0x64, 0x74, 0x8B)
C_CODE_INLINE = RGBColor(0x1E, 0x40, 0xAF)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_WARN = RGBColor(0x92, 0x40, 0x0E)

FONT_CN = "PingFang SC"
FONT_MONO = "Menlo"

PRINT_WIDTH_IN = 6.51  # A4 8.27" - 2 * 0.88" margins


# ---------------------------------------------------------------------------
# Low-Level OOXML Helpers
# ---------------------------------------------------------------------------

def set_run_font(
    run,
    font_name: str = FONT_CN,
    size_pt: Optional[float] = None,
    bold: Optional[bool] = None,
    italic: Optional[bool] = None,
    color: Optional[RGBColor] = None,
) -> None:
    run.font.name = font_name
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:eastAsia"), font_name)
    rFonts.set(qn("w:cs"), font_name)
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in tcPr.findall(qn("w:shd")):
        tcPr.remove(existing)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=70, bottom=70, left=110, right=110) -> None:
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


def set_table_borders(table, color: str = BORDER_HEX, sz: int = 4) -> None:
    tblPr = table._tbl.tblPr
    for existing in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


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


def set_paragraph_bottom_border(paragraph, color: str = NAVY_HEX, sz: int = 12) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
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
    """Force BOTH w:tblGrid/w:gridCol AND every cell's w:tcW so LibreOffice & Word honor exact widths."""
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
    tblPr = tbl.tblPr
    tblPr.addnext(new_grid)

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


def add_field(paragraph, field_name: str, size_pt: float = 8.5, color: RGBColor = C_LIGHT_MUTED) -> None:
    r1 = paragraph.add_run()
    set_run_font(r1, FONT_CN, size_pt=size_pt, color=color)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r1._r.append(fld_begin)

    r2 = paragraph.add_run()
    set_run_font(r2, FONT_CN, size_pt=size_pt, color=color)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    r2._r.append(instr)

    r3 = paragraph.add_run()
    set_run_font(r3, FONT_CN, size_pt=size_pt, color=color)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r3._r.append(fld_sep)

    r4 = paragraph.add_run("1")
    set_run_font(r4, FONT_CN, size_pt=size_pt, color=color)

    r5 = paragraph.add_run()
    set_run_font(r5, FONT_CN, size_pt=size_pt, color=color)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r5._r.append(fld_end)


# ---------------------------------------------------------------------------
# Text & Inline Markdown / Math Helpers
# ---------------------------------------------------------------------------

def clean_latex_math(expr: str) -> str:
    """Convert light LaTeX math in this report into crisp Unicode mathematical notation."""
    s = expr.strip()
    s = s.replace(r"\quad", "    ")
    s = re.sub(r"\\text\{([^}]+)\}", r"\1", s)
    sub_map = {
        "_{i-1}": "ᵢ₋₁",
        "_{i}": "ᵢ",
        "_i": "ᵢ",
    }
    for k, v in sub_map.items():
        s = s.replace(k, v)
    s = re.sub(
        r"\\frac\{([^}]+)\}\{([^}]+)\}",
        r"( \1 ) / \2",
        s,
    )
    s = s.replace(" - ", " − ")
    return s


INLINE_PATTERN = re.compile(
    r"(\*\*[^*]+\*\*|`[^`]+`|\$[^$]+\$|\*[^*\n]+\*)"
)


def append_inline_formatted(
    paragraph,
    text: str,
    base_size: float = 10.2,
    base_color: RGBColor = C_BODY,
    base_bold: bool = False,
    base_italic: bool = False,
) -> None:
    """Render inline **bold**, `code`, *italic*, $math$, and <br> cleanly."""
    parts_br = re.split(r"<br\s*/?>", text)
    for br_idx, segment in enumerate(parts_br):
        if br_idx > 0:
            paragraph.add_run().add_break()
        pos = 0
        for m in INLINE_PATTERN.finditer(segment):
            if m.start() > pos:
                r = paragraph.add_run(segment[pos : m.start()])
                set_run_font(
                    r,
                    FONT_CN,
                    size_pt=base_size,
                    bold=base_bold,
                    italic=base_italic,
                    color=base_color,
                )
            tok = m.group(0)
            if tok.startswith("**") and tok.endswith("**"):
                inner = tok[2:-2]
                # Allow nested `code` inside **bold**
                if "`" in inner:
                    append_inline_formatted(
                        paragraph,
                        inner,
                        base_size=base_size,
                        base_color=base_color,
                        base_bold=True,
                        base_italic=base_italic,
                    )
                else:
                    r = paragraph.add_run(inner)
                    set_run_font(
                        r,
                        FONT_CN,
                        size_pt=base_size,
                        bold=True,
                        italic=base_italic,
                        color=base_color,
                    )
            elif tok.startswith("`") and tok.endswith("`"):
                r = paragraph.add_run(tok[1:-1])
                code_color = RGBColor(0xBF, 0xDB, 0xFE) if base_color == C_WHITE else C_CODE_INLINE
                set_run_font(
                    r,
                    FONT_MONO,
                    size_pt=max(base_size - 1.2, 8.0),
                    bold=base_bold,
                    color=code_color,
                )
            elif tok.startswith("$") and tok.endswith("$"):
                r = paragraph.add_run(clean_latex_math(tok[1:-1]))
                set_run_font(
                    r,
                    FONT_CN,
                    size_pt=base_size,
                    bold=base_bold,
                    italic=True,
                    color=C_NAVY,
                )
            elif tok.startswith("*") and tok.endswith("*"):
                r = paragraph.add_run(tok[1:-1])
                set_run_font(
                    r,
                    FONT_CN,
                    size_pt=base_size,
                    bold=base_bold,
                    italic=True,
                    color=base_color,
                )
            pos = m.end()
        if pos < len(segment):
            r = paragraph.add_run(segment[pos:])
            set_run_font(
                r,
                FONT_CN,
                size_pt=base_size,
                bold=base_bold,
                italic=base_italic,
                color=base_color,
            )


def display_width(text: str) -> int:
    """Approximate monospace column width (CJK = 2, ASCII = 1)."""
    w = 0
    for ch in text:
        w += 2 if ord(ch) > 127 else 1
    return w


def wrap_code_line(line: str, max_cols: int = 86) -> List[str]:
    """Soft-wrap long code lines cleanly so zero overflow occurs in Word/PDF."""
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
# Document Sections: Cover, TOC, Header/Footer
# ---------------------------------------------------------------------------

def configure_document(doc: Document) -> None:
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)   # A4
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.85)
    sec.bottom_margin = Inches(0.85)
    sec.left_margin = Inches(0.88)
    sec.right_margin = Inches(0.88)
    sec.header_distance = Inches(0.42)
    sec.footer_distance = Inches(0.42)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal.font.size = Pt(10.2)
    normal.font.color.rgb = C_BODY
    rPr = normal.element.get_or_add_rPr()
    rFonts = OxmlElement("w:rFonts")
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rFonts.set(qn(f"w:{attr}"), FONT_CN)
    rPr.insert(0, rFonts)

    # Running Header (pages 2+)
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(4)
    hrun = hp.add_run("北京邮电大学《计算机网络实验》实验报告 — 基于 PJSIP 的音视频 SIP 通信系统")
    set_run_font(hrun, FONT_CN, size_pt=8.5, color=C_LIGHT_MUTED)
    set_paragraph_bottom_border(hp, color=BORDER_HEX, sz=6)

    # Running Footer (pages 2+)
    ftr = sec.footer
    fp_blank = ftr.paragraphs[0]
    fp_blank.paragraph_format.space_before = Pt(0)
    fp_blank.paragraph_format.space_after = Pt(0)
    ftbl = ftr.add_table(rows=1, cols=2, width=Inches(PRINT_WIDTH_IN))
    ftbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(ftbl)
    apply_col_widths(ftbl, [4.2, PRINT_WIDTH_IN - 4.2])
    c_left, c_right = ftbl.rows[0].cells
    set_cell_borders(c_left, top=("single", 6, BORDER_HEX))
    set_cell_borders(c_right, top=("single", 6, BORDER_HEX))
    set_cell_margins(c_left, top=60, bottom=0, left=0, right=0)
    set_cell_margins(c_right, top=60, bottom=0, left=0, right=0)

    pl = c_left.paragraphs[0]
    pl.alignment = WD_ALIGN_PARAGRAPH.LEFT
    rl = pl.add_run("北京邮电大学计算机学院（国家示范性软件学院）")
    set_run_font(rl, FONT_CN, size_pt=8.5, color=C_LIGHT_MUTED)

    pr = c_right.paragraphs[0]
    pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_pre = pr.add_run("第 ")
    set_run_font(r_pre, FONT_CN, size_pt=8.5, color=C_LIGHT_MUTED)
    add_field(pr, "PAGE")
    r_mid = pr.add_run(" 页 / 共 ")
    set_run_font(r_mid, FONT_CN, size_pt=8.5, color=C_LIGHT_MUTED)
    add_field(pr, "NUMPAGES")
    r_end = pr.add_run(" 页")
    set_run_font(r_end, FONT_CN, size_pt=8.5, color=C_LIGHT_MUTED)


def build_cover_page(doc: Document) -> None:
    # Top Navy Banner Strip
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(banner)
    apply_col_widths(banner, [PRINT_WIDTH_IN])
    bcell = banner.rows[0].cells[0]
    set_cell_shading(bcell, NAVY_HEX)
    set_cell_margins(bcell, top=120, bottom=120, left=180, right=180)
    bp = bcell.paragraphs[0]
    bp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ban = bp.add_run("BEIJING UNIVERSITY OF POSTS AND TELECOMMUNICATIONS")
    set_run_font(r_ban, FONT_CN, size_pt=9.5, bold=True, color=C_WHITE)

    # University & College Header
    p_univ = doc.add_paragraph()
    p_univ.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_univ.paragraph_format.space_before = Pt(24)
    p_univ.paragraph_format.space_after = Pt(4)
    r_u = p_univ.add_run("北京邮电大学")
    set_run_font(r_u, FONT_CN, size_pt=26.0, bold=True, color=C_NAVY)

    p_school = doc.add_paragraph()
    p_school.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_school.paragraph_format.space_before = Pt(0)
    p_school.paragraph_format.space_after = Pt(14)
    r_s = p_school.add_run("计算机学院（国家示范性软件学院）")
    set_run_font(r_s, FONT_CN, size_pt=14.5, bold=True, color=C_BLUE)

    p_course = doc.add_paragraph()
    p_course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_course.paragraph_format.space_before = Pt(2)
    p_course.paragraph_format.space_after = Pt(20)
    r_c = p_course.add_run("《计算机网络实验》课程实验报告")
    set_run_font(r_c, FONT_CN, size_pt=19.0, bold=True, color=C_BODY)

    # Framed Experiment Title Card
    title_tbl = doc.add_table(rows=1, cols=1)
    title_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(title_tbl)
    apply_col_widths(title_tbl, [PRINT_WIDTH_IN])
    tcell = title_tbl.rows[0].cells[0]
    set_cell_shading(tcell, CALLOUT_BG_HEX)
    set_cell_margins(tcell, top=175, bottom=175, left=220, right=220)
    set_cell_borders(
        tcell,
        top=("single", 12, NAVY_HEX),
        bottom=("single", 12, NAVY_HEX),
        left=("single", 24, NAVY_HEX),
        right=("single", 6, BORDER_HEX),
    )

    tp1 = tcell.paragraphs[0]
    tp1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp1.paragraph_format.space_before = Pt(0)
    tp1.paragraph_format.space_after = Pt(6)
    tp1.paragraph_format.line_spacing = 1.32
    rt1 = tp1.add_run("基于 PJSIP 开源协议栈的跨平台音视频\nSIP 通信系统设计与实现")
    set_run_font(rt1, FONT_CN, size_pt=18.0, bold=True, color=C_NAVY)

    tp2 = tcell.add_paragraph()
    tp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp2.paragraph_format.space_before = Pt(2)
    tp2.paragraph_format.space_after = Pt(0)
    rt2 = tp2.add_run(
        "Design and Implementation of a Cross-Platform Audio/Video SIP Communication System\n"
        "Powered by PJSIP 2.18, Qt 6, OpenH264/VP8, and ICE/STUN/TURN (BUPT-SipPhone)"
    )
    set_run_font(rt2, FONT_CN, size_pt=9.2, italic=True, color=C_MUTED)

    # Spacer
    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(16)
    p_sp.paragraph_format.space_after = Pt(0)

    # Metadata Info Table (with highlighted placeholders)
    meta_rows = [
        ("小组成员 1", "[成员1姓名]（学号：[成员1学号]）", True),
        ("小组成员 2", "[成员2姓名]（学号：[成员2学号]）", True),
        ("所在班级", "[班级]", True),
        ("指导教师", "张海旸", False),
        ("核心技术栈", "PJSIP 2.18 · Qt 6 · OpenH264 / VP8 · ICE / STUN / TURN · RFC 3261", False),
        ("目标平台", "Windows x64（MSVC 绿色便携版）& macOS ARM64", False),
        ("实验日期", "2026年12月", False),
    ]
    mtbl = doc.add_table(rows=len(meta_rows), cols=2)
    mtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(mtbl)
    apply_col_widths(mtbl, [1.35, 4.85])

    for idx, (label, val, is_placeholder) in enumerate(meta_rows):
        row = mtbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells
        c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(c0, top=82, bottom=82, left=80, right=100)
        set_cell_margins(c1, top=82, bottom=82, left=130, right=90)
        set_cell_borders(c0, bottom=("single", 6, BORDER_HEX))
        set_cell_borders(c1, bottom=("single", 6, BORDER_HEX))
        if is_placeholder:
            set_cell_shading(c1, PLACEHOLDER_BG_HEX)

        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        r0 = p0.add_run(label)
        set_run_font(r0, FONT_CN, size_pt=10.5, bold=True, color=C_NAVY)

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        r1 = p1.add_run(val)
        set_run_font(
            r1,
            FONT_CN,
            size_pt=10.2 if label == "核心技术栈" else 10.5,
            bold=is_placeholder or label == "指导教师",
            color=C_WARN if is_placeholder else C_BODY,
        )

    # Bottom verification badge & note
    p_note = doc.add_paragraph()
    p_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_note.paragraph_format.space_before = Pt(24)
    p_note.paragraph_format.space_after = Pt(4)
    rn1 = p_note.add_run("提示：提交前请将上方黄色高亮占位符替换为真实姓名、学号与班级信息")
    set_run_font(rn1, FONT_CN, size_pt=8.8, italic=True, color=C_WARN)

    p_foot = doc.add_paragraph()
    p_foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_foot.paragraph_format.space_before = Pt(4)
    rf = p_foot.add_run("北京邮电大学计算机学院 · 2026年12月 · 北京")
    set_run_font(rf, FONT_CN, size_pt=10.2, bold=True, color=C_NAVY)

    doc.add_page_break()


def build_toc_page(doc: Document, headings: List[Tuple[int, str]]) -> None:
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(4)
    p_title.paragraph_format.keep_with_next = True
    rt = p_title.add_run("目  录")
    set_run_font(rt, FONT_CN, size_pt=15.0, bold=True, color=C_NAVY)
    set_paragraph_bottom_border(p_title, color=NAVY_HEX, sz=12)

    toc_tbl = doc.add_table(rows=len(headings), cols=2)
    toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(toc_tbl)
    apply_col_widths(toc_tbl, [5.92, PRINT_WIDTH_IN - 5.92])

    for idx, (lvl, title) in enumerate(headings):
        row = toc_tbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells
        is_major = lvl == 1 or title in ("实验摘要", "参考文献与主要技术标准")
        set_cell_margins(
            c0,
            top=16 if is_major else 4,
            bottom=14 if is_major else 4,
            left=36 if is_major else (200 if lvl == 2 else 380),
            right=24,
        )
        set_cell_margins(c1, top=16 if is_major else 4, bottom=14 if is_major else 4, left=16, right=36)
        if is_major:
            set_cell_shading(c0, ZEBRA_HEX)
            set_cell_shading(c1, ZEBRA_HEX)
            set_cell_borders(c0, bottom=("single", 4, BORDER_HEX))
            set_cell_borders(c1, bottom=("single", 4, BORDER_HEX))

        clean_title = title.replace("`", "")
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        p0.paragraph_format.line_spacing = 1.06
        r0 = p0.add_run(clean_title)
        set_run_font(
            r0,
            FONT_CN,
            size_pt=9.4 if is_major else (8.6 if lvl == 2 else 7.9),
            bold=is_major,
            color=C_NAVY if is_major else (C_BODY if lvl == 2 else C_MUTED),
        )

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.06
        tag = "章节" if lvl == 1 else ("摘要" if title == "实验摘要" else ("文献" if "参考" in title else ""))
        r1 = p1.add_run(tag)
        set_run_font(r1, FONT_CN, size_pt=7.8, color=C_LIGHT_MUTED)


# ---------------------------------------------------------------------------
# Block Renderers
# ---------------------------------------------------------------------------

def add_heading(doc: Document, level: int, text: str, force_page_break: bool = False) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.keep_with_next = True
    clean_text = text.replace("`", "")

    if level == 1:
        pf.page_break_before = force_page_break
        pf.space_before = Pt(4 if force_page_break else 16)
        pf.space_after = Pt(10)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_CN, size_pt=15.5, bold=True, color=C_NAVY)
        set_paragraph_bottom_border(p, color=NAVY_HEX, sz=12)
        p.style = doc.styles["Normal"]
        # Attach outlineLvl so PDF bookmarks / Word Navigation Pane work!
        pPr = p._p.get_or_add_pPr()
        ol = OxmlElement("w:outlineLvl")
        ol.set(qn("w:val"), "0")
        pPr.append(ol)
    elif level == 2:
        pf.space_before = Pt(13)
        pf.space_after = Pt(6)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_CN, size_pt=12.8, bold=True, color=C_BLUE)
        pPr = p._p.get_or_add_pPr()
        ol = OxmlElement("w:outlineLvl")
        ol.set(qn("w:val"), "1")
        pPr.append(ol)
    else:
        pf.space_before = Pt(9)
        pf.space_after = Pt(4)
        r = p.add_run(clean_text)
        set_run_font(r, FONT_CN, size_pt=11.0, bold=True, color=C_ACCENT)
        pPr = p._p.get_or_add_pPr()
        ol = OxmlElement("w:outlineLvl")
        ol.set(qn("w:val"), "2")
        pPr.append(ol)


def add_body_paragraph(doc: Document, text: str, keep_with_next: bool = False) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(5.5)
    pf.line_spacing = 1.38
    pf.keep_with_next = keep_with_next
    append_inline_formatted(p, text, base_size=10.2, base_color=C_BODY)


def add_list_item(doc: Document, marker: str, text: str) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Inches(0.28)
    pf.first_line_indent = Inches(-0.20)
    pf.space_before = Pt(0)
    pf.space_after = Pt(3.5)
    pf.line_spacing = 1.35
    rm = p.add_run(marker + " ")
    set_run_font(rm, FONT_CN, size_pt=10.0, bold=True, color=C_NAVY)
    append_inline_formatted(p, text, base_size=10.0, base_color=C_BODY)


def add_callout(doc: Document, lines: List[str]) -> None:
    text = " ".join(l.strip() for l in lines)
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(tbl)
    apply_col_widths(tbl, [PRINT_WIDTH_IN])
    set_row_cant_split(tbl.rows[0])
    cell = tbl.rows[0].cells[0]
    set_cell_shading(cell, CALLOUT_BG_HEX)
    set_cell_margins(cell, top=100, bottom=100, left=160, right=140)
    set_cell_borders(
        cell,
        top=("single", 4, BORDER_HEX),
        bottom=("single", 4, BORDER_HEX),
        left=("single", 20, NAVY_HEX),
        right=("single", 4, BORDER_HEX),
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.35
    append_inline_formatted(p, text, base_size=9.6, base_color=C_NAVY)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_math_block(doc: Document, expr: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(tbl)
    apply_col_widths(tbl, [PRINT_WIDTH_IN])
    set_row_cant_split(tbl.rows[0])
    cell = tbl.rows[0].cells[0]
    set_cell_shading(cell, ZEBRA_HEX)
    set_cell_margins(cell, top=90, bottom=90, left=140, right=140)
    set_cell_borders(
        cell,
        top=("single", 4, BORDER_HEX),
        bottom=("single", 4, BORDER_HEX),
        left=("single", 14, ACCENT_HEX),
        right=("single", 4, BORDER_HEX),
    )
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(clean_latex_math(expr))
    set_run_font(r, FONT_CN, size_pt=10.5, bold=True, italic=True, color=C_NAVY)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_code_block(doc: Document, lang: str, raw_lines: List[str]) -> None:
    wrapped: List[str] = []
    for ln in raw_lines:
        wrapped.extend(wrap_code_line(ln.rstrip("\r\n"), max_cols=86))

    lang_labels = {
        "cpp": "C++17 源码",
        "c": "C 配置文件",
        "python": "Python 3 服务端源码",
        "yaml": "GitHub Actions CI 工作流",
        "text": "真实运行 / 抓包输出",
    }
    label = lang_labels.get(lang.lower(), lang.upper() if lang else "代码片段")

    tbl = doc.add_table(rows=2, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_no_borders(tbl)
    apply_col_widths(tbl, [PRINT_WIDTH_IN])

    # Header bar
    hdr_row = tbl.rows[0]
    set_row_cant_split(hdr_row)
    set_row_header(hdr_row)
    hcell = hdr_row.cells[0]
    set_cell_shading(hcell, CODE_HDR_HEX)
    set_cell_margins(hcell, top=45, bottom=45, left=140, right=120)
    set_cell_borders(
        hcell,
        top=("single", 6, BORDER_HEX),
        bottom=("single", 4, BORDER_HEX),
        left=("single", 20, NAVY_HEX),
        right=("single", 6, BORDER_HEX),
    )
    hp = hcell.paragraphs[0]
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(0)
    hp.paragraph_format.keep_with_next = True
    hr = hp.add_run(f"▸ {label}")
    set_run_font(hr, FONT_CN, size_pt=8.5, bold=True, color=C_NAVY)

    # Code body cell
    body_row = tbl.rows[1]
    if len(wrapped) <= 28:
        set_row_cant_split(body_row)
    bcell = body_row.cells[0]
    bcell.width = Inches(PRINT_WIDTH_IN)
    set_cell_shading(bcell, CODE_BG_HEX)
    set_cell_margins(bcell, top=80, bottom=80, left=140, right=110)
    set_cell_borders(
        bcell,
        top=("none", 0, BORDER_HEX),
        bottom=("single", 6, BORDER_HEX),
        left=("single", 20, NAVY_HEX),
        right=("single", 6, BORDER_HEX),
    )
    for idx, ln in enumerate(wrapped):
        cp = bcell.paragraphs[0] if idx == 0 else bcell.add_paragraph()
        cp.paragraph_format.space_before = Pt(0)
        cp.paragraph_format.space_after = Pt(0)
        cp.paragraph_format.line_spacing = 1.15
        cr = cp.add_run(ln if ln else " ")
        is_comment = ln.lstrip().startswith(("//", "#", "/*", "*", "---"))
        set_run_font(
            cr,
            FONT_MONO,
            size_pt=7.9,
            color=C_MUTED if is_comment else RGBColor(0x0F, 0x17, 0x2A),
        )

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(5)


def compute_col_widths(rows: List[List[str]], total_w: float) -> List[float]:
    """Compute smart proportional column widths so short numeric columns stay compact."""
    ncols = len(rows[0])
    scores = [0.0] * ncols
    for r_idx, row in enumerate(rows):
        for c_idx in range(min(ncols, len(row))):
            txt = re.sub(r"\*\*|`|</?br\s*/?>", "", row[c_idx])
            w = float(display_width(txt))
            if r_idx == 0:
                scores[c_idx] = max(scores[c_idx], w * 1.15)
            else:
                scores[c_idx] = max(scores[c_idx], min(w, 68.0))
    # Dampen extremes using power 0.72 so wide columns get room without crushing narrow ones
    weights = [max(s, 6.0) ** 0.72 for s in scores]
    wsum = sum(weights)
    widths = [total_w * (wt / wsum) for wt in weights]
    # Enforce reasonable minimum column width
    min_w = 0.44 if ncols >= 7 else (0.48 if ncols >= 5 else 0.78)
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


def add_markdown_table(doc: Document, table_lines: List[str]) -> None:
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
    while len(aligns) < ncols:
        aligns.append("left")

    col_widths = compute_col_widths(parsed_rows, PRINT_WIDTH_IN)
    font_sz = 8.3 if ncols >= 7 else (8.8 if ncols >= 5 else 9.2)

    tbl = doc.add_table(rows=len(parsed_rows), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color=BORDER_HEX, sz=4)
    apply_col_widths(tbl, col_widths)

    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }

    for r_idx, row_vals in enumerate(parsed_rows):
        row = tbl.rows[r_idx]
        set_row_cant_split(row)
        if r_idx == 0:
            set_row_header(row)
        for c_idx in range(ncols):
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top=52, bottom=52, left=68, right=68)
            if r_idx == 0:
                set_cell_shading(cell, NAVY_HEX)
            elif r_idx % 2 == 0:
                set_cell_shading(cell, ZEBRA_HEX)

            p = cell.paragraphs[0]
            p.alignment = align_map[aligns[c_idx]]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.25
            if r_idx == 0:
                append_inline_formatted(
                    p, val, base_size=font_sz, base_color=C_WHITE, base_bold=True
                )
            else:
                append_inline_formatted(
                    p, val, base_size=font_sz, base_color=C_BODY
                )

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(5)


def add_figure(doc: Document, rel_path: str, alt: str, caption: Optional[str]) -> None:
    abs_path = (MD_PATH.parent / rel_path).resolve()
    if not abs_path.exists():
        raise FileNotFoundError(f"Missing report image: {abs_path}")

    with Image.open(abs_path) as im:
        w_px, h_px = im.size
    ratio = w_px / float(h_px)

    # Size cleanly within 5.75 - 6.12 inches width and keep tall dialogs compact
    max_w = 6.12
    max_h = 4.25
    if "07_settings_nat_probe" in abs_path.name:
        max_w = 4.65
        max_h = 4.05
    elif "screenshots/" in rel_path and "wireshark_" not in abs_path.name:
        max_w = 5.75
        max_h = 3.55

    disp_w = max_w
    disp_h = disp_w / ratio
    if disp_h > max_h:
        disp_h = max_h
        disp_w = disp_h * ratio

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(5)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True  # NEVER orphan caption!
    run = p_img.add_run()
    run.add_picture(str(abs_path), width=Inches(disp_w))

    cap_text = caption.strip() if caption else alt.strip()
    if cap_text.startswith("*") and cap_text.endswith("*"):
        cap_text = cap_text[1:-1].strip()
    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(1)
    p_cap.paragraph_format.space_after = Pt(8)
    p_cap.paragraph_format.line_spacing = 1.22
    p_cap.paragraph_format.keep_together = True  # NEVER split multi-line caption across pages!
    append_inline_formatted(
        p_cap, cap_text, base_size=8.8, base_color=C_MUTED, base_italic=True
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
        if s == "## 实验摘要":
            started = True
        if not started:
            continue
        if s.startswith("# "):
            headings.append((1, s[2:].strip()))
        elif s.startswith("## "):
            headings.append((2, s[3:].strip()))
        elif s.startswith("### "):
            headings.append((3, s[4:].strip()))
    return headings


def build_report() -> None:
    raw_lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    headings = extract_toc_headings(raw_lines)

    doc = Document()
    configure_document(doc)
    build_cover_page(doc)
    build_toc_page(doc, headings)

    # Locate start of main body (`## 实验摘要`)
    start_idx = 0
    for i, ln in enumerate(raw_lines):
        if ln.strip() == "## 实验摘要":
            start_idx = i
            break

    i = start_idx
    n = len(raw_lines)
    chapter_count = 0

    while i < n:
        line = raw_lines[i].rstrip()
        stripped = line.strip()

        if not stripped or stripped == "---":
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: List[str] = []
            i += 1
            while i < n and not raw_lines[i].strip().startswith("```"):
                code_lines.append(raw_lines[i])
                i += 1
            i += 1  # consume closing ```
            add_code_block(doc, lang, code_lines)
            continue

        # Display math block $$ ... $$
        if stripped.startswith("$$") and stripped.endswith("$$") and len(stripped) > 4:
            add_math_block(doc, stripped[2:-2])
            i += 1
            continue

        # Headings
        if stripped.startswith("# "):
            chapter_count += 1
            add_heading(doc, 1, stripped[2:].strip(), force_page_break=True)
            i += 1
            continue
        if stripped.startswith("## "):
            title = stripped[3:].strip()
            if title in ("实验摘要", "参考文献与主要技术标准"):
                add_heading(
                    doc,
                    1,
                    title,
                    force_page_break=True,
                )
            else:
                add_heading(doc, 2, title)
            i += 1
            continue
        if stripped.startswith("### "):
            add_heading(doc, 3, stripped[4:].strip())
            i += 1
            continue

        # Blockquote callout
        if stripped.startswith("> "):
            q_lines: List[str] = []
            while i < n and raw_lines[i].strip().startswith("> "):
                q_lines.append(raw_lines[i].strip()[2:])
                i += 1
            add_callout(doc, q_lines)
            continue

        # Markdown Table
        if stripped.startswith("|") and stripped.endswith("|"):
            t_lines: List[str] = []
            while i < n and raw_lines[i].strip().startswith("|") and raw_lines[i].strip().endswith("|"):
                t_lines.append(raw_lines[i].strip())
                i += 1
            add_markdown_table(doc, t_lines)
            continue

        # Image with optional italic caption on next non-empty line
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            alt, rel = img_m.group(1), img_m.group(2)
            caption = None
            j = i + 1
            while j < n and not raw_lines[j].strip():
                j += 1
            if j < n and raw_lines[j].strip().startswith("*") and raw_lines[j].strip().endswith("*") and not raw_lines[j].strip().startswith("**"):
                caption = raw_lines[j].strip()
                i = j + 1
            else:
                i += 1
            add_figure(doc, rel, alt, caption)
            continue

        # Ordered list item
        ol_m = re.match(r"^(\d+\.)\s+(.*)$", stripped)
        if ol_m:
            add_list_item(doc, ol_m.group(1), ol_m.group(2))
            i += 1
            continue

        # Unordered list item
        ul_m = re.match(r"^[-*]\s+(.*)$", stripped)
        if ul_m:
            add_list_item(doc, "•", ul_m.group(1))
            i += 1
            continue

        # Bold table title right before a Markdown table -> keep_with_next!
        is_tbl_caption = stripped.startswith("**表 ") and stripped.endswith("**")
        add_body_paragraph(doc, stripped, keep_with_next=is_tbl_caption)
        i += 1

    doc.save(str(DOCX_PATH))
    print(f"Generated DOCX: {DOCX_PATH} ({DOCX_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_report()
