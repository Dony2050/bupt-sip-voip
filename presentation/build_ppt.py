#!/usr/bin/env python3
"""
BUPT Computer Networks Lab Acceptance Defense Slide Deck Generator (21 Slides)
- Minimalist academic 2-color design (Pure White #FFFFFF + BUPT Deep Navy #1B3B6F)
- Zero drop shadows, zero colorful pills, zero forbidden AI clichés
- Native PowerPoint vector syntax-highlighted code blocks (Pygments -> PPTX runs)
- Generous full-clarity placement of 450-DPI academic diagrams, 2-pane Wireshark
  plates (each on its own 8.4"-wide slide), and 2160x1360 Retina liquid-aurora UI shots
- Synced 100% to fresh 3,417-frame captures (#61) and Win64 Run #51811342241 + macOS .app (#65)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt
from pygments import lex
from pygments.lexers import CLexer, CppLexer, PythonLexer, TextLexer, YamlLexer
from pygments.token import Token

# =============================================================================
# Paths & Constants
# =============================================================================

ROOT = Path("/Users/dony/Project/计网")
PRES_DIR = ROOT / "presentation"
SHOTS_DIR = ROOT / "docs" / "screenshots"
DIAGS_DIR = ROOT / "docs" / "diagrams"
OUTPUT_PPTX = PRES_DIR / "BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx"

SLIDE_W = 13.333
SLIDE_H = 7.500
TOTAL_SLIDES = 21

FONT_CJK = "PingFang SC"
FONT_MONO = "Menlo"

# Strict Minimalist Academic Palette (2-Color + Neutrals)
C_NAVY = RGBColor(0x1B, 0x3B, 0x6F)        # Primary BUPT Deep Navy
C_NAVY_COVER = RGBColor(0x13, 0x26, 0x44)  # Calm Deep Navy for Cover / Closing
C_STEEL = RGBColor(0x2E, 0x6D, 0xA4)       # Subtle Steel Blue secondary accent
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)       # Slide canvas
C_TINT = RGBColor(0xF6, 0xF8, 0xFA)        # Subtle light surface (code box / zebra rows)
C_TINT_HDR = RGBColor(0xEE, 0xF2, 0xF7)    # Code box header bar
C_BORDER = RGBColor(0xDC, 0xE3, 0xEC)      # Hairline border
C_RULE = RGBColor(0xE5, 0xE7, 0xEB)        # Footer rule
C_TEXT = RGBColor(0x1F, 0x29, 0x37)        # Primary charcoal body
C_MUTED = RGBColor(0x6B, 0x72, 0x80)       # Secondary gray metadata/captions
C_COVER_SUB = RGBColor(0xCB, 0xD5, 0xE1)   # Light gray on dark cover
C_COVER_ACC = RGBColor(0x93, 0xC5, 0xFD)   # Soft ice blue on dark cover

# Restrained GitHub-Light IDE syntax colors for native vector code boxes
CODE_COLORS = {
    Token.Keyword: RGBColor(0x1B, 0x4B, 0x9C),          # Deep Navy Blue
    Token.Keyword.Constant: RGBColor(0x95, 0x38, 0x00), # Muted Rust
    Token.Keyword.Type: RGBColor(0x05, 0x50, 0xAE),     # Steel Blue
    Token.Name.Builtin: RGBColor(0x05, 0x50, 0xAE),
    Token.Name.Function: RGBColor(0x1F, 0x29, 0x37),
    Token.Name.Class: RGBColor(0x05, 0x50, 0xAE),
    Token.Name.Tag: RGBColor(0x1B, 0x4B, 0x9C),         # YAML keys
    Token.Name.Attribute: RGBColor(0x05, 0x50, 0xAE),
    Token.Literal.String: RGBColor(0x11, 0x63, 0x29),   # Dark Forest Green
    Token.Literal.Number: RGBColor(0x95, 0x38, 0x00),   # Muted Rust
    Token.Comment: RGBColor(0x6E, 0x77, 0x81),          # Muted Slate Gray
    Token.Comment.Preproc: RGBColor(0x1B, 0x4B, 0x9C),
    Token.Comment.PreprocFile: RGBColor(0x11, 0x63, 0x29),
    Token.Operator: RGBColor(0x24, 0x29, 0x2F),
    Token.Punctuation: RGBColor(0x4B, 0x55, 0x63),
}
CODE_DEFAULT = RGBColor(0x24, 0x29, 0x2F)

FORBIDDEN_AI_PHRASES = [
    "赋能", "闭环", "全景", "全方位", "一站式", "范式", "深度融合",
    "显著提升", "卓越", "匠心", "冲刺A档", "冲刺 A 档", "A档评分",
    "A 档评分", "目标等级：A", "满配", "零瑕疵", "零卡顿", "零异常",
    "零失真", "开箱即用", "无侵入", "痛点", "破局", "打通最后一公里",
    "双轨", "多维", "全链路", "核心亮点", "完美契合", "值得一提的是",
    "综上所述，本项目不仅", "21/21", "断言全通", "Wireshark 级",
    "工业级", "电影级", "为何远胜",
]

STALE_DATA_TOKENS = [
    "3,236", "411,564", "402 KB", "51778313397", "4.38 MiB",
    "#614", "63063", "56296", "1,034.24", "1,034.2", "4af5e376",
    "17845322732", "双声道",
]


# =============================================================================
# Core XML & Shape Helpers (Flat Modern Vector, Zero Default Shadows)
# =============================================================================

def _disable_shadow(shape):
    """Strip theme drop shadow (effectRef idx=0) and set empty <a:effectLst/>."""
    el = shape._element
    style = el.find(qn("p:style"))
    if style is not None:
        eff_ref = style.find(qn("a:effectRef"))
        if eff_ref is not None:
            eff_ref.set("idx", "0")
    spPr = el.spPr
    for existing in list(spPr.findall(qn("a:effectLst"))):
        spPr.remove(existing)
    spPr.append(OxmlElement("a:effectLst"))


def set_run_font(
    run,
    size_pt: float,
    color: RGBColor,
    bold: bool = False,
    italic: bool = False,
    latin_font: str = FONT_CJK,
    ea_font: str = FONT_CJK,
):
    run.font.name = latin_font
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color

    rPr = run._r.get_or_add_rPr()
    for tag, face in (("a:latin", latin_font), ("a:ea", ea_font), ("a:cs", latin_font)):
        existing = rPr.find(qn(tag))
        if existing is not None:
            rPr.remove(existing)
        el = OxmlElement(tag)
        el.set("typeface", face)
        rPr.append(el)


def set_slide_bg(slide, color: RGBColor):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_color: Optional[RGBColor] = None,
    line_color: Optional[RGBColor] = None,
    line_pt: float = 0.75,
):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill_color is not None:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_color
    else:
        shp.fill.background()
    if line_color is not None:
        shp.line.color.rgb = line_color
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    _disable_shadow(shp)
    return shp


def add_textbox(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size_pt: float = 11.5,
    color: RGBColor = C_TEXT,
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing: float = 1.20,
    space_after_pt: float = 2.0,
    latin_font: str = FONT_CJK,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)

    for idx, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after_pt)
        r = p.add_run()
        r.text = line
        set_run_font(r, size_pt=size_pt, color=color, bold=bold, latin_font=latin_font, ea_font=FONT_CJK)
    return tb


def add_rich_paragraphs(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    paragraphs: Sequence[Sequence[Tuple[str, float, RGBColor, bool]]],
    line_spacing: float = 1.22,
    space_after_pt: float = 4.5,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)

    for idx, runs in enumerate(paragraphs):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after_pt)
        for txt, sz, col, bld in runs:
            r = p.add_run()
            r.text = txt
            set_run_font(r, size_pt=sz, color=col, bold=bld)
    return tb


def add_image_fit(
    slide,
    img_path: Path,
    x: float,
    y: float,
    max_w: float,
    max_h: float,
    align: str = "center",
    valign: str = "middle",
    border_color: Optional[RGBColor] = C_BORDER,
    border_pt: float = 0.75,
) -> Tuple[float, float, float, float]:
    """Insert image at original lossless resolution preserving exact aspect ratio."""
    with Image.open(img_path) as im:
        px_w, px_h = im.size
    ratio = px_w / float(px_h)

    if max_w / max_h > ratio:
        ih = max_h
        iw = ih * ratio
    else:
        iw = max_w
        ih = iw / ratio

    if align == "left":
        ix = x
    elif align == "right":
        ix = x + max_w - iw
    else:
        ix = x + (max_w - iw) / 2.0

    if valign == "top":
        iy = y
    elif valign == "bottom":
        iy = y + max_h - ih
    else:
        iy = y + (max_h - ih) / 2.0

    if border_color is not None:
        add_rect(
            slide,
            ix - 0.015,
            iy - 0.015,
            iw + 0.03,
            ih + 0.03,
            fill_color=C_WHITE,
            line_color=border_color,
            line_pt=border_pt,
        )

    slide.shapes.add_picture(str(img_path), Inches(ix), Inches(iy), width=Inches(iw), height=Inches(ih))
    return ix, iy, iw, ih


def _set_cell_borders(cell, border_color_hex: str = "DCE3EC", sz: str = "6350"):
    tcPr = cell._tc.get_or_add_tcPr()
    for edge in ("lnL", "lnR", "lnT", "lnB"):
        for existing in list(tcPr.findall(qn(f"a:{edge}"))):
            tcPr.remove(existing)
        ln = OxmlElement(f"a:{edge}")
        ln.set("w", sz)
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        sf = OxmlElement("a:solidFill")
        srgb = OxmlElement("a:srgbClr")
        srgb.set("val", border_color_hex)
        sf.append(srgb)
        ln.append(sf)
        tcPr.append(ln)


def add_academic_table(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    rows: Sequence[Sequence[str]],
    col_widths: Sequence[float],
    header_size: float = 10.0,
    body_size: float = 9.5,
    bold_col0: bool = True,
    align_cols: Optional[Sequence] = None,
    row_heights: Optional[Sequence[float]] = None,
):
    """Clean minimalist academic table: BUPT Navy header + white/#F6F8FA zebra rows."""
    tbl_shape = slide.shapes.add_table(len(rows), len(col_widths), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)
    if row_heights:
        for r_i, rh in enumerate(row_heights):
            tbl.rows[r_i].height = Inches(rh)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.07)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            _set_cell_borders(cell, "DCE3EC", "6350")
            cell.fill.solid()
            if r_idx == 0:
                cell.fill.fore_color.rgb = C_NAVY
            else:
                cell.fill.fore_color.rgb = C_WHITE if r_idx % 2 == 1 else C_TINT

            tf = cell.text_frame
            tf.word_wrap = True
            for p_idx, line in enumerate(val.split("\n")):
                p = tf.paragraphs[0] if p_idx == 0 else tf.add_paragraph()
                p.alignment = align_cols[c_idx] if align_cols else PP_ALIGN.LEFT
                p.line_spacing = 1.15
                r = p.add_run()
                r.text = line
                is_hdr = (r_idx == 0)
                set_run_font(
                    r,
                    size_pt=header_size if is_hdr else body_size,
                    color=C_WHITE if is_hdr else (C_NAVY if (bold_col0 and c_idx == 0) else C_TEXT),
                    bold=is_hdr or (bold_col0 and c_idx == 0),
                )
    return tbl_shape


# =============================================================================
# Native Vector Syntax-Highlighted Code Box (Pygments -> PPTX Runs)
# =============================================================================

def _pygments_color(ttype) -> Tuple[RGBColor, bool]:
    cur = ttype
    is_bold = False
    while cur is not None:
        if cur in (Token.Keyword, Token.Comment.Preproc, Token.Name.Tag):
            is_bold = True
        if cur in CODE_COLORS:
            return CODE_COLORS[cur], is_bold
        cur = cur.parent
    return CODE_DEFAULT, False


def add_vector_code_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lang_badge: str,
    code: str,
    lang: str = "cpp",
    font_size: float = 9.0,
    line_spacing: float = 1.16,
):
    """Flat light-mode native PowerPoint vector code box (#F6F8FA bg, crisp at infinite zoom)."""
    add_rect(slide, x, y, w, h, fill_color=C_TINT, line_color=C_BORDER, line_pt=0.75)
    add_rect(slide, x, y, w, 0.30, fill_color=C_TINT_HDR, line_color=C_BORDER, line_pt=0.5)
    add_rect(slide, x, y, w, 0.028, fill_color=C_NAVY)

    add_textbox(slide, x + 0.10, y + 0.055, w - 1.55, 0.22, title, size_pt=8.7, color=C_NAVY, bold=True, latin_font=FONT_MONO)
    add_textbox(slide, x + w - 1.48, y + 0.06, 1.38, 0.20, lang_badge, size_pt=8.1, color=C_MUTED, bold=True, align=PP_ALIGN.RIGHT, latin_font=FONT_MONO)

    lexer_map = {
        "cpp": CppLexer(),
        "c": CLexer(),
        "python": PythonLexer(),
        "yaml": YamlLexer(),
        "text": TextLexer(),
    }
    lexer = lexer_map.get(lang, TextLexer())
    lines_tokens: List[List[Tuple[RGBColor, bool, str]]] = [[]]
    for ttype, value in lex(code.strip("\n"), lexer):
        col, is_bold = _pygments_color(ttype)
        parts = value.split("\n")
        for idx, part in enumerate(parts):
            if idx > 0:
                lines_tokens.append([])
            if part:
                lines_tokens[-1].append((col, is_bold, part))
    while lines_tokens and not lines_tokens[-1]:
        lines_tokens.pop()

    tb = slide.shapes.add_textbox(Inches(x + 0.09), Inches(y + 0.35), Inches(w - 0.16), Inches(h - 0.40))
    tf = tb.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)

    for line_idx, toks in enumerate(lines_tokens):
        p = tf.paragraphs[0] if line_idx == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = line_spacing
        p.space_after = Pt(0)
        if not toks:
            r = p.add_run()
            r.text = " "
            set_run_font(r, size_pt=font_size, color=CODE_DEFAULT, latin_font=FONT_MONO, ea_font=FONT_CJK)
            continue
        for col, is_bold, txt in toks:
            r = p.add_run()
            r.text = txt
            set_run_font(
                r,
                size_pt=font_size,
                color=col,
                bold=is_bold,
                latin_font=FONT_MONO,
                ea_font=FONT_CJK,
            )


# =============================================================================
# Minimalist Content Slide Chrome (Pure White, Clean Header & Footer)
# =============================================================================

def add_chrome(slide, title: str, section_tag: str, slide_num: int):
    set_slide_bg(slide, C_WHITE)

    add_textbox(slide, 0.45, 0.18, 9.20, 0.48, title, size_pt=21.5, color=C_NAVY, bold=True)
    add_textbox(slide, 9.65, 0.27, 3.23, 0.32, section_tag, size_pt=10.2, color=C_MUTED, bold=True, align=PP_ALIGN.RIGHT)
    add_rect(slide, 0.45, 0.76, 12.43, 0.012, fill_color=C_BORDER)
    add_rect(slide, 0.45, 0.755, 1.35, 0.026, fill_color=C_NAVY)

    add_rect(slide, 0.45, 7.08, 12.43, 0.008, fill_color=C_RULE)
    add_textbox(slide, 0.45, 7.14, 7.50, 0.25, "基于 PJSIP 的音视频 SIP 通信系统 · 实验验收汇报", size_pt=9.2, color=C_MUTED)
    add_textbox(slide, 11.78, 7.14, 1.10, 0.25, f"{slide_num:02d} / {TOTAL_SLIDES:02d}", size_pt=9.2, color=C_MUTED, align=PP_ALIGN.RIGHT)


def add_section_block(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    heading: str,
    body_paragraphs: Sequence[Sequence[Tuple[str, float, RGBColor, bool]]],
    top_rule: bool = True,
    heading_size: float = 12.0,
    space_after: float = 3.5,
):
    if top_rule:
        add_rect(slide, x, y, w, 0.022, fill_color=C_NAVY)
        hy = y + 0.07
    else:
        hy = y
    add_textbox(slide, x, hy, w, 0.30, heading, size_pt=heading_size, color=C_NAVY, bold=True)
    add_rich_paragraphs(
        slide,
        x,
        hy + 0.30,
        w,
        max(0.30, h - (hy - y) - 0.32),
        body_paragraphs,
        line_spacing=1.22,
        space_after_pt=space_after,
    )


# =============================================================================
# Slides 01 - 21
# =============================================================================

def build_slide_01_cover(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)

    # Left calm Deep Navy academic panel
    add_rect(slide, 0.0, 0.0, 5.65, SLIDE_H, fill_color=C_NAVY_COVER)
    add_rect(slide, 5.65, 0.0, 0.035, SLIDE_H, fill_color=C_STEEL)

    add_textbox(slide, 0.52, 0.62, 4.70, 0.34, "北京邮电大学计算机学院  ·  计算机网络实验", size_pt=11.0, color=C_COVER_ACC, bold=True)
    add_rect(slide, 0.52, 1.06, 0.72, 0.035, fill_color=C_COVER_ACC)

    add_textbox(
        slide,
        0.52,
        1.32,
        4.80,
        1.55,
        "基于 PJSIP 的跨平台\n音视频 SIP 通信系统",
        size_pt=29.5,
        color=C_WHITE,
        bold=True,
        line_spacing=1.22,
    )

    add_textbox(slide, 0.52, 3.04, 4.70, 0.40, "BUPT-SipPhone  ·  实验验收汇报", size_pt=14.5, color=C_COVER_SUB, bold=True)
    add_textbox(
        slide,
        0.52,
        3.56,
        4.75,
        0.65,
        "PJSIP 2.18  /  Qt 6 (C++17)  /  H.264 & VP8\nRFC 3261 · RFC 3581 · ICE / STUN / TURN",
        size_pt=10.2,
        color=RGBColor(0x94, 0xA3, 0xB8),
        line_spacing=1.42,
    )

    add_rect(slide, 0.52, 4.90, 4.55, 0.012, fill_color=RGBColor(0x33, 0x4E, 0x73))
    add_rich_paragraphs(
        slide,
        0.52,
        5.12,
        4.75,
        1.90,
        [
            [("小组成员：", 11.0, C_COVER_ACC, True), ("李宇星（2026110864）", 11.0, C_WHITE, False)],
            [("　　　　　", 11.0, C_COVER_ACC, False), ("林艺翔（2026110865）", 11.0, C_WHITE, False)],
            [("所属班级：", 11.0, C_COVER_ACC, True), ("[班级]", 11.0, C_WHITE, False)],
            [("指导教师：", 11.0, C_COVER_ACC, True), ("张海旸", 11.0, C_WHITE, False)],
            [("汇报日期：", 11.0, C_COVER_ACC, True), ("2026 年 12 月", 11.0, C_COVER_SUB, False)],
        ],
        line_spacing=1.25,
        space_after_pt=4.5,
    )

    # Right Pure White panel: New 24fps liquid-aurora BUPT Studio Cam main UI screenshot
    ix, iy, iw, ih = add_image_fit(
        slide,
        SHOTS_DIR / "01_page_call_video.png",
        6.02,
        0.64,
        6.92,
        4.48,
        valign="top",
        border_color=C_BORDER,
        border_pt=1.0,
    )
    add_textbox(
        slide,
        6.02,
        iy + ih + 0.16,
        6.92,
        0.48,
        "系统主界面实拍：代理模式 H.264 640×480@30fps 双向视频通话\n五页面侧边栏布局 · 24fps BUPT Studio Cam 测试流 · 本地画中画与 WAV 录音",
        size_pt=10.0,
        color=C_MUTED,
        align=PP_ALIGN.CENTER,
        line_spacing=1.30,
    )

    summary = [
        ("双平台便携交付", "macOS ARM64 独立 .app\nWin64 MSVC CI 77 MB 便携包"),
        ("本地实验服务端", "Python asyncio RFC 3261 代理\n内置 IVR 12345 + coturn 3478"),
        ("实测抓包验证", "4 组真实 .pcapng 共 3,417 帧\ntshark 逐帧解析 · 0.00% 丢包"),
    ]
    sw = 2.18
    sgap = 0.19
    for idx, (k, v) in enumerate(summary):
        sx = 6.02 + idx * (sw + sgap)
        add_rect(slide, sx, 5.92, sw, 0.022, fill_color=C_NAVY)
        add_textbox(slide, sx, 6.00, sw, 0.28, k, size_pt=11.0, color=C_NAVY, bold=True)
        add_textbox(slide, sx, 6.30, sw, 0.60, v, size_pt=9.4, color=C_MUTED, line_spacing=1.28)


def build_slide_02_agenda(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "汇报目录与系统整体概况", "目录与验收流程", 2)

    add_textbox(
        slide, 0.45, 0.92, 12.43, 0.34,
        "本汇报严格按课程《验收流程》五个步骤展开，结合实机界面截图、架构原理图、核心源码与 Wireshark 实测抓包进行讲解：",
        size_pt=11.0, color=C_TEXT,
    )

    rows = [
        ["验收步骤", "汇报主题", "页码", "核心展示与讲解内容"],
        ["步骤 01", "系统全功能现场展示", "P03 – P06", "5 页面重构界面、24fps Studio Cam 双向视频与 PiP、拨号/DTMF、中文 IM、诊断与演示分工"],
        ["步骤 02", "开发环境与小组协作", "P07 – P09", "PJSIP 2.18 + Qt 6 技术栈、FFmpeg 9.0.2 编译修复、GitFlow 分工、Win64 CI 与 macOS 便携包"],
        ["步骤 03", "系统架构与核心技术", "P10 – P13", "客户端四层架构、mod_bupt_sniffer 信令拦截、QtSink 视频会议桥、MJPEG Studio Cam 与服务端"],
        ["步骤 04", "系统穿透内网技术", "P14 – P15", "RFC 3489 四类 NAT 对比、信令 rport/Contact 重写 + 媒体 PJNATH ICE/STUN/TURN 代码与抓包"],
        ["步骤 05", "网络消息收发过程", "P16 – P20", "完整 SIP/SDP/RTP/RTCP 时序、4 组真实 .pcapng (3,417 帧) 独立逐帧解析与媒体质量量化统计"],
    ]
    add_academic_table(
        slide,
        0.45,
        1.32,
        12.43,
        3.22,
        rows,
        col_widths=[1.15, 2.35, 1.25, 7.68],
        header_size=10.5,
        body_size=10.0,
    )

    cols = [
        ("客户端设计 (client/)",
         [("采用 C++17 与 Qt 6 编写，静态链接 PJSIP 2.18。界面拆分为通话、拨号、消息、诊断、设置五页，默认浅色主题并支持深色切换。", 10.0, C_TEXT, False),
          ("内置无头 QtSink 视频渲染与 24fps 流体极光 BUPT Studio Cam 测试源，兼容有/无摄像头和有/无声卡测试环境。", 10.0, C_MUTED, False)]),
        ("服务端与中继 (server/)",
         [("自研纯 Python 3 asyncio SIP 服务器（bupt_sip_server.py），支持 Digest MD5 鉴权、OPTIONS 心跳、Record-Route 状态代理与内置 IVR 12345。", 10.0, C_TEXT, False),
          ("配合 coturn 4.19.2 (UDP 3478) 实现 STUN 反射与 TURN 中继，可一键切换至北邮校内 Freeiris2 (10.105.240.15)。", 10.0, C_MUTED, False)]),
        ("工程交付与实测数据",
         [("GitHub Actions Win64 CI (Run #51811342241) 产出 77 MB 便携包，macOS 提供一键脚本 setup_macos.sh 与 116 MB 独立 .app。", 10.0, C_TEXT, False),
          ("双端联调采集 4 组真实 .pcapng（共 3,417 帧）与 423 KB 双向混音 WAV 录音，全部由 tshark 独立核验。", 10.0, C_MUTED, False)]),
    ]
    cw = 3.96
    cgap = 0.275
    for idx, (title, paras) in enumerate(cols):
        cx = 0.45 + idx * (cw + cgap)
        add_section_block(
            slide, cx, 4.78, cw, 2.12, title,
            [[p] for p in paras],
            heading_size=12.0,
            space_after=4.5,
        )


def build_slide_03_call_stage(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "音视频通话主界面与视频测试源设计", "01  系统功能展示", 3)

    # Left: Large crisp Page 0 Call Video screenshot (8.20" x 5.16")
    ix, iy, iw, ih = add_image_fit(
        slide,
        SHOTS_DIR / "01_page_call_video.png",
        0.45,
        0.96,
        8.22,
        5.35,
        align="left",
        valign="top",
    )
    add_textbox(
        slide,
        ix,
        iy + ih + 0.12,
        iw,
        0.46,
        "图 1  页面 1（音视频通话）：代理模式 3001 <-> 3002 双向 H.264 640×480@30fps 实机运行界面，\n上方显示注册状态与三模式快捷切换，HUD 显示 RTT 1.2 ms，底部居中悬浮栏已开启 WAV 录音（00:04）。",
        size_pt=9.6,
        color=C_MUTED,
        line_spacing=1.28,
    )

    specs = [
        ("五页面侧边栏界面重构",
         "将早期拥挤的单屏三栏界面拆分为 76px 深蓝导航栏 + 五个独立工作区（通话、拨号、消息、诊断、设置），默认采用浅色背景提升信息可读性。"),
        ("嵌入式双向视频与画中画",
         "通话建立后全幅呈现远端 H.264/VP8 解码画面，右下角叠加可折叠本地预览，左上角 HUD 实时显示编解码、分辨率、帧率与往返时延。"),
        ("24fps 流体极光 BUPT Studio Cam",
         "内置循环 MJPEG 资源帧解码为 640×480 I420 视频流并直接送入 OpenH264/VP8 编码器，无实体摄像头环境下也能展示自然清晰的真实视频传输。"),
        ("完整通话控制与双向混音录音",
         "悬浮栏集成静音、开关视频、视频源切换、Hold 保持（re-INVITE）、双向混音 WAV 录音（16 kHz / 16-bit 单声道，实测 433,324 B / 13.54 s）、DTMF 与音量调节。"),
    ]
    sy = 0.96
    sh = 1.44
    for title, desc in specs:
        add_section_block(
            slide, 8.88, sy, 4.00, sh, title,
            [[(desc, 9.9, C_TEXT, False)]],
            heading_size=11.5,
            space_after=2.0,
        )
        sy += sh + 0.08


def build_slide_04_contacts_im(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "联系人拨号盘与 RFC 3428 即时消息", "01  系统功能展示", 4)

    # Top row: Two large crisp 2160x1360 screenshots (6.10" x 3.84")
    ix1, iy1, iw1, ih1 = add_image_fit(slide, SHOTS_DIR / "02_page_dialpad_contacts.png", 0.45, 0.95, 6.10, 3.92, valign="top")
    ix2, iy2, iw2, ih2 = add_image_fit(slide, SHOTS_DIR / "03_page_im_chat.png", 6.78, 0.95, 6.10, 3.92, valign="top")

    add_section_block(
        slide,
        0.45,
        iy1 + ih1 + 0.16,
        6.10,
        1.88,
        "页面 2：联系人通讯录、通话历史与拨号盘",
        [
            [("• 通讯录与历史：", 10.2, C_NAVY, True), ("支持关键字过滤、新增/删除联系人及按账号持久化保存（JSON），每条记录可直接发起语音或视频呼叫。", 10.0, C_TEXT, False)],
            [("• 3×4 拨号盘与 DTMF：", 10.2, C_NAVY, True), ("空闲时输入目标 SIP URI 或点击快捷按钮（分机 3002 / 测试 IVR 12345 / P2P 5064）；通话中按键自动发送 RFC 2833 电话事件。", 10.0, C_TEXT, False)],
        ],
        heading_size=11.8,
        space_after=4.0,
    )

    add_section_block(
        slide,
        6.78,
        iy2 + ih2 + 0.16,
        6.10,
        1.88,
        "页面 3：点对点 SIP MESSAGE 即时消息",
        [
            [("• 经典双栏会话布局：", 10.2, C_NAVY, True), ("左侧维护会话列表与最近摘要，右侧以气泡区分收发消息，显示时间戳与对端 200 OK 送达确认。", 10.0, C_TEXT, False)],
            [("• 协议与编码支持：", 10.2, C_NAVY, True), ("调用 PJSUA pjsua_im_send() 发送 RFC 3428 SIP MESSAGE（UTF-8 中文），支持通话中同步交互与本地历史记录持久化。", 10.0, C_TEXT, False)],
        ],
        heading_size=11.8,
        space_after=4.0,
    )


def build_slide_05_diagnostics(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "实时网络质量监控与 SIP/SDP 信令诊断", "01  系统功能展示", 5)

    # Left: Large crisp Page 3 Diagnostics screenshot (8.22" x 5.18")
    ix, iy, iw, ih = add_image_fit(
        slide,
        SHOTS_DIR / "04_page_diagnostics_qos_sip.png",
        0.45,
        0.96,
        8.22,
        5.35,
        align="left",
        valign="top",
    )
    add_textbox(
        slide,
        ix,
        iy + ih + 0.12,
        iw,
        0.46,
        "图 2  页面 4（网络监控与信令诊断）：上方展示实时 RTT (0.2 ms) / 抖动 (0.7 ms) / 丢包率 (0.00%) 与音视频码率曲线\n（可见 Hold 期间码率跌落与恢复），下方左栏为全量 SIP 报文列表，右栏为所选 #18 INVITE 原始头部与 Route。",
        size_pt=9.6,
        color=C_MUTED,
        line_spacing=1.28,
    )

    blocks = [
        ("实时 RTCP 质量采集与双曲线",
         "MediaStatsCollector 每 500 ms 查询活跃流的 RTCP 统计，通过自定义 QPainter 组件同步绘制时延/抖动/丢包率与音视频 TX/RX 码率曲线，实测 RTT 0.2 ms、抖动 0.7 ms、TX 324 / RX 286 零丢包。"),
        ("协议栈底层信令截取",
         "通过注册 pjsip_module 钩子在传输层截取所有进出报文，不依赖外部抓包工具即可实时查看 REGISTER、401、OPTIONS、INVITE、re-INVITE、MESSAGE 与 BYE 交互过程。"),
        ("筛选检索与报文导出",
         "提供关键字实时过滤与“仅显示含 SDP”复选框；点选任意报文可在右栏高亮查看完整头部与 SDP 属性，支持一键复制原文及导出文本日志用于实验分析。"),
    ]
    by = 0.96
    bh = 1.92
    for title, desc in blocks:
        add_section_block(
            slide, 8.88, by, 4.00, bh, title,
            [[(desc, 10.1, C_TEXT, False)]],
            heading_size=11.8,
            space_after=2.5,
        )
        by += bh + 0.10


def build_slide_06_settings_demo(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "账号与 NAT 设置、深色 P2P 模式及现场演示分工", "01  系统功能展示", 6)

    # Top row: New 2160x1360 Settings/NAT + Dark P2P (each 6.08" x 3.83")
    ix1, iy1, iw1, ih1 = add_image_fit(slide, SHOTS_DIR / "05_page_settings_nat.png", 0.45, 0.94, 6.08, 3.85, valign="top")
    ix2, iy2, iw2, ih2 = add_image_fit(slide, SHOTS_DIR / "06_page_p2p_dark_mode.png", 6.80, 0.94, 6.08, 3.85, valign="top")

    add_textbox(slide, ix1, iy1 + ih1 + 0.05, iw1, 0.25, "页面 5：三模式预设、BUPT Studio Cam 切换与 STUN NAT 探测 (127.0.0.1:53427)", size_pt=9.2, color=C_MUTED, align=PP_ALIGN.CENTER)
    add_textbox(slide, ix2, iy2 + ih2 + 0.05, iw2, 0.25, "深色主题 + 无代理 P2P 直连模式（H.264 640×480@30fps · RTT 3.1 ms · P2P）", size_pt=9.2, color=C_MUTED, align=PP_ALIGN.CENTER)

    add_textbox(
        slide, 0.45, 5.10, 12.43, 0.26,
        "现场双人验收演示脚本（服务端：server/start_testbed.sh  |  同学 A：分机 3001 / 端口 5062  |  同学 B：分机 3002 / 端口 5064）",
        size_pt=10.2, color=C_NAVY, bold=True,
    )
    demo_rows = [
        ["1. 注册与鉴权", "2. 代理双向视频", "3. Hold 与 DTMF", "4. IM 与实时诊断", "5. 主题与 IVR 12345", "6. P2P 与 NAT 探测"],
        [
            "双端选“本地呼叫中心”，展示顶部绿标已注册与 401->200 抓包",
            "A 呼 3002 视频，B 接听；展示远端画面、PiP 与 WAV 录音",
            "A 点击“保持”发 re-INVITE 再恢复；拨号盘发 123# DTMF",
            "双端互发中文 IM；切诊断页看 Hold 码率回落与 SDP 原文",
            "切深浅主题；拨 12345 听服务器 440/880Hz 欢迎音与回环",
            "切“P2P 直连”互拨 IP:Port；设置页执行一键 STUN 探测",
        ],
    ]
    add_academic_table(
        slide,
        0.45,
        5.40,
        12.43,
        1.52,
        demo_rows,
        col_widths=[2.07] * 6,
        header_size=9.5,
        body_size=8.9,
        bold_col0=False,
    )


def build_slide_07_dev_env(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "跨平台开发环境、技术栈选型与编译适配", "02  开发环境与协作", 7)

    rows = [
        ["模块层次", "选型组件与实测版本", "在系统中的职责"],
        ["通信协议栈", "PJSIP 2.18 (静态编译)", "SIP/SDP 信令、PJMEDIA 音视频会议桥、PJNATH 穿透"],
        ["桌面 GUI", "Qt 6 (Win 6.8.3 / Mac 6.12.1)", "Widgets 五页面布局、双主题 QSS、QPainter QoS 绘图"],
        ["视频编解码", "OpenH264 + libvpx + VideoToolbox", "H.264/VP8 编解码；内置 24fps Studio Cam 与 Colorbar"],
        ["音频处理", "Opus / Speex / G.722 / PCMU", "自适应抖动缓冲、RFC 2833 DTMF 与 WAV 混音录制"],
        ["服务端/中继", "Python 3 asyncio + coturn 4.19.2", "自研 RFC 3261 注册/代理/IVR 12345 + STUN/TURN 3478"],
        ["构建与抓包", "CMake + Ninja + Wireshark 4.6.9", "macOS Clang / Win64 MSVC CI + tshark 离线协议分析"],
    ]
    add_academic_table(
        slide, 0.45, 0.96, 6.15, 3.82, rows,
        col_widths=[1.08, 2.28, 2.79],
        header_size=9.6, body_size=9.0,
    )

    add_rect(slide, 0.45, 4.98, 6.15, 1.92, fill_color=C_TINT, line_color=C_BORDER, line_pt=0.75)
    add_rect(slide, 0.45, 4.98, 0.045, 1.92, fill_color=C_NAVY)
    add_textbox(slide, 0.62, 5.06, 5.86, 0.30, "开发排障记录：macOS Homebrew FFmpeg 9.0.2 兼容性修复", size_pt=11.4, color=C_NAVY, bold=True)
    add_rich_paragraphs(
        slide, 0.62, 5.38, 5.86, 1.44,
        [
            [("问题原因：", 9.9, C_NAVY, True), ("Homebrew 升级至 FFmpeg 9.0.2（libavcodec 63.x）后移除了 AVCodec::pix_fmts 字段，导致 PJSIP 2.18 旧版 ffmpeg_vid_codecs.c 编译中断。", 9.8, C_TEXT, False)],
            [("解决方式：", 9.9, C_NAVY, True), ("在 config_site.h 中保留 PJMEDIA_HAS_FFMPEG=1（供 libswscale 图像缩放），设置 PJMEDIA_HAS_FFMPEG_VID_CODEC=0 停用旧封装层，视频统一采用 OpenH264、VideoToolbox 与 libvpx。", 9.8, C_TEXT, False)],
        ],
        line_spacing=1.22,
        space_after_pt=4.0,
    )

    config_code = """/* client/config/config_site.h - 跨平台 PJSIP 2.18 编译宏 */
#define PJMEDIA_HAS_VIDEO                   1
#define PJMEDIA_HAS_LIBYUV                  1
#define PJMEDIA_VIDEO_DEV_HAS_SDL           1
#define PJMEDIA_VIDEO_DEV_HAS_CBAR_SRC      1
#define PJMEDIA_VIDEO_DEV_HAS_NULL          1

/* 主力视频编解码器：Cisco OpenH264 (H.264) + libvpx (VP8) */
#define PJMEDIA_HAS_OPENH264_CODEC          1
#define PJMEDIA_HAS_VPX_CODEC               1
#define PJMEDIA_HAS_VPX_CODEC_VP8           1

/* FFmpeg 9.0.2 (libavcodec 63) 兼容处理：保留 libswscale，停用旧视频桥 */
#if defined(__APPLE__)
#   define PJMEDIA_HAS_FFMPEG               1
#else
#   define PJMEDIA_HAS_FFMPEG               0
#endif
#define PJMEDIA_HAS_FFMPEG_VID_CODEC        0

/* 平台原生采集与硬解后端 (Windows DirectShow / macOS AVFoundation) */
#if defined(_WIN32)
#   define PJMEDIA_VIDEO_DEV_HAS_DSHOW      1
#elif defined(__APPLE__)
#   define PJMEDIA_VIDEO_DEV_HAS_DARWIN     1
#   define PJMEDIA_HAS_VID_TOOLBOX_CODEC    1
#endif

/* 扩大 SIP 单包上限，容纳多候选 ICE SDP 与音视频编解码列表 */
#define PJSIP_MAX_PKT_LEN                   6000"""

    add_vector_code_box(
        slide, 6.82, 0.96, 6.06, 5.94,
        "client/config/config_site.h", "C / Header",
        config_code, lang="c", font_size=9.2, line_spacing=1.18,
    )


def build_slide_08_gitflow(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "两人小组分工与 GitFlow 协作规范", "02  开发环境与协作", 8)

    add_textbox(slide, 0.45, 0.94, 5.45, 0.28, "职责分工与模块接口边界（以 SipTypes.h 与 Qt 信号槽解耦）", size_pt=11.4, color=C_NAVY, bold=True)
    div_rows = [
        ["成员", "负责分支", "核心模块与主要产出"],
        ["李宇星 (2026110864)", "feat/core-pjsip", "PJSIP 2.18 编译适配、SipEngine、SipPacketSniffer、VideoFrameSink、StudioTestCam、MediaStatsCollector、CMake"],
        ["林艺翔 (2026110865)", "feat/ui & server", "Qt 6 五页面界面与双主题 QSS、bupt_sip_server.py、coturn 部署、双端 E2E 抓包分析、Win64/macOS 打包与文档"],
    ]
    add_academic_table(
        slide, 0.45, 1.26, 5.45, 2.02, div_rows,
        col_widths=[1.06, 1.22, 3.17],
        header_size=9.5, body_size=8.9,
    )

    add_textbox(slide, 0.45, 3.44, 5.45, 0.28, "真实 Git 提交演进记录（仓库 main @ a42af1d）", size_pt=11.4, color=C_NAVY, bold=True)
    git_rows = [
        ["Commit", "类型", "提交内容说明"],
        ["802ab2b", "chore", "跨平台 config_site.h 与 .gitignore 工程基线"],
        ["e5d59b0", "feat(server)", "自研 RFC 3261 SIP 代理、IVR 12345 与 coturn 配置"],
        ["5bbf1e5", "feat(core)", "C++17 PJSIP 核心引擎、信令截取、视频桥与 CMake"],
        ["b162a71", "ci(windows)", "GitHub Actions Windows x64 MSVC 便携版构建流水线"],
        ["a61ec99", "feat(ui,core)", "重构五页面浅色界面并新增 BUPT Studio Cam 虚拟源"],
        ["a42af1d", "feat(video)", "升级 24fps 流体极光循环视频流、修复被叫 180 振铃提示"],
    ]
    add_academic_table(
        slide, 0.45, 3.76, 5.45, 3.14, git_rows,
        col_widths=[0.84, 1.06, 3.55],
        header_size=9.2, body_size=8.7,
    )

    # Right: Large crisp 450-DPI 06_dev_gitflow_cicd.png (6.76" x 3.94")
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "06_dev_gitflow_cicd.png",
        6.12, 0.96, 6.76, 4.10,
        valign="top",
    )
    add_textbox(slide, ix, iy + ih + 0.08, iw, 0.24, "图 3  两人小组 GitFlow 分支协作、交叉评审与自动构建流水线", size_pt=9.2, color=C_MUTED, align=PP_ALIGN.CENTER)

    add_section_block(
        slide, 6.12, iy + ih + 0.40, 6.76, 1.62,
        "日常协作与集成验收规则",
        [
            [("• 契约先行：", 10.0, C_NAVY, True), ("优先锁定 SipTypes.h 数据结构与 SipEngine 槽函数签名，确保核心与界面并行联调零冲突。", 9.8, C_TEXT, False)],
            [("• 合并与交付门禁：", 10.0, C_NAVY, True), ("推送 main 前需通过本机 0 警告编译与 --self-test 自检；并配套 setup_macos.sh 方便队友一键搭建 macOS 环境。", 9.8, C_TEXT, False)],
        ],
        heading_size=11.4,
        space_after=4.0,
    )


def build_slide_09_win_ci(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "跨平台 CMake 构建、Win64 CI 与 macOS 便携打包", "02  开发环境与协作", 9)

    ci_code = """# .github/workflows/build-windows.yml (windows-latest / MSVC x64)
- uses: ilammy/msvc-dev-cmd@v1        # VS 2026 MSVC 19.52 x64
- uses: jurplel/install-qt-action@v4  # Qt 6.8.3 (win64_msvc2022_64)
- run: vcpkg install sdl2 openh264 libvpx opus --triplet x64-windows

# 1. 静态构建 PJSIP 2.18（Windows 原生 Schannel，免 OpenSSL DLL）
cmake -S $pjSrc -B $pjBuild -G Ninja -DBUILD_SHARED_LIBS=OFF `
  -DPJLIB_WITH_SSL=schannel -DSRTP_WITH_OPENSSL=OFF `
  -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_VIDEODEV_DSHOW=ON `
  -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON

# 2. CMakeLists.txt 关键次序：先 Pj 后 Qt6，避免 FindFFmpeg 遮蔽
cmake -S client -B client/build-win64 -G Ninja -DPJSIP_PREFIX="$pjInstall"
& "$env:QT_ROOT_DIR\\bin\\windeployqt.exe" --release BUPT-SipPhone.exe

# 3. 剥离开发环境变量，在隔离 PATH 下运行自检验证便携性
$env:PATH = "$env:SystemRoot\\System32;$env:SystemRoot"
Start-Process BUPT-SipPhone.exe -ArgumentList "--self-test","--null-audio"
# 实测：ExitCode=0 | 7 Video Devs (含 BUPT Studio Cam) | 13 Codecs"""

    add_vector_code_box(
        slide, 0.45, 0.96, 6.32, 4.34,
        ".github/workflows/build-windows.yml & client/CMakeLists.txt", "YAML / CMake",
        ci_code, lang="yaml", font_size=8.7, line_spacing=1.18,
    )

    add_section_block(
        slide, 0.45, 5.46, 6.32, 1.48,
        "双平台队友交付包与一键部署脚本",
        [
            [("• Win64 Run #51811342241：", 9.7, C_NAVY, True), ("BUPT-SipPhone.exe (7.83 MiB, SHA-256 fdb773c3...fe5b)，ZIP 34.34 MiB (UTF-8 0x800, SHA-256 71781fc1...fe04)。", 9.4, C_TEXT, False)],
            [("• macOS 队友交付：", 9.7, C_NAVY, True), ("提供一键编译脚本 scripts/setup_macos.sh 与 116 MB 独立 BUPT-SipPhone.app（ZIP 48.91 MiB，73 个 Mach-O 零 Homebrew 依赖）。", 9.4, C_TEXT, False)],
        ],
        heading_size=11.1,
        space_after=3.0,
    )

    # Right Top: Dual-platform build & verification comparison table (exact #65 Run #51811342241 + macOS .app)
    add_textbox(slide, 6.98, 0.94, 5.90, 0.28, "macOS ARM64 与 Windows x64 构建验证实测结果", size_pt=11.5, color=C_NAVY, bold=True)
    ver_rows = [
        ["核验项目", "macOS ARM64 (.app 便携版)", "Windows x64 (CI Run #51811342241)"],
        ["编译工具链", "Apple Clang + Qt 6.12.1", "VS 2026 MSVC 19.52 + Qt 6.8.3 + Ninja"],
        ["编译状态", "Release 0 错误 / 0 警告", "通过 · 耗时 4m 51s (冷缓存 16m 55s)"],
        ["主程序规格", "ARM64 Mach-O (codesign PASS)", "PE32+ x86-64 · 7.83 MiB (8,211,456 B)"],
        ["便携包交付", "BUPT-SipPhone.app (116 MB / ZIP 48.91 MiB)", "77 MB (32 文件) / ZIP 34.34 MiB (UTF-8)"],
        ["隔离自检结果", "退出码 0 · 12 视频 / 14 编解码", "退出码 0 · 7 视频 (含 Studio Cam) / 13 编解码"],
    ]
    add_academic_table(
        slide, 6.98, 1.26, 5.90, 3.28, ver_rows,
        col_widths=[1.14, 2.16, 2.60],
        header_size=9.1, body_size=8.6,
    )

    add_section_block(
        slide, 6.98, 4.70, 5.90, 2.22,
        "跨平台构建与便携打包关键处理",
        [
            [("1. 解决 FindFFmpeg 大小写遮蔽：", 9.8, C_NAVY, True), ("macOS/Win 文件系统大小写不敏感，CMake 须先 find_package(Pj) 再 find_package(Qt6)，避免模块遮蔽。", 9.6, C_TEXT, False)],
            [("2. macOS 零外部依赖重定位：", 9.8, C_NAVY, True), ("macdeployqt 后递归修正 73 个 Mach-O 与 dlopen 的 libSDL3，otool -L 核验 0 条 /opt/homebrew 引用。", 9.6, C_TEXT, False)],
            [("3. Win64 中文名编码修复：", 9.8, C_NAVY, True), ("MSVC 强制 /utf-8；用 Python zipfile 重打 Win64 包并验证 UTF-8 标志位 0x800，确保 Windows 解压不乱码。", 9.6, C_TEXT, False)],
        ],
        heading_size=11.3,
        space_after=3.5,
    )


def build_slide_10_architecture(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "系统总体分层架构与端到端通信拓扑", "03  系统架构与核心技术", 10)

    # Left: Large crisp 450-DPI 01_system_architecture.png (8.26" x 4.82")
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "01_system_architecture.png",
        0.45, 1.02, 8.28, 5.20,
        align="left", valign="middle",
    )
    add_textbox(
        slide, ix, iy + ih + 0.14, iw, 0.30,
        "图 4  BUPT-SipPhone 四层软件架构（Qt 6 / C++17 / PJSIP 2.18 / OS）及与 SIP 代理、coturn 中继的拓扑关系",
        size_pt=9.4, color=C_MUTED, align=PP_ALIGN.CENTER,
    )

    layers = [
        ("1. 表现层（Qt 6 Widgets）",
         "由左侧导航栏和 5 个功能页构成，负责视频渲染呈现、拨号与 DTMF 交互、IM 会话、QoS 实时曲线绘制、信令过滤展示及账号/NAT 配置。"),
        ("2. 核心层（C++17 PIMPL）",
         "SipEngine 封装 PJSUA 初始化、账号切换、呼叫控制与录音；所有 PJSIP 后台线程回调统一经 Qt::QueuedConnection 转发至 UI 主线程。"),
        ("3. 协议栈（PJSIP 2.18）",
         "PJSIP 处理 RFC 3261 事务/对话与 Digest 鉴权；PJMEDIA 负责音视频编解码与会议桥混流；PJNATH 实现 STUN、ICE 连通性检查与 TURN 转发。"),
        ("4. 服务端与测试基础设施",
         "本地 Python 服务端承担注册、状态代理与 IVR 12345；coturn (3478) 提供公网地址反射与对称 NAT 中继；客户端亦支持直连北邮校内 Freeiris2。"),
    ]
    ly = 0.96
    lh = 1.44
    for title, desc in layers:
        add_section_block(
            slide, 8.94, ly, 3.94, lh, title,
            [[(desc, 9.8, C_TEXT, False)]],
            heading_size=11.4,
            space_after=2.0,
        )
        ly += lh + 0.08


def build_slide_11_sniffer(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "PJSIP 模块分发机制与底层信令拦截实现", "03  系统架构与核心技术", 11)

    # Left Top: Enlarged 450-DPI 02_pjsip_message_dispatch.png (6.60" x 3.85")
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "02_pjsip_message_dispatch.png",
        0.45, 0.95, 6.62, 3.92,
        align="left", valign="top",
    )
    add_textbox(slide, ix, iy + ih + 0.06, iw, 0.24, "图 5  PJSIP 2.18 协议栈模块分发优先级链与 mod_bupt_sniffer 跨线程桥接", size_pt=9.1, color=C_MUTED, align=PP_ALIGN.CENTER)

    add_section_block(
        slide, 0.45, iy + ih + 0.36, 6.62, 1.82,
        "实现原理与线程安全设计",
        [
            [("1. 最高优先级旁路截取：", 10.0, C_NAVY, True), ("模块优先级设为 PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1，早于事务层与对话层捕获原始 SIP/SDP。", 9.8, C_TEXT, False)],
            [("2. 只读放行与队列投递：", 10.0, C_NAVY, True), ("onRxRequest / onRxResponse 返回 PJ_FALSE 不拦截分发；回调经 Qt::QueuedConnection 异步送主线程刷新界面。", 9.8, C_TEXT, False)],
        ],
        heading_size=11.4,
        space_after=3.5,
    )

    sniffer_code = """// client/src/core/SipPacketSniffer.cpp
// 1. 收发回调：只读复制原始报文，接收钩子返回 PJ_FALSE 放行
pj_bool_t onRxRequest(pjsip_rx_data* r)
    { handleRx(r); return PJ_FALSE; }
pj_bool_t onRxResponse(pjsip_rx_data* r)
    { handleRx(r); return PJ_FALSE; }
pj_status_t onTxRequest(pjsip_tx_data* t)
    { handleTx(t); return PJ_SUCCESS; }
pj_status_t onTxResponse(pjsip_tx_data* t)
    { handleTx(t); return PJ_SUCCESS; }

// 2. 定义协议栈拦截模块，抢占传输层最高优先级
pjsip_module mod_bupt_sniffer = {
    nullptr, nullptr,
    { const_cast<char*>("mod-bupt-sniffer"), 16 },
    -1,
    PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1,
    nullptr, nullptr, nullptr, nullptr,
    &onRxRequest, &onRxResponse,
    &onTxRequest, &onTxResponse, nullptr
};

// 3. 挂载至 PJSUA 底层 Endpoint，加锁保护回调指针
bool SipPacketSniffer::registerModule(PacketCallback cb) {
    pjsip_endpoint* endpt = pjsua_get_pjsip_endpt();
    if (!endpt) return false;
    { std::lock_guard<std::mutex> lk(g_snifferMutex);
      g_packetCallback = std::move(cb); }
    mod_bupt_sniffer.id = -1;
    return pjsip_endpt_register_module(
               endpt, &mod_bupt_sniffer) == PJ_SUCCESS;
}"""

    add_vector_code_box(
        slide, 7.26, 0.95, 5.62, 5.95,
        "client/src/core/SipPacketSniffer.cpp · L193–254", "C++17",
        sniffer_code, lang="cpp", font_size=8.6, line_spacing=1.14,
    )


def build_slide_12_media_video(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "音视频媒体流水线、画中画渲染与 Studio Cam", "03  系统架构与核心技术", 12)

    # Left Top: Enlarged 450-DPI 03_av_media_pipeline.png (6.85" x 4.00"!)
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "03_av_media_pipeline.png",
        0.45, 0.95, 6.86, 4.08,
        align="left", valign="top",
    )
    add_textbox(slide, ix, iy + ih + 0.06, iw, 0.24, "图 6  视频（H.264/VP8）与音频（Opus/Speex/PCMU）会议桥媒体流水线", size_pt=9.1, color=C_MUTED, align=PP_ALIGN.CENTER)

    add_section_block(
        slide, 0.45, iy + ih + 0.36, 6.86, 1.66,
        "嵌入式视频渲染与 24fps 虚拟采集源",
        [
            [("1. QtSink + 视频会议桥：", 9.9, C_NAVY, True), ("注册无头渲染驱动抑制外部 SDL 弹窗；将自定义 pjmedia_port 挂入 PJSIP 2.18 视频会议桥，配合组锁（grp_lock）安全析构并按 BT.601 转换 I420->RGB32。", 9.6, C_TEXT, False)],
            [("2. 24fps StudioTestCam：", 9.9, C_NAVY, True), ("从 Qt 资源读取循环 MJPEG（:/video/studio_loop.mjpg），按 24fps 解码为 640×480 I420 送入真实 H.264/VP8 编码传输。", 9.6, C_TEXT, False)],
        ],
        heading_size=11.3,
        space_after=3.5,
    )

    video_code = """// client/src/core/VideoFrameSink.cpp
pjmedia_vid_register_factory(&createQtNullFactory, nullptr);

pjmedia_port_info_init2(&state->port.info, &pjName,
    PJMEDIA_SIG_CLASS_PORT_VID('Q', 'T'),
    PJMEDIA_DIR_RENDER, &sinkFmt);
state->port.put_frame  = &VideoFrameSink::onPutFrame;
state->port.on_destroy = &VideoFrameSink::onPortDestroy;

// PJSIP 2.18 会议桥要求初始化组锁，防止异步析构竞态
pjmedia_port_init_grp_lock(&state->port, state->pool, nullptr);
pjsua_vid_conf_add_port(state->pool, &state->port,
                        nullptr, &state->sinkSlot);
pjsua_vid_conf_connect(srcSlot, state->sinkSlot, nullptr);

pj_status_t VideoFrameSink::onPutFrame(pjmedia_port* port,
                                       pjmedia_frame* frame) {
    if (nowMs - state->lastEmitMs < 20) return PJ_SUCCESS;
    QImage img = convertFrameToQImage(port->info.fmt, frame);
    if (!img.isNull() && cb) cb(img); // 刷新远端主舞台/PiP
    return PJ_SUCCESS;
}

// client/src/core/StudioTestCam.cpp (24fps MJPEG 循环源)
QFile resFile(":/video/studio_loop.mjpg");
// 解析 SOI(FF D8)..EOI(FF D9) 帧表 -> 解码输出 I420
pjmedia_vid_register_factory(&createStudioCamFactory, nullptr);"""

    add_vector_code_box(
        slide, 7.48, 0.95, 5.40, 5.95,
        "VideoFrameSink.cpp & StudioTestCam.cpp", "C++17",
        video_code, lang="cpp", font_size=8.4, line_spacing=1.18,
    )


def build_slide_13_qos_server(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "RTCP 质量统计采集与本地 RFC 3261 呼叫中心", "03  系统架构与核心技术", 13)

    qos_code = """// client/src/core/MediaStatsCollector.cpp (500 ms 采样)
pjsua_stream_stat stat;
if (pjsua_call_get_stream_stat(callId, med.index, &stat)
    == PJ_SUCCESS) {
    snap.txPackets += stat.rtcp.tx.pkt;
    snap.rxPackets += stat.rtcp.rx.pkt;
    snap.rxLost    += stat.rtcp.rx.loss;
    snap.rttMs      = stat.rtcp.rtt.last / 1000.0;       // ms
    snap.jitterMs   = stat.rtcp.rx.jitter.last / 1000.0; // ms
}
// 增量字节数换算音视频实时码率 (kbps)
snap.videoRxKbps = (curVideoRx - prevVideoRx) * 8.0
                   / (dtSec * 1000.0);

// 查询 PJNATH ICE 胜出候选对 (host / srflx / relay)
pjmedia_transport_info tpInfo;
pjsua_call_get_med_transport_info(callId, medIdx, &tpInfo);
const auto* ice = reinterpret_cast<
    const pjmedia_ice_transport_info*>(spc.buffer);
const char* lt = pj_ice_get_cand_type_name(ice->comp[0].lcand_type);
const char* rt = pj_ice_get_cand_type_name(ice->comp[0].rcand_type);"""

    add_vector_code_box(
        slide, 0.45, 0.96, 6.08, 4.18,
        "client/src/core/MediaStatsCollector.cpp · L97–245", "C++17",
        qos_code, lang="cpp", font_size=8.8, line_spacing=1.18,
    )

    add_section_block(
        slide, 0.45, 5.30, 6.08, 1.64,
        "客户端质量采集与可视化链路",
        [
            [("• 指标提取：", 10.0, C_NAVY, True), ("周期性读取活跃音视频流 RTCP 统计，计算丢包率、RTT、RFC 3550 抖动与瞬时收发码率，驱动诊断页双图表实时刷新。", 9.8, C_TEXT, False)],
            [("• 通道回显：", 10.0, C_NAVY, True), ("同步解析传输层 ICE 状态，在界面直接展示当前协商出的候选地址对类型（如 srflx <-> srflx 或 relay）。", 9.8, C_TEXT, False)],
        ],
        heading_size=11.4,
        space_after=4.0,
    )

    srv_code = """# server/sip_server/bupt_sip_server.py (纯 Python 3 asyncio)
def _issue_auth_challenge(self, req, src_addr):
    nonce = secrets.token_hex(16)
    self.nonces[nonce] = time.monotonic()
    hdr = (f'Digest realm="{self.config.realm}", '
           f'nonce="{nonce}", algorithm=MD5')
    resp = build_response(req, 401, "Unauthorized",
                          extra_headers=[("WWW-Authenticate", hdr)])
    # 严格按 topmost Via 的 received:rport 原路返回 (RFC 3581)
    self.send_response_via_stack(resp, src_addr)

def _handle_invite(self, req, src_addr):
    target_user = parse_sip_uri(req.request_uri).user.lower()
    if not to_tag and target_user == "12345":
        return self._start_ivr_call(req, src_addr)   # 内置 IVR UAS
    binding = self._lookup_registration(target_user) # 查注册绑定表
    self.send_response_via_stack(
        build_response(req, 100, "Trying"), src_addr)
    self._proxy_request_to_target(
        req, src_addr, binding.contact_uri,
        add_record_route=True)   # 注入 Record-Route;lr 保持在路径中"""

    add_vector_code_box(
        slide, 6.80, 0.96, 6.08, 4.18,
        "server/sip_server/bupt_sip_server.py · L1658–2048", "Python 3",
        srv_code, lang="python", font_size=8.8, line_spacing=1.18,
    )

    add_section_block(
        slide, 6.80, 5.30, 6.08, 1.64,
        "自研本地 SIP 呼叫中心能力",
        [
            [("• 完整 RFC 3261/3581：", 10.0, C_NAVY, True), ("基于标准库 asyncio 实现 UDP/TCP 注册鉴权、OPTIONS 心跳、状态代理、re-INVITE 转发与 RFC 3428 IM 路由，零第三方依赖。", 9.8, C_TEXT, False)],
            [("• 内置测试台与自测：", 10.0, C_NAVY, True), ("拨打 12345 触发内置 IVR 应答 PCMU 440/880Hz 欢迎音与语音回环；配套 test_sip_server.py 6 项测试全部通过。", 9.8, C_TEXT, False)],
        ],
        heading_size=11.4,
        space_after=4.0,
    )


def build_slide_14_nat_mechanism(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "NAT 类型分类与信令/媒体双层穿透机制", "04  内网穿透技术", 14)

    # Left: Large crisp 450-DPI 04_nat_traversal_ice.png (8.68" x 5.06")
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "04_nat_traversal_ice.png",
        0.45, 0.98, 8.70, 5.35,
        align="left", valign="middle",
    )
    add_textbox(
        slide, ix, iy + ih + 0.12, iw, 0.30,
        "图 7  RFC 3489 四类 NAT 穿透难度对比与 BUPT-SipPhone 信令/媒体分层穿透机制",
        size_pt=9.4, color=C_MUTED, align=PP_ALIGN.CENTER,
    )

    sections = [
        ("一、SIP 信令层穿透（RFC 3581）",
         [("• 对称响应路由：", 10.0, C_NAVY, True), ("客户端在 Via 头部携带 rport 参数，服务端提取报文真实源地址并填入 received 与 rport，确保 401/200 响应原路穿透 NAT 返回。", 9.8, C_TEXT, False)],
         [("• Contact 重写与保活：", 10.0, C_NAVY, True), ("客户端根据响应中的公网映射自动重写 Contact，并每 15 s 发送 UDP CRLF 保活包，防止路由器 NAT 映射表超时回收。", 9.8, C_TEXT, False)]),
        ("二、RTP 媒体层穿透（PJNATH ICE）",
         [("• 多类候选收集：", 10.0, C_NAVY, True), ("遵循 RFC 8445 并发收集本地 Host、STUN 反射 Srflx 与 TURN 中继 Relay 候选地址，写入 INVITE/200 OK 的 SDP a=candidate 行。", 9.8, C_TEXT, False)],
         [("• 连通性检查择优：", 10.0, C_NAVY, True), ("双方交互 STUN Binding 探测，在锥型 NAT 下优先提名 Host/Srflx 直连通道以获得最低时延。", 9.8, C_TEXT, False)]),
        ("三、对称型 NAT 兜底（coturn TURN）",
         [("• 中继回退：", 10.0, C_NAVY, True), ("面对 Symmetric NAT 不同目标映射不同端口导致打洞失败的场景，自动向 coturn (UDP 3478) 发起 ALLOCATE 请求，经 49152–49300 端口中继转发媒体。", 9.8, C_TEXT, False)]),
    ]
    sy = 0.96
    heights = [2.04, 2.04, 1.62]
    for (title, *paras), bh in zip(sections, heights):
        add_section_block(slide, 9.36, sy, 3.52, bh, title, paras, heading_size=11.4, space_after=3.5)
        sy += bh + 0.12


def build_slide_15_nat_code_pcap(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "内网穿透核心代码与 STUN / ICE / TURN 抓包验证", "04  内网穿透技术", 15)

    # Left: Compact crisp native vector SipEngine.cpp (4.65" wide -> gives Wireshark plate 7.60" width!)
    nat_code = """// client/src/core/SipEngine.cpp
// 1. 信令层：rport + Contact 重写 + 15s 保活
accCfg.allow_contact_rewrite  = PJ_TRUE;
accCfg.contact_rewrite_method =
    PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE;
accCfg.allow_via_rewrite      = PJ_TRUE;
accCfg.ka_interval            = cfg.keepAliveSec;
accCfg.ka_data                = pj_str("\\r\\n");

// 2. 媒体层：STUN (5389) + PJNATH ICE (8445)
uaCfg.stun_srv_cnt            = 1;
uaCfg.stun_srv[0]             = pj_str(stunBuf);
accCfg.ice_cfg_use = PJSUA_ICE_CONFIG_USE_CUSTOM;
accCfg.ice_cfg.enable_ice     = PJ_TRUE;

// 3. 对称 NAT 兜底：coturn TURN (RFC 5766)
accCfg.turn_cfg_use = PJSUA_TURN_CONFIG_USE_CUSTOM;
accCfg.turn_cfg.enable_turn   = PJ_TRUE;
accCfg.turn_cfg.turn_server   = pj_str(turnBuf);
accCfg.turn_cfg.turn_conn_type = PJ_TURN_TP_UDP;
accCfg.turn_cfg.turn_auth_cred.type =
    PJ_STUN_AUTH_CRED_STATIC;

// 4. 一键 NAT 探测 (Binding + RFC 3489)
queryStunMappedAddress(stunSpec, &mapped, &info);
pjsua_detect_nat_type();"""

    add_vector_code_box(
        slide, 0.45, 0.95, 4.65, 4.46,
        "SipEngine.cpp · L970–1900", "C++17",
        nat_code, lang="cpp", font_size=7.9, line_spacing=1.17,
    )

    add_section_block(
        slide, 0.45, 5.54, 4.65, 1.40,
        "多网卡过滤与 ICE 宿主候选保留",
        [[("初始化跳过 198.18.0.0/15 虚拟代理网段防止填错 Contact；启用 ICE 时保持 rtp_cfg.bound_addr 为 0.0.0.0，确保完整收集非回环 Host/Srflx/Relay 候选。", 9.2, C_TEXT, False)]],
        heading_size=10.8,
        space_after=2.0,
    )

    # Right Top: HUGE 7.60"-wide 450-DPI Light-Mode wireshark_04_nat_stun_ice.png (7.60" x 4.60"!)
    ix, iy, iw, ih = add_image_fit(
        slide, SHOTS_DIR / "wireshark_04_nat_stun_ice.png",
        5.28, 0.95, 7.60, 4.66,
        valign="top",
    )
    add_textbox(slide, ix, iy + ih + 0.05, iw, 0.22, "图 8  场景 4 抓包（04_nat_stun_ice_turn.pcapng · 236 帧）：聚焦 Frame #2 STUN 响应", size_pt=9.0, color=C_MUTED, align=PP_ALIGN.CENTER)

    # Right Bottom: Exact #61 verified metrics + RFC 8445 accurate prflx attribution!
    add_section_block(
        slide, 5.28, iy + ih + 0.31, 7.60, 1.12,
        "场景 4 实测核验（13.90 s · 236 帧 · 含 172 帧 STUN/TURN）",
        [
            [("• 映射与 TURN：", 9.4, C_NAVY, True), ("Frame #2 返回 XOR-MAPPED-ADDRESS 127.0.0.1:59491 与 FINGERPRINT (0x408f1bae [correct])；Frame #60 发送 TURN ALLOCATE；界面探测反射 127.0.0.1:53427。", 9.2, C_TEXT, False)],
            [("• 四类 ICE 候选：", 9.4, C_NAVY, True), ("#95 INVITE / #138 / #151 200 OK 携带 host、srflx、relay 候选，连通性检查后在 #187–#190 UPDATE / 200 OK 补充 prflx 候选。", 9.2, C_TEXT, False)],
        ],
        heading_size=10.8,
        space_after=2.0,
    )


def build_slide_16_sequence(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "音视频通信全过程网络消息收发时序", "05  网络消息收发过程", 16)

    # Left: Large crisp 450-DPI 05_sip_protocol_sequence.png (8.68" x 5.06")
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "05_sip_protocol_sequence.png",
        0.45, 0.98, 8.70, 5.35,
        align="left", valign="middle",
    )
    add_textbox(
        slide, ix, iy + ih + 0.12, iw, 0.30,
        "图 9  完整 SIP / SDP / RTP / RTCP 交互时序（覆盖 Digest MD5 注册、OPTIONS 保活、代理呼叫、Hold、IM 与 IVR 12345）",
        size_pt=9.4, color=C_MUTED, align=PP_ALIGN.CENTER,
    )

    phases = [
        ("阶段 1：注册鉴权与 NAT 保活",
         "主被叫发送 REGISTER -> 服务端回 401（携带 realm/nonce）-> 客户端计算 Digest MD5 再次 REGISTER -> 200 OK（均值 2.75 ms）；随后服务端立即下发 OPTIONS 保活（场景 1 实测 0.36/0.53 ms）。"),
        ("阶段 2：呼叫建立与 SDP 协商",
         "主叫 INVITE 携带音视频编解码与 ICE Offer；代理回 100 Trying 并附加 Record-Route 转发被叫；振铃 180 -> 接听 200 OK（Answer SDP）-> ACK 完成三次握手。"),
        ("阶段 3：媒体传输与会话控制",
         "双端通过直连或 TURN 传输 H.264 与 Speex/PCMU RTP 流，周期交互 RTCP SR/RR；对话内支持 re-INVITE 保持恢复、RFC 2833 DTMF 与 SIP MESSAGE。"),
        ("阶段 4：会话释放与资源回收",
         "任一方发送 BYE 沿 Record-Route 路径送达对端，收到 200 OK（P2P 实测 0.61 ms，四场景均值 10.37 ms）后关闭 RTP 套接字并释放会议桥槽位。"),
    ]
    py = 0.96
    ph = 1.44
    for title, desc in phases:
        add_section_block(
            slide, 9.36, py, 3.52, ph, title,
            [[(desc, 9.7, C_TEXT, False)]],
            heading_size=11.4,
            space_after=2.0,
        )
        py += ph + 0.08


def build_slide_17_pcap_register(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "抓包分析（一）：Digest MD5 注册鉴权与保活", "05  网络消息收发过程", 17)

    # Left: Dedicated HUGE 8.40"-wide 450-DPI wireshark_01_register.png (8.40" x 5.08"!)
    ix, iy, iw, ih = add_image_fit(
        slide, SHOTS_DIR / "wireshark_01_register.png",
        0.45, 0.96, 8.40, 5.25,
        align="left", valign="top",
    )
    add_textbox(
        slide, ix, iy + ih + 0.14, iw, 0.48,
        "图 10  场景 1 抓包（01_register_digest_md5.pcapng · 5.58 s · 共 20 帧 SIP）：\n"
        "完整记录 3001 与 3002 的无鉴权 REGISTER -> 401 质询 -> MD5 鉴权 REGISTER -> 200 OK -> OPTIONS 保活过程。",
        size_pt=9.5, color=C_MUTED, line_spacing=1.30,
    )

    # Right: Field-by-field verification table (exact #61 numbers!)
    add_textbox(slide, 9.04, 0.96, 3.84, 0.28, "注册与保活关键字段核验", size_pt=11.6, color=C_NAVY, bold=True)
    reg_rows = [
        ["核验项", "实测字段与结果"],
        ["Frame #1->#2\n401 质询", "REGISTER (556 B) -> 401 Unauthorized (507 B)，耗时 1.94 ms。"],
        ["Digest MD5\n鉴权参数", "WWW-Authenticate: Digest realm=\"bupt-voip\", nonce=\"f27c6409...\", algorithm=MD5。"],
        ["RFC 3581\nVia 注入", "10/10 帧服务端响应均注入 rport=5062/5064 与 received=127.0.0.1。"],
        ["Frame #3->#4\n鉴权通过", "携带 Authorization MD5 响应重新注册 -> 200 OK (expires=300)，耗时 3.17 ms。"],
        ["Frame #5->#6\nOPTIONS 保活", "注册成功后服务端立即发 OPTIONS 探测 NAT 绑定，实测往返仅 0.36 / 0.53 ms。"],
    ]
    add_academic_table(
        slide, 9.04, 1.30, 3.84, 5.58, reg_rows,
        col_widths=[1.12, 2.72],
        header_size=9.4, body_size=8.9,
        row_heights=[0.38, 1.00, 1.10, 1.00, 1.05, 1.05],
    )


def build_slide_18_pcap_p2p(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "抓包分析（二）：无代理 P2P 音视频与 SDP 协商", "05  网络消息收发过程", 18)

    # Left: Dedicated HUGE 8.40"-wide 450-DPI wireshark_02_p2p_av.png (8.40" x 5.08"!)
    ix, iy, iw, ih = add_image_fit(
        slide, SHOTS_DIR / "wireshark_02_p2p_av.png",
        0.45, 0.96, 8.40, 5.25,
        align="left", valign="top",
    )
    add_textbox(
        slide, ix, iy + ih + 0.14, iw, 0.48,
        "图 11  场景 2 抓包（02_p2p_av_call.pcapng · 9.29 s · 共 1,225 帧）：\n"
        "协议构成：SIP/SDP 2 帧  |  SIP 5 帧  |  音频 RTP 102 帧  |  H.264 视频 1,092 帧  |  RTCP 24 帧。",
        size_pt=9.5, color=C_MUTED, line_spacing=1.30,
    )

    add_textbox(slide, 9.04, 0.96, 3.84, 0.28, "P2P 呼叫与媒体流实测指标", size_pt=11.6, color=C_NAVY, bold=True)
    p2p_rows = [
        ["分析项目", "实测报文与量化结果"],
        ["Frame #1\n直拨 INVITE", "不经注册服务器，直拨 sip:3002@127.0.0.1:5064 (1,983 B)，Via 携带 rport。"],
        ["SDP 媒体声明", "m=audio 4000 (Speex/Opus/G722/PCMU) 与 m=video 4002 (PT 97 H.264 / 102 VP8)。"],
        ["呼叫建立握手", "#2 100 Trying (26.11 ms) -> #3 180 Ringing (27.93 ms) -> #6 200 OK (393.32 ms) -> #13 ACK。"],
        ["H.264 与音频", "24fps Studio Cam 经 OpenH264 编码：视频 1,068.94 kbps (抖动 1.78 ms)；音频 8.21 kbps。"],
        ["#1220->#1223\n正常拆线", "主叫发 BYE -> 被叫回 200 OK，拆线响应仅 0.61 ms，全程 24 帧 RTCP 零丢包。"],
    ]
    add_academic_table(
        slide, 9.04, 1.30, 3.84, 5.58, p2p_rows,
        col_widths=[1.12, 2.72],
        header_size=9.4, body_size=8.9,
        row_heights=[0.38, 1.02, 1.04, 1.08, 1.06, 1.00],
    )


def build_slide_19_pcap_proxy(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "抓包分析（三）：代理呼叫、Hold 保持、IM 与 IVR 12345", "05  网络消息收发过程", 19)

    # Left: Dedicated HUGE 8.40"-wide 450-DPI wireshark_03_proxy_hold_im.png (8.40" x 5.08"!)
    ix, iy, iw, ih = add_image_fit(
        slide, SHOTS_DIR / "wireshark_03_proxy_hold_im.png",
        0.45, 0.96, 8.40, 5.25,
        align="left", valign="top",
    )
    add_textbox(
        slide, ix, iy + ih + 0.14, iw, 0.48,
        "图 12  场景 3 抓包（03_proxy_av_hold_im_dtmf.pcapng · 21.78 s · 共 1,936 帧）：\n"
        "协议构成：SIP/SDP 67 帧  |  音频 RTP 377 帧  |  H.264 视频 1,394 帧  |  DTMF 40 帧  |  RTCP 58 帧  |  WAV 433,324 B。",
        size_pt=9.5, color=C_MUTED, line_spacing=1.30,
    )

    add_textbox(slide, 9.04, 0.96, 3.84, 0.28, "关键里程碑帧逐帧拆解", size_pt=11.6, color=C_NAVY, bold=True)
    ms_rows = [
        ["帧号", "事件与协议行为核验"],
        ["#13 / #15", "代理 INVITE：服务端注入 Record-Route: <sip:127.0.0.1:5060;lr>，锁定后续对话内信令路径。"],
        ["#663 / #665\n#724 恢复", "Hold re-INVITE (2,072 B)：携带 Route 与 SDP a=sendonly 暂停媒体；#724/#726 切回 a=sendrecv。"],
        ["#1023 等\n(共 40 帧)", "RFC 2833 DTMF：以独立 RTP-DTMF 电话事件包传输按键，不受有损语音编解码影响。"],
        ["#1475\n#1594", "RFC 3428 IM：双向 SIP MESSAGE 承载 UTF-8 中文文本，代理转发并获 200 OK（均值 2.91 ms）。"],
        ["#1750–\n#1928", "内置 IVR 12345：拨打 sip:12345@127.0.0.1:5060，服务端 UAS 应答 PCMU 欢迎音并回环 RTP。"],
    ]
    add_academic_table(
        slide, 9.04, 1.30, 3.84, 5.58, ms_rows,
        col_widths=[0.96, 2.88],
        header_size=9.4, body_size=8.9,
        row_heights=[0.38, 1.00, 1.12, 1.00, 1.04, 1.04],
    )


def build_slide_20_qos_eval(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(slide, "实测 RTP/RTCP 媒体质量与四场景量化统计", "05  网络消息收发过程", 20)

    # Left: Dedicated HUGE 8.40"-wide 450-DPI 07_pcap_rtp_qos_analysis.png (8.40" x 5.08"!)
    ix, iy, iw, ih = add_image_fit(
        slide, DIAGS_DIR / "07_pcap_rtp_qos_analysis.png",
        0.45, 0.96, 8.40, 5.25,
        align="left", valign="top",
    )
    add_textbox(
        slide, ix, iy + ih + 0.14, iw, 0.44,
        "图 13  基于 4 组真实 .pcapng 离线解析的吞吐量曲线（含 Hold 谷底与 IVR 音频段）、RFC 3550 抖动、协议分布与 SIP 时延。",
        size_pt=9.4, color=C_MUTED, line_spacing=1.28,
    )

    # Right Top: 4-scenario quantitative summary table (exact #61 numbers!)
    add_textbox(slide, 9.04, 0.96, 3.84, 0.28, "四组实测抓包汇总（合计 3,417 帧）", size_pt=11.3, color=C_NAVY, bold=True)
    q_rows = [
        ["场景", "帧数", "关键实测指标"],
        ["01 注册", "20", "401 1.94ms；200 3.17ms；OPTIONS 0.36ms"],
        ["02 P2P", "1,225", "H.264 1,068.9 kbps (抖动 1.78ms)"],
        ["03 代理", "1,936", "H.264 827.6 kbps (抖动 0.61ms)；40 DTMF"],
        ["04 NAT", "236", "172 STUN/TURN；4 类 ICE 候选齐全"],
        ["合计", "3,417", "RTP 丢包 0.00%；WAV 录音 423 KB"],
    ]
    add_academic_table(
        slide, 9.04, 1.28, 3.84, 2.86, q_rows,
        col_widths=[0.84, 0.62, 2.38],
        header_size=8.9, body_size=8.4,
    )

    add_section_block(
        slide, 9.04, 4.30, 3.84, 2.62,
        "实验数据分析结论",
        [
            [("1. Hold 曲线可验证：", 9.7, C_NAVY, True), ("图 1 阴影段（4.5–7.1 s）H.264 吞吐降至 0，恢复后回升至 ~1,100 kbps，15 s 后出现 IVR PCMU 音频流。", 9.4, C_TEXT, False)],
            [("2. 低抖动与零丢包：", 9.7, C_NAVY, True), ("场景 3 音频平均抖动 0.78 ms、视频平均抖动 0.61 ms，远低于 ITU-T G.114 30 ms 阈值，全程 0 丢包。", 9.4, C_TEXT, False)],
            [("3. 信令响应统计：", 9.7, C_NAVY, True), ("四场景均值 REGISTER->200 2.75 ms、MESSAGE 2.91 ms、OPTIONS 4.80 ms、BYE 10.37 ms。", 9.4, C_TEXT, False)],
        ],
        heading_size=11.2,
        space_after=3.5,
    )


def build_slide_21_summary_qa(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_NAVY_COVER)

    add_rect(slide, 0.0, 0.0, SLIDE_W, 0.055, fill_color=C_STEEL)

    add_textbox(slide, 0.56, 0.36, 9.50, 0.50, "实验总结、实际排障体会与提问交流", size_pt=25.0, color=C_WHITE, bold=True)
    add_textbox(slide, 10.60, 0.48, 2.18, 0.30, f"{TOTAL_SLIDES:02d} / {TOTAL_SLIDES:02d}", size_pt=11.0, color=C_COVER_ACC, align=PP_ALIGN.RIGHT)
    add_rect(slide, 0.56, 0.96, 12.21, 0.012, fill_color=RGBColor(0x33, 0x4E, 0x73))

    add_rect(slide, 0.56, 1.20, 5.82, 0.028, fill_color=C_COVER_ACC)
    add_textbox(slide, 0.56, 1.32, 5.82, 0.38, "主要完成工作", size_pt=15.0, color=C_COVER_ACC, bold=True)
    add_rich_paragraphs(
        slide, 0.56, 1.78, 5.82, 3.30,
        [
            [("1. 跨平台音视频软电话客户端", 12.0, C_WHITE, True)],
            [("基于 PJSIP 2.18 与 Qt 6 构建五页面桌面客户端，完成注册鉴权、P2P/代理呼叫、H.264/VP8 双向视频与 PiP、Hold、DTMF、中文 IM、WAV 录音及双主题切换。", 10.4, C_COVER_SUB, False)],
            [("2. 配套服务端与双层内网穿透", 12.0, C_WHITE, True)],
            [("编写纯 Python asyncio RFC 3261 注册/代理与 IVR 12345 服务端，结合 coturn 实现信令 rport/Contact 重写与媒体 ICE/STUN/TURN 穿透。", 10.4, C_COVER_SUB, False)],
            [("3. 实机抓包与双平台便携交付", 12.0, C_WHITE, True)],
            [("采集 4 组真实 .pcapng 共 3,417 帧并完成 tshark 量化分析；交付 macOS ARM64 独立 .app (116 MB)、setup_macos.sh 与 Win64 CI 便携包 (77 MB)。", 10.4, C_COVER_SUB, False)],
        ],
        line_spacing=1.24,
        space_after_pt=6.0,
    )

    add_rect(slide, 6.66, 1.20, 0.012, 3.85, fill_color=RGBColor(0x33, 0x4E, 0x73))

    add_rect(slide, 6.95, 1.20, 5.82, 0.028, fill_color=C_COVER_ACC)
    add_textbox(slide, 6.95, 1.32, 5.82, 0.38, "开发与调试中解决的三个实际问题", size_pt=15.0, color=C_COVER_ACC, bold=True)
    add_rich_paragraphs(
        slide, 6.95, 1.78, 5.82, 3.30,
        [
            [("① FFmpeg 9.0.2 编译不兼容", 12.0, C_WHITE, True)],
            [("定位 libavcodec 63 移除 AVCodec::pix_fmts 引发的编译错误，通过停用 PJSIP 旧 FFmpeg 视频封装层并保留 libswscale，统一改走 OpenH264/VideoToolbox/VP8。", 10.4, C_COVER_SUB, False)],
            [("② 跨平台视频内嵌与异步析构竞态", 12.0, C_WHITE, True)],
            [("解决 SDL 外弹窗口在 macOS 主线程受限的问题，改用无头 QtSink + 视频会议桥组锁（grp_lock）实现画中画，并自研 24fps Studio Cam 改善无摄像头演示效果。", 10.4, C_COVER_SUB, False)],
            [("③ 多网卡假 IP、依赖重定位与抓包权限", 12.0, C_WHITE, True)],
            [("跳过 198.18.0.0/15 代理虚拟网段并在 ICE 下保留 Host 候选；完成 macOS .app 73 个 Mach-O 零 Homebrew 依赖打包；编写透明回环抓包桥输出标准 .pcapng。", 10.4, C_COVER_SUB, False)],
        ],
        line_spacing=1.24,
        space_after_pt=6.0,
    )

    add_rect(slide, 0.56, 5.34, 12.21, 0.015, fill_color=C_STEEL)
    add_textbox(
        slide, 0.56, 5.56, 12.21, 0.55,
        "感谢各位老师聆听，欢迎批评指正与现场提问（Q & A）",
        size_pt=22.0, color=C_WHITE, bold=True, align=PP_ALIGN.CENTER,
    )
    add_textbox(
        slide, 0.56, 6.26, 12.21, 0.36,
        "汇报小组：李宇星 (2026110864) · 林艺翔 (2026110865)   |   [班级]   |   指导教师：张海旸   |   北京邮电大学计算机学院",
        size_pt=11.0, color=C_COVER_SUB, align=PP_ALIGN.CENTER,
    )


# =============================================================================
# Automated Forbidden AI Cliché & Stale-Data Audit
# =============================================================================

def audit_deck_text(prs: Presentation) -> None:
    violations: List[str] = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        chunks: List[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                chunks.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        chunks.append(cell.text)
        joined = "\n".join(chunks)
        for bad in FORBIDDEN_AI_PHRASES:
            if bad in joined:
                violations.append(f"Slide {s_idx:02d}: forbidden AI phrase '{bad}'")
        for stale in STALE_DATA_TOKENS:
            if stale in joined:
                violations.append(f"Slide {s_idx:02d}: stale Round-2 token '{stale}'")
        if "↔" in joined:
            violations.append(f"Slide {s_idx:02d}: emoji-prone arrow '↔' found")
    if violations:
        print("ERROR: Text audit failed:")
        for v in violations:
            print("  -", v)
        sys.exit(1)
    print("[Audit] Tone & data-freshness check PASS: 0 forbidden AI clichés, 0 stale tokens, 0 emoji arrows.")


def main():
    PRES_DIR.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    build_slide_01_cover(prs)
    build_slide_02_agenda(prs)
    build_slide_03_call_stage(prs)
    build_slide_04_contacts_im(prs)
    build_slide_05_diagnostics(prs)
    build_slide_06_settings_demo(prs)
    build_slide_07_dev_env(prs)
    build_slide_08_gitflow(prs)
    build_slide_09_win_ci(prs)
    build_slide_10_architecture(prs)
    build_slide_11_sniffer(prs)
    build_slide_12_media_video(prs)
    build_slide_13_qos_server(prs)
    build_slide_14_nat_mechanism(prs)
    build_slide_15_nat_code_pcap(prs)
    build_slide_16_sequence(prs)
    build_slide_17_pcap_register(prs)
    build_slide_18_pcap_p2p(prs)
    build_slide_19_pcap_proxy(prs)
    build_slide_20_qos_eval(prs)
    build_slide_21_summary_qa(prs)

    assert len(prs.slides) == TOTAL_SLIDES, f"Expected {TOTAL_SLIDES} slides, got {len(prs.slides)}"
    audit_deck_text(prs)

    prs.save(str(OUTPUT_PPTX))
    size_mb = OUTPUT_PPTX.stat().st_size / (1024 * 1024)
    print(f"[Done] Saved {OUTPUT_PPTX} ({len(prs.slides)} slides, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
