#!/usr/bin/env python3
"""
BUPT Computer Networks Acceptance Defense Presentation Generator
Generates a 20-slide 16:9 widescreen PPTX aligned strictly with the 5-step
course acceptance procedure (`验收流程`), combining real GUI screenshots,
300-DPI architecture/protocol diagrams, real Wireshark 3-pane plates,
quantitative QoS charts, and IDE-grade syntax-highlighted real source code cards.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont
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
CODE_CARD_DIR = PRES_DIR / "code_cards"
SHOTS_DIR = ROOT / "docs" / "screenshots"
DIAGS_DIR = ROOT / "docs" / "diagrams"
OUTPUT_PPTX = PRES_DIR / "BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx"

SLIDE_W = 13.333
SLIDE_H = 7.500
TOTAL_SLIDES = 20

FONT_MAIN = "PingFang SC"
FONT_MONO_PATH = "/System/Library/Fonts/Menlo.ttc"
FONT_CJK_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"

# Executive BUPT Tech Palette
C_NAVY_DEEP = RGBColor(0x0B, 0x1F, 0x3A)
C_NAVY_MID = RGBColor(0x16, 0x2E, 0x52)
C_NAVY_CARD = RGBColor(0x12, 0x29, 0x4A)
C_BLUE_BUPT = RGBColor(0x1D, 0x4E, 0xD8)
C_BLUE_BRIGHT = RGBColor(0x25, 0x63, 0xEB)
C_BLUE_LIGHT = RGBColor(0x38, 0xBD, 0xF8)
C_BLUE_TINT = RGBColor(0xEF, 0xF6, 0xFF)
C_CYAN = RGBColor(0x08, 0x91, 0xB2)
C_CYAN_TINT = RGBColor(0xEC, 0xFE, 0xFF)
C_EMERALD = RGBColor(0x05, 0x96, 0x69)
C_EMERALD_TINT = RGBColor(0xEC, 0xFD, 0xF5)
C_AMBER = RGBColor(0xD9, 0x77, 0x06)
C_AMBER_LIGHT = RGBColor(0xFB, 0xBF, 0x24)
C_AMBER_TINT = RGBColor(0xFF, 0xFB, 0xEB)
C_PURPLE = RGBColor(0x7C, 0x3A, 0xED)
C_PURPLE_TINT = RGBColor(0xF5, 0xF3, 0xFF)
C_ROSE = RGBColor(0xE1, 0x1D, 0x48)

C_SLATE_BG = RGBColor(0xF4, 0xF7, 0xFB)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_BORDER = RGBColor(0xCB, 0xD5, 0xE1)
C_BORDER_LIGHT = RGBColor(0xE2, 0xE8, 0xF0)
C_TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
C_TEXT_BODY = RGBColor(0x33, 0x41, 0x55)
C_TEXT_MUTED = RGBColor(0x64, 0x74, 0x8B)
C_TEXT_LIGHT = RGBColor(0xCB, 0xD5, 0xE1)

PHASES = [
    ("1", "功能展示", "环节一 · 系统全功能展示", C_BLUE_BUPT, C_BLUE_TINT),
    ("2", "环境与协作", "环节二 · 开发环境与小组协作", C_PURPLE, C_PURPLE_TINT),
    ("3", "架构与技术", "环节三 · 系统架构与核心技术", C_CYAN, C_CYAN_TINT),
    ("4", "内网穿透", "环节四 · 系统穿透内网技术", C_EMERALD, C_EMERALD_TINT),
    ("5", "消息收发", "环节五 · 网络消息收发过程", C_AMBER, C_AMBER_TINT),
]


# =============================================================================
# Pygments -> 300-DPI Dark IDE Code Card Renderer (Pillow)
# =============================================================================

TOKEN_COLORS = {
    Token.Keyword: (198, 120, 221),           # Purple
    Token.Keyword.Constant: (209, 154, 102),  # Orange
    Token.Keyword.Type: (86, 182, 194),       # Cyan
    Token.Name.Builtin: (86, 182, 194),
    Token.Name.Function: (97, 175, 239),      # Blue
    Token.Name.Class: (229, 192, 123),        # Gold
    Token.Name.Decorator: (229, 192, 123),
    Token.Name.Tag: (224, 108, 117),          # Red-Coral (YAML keys)
    Token.Name.Attribute: (209, 154, 102),
    Token.Literal.String: (152, 195, 121),    # Green
    Token.Literal.Number: (209, 154, 102),    # Orange
    Token.Comment: (127, 132, 142),           # Muted Slate
    Token.Comment.Preproc: (198, 120, 221),   # Preprocessor Purple
    Token.Comment.PreprocFile: (152, 195, 121),
    Token.Operator: (86, 182, 194),
    Token.Punctuation: (203, 213, 225),
}
DEFAULT_CODE_COLOR = (226, 232, 240)


def _token_rgb(ttype) -> Tuple[int, int, int]:
    cur = ttype
    while cur is not None:
        if cur in TOKEN_COLORS:
            return TOKEN_COLORS[cur]
        cur = cur.parent
    return DEFAULT_CODE_COLOR


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x2E80 <= code <= 0x9FFF
        or 0xF900 <= code <= 0xFAFF
        or 0xFF00 <= code <= 0xFFEF
        or 0x3000 <= code <= 0x303F
    )


def _draw_mixed_text(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    color: Tuple[int, int, int],
    mono_font: ImageFont.FreeTypeFont,
    cjk_font: ImageFont.FreeTypeFont,
) -> float:
    """Draw mixed ASCII/CJK text cleanly with Menlo + Hiragino Sans GB fallback."""
    cur_x = x
    buf = []
    buf_is_cjk = None

    def flush():
        nonlocal cur_x
        if not buf:
            return
        segment = "".join(buf)
        fnt = cjk_font if buf_is_cjk else mono_font
        y_off = 1 if buf_is_cjk else 0
        draw.text((cur_x, y + y_off), segment, font=fnt, fill=color)
        cur_x += draw.textlength(segment, font=fnt)

    for ch in text:
        flag = _is_cjk(ch)
        if buf_is_cjk is None:
            buf_is_cjk = flag
            buf.append(ch)
        elif flag == buf_is_cjk:
            buf.append(ch)
        else:
            flush()
            buf = [ch]
            buf_is_cjk = flag
    flush()
    return cur_x


def _lex_sip_sdp(code: str) -> List[List[Tuple[Tuple[int, int, int], str]]]:
    """Custom clean syntax highlighter for SIP/SDP wire transcripts."""
    lines_tokens: List[List[Tuple[Tuple[int, int, int], str]]] = []
    for raw_line in code.splitlines():
        if not raw_line.strip():
            lines_tokens.append([])
            continue
        if raw_line.startswith("#") or raw_line.startswith("//"):
            lines_tokens.append([((127, 132, 142), raw_line)])
        elif raw_line.startswith(("SIP/2.0", "INVITE ", "REGISTER ", "ACK ", "BYE ", "MESSAGE ")):
            parts = raw_line.split(" ", 2)
            toks = [((97, 175, 239), parts[0])]
            if len(parts) > 1:
                toks.append((DEFAULT_CODE_COLOR, " "))
                toks.append(((152, 195, 121), parts[1]))
            if len(parts) > 2:
                toks.append((DEFAULT_CODE_COLOR, " "))
                toks.append(((229, 192, 123), parts[2]))
            lines_tokens.append(toks)
        elif len(raw_line) >= 2 and raw_line[1] == "=" and raw_line[0] in "vosctbma":
            k = raw_line[:2]
            v = raw_line[2:]
            col_k = (198, 120, 221) if raw_line[0] in "ma" else (86, 182, 194)
            col_v = (152, 195, 121) if raw_line[0] == "m" else (226, 232, 240)
            lines_tokens.append([(col_k, k), (col_v, v)])
        elif ":" in raw_line:
            hdr, rest = raw_line.split(":", 1)
            toks = [((224, 108, 117), hdr), ((203, 213, 225), ":")]
            # Highlight key SIP parameters
            if "rport=" in rest or "received=" in rest or "Digest" in rest:
                toks.append(((229, 192, 123), rest))
            else:
                toks.append(((226, 232, 240), rest))
            lines_tokens.append(toks)
        else:
            lines_tokens.append([(DEFAULT_CODE_COLOR, raw_line)])
    return lines_tokens


def render_code_card(
    filename_key: str,
    title: str,
    lang_badge: str,
    code: str,
    lang: str = "cpp",
    start_line: int = 1,
    highlight_lines: Optional[Iterable[int]] = None,
    target_w_in: float = 6.0,
    target_h_in: float = 5.0,
    font_size: int = 24,
) -> Path:
    """
    Render a crisp 300-DPI dark IDE code card PNG sized cleanly to match
    (target_w_in, target_h_in) without stretching or tiny unreadable text.
    """
    CODE_CARD_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CODE_CARD_DIR / f"{filename_key}.png"

    hl_set = set(highlight_lines or [])
    code_clean = code.strip("\n")

    # Tokenize into lines of (rgb, text)
    if lang == "sip":
        lines_tokens = _lex_sip_sdp(code_clean)
    else:
        lexer_map = {
            "cpp": CppLexer(),
            "c": CLexer(),
            "python": PythonLexer(),
            "yaml": YamlLexer(),
            "text": TextLexer(),
        }
        lexer = lexer_map.get(lang, TextLexer())
        lines_tokens = [[]]
        for ttype, value in lex(code_clean, lexer):
            rgb = _token_rgb(ttype)
            parts = value.split("\n")
            for idx, part in enumerate(parts):
                if idx > 0:
                    lines_tokens.append([])
                if part:
                    lines_tokens[-1].append((rgb, part))
        while lines_tokens and not lines_tokens[-1]:
            lines_tokens.pop()

    # Load fonts
    mono_font = ImageFont.truetype(FONT_MONO_PATH, font_size, index=0)
    mono_bold = ImageFont.truetype(FONT_MONO_PATH, max(font_size - 2, 16), index=1)
    cjk_font = ImageFont.truetype(FONT_CJK_PATH, max(font_size - 2, 16), index=0)
    header_font = ImageFont.truetype(FONT_MONO_PATH, max(font_size - 3, 18), index=1)
    header_cjk = ImageFont.truetype(FONT_CJK_PATH, max(font_size - 4, 17), index=2)
    badge_font = ImageFont.truetype(FONT_MONO_PATH, max(font_size - 5, 16), index=1)

    # Measure natural content bounds
    dummy = Image.new("RGB", (10, 10))
    ddraw = ImageDraw.Draw(dummy)

    line_h = int(font_size * 1.44)
    header_h = int(font_size * 2.15)
    pad_x = 30
    pad_y_top = 20
    pad_y_bot = 24
    gutter_w = 72

    max_line_px = 0.0
    for toks in lines_tokens:
        w = 0.0
        for _, txt in toks:
            for ch in txt:
                fnt = cjk_font if _is_cjk(ch) else mono_font
                w += ddraw.textlength(ch, font=fnt)
        if w > max_line_px:
            max_line_px = w

    content_w = int(pad_x + gutter_w + max_line_px + pad_x + 16)
    content_h = int(header_h + pad_y_top + len(lines_tokens) * line_h + pad_y_bot)

    # Keep tight vertical fit (no dead dark void at bottom) while preserving crisp resolution
    img_w = max(content_w, int(target_w_in * 235))
    img_h = content_h

    # Create RGBA canvas with crisp rounded rectangle
    img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    radius = 24
    bg_dark = (15, 23, 42, 255)      # #0F172A
    bg_hdr = (30, 41, 59, 255)       # #1E293B
    border_col = (51, 65, 85, 255)   # #334155

    # Main rounded container
    draw.rounded_rectangle([0, 0, img_w - 1, img_h - 1], radius=radius, fill=bg_dark, outline=border_col, width=3)

    # Header bar (top rounded, bottom flat)
    draw.rounded_rectangle([2, 2, img_w - 3, header_h], radius=radius - 2, fill=bg_hdr)
    draw.rectangle([2, header_h - radius, img_w - 3, header_h], fill=bg_hdr)
    draw.line([(2, header_h), (img_w - 3, header_h)], fill=border_col, width=2)

    # macOS traffic lights
    dot_y = header_h // 2
    dot_r = max(7, font_size // 3)
    for i, col in enumerate([(239, 68, 68), (245, 158, 11), (16, 185, 129)]):
        cx = 28 + i * (dot_r * 3)
        draw.ellipse([cx - dot_r, dot_y - dot_r, cx + dot_r, dot_y + dot_r], fill=col)

    # Filename title in header
    title_x = 28 + 3 * (dot_r * 3) + 12
    title_y = (header_h - (font_size - 3)) // 2 - 2
    _draw_mixed_text(draw, title_x, title_y, title, (226, 232, 240), header_font, header_cjk)

    # Language pill badge on right
    badge_w = int(ddraw.textlength(lang_badge, font=badge_font)) + 28
    badge_h = int(font_size * 1.25)
    bx2 = img_w - 22
    bx1 = bx2 - badge_w
    by1 = (header_h - badge_h) // 2
    by2 = by1 + badge_h
    draw.rounded_rectangle([bx1, by1, bx2, by2], radius=10, fill=(29, 78, 216, 255))
    draw.text(
        (bx1 + 14, by1 + (badge_h - (font_size - 5)) // 2 - 2),
        lang_badge,
        font=badge_font,
        fill=(255, 255, 255),
    )

    # Gutter separator
    gutter_sep_x = pad_x + gutter_w - 16
    draw.line([(gutter_sep_x, header_h + 10), (gutter_sep_x, img_h - 16)], fill=(30, 41, 59), width=2)

    # Render code lines
    y0 = header_h + pad_y_top
    for idx, toks in enumerate(lines_tokens):
        line_no = start_line + idx
        ly = y0 + idx * line_h

        if line_no in hl_set:
            draw.rectangle([4, ly - 3, img_w - 5, ly + line_h - 5], fill=(30, 58, 95, 210))
            draw.rectangle([4, ly - 3, 11, ly + line_h - 5], fill=(56, 189, 248, 255))

        ln_str = f"{line_no:>3d}"
        ln_col = (56, 189, 248) if line_no in hl_set else (100, 116, 139)
        draw.text((pad_x - 4, ly + 1), ln_str, font=mono_bold if line_no in hl_set else mono_font, fill=ln_col)

        cx = pad_x + gutter_w
        for rgb, txt in toks:
            cx = _draw_mixed_text(draw, cx, ly, txt, rgb, mono_font, cjk_font)

    img.save(out_path, "PNG")
    return out_path


# =============================================================================
# python-pptx Clean Typography & Layout Helpers
# =============================================================================

def set_run_font(
    run,
    size_pt: float,
    color: RGBColor,
    bold: bool = False,
    italic: bool = False,
    font_name: str = FONT_MAIN,
):
    """Set both Latin and East Asian font cleanly so LibreOffice & PowerPoint match."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color

    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        existing = rPr.find(qn(tag))
        if existing is not None:
            rPr.remove(existing)
        el = OxmlElement(tag)
        el.set("typeface", font_name)
        rPr.append(el)


def set_slide_bg(slide, color: RGBColor):
    bg = slide.background
    fill = bg.fill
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
    line_pt: float = 1.0,
    rounded: bool = False,
    radius: float = 0.06,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded and shp.adjustments:
        shp.adjustments[0] = radius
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
    shp.shadow.inherit = False
    return shp


def add_textbox(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size_pt: float = 12.0,
    color: RGBColor = C_TEXT_BODY,
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing: float = 1.18,
    margin_lr: float = 0.04,
    margin_tb: float = 0.02,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin_lr)
    tf.margin_right = Inches(margin_lr)
    tf.margin_top = Inches(margin_tb)
    tf.margin_bottom = Inches(margin_tb)

    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line
        set_run_font(run, size_pt=size_pt, color=color, bold=bold)
    return tb


def add_rich_paragraphs(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: Sequence[Sequence[Tuple[str, float, RGBColor, bool]]],
    line_spacing: float = 1.18,
    space_after_pt: float = 4.5,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
):
    """Add multi-styled paragraphs cleanly inside one text frame."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, runs_spec in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after_pt)
        for txt, sz, col, bld in runs_spec:
            r = p.add_run()
            r.text = txt
            set_run_font(r, size_pt=sz, color=col, bold=bld)
    return tb


def add_pill(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    bg_color: RGBColor,
    text_color: RGBColor,
    size_pt: float = 10.5,
    bold: bool = True,
    border_color: Optional[RGBColor] = None,
    radius: float = 0.45,
):
    shp = add_rect(
        slide,
        x,
        y,
        w,
        h,
        fill_color=bg_color,
        line_color=border_color,
        line_pt=0.9,
        rounded=True,
        radius=radius,
    )
    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    set_run_font(r, size_pt=size_pt, color=text_color, bold=bold)
    return shp


def add_image_fit(
    slide,
    img_path: Path,
    x: float,
    y: float,
    max_w: float,
    max_h: float,
    align: str = "center",
    valign: str = "middle",
    frame_bg: Optional[RGBColor] = None,
    frame_border: Optional[RGBColor] = None,
    frame_pad: float = 0.0,
    frame_radius: float = 0.03,
) -> Tuple[float, float, float, float]:
    """
    Insert image strictly preserving native aspect ratio inside [x, y, max_w, max_h].
    Optionally draws an outer card frame tightly matching either the bounding box
    or the image itself. Returns actual (ix, iy, iw, ih).
    """
    with Image.open(img_path) as im:
        px_w, px_h = im.size
    ratio = px_w / float(px_h)

    inner_w = max_w - 2 * frame_pad
    inner_h = max_h - 2 * frame_pad
    if inner_w / inner_h > ratio:
        ih = inner_h
        iw = ih * ratio
    else:
        iw = inner_w
        ih = iw / ratio

    if align == "left":
        ix = x + frame_pad
    elif align == "right":
        ix = x + max_w - frame_pad - iw
    else:
        ix = x + (max_w - iw) / 2.0

    if valign == "top":
        iy = y + frame_pad
    elif valign == "bottom":
        iy = y + max_h - frame_pad - ih
    else:
        iy = y + (max_h - ih) / 2.0

    if frame_bg is not None or frame_border is not None:
        add_rect(
            slide,
            ix - frame_pad,
            iy - frame_pad,
            iw + 2 * frame_pad,
            ih + 2 * frame_pad,
            fill_color=frame_bg,
            line_color=frame_border,
            line_pt=1.0,
            rounded=True,
            radius=frame_radius,
        )

    slide.shapes.add_picture(str(img_path), Inches(ix), Inches(iy), width=Inches(iw), height=Inches(ih))
    return ix, iy, iw, ih


def add_slide_chrome(
    slide,
    title: str,
    subtitle: str,
    phase_idx: Optional[int],
    slide_num: int,
):
    """
    Consistent executive header + persistent 5-step official `验收流程` footer bar.
    phase_idx: 0..4 for the 5 acceptance phases, None for Roadmap slide.
    """
    set_slide_bg(slide, C_SLATE_BG)

    accent = PHASES[phase_idx][3] if phase_idx is not None else C_BLUE_BUPT
    tint = PHASES[phase_idx][4] if phase_idx is not None else C_BLUE_TINT
    phase_label = PHASES[phase_idx][2] if phase_idx is not None else "汇报导览 · 严格对标 5 步验收流程"

    # Top white header bar
    add_rect(slide, 0.0, 0.0, SLIDE_W, 0.84, fill_color=C_WHITE)
    add_rect(slide, 0.0, 0.0, SLIDE_W, 0.055, fill_color=accent)
    add_rect(slide, 0.0, 0.835, SLIDE_W, 0.012, fill_color=C_BORDER_LIGHT)

    # Vertical color accent bar next to title
    add_rect(slide, 0.42, 0.14, 0.08, 0.56, fill_color=accent, rounded=True, radius=0.4)

    # Slide Title & Subtitle
    add_textbox(slide, 0.57, 0.11, 9.05, 0.38, title, size_pt=20.5, color=C_NAVY_DEEP, bold=True)
    add_textbox(slide, 0.57, 0.49, 9.05, 0.27, subtitle, size_pt=10.0, color=C_TEXT_MUTED)

    # Right Phase Pill
    add_pill(
        slide,
        9.72,
        0.22,
        3.18,
        0.38,
        phase_label,
        bg_color=tint,
        text_color=accent,
        size_pt=10.5,
        bold=True,
        border_color=accent,
        radius=0.45,
    )

    # Bottom 5-Step Progress Footer
    add_rect(slide, 0.0, 7.06, SLIDE_W, 0.44, fill_color=C_WHITE)
    add_rect(slide, 0.0, 7.055, SLIDE_W, 0.012, fill_color=C_BORDER_LIGHT)

    add_textbox(
        slide,
        0.42,
        7.13,
        2.55,
        0.28,
        "BUPT-SipPhone · 计网实验验收",
        size_pt=9.5,
        color=C_TEXT_MUTED,
        bold=True,
    )

    # 5 official acceptance steps indicator pills
    step_x = 3.10
    step_w = 1.62
    step_gap = 0.10
    for idx, (num_str, short_name, _, p_col, p_tint) in enumerate(PHASES):
        is_active = (phase_idx == idx)
        is_done = (phase_idx is not None and idx < phase_idx)
        if is_active:
            bg, fg, bdr = p_col, C_WHITE, p_col
        elif is_done:
            bg, fg, bdr = p_tint, p_col, p_col
        else:
            bg, fg, bdr = C_SLATE_BG, C_TEXT_MUTED, C_BORDER_LIGHT
        label = f"{'✓ ' if is_done else ''}{num_str}. {short_name}"
        add_pill(
            slide,
            step_x + idx * (step_w + step_gap),
            7.12,
            step_w,
            0.29,
            label,
            bg_color=bg,
            text_color=fg,
            size_pt=8.8,
            bold=is_active or is_done,
            border_color=bdr,
            radius=0.45,
        )

    # Page Number
    add_textbox(
        slide,
        11.85,
        7.13,
        1.05,
        0.28,
        f"{slide_num:02d} / {TOTAL_SLIDES:02d}",
        size_pt=9.8,
        color=C_NAVY_DEEP,
        bold=True,
        align=PP_ALIGN.RIGHT,
    )


def add_accent_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body_lines: Sequence[Sequence[Tuple[str, float, RGBColor, bool]]],
    accent_color: RGBColor,
    title_size: float = 13.0,
    left_stripe: bool = True,
    bg_color: RGBColor = C_WHITE,
):
    """Elevated white card with colored left or top stripe and rich body text."""
    add_rect(slide, x, y, w, h, fill_color=bg_color, line_color=C_BORDER, line_pt=0.9, rounded=True, radius=0.05)
    if left_stripe:
        add_rect(slide, x + 0.02, y + 0.08, 0.075, h - 0.16, fill_color=accent_color, rounded=True, radius=0.4)
        tx = x + 0.18
        tw = w - 0.28
        ty = y + 0.08
    else:
        add_rect(slide, x + 0.06, y + 0.02, w - 0.12, 0.065, fill_color=accent_color, rounded=True, radius=0.4)
        tx = x + 0.14
        tw = w - 0.28
        ty = y + 0.12

    add_textbox(slide, tx, ty, tw, 0.30, title, size_pt=title_size, color=C_NAVY_DEEP, bold=True)
    add_rich_paragraphs(
        slide,
        tx,
        ty + 0.31,
        tw,
        h - (ty - y) - 0.37,
        body_lines,
        line_spacing=1.18,
        space_after_pt=3.5,
    )


# =============================================================================
# Pre-render All High-DPI Syntax-Highlighted Code Cards
# =============================================================================

def generate_all_code_cards() -> dict[str, Path]:
    cards: dict[str, Path] = {}

    # 1. Slide 7: client/config/config_site.h
    cards["config_site"] = render_code_card(
        "01_config_site_h",
        "client/config/config_site.h · 跨平台视频与 FFmpeg 9 兼容配置",
        "C / C++",
        """/* 1. 启用视频子系统与软件/虚拟测试源 */
#define PJMEDIA_HAS_VIDEO                   1
#define PJMEDIA_HAS_LIBYUV                  1
#define PJMEDIA_VIDEO_DEV_HAS_SDL           1
#define PJMEDIA_VIDEO_DEV_HAS_CBAR_SRC      1   // 无摄像头自动降级彩条源

/* 2. 主力视频编解码器：OpenH264 (H.264) + libvpx (VP8) */
#define PJMEDIA_HAS_OPENH264_CODEC          1
#define PJMEDIA_HAS_VPX_CODEC               1
#define PJMEDIA_HAS_VPX_CODEC_VP8           1

/* 3. FFmpeg 9.0.2 (libavcodec 63) 破坏性变更兼容修复：
 *    移除 AVCodec::pix_fmts 导致旧 ffmpeg_vid_codecs.c 编译失败，
 *    保留 libswscale 同时禁用旧包装器，统一走 OpenH264/VideoToolbox/VP8 */
#if defined(__APPLE__)
#   define PJMEDIA_HAS_FFMPEG               1
#else
#   define PJMEDIA_HAS_FFMPEG               0
#endif
#define PJMEDIA_HAS_FFMPEG_VID_CODEC        0

/* 4. 平台原生采集与硬解适配 (Win64 DirectShow / macOS AVFoundation) */
#if defined(_WIN32)
#   define PJMEDIA_VIDEO_DEV_HAS_DSHOW      1
#elif defined(__APPLE__)
#   define PJMEDIA_VIDEO_DEV_HAS_DARWIN     1
#   define PJMEDIA_HAS_VID_TOOLBOX_CODEC    1
#endif
#define PJSIP_MAX_PKT_LEN                   6000 // 支持多候选 ICE SDP""",
        lang="c",
        start_line=8,
        highlight_lines=[12, 15, 27, 31, 33, 36],
        target_w_in=6.15,
        target_h_in=4.70,
        font_size=21,
    )

    # 2. Slide 9: .github/workflows/build-windows.yml
    cards["win_ci"] = render_code_card(
        "02_build_windows_yml",
        ".github/workflows/build-windows.yml · Win64 MSVC 自动构建与自检",
        "YAML / PS1",
        """# 1. 环境：windows-latest + MSVC x64 + Qt 6.8.3 + vcpkg 多媒体库
- uses: ilammy/msvc-dev-cmd@v1           # arch: x64 (VS 2026 / MSVC 19.52)
- uses: jurplel/install-qt-action@v4     # version: 6.8.3 (win64_msvc2022_64)
- run: vcpkg install sdl2 openh264 libvpx opus --triplet x64-windows

# 2. 静态编译 PJSIP 2.18（禁用 OpenSSL 依赖，改用 Windows 原生 Schannel）
cmake -S $pjSrc -B $pjBuild -G Ninja -DBUILD_SHARED_LIBS=OFF `
  -DPJLIB_WITH_SSL=schannel -DSRTP_WITH_OPENSSL=OFF `
  -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_VIDEODEV_DSHOW=ON `
  -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON `
  -DPJMEDIA_WITH_OPUS_CODEC=ON

# 3. 编译客户端并打包绿色免安装目录 (Qt6 + vcpkg DLL + MSVC CRT)
cmake -S client -B client/build-win64 -G Ninja -DPJSIP_PREFIX="$pjInstall"
& "$env:QT_ROOT_DIR\\bin\\windeployqt.exe" --release BUPT-SipPhone.exe

# 4. 隔离 PATH（仅保留 System32）运行 --self-test 证明 0 外部依赖
$env:PATH = "$env:SystemRoot\\System32;$env:SystemRoot"
Start-Process BUPT-SipPhone.exe -ArgumentList "--self-test","--null-audio"
# -> ExitCode = 0 | 6 Video Devs (QtSink+Colorbar) | 13 Codecs (H264/VP8/Opus)""",
        lang="yaml",
        start_line=22,
        highlight_lines=[25, 29, 30, 35, 39, 40],
        target_w_in=6.42,
        target_h_in=4.35,
        font_size=21,
    )

    # 3. Slide 11: client/src/core/SipPacketSniffer.cpp
    cards["sniffer"] = render_code_card(
        "03_sip_packet_sniffer_cpp",
        "client/src/core/SipPacketSniffer.cpp · 底层只读信令拦截模块",
        "C++17",
        """// 1. 接收/发送回调：只读拷贝原始 SIP+SDP 报文，返回 PJ_FALSE 放行
pj_bool_t onRxRequest(pjsip_rx_data* rdata)  { handleRx(rdata); return PJ_FALSE; }
pj_bool_t onRxResponse(pjsip_rx_data* rdata) { handleRx(rdata); return PJ_FALSE; }
pj_status_t onTxRequest(pjsip_tx_data* tdata)  { handleTx(tdata); return PJ_SUCCESS; }
pj_status_t onTxResponse(pjsip_tx_data* tdata) { handleTx(tdata); return PJ_SUCCESS; }

// 2. 定义 PJSIP 协议栈模块，优先级设为传输层最高 (TRANSPORT_LAYER - 1)
pjsip_module mod_bupt_sniffer = {
    nullptr, nullptr,
    { const_cast<char*>("mod-bupt-sniffer"), 16 },
    -1,
    PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1,  // 抢占所有事务/对话层之前
    nullptr, nullptr, nullptr, nullptr,      // load/start/stop/unload
    &onRxRequest, &onRxResponse,
    &onTxRequest, &onTxResponse, nullptr
};

// 3. 动态挂载至 PJSUA 底层 Endpoint，并通过 Qt::QueuedConnection 跨线程推送
bool SipPacketSniffer::registerModule(PacketCallback callback) {
    pjsip_endpoint* endpt = pjsua_get_pjsip_endpt();
    { std::lock_guard<std::mutex> lock(g_snifferMutex); g_packetCallback = callback; }
    return pjsip_endpt_register_module(endpt, &mod_bupt_sniffer) == PJ_SUCCESS;
}""",
        lang="cpp",
        start_line=193,
        highlight_lines=[194, 204, 206, 207, 214],
        target_w_in=6.05,
        target_h_in=4.18,
        font_size=21,
    )

    # 4. Slide 12: client/src/core/VideoFrameSink.cpp
    cards["video_sink"] = render_code_card(
        "04_video_frame_sink_cpp",
        "client/src/core/VideoFrameSink.cpp · 视频会议桥挂载与 BT.601 转换",
        "C++17",
        """// 1. 注册无头 QtSink Renderer 驱动，彻底屏蔽外部 SDL 弹窗与主线程冲突
pjmedia_vid_register_factory(&createQtNullFactory, nullptr);

// 2. 挂载自定义 pjmedia_port 至 PJSIP 2.18 视频会议桥 (dec_slot / preview_slot)
pjmedia_port_info_init2(&state->port.info, &pjName,
                        PJMEDIA_SIG_CLASS_PORT_VID('Q', 'T'),
                        PJMEDIA_DIR_RENDER, &sinkFmt);
state->port.put_frame  = &VideoFrameSink::onPutFrame;
state->port.on_destroy = &VideoFrameSink::onPortDestroy;

// PJSIP 2.18 会议桥强制要求组锁实现异步引用计数，防析构野指针崩溃
pjmedia_port_init_grp_lock(&state->port, state->pool, nullptr);
pjsua_vid_conf_add_port(state->pool, &state->port, nullptr, &state->sinkSlot);
pjsua_vid_conf_connect(srcSlot, state->sinkSlot, nullptr);

// 3. 实时回调：I420 / NV12 / RGB -> BT.601 QImage::Format_RGB32 -> Qt 信号
pj_status_t VideoFrameSink::onPutFrame(pjmedia_port* port, pjmedia_frame* frame) {
    if (nowMs - state->lastEmitMs < 20) return PJ_SUCCESS; // 节流上限 ~50fps
    QImage img = convertFrameToQImage(port->info.fmt, frame);
    if (!img.isNull() && cb) cb(img);   // 经 QueuedConnection 无闪烁渲染主画面/PiP
    return PJ_SUCCESS;
}""",
        lang="cpp",
        start_line=320,
        highlight_lines=[321, 331, 332, 333, 338, 339],
        target_w_in=6.05,
        target_h_in=4.18,
        font_size=21,
    )

    # 5. Slide 13 Left: client/src/core/MediaStatsCollector.cpp
    cards["qos_collector"] = render_code_card(
        "05_media_stats_cpp",
        "client/src/core/MediaStatsCollector.cpp · RTCP & ICE 指标提取",
        "C++17",
        """// 每 500ms 轮询活跃呼叫的音频/视频流 RTCP 统计与传输层 ICE 状态
pjsua_stream_stat stat;
if (pjsua_call_get_stream_stat(callId, med.index, &stat) == PJ_SUCCESS) {
    snap.txPackets += stat.rtcp.tx.pkt;
    snap.rxPackets += stat.rtcp.rx.pkt;
    snap.rxLost    += stat.rtcp.rx.loss;
    snap.rttMs      = stat.rtcp.rtt.last / 1000.0;        // us -> ms
    snap.jitterMs   = stat.rtcp.rx.jitter.last / 1000.0;  // RFC 3550 抖动
}
// 增量字节数计算瞬时码率 (kbps)
snap.videoRxKbps = (curVideoRxBytes - prevBytes) * 8.0 / (dtSec * 1000.0);

// 查询 PJNATH ICE 实际胜出的候选对 (host / srflx / relay)
pjmedia_transport_info tpInfo;
pjsua_call_get_med_transport_info(callId, medIdx, &tpInfo);
const auto* ice = reinterpret_cast<const pjmedia_ice_transport_info*>(buf);
const char* ltype = pj_ice_get_cand_type_name(ice->comp[0].lcand_type);
const char* rtype = pj_ice_get_cand_type_name(ice->comp[0].rcand_type);""",
        lang="cpp",
        start_line=97,
        highlight_lines=[99, 103, 104, 107, 111, 113],
        target_w_in=6.12,
        target_h_in=3.30,
        font_size=20,
    )

    # 6. Slide 13 Right: server/sip_server/bupt_sip_server.py
    cards["sip_server"] = render_code_card(
        "06_bupt_sip_server_py",
        "server/sip_server/bupt_sip_server.py · MD5 鉴权/代理/IVR 12345",
        "Python 3",
        """# 1. RFC 3261 Digest MD5 401 挑战鉴权 + RFC 3581 rport/received 对称路由
def _issue_auth_challenge(self, req, src_addr):
    nonce = secrets.token_hex(16)
    self.nonces[nonce] = time.monotonic()
    hdr = f'Digest realm="{self.config.realm}", nonce="{nonce}", algorithm=MD5'
    resp = build_response(req, 401, "Unauthorized",
                          extra_headers=[("WWW-Authenticate", hdr)])
    self.send_response_via_stack(resp, src_addr)  # 沿 received:rport 原路返回

# 2. INVITE 路由：内置 IVR 12345 (UAS PCMU 欢迎音/回环) vs 状态代理转发
def _handle_invite(self, req, src_addr):
    target_user = parse_sip_uri(req.request_uri).user.lower()
    if not to_tag and target_user == "12345":
        return self._start_ivr_call(req, src_addr)       # 内置语音测试台
    binding = self._lookup_registration(target_user)     # 查找 NAT 绑定表
    self.send_response_via_stack(build_response(req, 100, "Trying"), src_addr)
    self._proxy_request_to_target(req, src_addr, binding.contact_uri,
                                  add_record_route=True) # 注入 Record-Route;lr""",
        lang="python",
        start_line=1658,
        highlight_lines=[1662, 1665, 1670, 1671, 1674, 1675],
        target_w_in=6.12,
        target_h_in=3.30,
        font_size=20,
    )

    # 7. Slide 15: client/src/core/SipEngine.cpp (NAT / ICE / STUN / TURN)
    cards["nat_code"] = render_code_card(
        "07_sip_engine_nat_cpp",
        "client/src/core/SipEngine.cpp · 双层 NAT 穿透与 STUN 探测实现",
        "C++17",
        """// 1. 第一层：SIP 信令层 NAT 穿透 (RFC 3581 rport + Contact 重写 + 保活)
accCfg.allow_contact_rewrite  = cfg.allowContactRewrite ? PJ_TRUE : PJ_FALSE;
accCfg.contact_rewrite_method = PJSUA_CONTACT_REWRITE_ALWAYS_UPDATE;
accCfg.allow_via_rewrite      = cfg.enableRport ? PJ_TRUE : PJ_FALSE;
accCfg.ka_interval            = cfg.keepAliveSec;        // 15s UDP CRLF 保活
accCfg.ka_data                = pj_str("\\r\\n");

// 2. 第二层：RTP 媒体层穿透 — PJNATH ICE (RFC 8445) + STUN (RFC 5389)
uaCfg.stun_srv_cnt            = 1;
uaCfg.stun_srv[0]             = pj_str(stunUtf8.data()); // 127.0.0.1:3478
accCfg.ice_cfg_use            = PJSUA_ICE_CONFIG_USE_CUSTOM;
accCfg.ice_cfg.enable_ice     = cfg.enableIce ? PJ_TRUE : PJ_FALSE;

// 3. 对称型 NAT 兜底：coturn TURN 中继 (RFC 5766 ALLOCATE + 长期静态凭据)
accCfg.turn_cfg_use           = PJSUA_TURN_CONFIG_USE_CUSTOM;
accCfg.turn_cfg.enable_turn   = cfg.enableTurn ? PJ_TRUE : PJ_FALSE;
accCfg.turn_cfg.turn_server   = pj_str(turnSrvUtf8.data());
accCfg.turn_cfg.turn_conn_type = PJ_TURN_TP_UDP;
accCfg.turn_cfg.turn_auth_cred.type = PJ_STUN_AUTH_CRED_STATIC;

// 4. 一键 NAT 类型探测：RFC 5389 Binding 反射 + PJSIP RFC 3489 异步分类
queryStunMappedAddress(stunSpec, &mappedAddr, &stunDetail);
pjsua_detect_nat_type();""",
        lang="cpp",
        start_line=970,
        highlight_lines=[971, 973, 978, 981, 985, 991, 992],
        target_w_in=5.92,
        target_h_in=4.18,
        font_size=20,
    )

    # 8. Slide 17: Real captured SIP/SDP transcript
    cards["sip_sdp_wire"] = render_code_card(
        "08_real_sip_sdp_wire",
        "实测抓包核心报文节选 · 01_register (Frame #2) & 02_p2p_av (Frame #1)",
        "SIP / SDP",
        """# [场景1 Frame #2] 401 鉴权挑战 + RFC 3581 rport/received 注入 (1.76 ms · 均值 1.28 ms)
SIP/2.0 401 Unauthorized
Via: SIP/2.0/UDP 127.0.0.1:5062;rport=5062;branch=z9hG4bKPj6ECE0CD3...;received=127.0.0.1
WWW-Authenticate: Digest realm="bupt-voip", nonce="a41848ea0fdd3361e23cc903f70bd39f", algorithm=MD5
# [场景2 Frame #1] P2P 音视频 INVITE SDP Offer (音频 Speex/Opus + 视频 H.264)
INVITE sip:3002@127.0.0.1:5064 SIP/2.0   |   User-Agent: BUPT-SipPhone/2.0 (PJSIP 2.18)
m=audio 4000 RTP/AVP 96 97 98 99 3 0 8 9 100 120 121 122 123   // a=rtpmap:96 speex/16000
m=video 4002 RTP/AVP 97 102                                    // a=rtpmap:97 H264/90000 · a=sendrecv""",
        lang="sip",
        start_line=1,
        highlight_lines=[2, 3, 4, 7, 8],
        target_w_in=7.62,
        target_h_in=2.16,
        font_size=18,
    )

    return cards


# =============================================================================
# Slide Builders (Slides 1 - 20)
# =============================================================================

def build_slide_01_cover(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_NAVY_DEEP)

    # Geometric tech accents (clean minimal, zero clutter)
    add_rect(slide, 0.0, 0.0, SLIDE_W, 0.08, fill_color=C_BLUE_LIGHT)
    add_rect(slide, 9.6, -0.4, 4.4, 8.3, fill_color=RGBColor(0x0E, 0x26, 0x47))
    add_rect(slide, 0.0, 7.12, SLIDE_W, 0.38, fill_color=RGBColor(0x07, 0x15, 0x29))

    # Top school/course pill
    add_pill(
        slide,
        0.58,
        0.52,
        5.55,
        0.40,
        "北京邮电大学计算机学院 · 《计算机网络实验》验收汇报",
        bg_color=C_NAVY_MID,
        text_color=C_BLUE_LIGHT,
        size_pt=11.5,
        bold=True,
        border_color=C_BLUE_BRIGHT,
        radius=0.45,
    )

    # Hero Title
    add_textbox(
        slide,
        0.58,
        1.15,
        6.35,
        1.55,
        "基于 PJSIP 的跨平台\n音视频 SIP 通信系统",
        size_pt=35.0,
        color=C_WHITE,
        bold=True,
        line_spacing=1.18,
    )

    # Product subtitle (clean single line above highlight chips)
    add_textbox(
        slide,
        0.58,
        2.82,
        6.38,
        0.42,
        "BUPT-SipPhone  ·  PJSIP 2.18 + Qt 6 + ICE / STUN / TURN",
        size_pt=14.6,
        color=C_BLUE_LIGHT,
        bold=True,
    )

    # 4 tech highlight badges (2x2)
    chips = [
        ("双向 H.264/VP8 实时视频 + PiP", C_BLUE_BUPT),
        ("RFC 3581 + ICE / TURN 双层穿透", C_EMERALD),
        ("1,917 帧真机 Wireshark 抓包验证", C_AMBER),
        ("macOS ARM64 + Win64 双平台交付", C_PURPLE),
    ]
    for i, (txt, col) in enumerate(chips):
        r, c = divmod(i, 2)
        add_pill(
            slide,
            0.58 + c * 3.12,
            3.42 + r * 0.50,
            2.98,
            0.38,
            txt,
            bg_color=C_NAVY_MID,
            text_color=C_WHITE,
            size_pt=10.2,
            bold=True,
            border_color=col,
            radius=0.35,
        )

    # Presenter info card
    add_rect(
        slide,
        0.58,
        4.70,
        6.18,
        1.92,
        fill_color=C_NAVY_CARD,
        line_color=RGBColor(0x28, 0x4B, 0x7A),
        line_pt=1.0,
        rounded=True,
        radius=0.06,
    )
    add_rect(slide, 0.58, 4.78, 0.08, 1.76, fill_color=C_BLUE_LIGHT, rounded=True, radius=0.4)
    add_rich_paragraphs(
        slide,
        0.82,
        4.86,
        5.80,
        1.65,
        [
            [("汇报成员：", 12.5, C_BLUE_LIGHT, True), ("[成员1姓名 / 学号]  ·  [成员2姓名 / 学号]", 12.5, C_WHITE, True)],
            [("所属班级：", 12.5, C_BLUE_LIGHT, True), ("[班级]    |    ", 12.5, C_WHITE, False),
             ("指导教师：", 12.5, C_BLUE_LIGHT, True), ("张海旸", 12.5, C_WHITE, True)],
            [("验收覆盖：", 12.0, C_TEXT_LIGHT, True), ("全功能实机展示 · 环境协作 · 架构代码 · 内网穿透 · 抓包拆解", 11.2, C_TEXT_LIGHT, False)],
            [("汇报时间：", 12.0, C_TEXT_LIGHT, True), ("2026 年 12 月    |    目标等级：A 档 (90–100 分)", 11.2, C_AMBER_LIGHT, True)],
        ],
        line_spacing=1.22,
        space_after_pt=6.0,
    )

    # Right-side framed real live video call preview
    add_rect(
        slide,
        7.05,
        1.05,
        5.82,
        4.32,
        fill_color=RGBColor(0x09, 0x16, 0x2B),
        line_color=C_BLUE_BRIGHT,
        line_pt=1.5,
        rounded=True,
        radius=0.04,
    )
    add_image_fit(
        slide,
        SHOTS_DIR / "03_proxy_av_call.png",
        7.17,
        1.18,
        5.58,
        3.48,
        valign="top",
    )
    add_textbox(
        slide,
        7.20,
        4.70,
        5.52,
        0.58,
        "实机运行截图 · 代理模式 H.264 640×480@30fps 双向视频通话\n内置远端主舞台 + 本地画中画 PiP + HUD 质量浮层 + WAV 实时录音",
        size_pt=10.2,
        color=C_TEXT_LIGHT,
        align=PP_ALIGN.CENTER,
        line_spacing=1.22,
    )

    # Bottom right quick stats strip
    mini_stats = [
        ("PJSIP 2.18", "C++17 + Qt 6"),
        ("21 / 21", "抓包断言全通"),
        ("0.00%", "实测 RTP 丢包"),
    ]
    for idx, (val, lbl) in enumerate(mini_stats):
        bx = 7.05 + idx * 1.98
        add_rect(
            slide,
            bx,
            5.58,
            1.86,
            1.04,
            fill_color=C_NAVY_CARD,
            line_color=RGBColor(0x28, 0x4B, 0x7A),
            line_pt=1.0,
            rounded=True,
            radius=0.08,
        )
        add_textbox(slide, bx, 5.68, 1.86, 0.44, val, size_pt=18.0, color=C_BLUE_LIGHT, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(slide, bx, 6.18, 1.86, 0.34, lbl, size_pt=10.2, color=C_TEXT_LIGHT, align=PP_ALIGN.CENTER)

    add_textbox(
        slide,
        0.58,
        7.17,
        12.20,
        0.26,
        "Beijing University of Posts and Telecommunications · School of Computer Science · VoIP / SIP Lab Defense",
        size_pt=9.2,
        color=C_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )


def build_slide_02_roadmap(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "汇报目录与课程《验收流程》全链路对标",
        "严格遵循验收五大步骤，有机融合 实机截图 · 架构原理图 · 核心源码 · 真机 Wireshark 抓包",
        phase_idx=None,
        slide_num=2,
    )

    # Top banner
    add_rect(slide, 0.42, 0.98, 12.49, 0.56, fill_color=C_BLUE_TINT, line_color=C_BLUE_BRIGHT, line_pt=0.9, rounded=True, radius=0.12)
    add_rich_paragraphs(
        slide,
        0.60,
        1.07,
        12.15,
        0.40,
        [[
            ("验收对齐原则：", 12.0, C_BLUE_BUPT, True),
            ("完整覆盖 ", 11.5, C_TEXT_DARK, False),
            ("① 双人全功能演示", 11.5, C_BLUE_BUPT, True),
            (" → ", 11.5, C_TEXT_MUTED, False),
            ("② 环境与协作", 11.5, C_PURPLE, True),
            (" → ", 11.5, C_TEXT_MUTED, False),
            ("③ 架构与核心技术", 11.5, C_CYAN, True),
            (" → ", 11.5, C_TEXT_MUTED, False),
            ("④ 内网穿透技术", 11.5, C_EMERALD, True),
            (" → ", 11.5, C_TEXT_MUTED, False),
            ("⑤ 网络消息收发抓包", 11.5, C_AMBER, True),
        ]],
        valign=MSO_ANCHOR.MIDDLE,
    )

    # 5 horizontal step cards (concise 1-line bullets -> balanced rhythm across all 5 cards)
    cards_data = [
        ("01", "现场全功能展示", "Slides 03–06", C_BLUE_BUPT, C_BLUE_TINT,
         ["• 注册 / P2P / 代理 / IVR",
          "• H.264 双向视频与 PiP",
          "• 深浅双主题 Qt 6 GUI",
          "• IM / DTMF / QoS / 录音",
          "• 双人 6 步现场验收脚本"]),
        ("02", "开发环境与协作", "Slides 07–09", C_PURPLE, C_PURPLE_TINT,
         ["• PJSIP 2.18 + Qt 6 选型",
          "• FFmpeg 9.0.2 兼容攻坚",
          "• 两人 GitFlow 职责分工",
          "• 6 次规范提交与接口契约",
          "• Win64 MSVC CI 首过交付"]),
        ("03", "系统架构与技术", "Slides 10–13", C_CYAN, C_CYAN_TINT,
         ["• 四层架构与通信拓扑图",
          "• mod_bupt_sniffer 拦截",
          "• QtSink 会议桥无弹窗渲染",
          "• 500ms RTCP/ICE 采集",
          "• asyncio RFC 3261 服务端"]),
        ("04", "内网穿透技术", "Slides 14–15", C_EMERALD, C_EMERALD_TINT,
         ["• RFC 3489 四类 NAT 剖析",
          "• 信令 rport + Contact 重写",
          "• 媒体 PJNATH ICE 打洞",
          "• 对称 NAT 兜底 TURN",
          "• 172 帧 STUN/TURN 实测"]),
        ("05", "网络消息收发", "Slides 16–19", C_AMBER, C_AMBER_TINT,
         ["• 4 阶段 SIP/SDP 时序全景",
          "• Digest MD5 401 实包拆解",
          "• P2P / 代理 / Hold / IM",
          "• 内置 IVR 12345 语音回环",
          "• 1,917 帧 RTP 质量评估"]),
    ]

    cw = 2.35
    gap = 0.185
    y_top = 1.72
    ch = 3.55
    for i, (num, heading, pages, col, tint, bullets) in enumerate(cards_data):
        cx = 0.42 + i * (cw + gap)
        add_rect(slide, cx, y_top, cw, ch, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.05)
        add_rect(slide, cx, y_top, cw, 0.10, fill_color=col)
        add_pill(slide, cx + 0.14, y_top + 0.22, 0.56, 0.34, num, bg_color=col, text_color=C_WHITE, size_pt=12.0, bold=True, radius=0.35)
        add_pill(slide, cx + 0.80, y_top + 0.24, 1.40, 0.30, pages, bg_color=tint, text_color=col, size_pt=9.5, bold=True, radius=0.4)
        add_textbox(slide, cx + 0.14, y_top + 0.66, cw - 0.28, 0.36, heading, size_pt=14.0, color=C_NAVY_DEEP, bold=True)
        add_rect(slide, cx + 0.14, y_top + 1.06, cw - 0.28, 0.015, fill_color=C_BORDER_LIGHT)
        add_textbox(
            slide,
            cx + 0.12,
            y_top + 1.18,
            cw - 0.24,
            2.22,
            "\n".join(bullets),
            size_pt=10.2,
            color=C_TEXT_BODY,
            line_spacing=1.52,
        )

    # Bottom A-Grade Rubric Completion Strip
    add_rect(slide, 0.42, 5.45, 12.49, 1.44, fill_color=C_NAVY_DEEP, rounded=True, radius=0.06)
    add_textbox(
        slide,
        0.62,
        5.55,
        12.10,
        0.30,
        "A 档（90–100 分）评分标准达成度总览 · 全部实机与自动化验证通过",
        size_pt=12.5,
        color=C_AMBER_LIGHT,
        bold=True,
    )
    kpis = [
        ("基础 + A 档全达标", "注册 / P2P / 代理 / IVR\n双向视频 + 深浅双主题 GUI", C_BLUE_LIGHT),
        ("6 大高分工程扩展", "实时信令窗 / QoS 双曲线\nNAT 探测 / IM / DTMF / 录音", RGBColor(0xA7, 0x8B, 0xFA)),
        ("21 / 21 抓包断言 PASS", "4 场景 1,917 帧真实 .pcapng\n全场景 0.00% 丢包 · 全通过", RGBColor(0x34, 0xD3, 0x99)),
        ("双平台 0 警告交付", "macOS ARM64 (0 警告编译)\nWin64 CI 73MB 免安装便携版", C_AMBER_LIGHT),
    ]
    kw = 2.95
    kgap = 0.14
    for idx, (t, desc, col) in enumerate(kpis):
        kx = 0.60 + idx * (kw + kgap)
        add_rect(slide, kx, 5.93, kw, 0.84, fill_color=C_NAVY_MID, line_color=col, line_pt=0.9, rounded=True, radius=0.08)
        add_textbox(slide, kx + 0.12, 5.99, kw - 0.24, 0.28, f"✓  {t}", size_pt=11.5, color=col, bold=True)
        add_textbox(slide, kx + 0.12, 6.29, kw - 0.24, 0.44, desc, size_pt=9.4, color=C_TEXT_LIGHT, line_spacing=1.18)


def build_slide_03_features_overview(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "系统功能全景与 A 档评分标准对标",
        "完整覆盖基础语音/代理/P2P 通信、A 档双向实时视频与 Qt 6 双主题 GUI，并叠加六大工程扩展",
        phase_idx=0,
        slide_num=3,
    )

    # Left: 3 structured tier cards
    add_accent_card(
        slide,
        0.42,
        0.96,
        6.02,
        1.82,
        "一、基础通信能力（RFC 3261 / 3550 必选全覆盖）",
        [
            [("• 鉴权注册：", 11.2, C_NAVY_DEEP, True), ("Digest MD5 质询鉴权 (401→200) + OPTIONS 心跳保活", 11.0, C_TEXT_BODY, False)],
            [("• 三模一键切换：", 11.2, C_NAVY_DEEP, True), ("本地呼叫中心 (127.0.0.1:5060) / 无代理 P2P 直连 / 北邮校内 Freeiris2 (10.105.240.15)", 11.0, C_TEXT_BODY, False)],
            [("• 语音测试台：", 11.2, C_NAVY_DEEP, True), ("内置 IVR 12345 (PCMU 440/880Hz 欢迎音 + 实时回环)", 11.0, C_TEXT_BODY, False)],
        ],
        accent_color=C_BLUE_BUPT,
    )

    add_accent_card(
        slide,
        0.42,
        2.92,
        6.02,
        1.82,
        "二、A 档进阶亮点（双向实时视频与现代双主题 GUI）",
        [
            [("• 双向高清视频：", 11.2, C_NAVY_DEEP, True), ("H.264 (OpenH264/VideoToolbox) + VP8，640×480 @ 30fps", 11.0, C_TEXT_BODY, False)],
            [("• 无弹窗嵌入式 PiP：", 11.2, C_NAVY_DEEP, True), ("Qt 6 主舞台渲染远端画面 + 右下角可折叠本地预览，支持摄像头/Colorbar 热切换", 11.0, C_TEXT_BODY, False)],
            [("• 深浅双主题切换：", 11.2, C_NAVY_DEEP, True), ("暗夜深蓝 / 清爽浅色 QSS 一键切换，含通讯录与通话记录持久化", 11.0, C_TEXT_BODY, False)],
        ],
        accent_color=C_PURPLE,
    )

    add_accent_card(
        slide,
        0.42,
        4.88,
        6.02,
        2.02,
        "三、六大特色工程扩展（超越基础实验要求）",
        [
            [("① 内置 SIP/SDP 信令抓包器：", 11.0, C_EMERALD, True), ("无需外挂工具即可实时过滤、高亮原始报文", 10.8, C_TEXT_BODY, False)],
            [("② 500ms 实时 QoS 仪表盘：", 11.0, C_EMERALD, True), ("动态绘出 RTT / Jitter / 丢包率与音视频码率曲线", 10.8, C_TEXT_BODY, False)],
            [("③ STUN 一键 NAT 诊断：", 11.0, C_EMERALD, True), ("自动识别公网反射地址并给出 ICE/TURN 策略建议", 10.8, C_TEXT_BODY, False)],
            [("④ IM / DTMF / Hold / WAV：", 11.0, C_EMERALD, True), ("RFC 3428 中文聊天、RFC 2833 按键音、re-INVITE 保持、双向混音 WAV 录音", 10.8, C_TEXT_BODY, False)],
        ],
        accent_color=C_EMERALD,
    )

    # Right: Stacked Dark & Light theme real screenshots
    # Top screenshot: Dark theme registered
    add_rect(slide, 6.62, 0.96, 6.29, 2.90, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, SHOTS_DIR / "01_main_registered.png", 6.72, 1.04, 6.09, 2.48, valign="top")
    add_pill(slide, 6.76, 3.55, 1.65, 0.25, "深色主题 · 待机已注册", bg_color=C_NAVY_DEEP, text_color=C_BLUE_LIGHT, size_pt=8.8)
    add_textbox(slide, 8.50, 3.55, 4.30, 0.26, "顶部绿标 3001@127.0.0.1 + 通讯录 + 本地 PiP + 拨号盘", size_pt=9.2, color=C_TEXT_MUTED)

    # Bottom screenshot: Light theme active video + IM
    add_rect(slide, 6.62, 4.00, 6.29, 2.90, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, SHOTS_DIR / "08_light_theme.png", 6.72, 4.08, 6.09, 2.48, valign="top")
    add_pill(slide, 6.76, 6.59, 1.65, 0.25, "浅色主题 · 视频 + IM", bg_color=C_BLUE_TINT, text_color=C_BLUE_BUPT, size_pt=8.8, border_color=C_BLUE_BRIGHT)
    add_textbox(slide, 8.50, 6.59, 4.30, 0.26, "一键切换浅色 QSS · 同步显示双向 H.264 视频与中文 IM 气泡", size_pt=9.2, color=C_TEXT_MUTED)


def build_slide_04_av_demo(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "核心语音与双向视频通话实机演示（P2P 直连 & 代理模式）",
        "H.264 640×480@30fps 远端主画面 + 本地画中画 PiP + 实时音频电平表 + 双向混音 WAV 录音",
        phase_idx=0,
        slide_num=4,
    )

    # Top row: Two large framed real screenshots side-by-side
    # Left: P2P video call
    add_rect(slide, 0.42, 0.96, 6.14, 4.02, fill_color=C_WHITE, line_color=C_BLUE_BRIGHT, line_pt=1.1, rounded=True, radius=0.04)
    add_pill(slide, 0.56, 1.06, 5.86, 0.30, "场景 A · 无代理 P2P 直连音视频通话（sip:3002@127.0.0.1:15064）", bg_color=C_BLUE_TINT, text_color=C_BLUE_BUPT, size_pt=10.0)
    add_image_fit(slide, SHOTS_DIR / "02_p2p_video_call.png", 0.54, 1.42, 5.90, 3.48)

    # Right: Proxy A/V call with REC WAV
    add_rect(slide, 6.77, 0.96, 6.14, 4.02, fill_color=C_WHITE, line_color=C_EMERALD, line_pt=1.1, rounded=True, radius=0.04)
    add_pill(slide, 6.91, 1.06, 5.86, 0.30, "场景 B · 代理分机双向视频 + WAV 录音（3001 <-> 3002）", bg_color=C_EMERALD_TINT, text_color=C_EMERALD, size_pt=10.0)
    add_image_fit(slide, SHOTS_DIR / "03_proxy_av_call.png", 6.89, 1.42, 5.90, 3.48)

    # Bottom row: 4 crisp capability callout cards
    callouts = [
        ("双向 H.264 / VP8 视频", C_BLUE_BUPT,
         "实时解码 640×480 @ 30fps，\n左上角 HUD 浮层直出编解码、\n分辨率、帧率与 RTT (0.2ms)。"),
        ("高保真音频与电平监控", C_CYAN,
         "支持 Opus 48kHz / Speex / G.722\n/ PCMU；底部配备麦克风 TX 与\n扬声器 RX 独立增益与实时 VU 表。"),
        ("Hold 保持与媒体热切换", C_PURPLE,
         "通话中一键触发 re-INVITE 保持\n(a=sendonly) 与恢复；支持静音、\n视频开关及摄像头/彩条热切换。"),
        ("双向混音 WAV 实时录音", C_ROSE,
         "挂载 PJSUA 音频会议桥混音录制，\n右上角亮起 REC WAV 呼吸灯；实测\n落盘 449,964 B (439 KB) 可播文件。"),
    ]
    cw = 2.98
    cgap = 0.19
    for idx, (title, col, desc) in enumerate(callouts):
        cx = 0.42 + idx * (cw + cgap)
        add_rect(slide, cx, 5.14, cw, 1.76, fill_color=C_WHITE, line_color=C_BORDER, line_pt=0.9, rounded=True, radius=0.06)
        add_rect(slide, cx + 0.08, 5.16, cw - 0.16, 0.065, fill_color=col, rounded=True, radius=0.4)
        add_textbox(slide, cx + 0.14, 5.29, cw - 0.28, 0.30, title, size_pt=12.2, color=C_NAVY_DEEP, bold=True)
        add_textbox(slide, cx + 0.14, 5.63, cw - 0.28, 1.18, desc, size_pt=10.3, color=C_TEXT_BODY, line_spacing=1.28)


def build_slide_05_extra_features(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "特色扩展功能展示（QoS 仪表盘 / 信令监视器 / IM / NAT 诊断）",
        "全部扩展模块原生集成于 Qt 6 主界面与设置对话框，开箱即用、实机验证零异常",
        phase_idx=0,
        slide_num=5,
    )

    # 2x2 grid of crisp cards (screenshot on left, clean badge + description on right)
    items = [
        ("04_qos_dashboard.png", "① 实时 QoS 监控", "实时 QoS 质量监控仪表盘", C_BLUE_BUPT, C_BLUE_TINT,
         "500ms 刷新 RTT (0.2ms) / 抖动 (0.3ms) / 0.00% 丢包与音视频 TX/RX 码率双曲线，实时展示编解码与 ICE 通道。"),
        ("05_sip_inspector.png", "② SIP 信令抓包", "内置 Wireshark 级信令监视器", C_PURPLE, C_PURPLE_TINT,
         "基于底层 mod_bupt_sniffer 无侵入捕获收发报文，支持关键词检索、“仅含 SDP”过滤、原始高亮与日志导出。"),
        ("06_im_chat.png", "③ IM 消息 & DTMF", "RFC 3428 IM 与 RFC 2833 DTMF", C_CYAN, C_CYAN_TINT,
         "通话中双向收发 UTF-8 中文 SIP MESSAGE 气泡聊天并持久化；拨号盘在通话态自动切换为 RFC 2833 按键音。"),
        ("07_settings_nat_probe.png", "④ STUN / NAT 诊断", "内网穿透配置与一键 NAT 探测", C_EMERALD, C_EMERALD_TINT,
         "可视化配置 ICE / STUN / TURN (3478)、RFC 3581 rport 与 Contact 重写；一键反射地址 127.0.0.1:64762。"),
    ]

    cell_w = 6.14
    cell_h = 2.90
    gap_x = 0.21
    gap_y = 0.16

    for idx, (fname, pill_txt, title, col, tint, desc) in enumerate(items):
        r, c = divmod(idx, 2)
        cx = 0.42 + c * (cell_w + gap_x)
        cy = 0.96 + r * (cell_h + gap_y)

        add_rect(slide, cx, cy, cell_w, cell_h, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
        add_rect(slide, cx + 0.02, cy + 0.08, 0.07, cell_h - 0.16, fill_color=col, rounded=True, radius=0.4)

        img_box_w = 3.66
        add_image_fit(
            slide,
            SHOTS_DIR / fname,
            cx + 0.16,
            cy + 0.10,
            img_box_w,
            cell_h - 0.20,
            frame_border=C_BORDER_LIGHT,
            frame_pad=0.03,
        )

        tx = cx + 0.16 + img_box_w + 0.14
        tw = cell_w - (tx - cx) - 0.14
        add_pill(slide, tx, cy + 0.16, tw, 0.34, pill_txt, bg_color=tint, text_color=col, size_pt=9.6, border_color=col)
        add_textbox(slide, tx, cy + 0.58, tw, 0.50, title, size_pt=11.4, color=C_NAVY_DEEP, bold=True, line_spacing=1.16)
        add_textbox(slide, tx, cy + 1.12, tw, 1.62, desc, size_pt=9.6, color=C_TEXT_BODY, line_spacing=1.30)


def build_slide_06_live_demo_script(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "现场双人验收演示脚本与操作清单",
        "对应验收环节一“现场两位同学展示系统的所有功能”，3 分钟流畅走完 6 大演示环节",
        phase_idx=0,
        slide_num=6,
    )

    # Top role assignment bar
    roles = [
        ("服务端后台", "server/start_testbed.sh  →  SIP Registrar/Proxy (UDP 5060) + IVR 12345 + coturn STUN/TURN (3478)", C_NAVY_DEEP, C_BLUE_LIGHT),
        ("同学 A · 主叫端", "分机 3001 (UDP 5062) · 发起视频/Hold/录音/NAT 探测", C_BLUE_BUPT, C_WHITE),
        ("同学 B · 被叫端", "分机 3002 (UDP 5064) · 应答/IM/主题切换/P2P 接听", C_EMERALD, C_WHITE),
    ]
    add_rect(slide, 0.42, 0.96, 6.25, 0.58, fill_color=roles[0][2], rounded=True, radius=0.10)
    add_rich_paragraphs(
        slide, 0.56, 1.03, 6.00, 0.44,
        [[("服务端后台：", 10.5, roles[0][3], True), (roles[0][1], 9.8, C_WHITE, False)]],
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_pill(slide, 6.80, 0.98, 2.98, 0.54, f"同学 A：分机 3001 (UDP 5062)", bg_color=C_BLUE_BUPT, text_color=C_WHITE, size_pt=10.8, radius=0.18)
    add_pill(slide, 9.91, 0.98, 3.00, 0.54, f"同学 B：分机 3002 (UDP 5064)", bg_color=C_EMERALD, text_color=C_WHITE, size_pt=10.8, radius=0.18)

    # 3x2 Step cards
    steps = [
        ("STEP 1", "双端注册与鉴权验证", "约 20s", C_BLUE_BUPT,
         "• 双端选择“本地 SIP 呼叫中心”预设点击切换\n"
         "• 观察顶部胶囊变为绿色【已注册 3001 / 3002】\n"
         "• 切至“SIP 信令抓包”现场查看 REGISTER → 401 Digest MD5 → 200 OK + OPTIONS 保活"),
        ("STEP 2", "代理双向音视频 + 录音", "约 40s", C_PURPLE,
         "• 同学 A 点击快捷芯片“分机 3002”→【视频呼叫】\n"
         "• 同学 B 点击顶部来电横幅【视频接听】\n"
         "• 展示远端 H.264 640×480@30fps + 右下本地 PiP、HUD、VU 电平表，点击【录音 WAV】亮红灯"),
        ("STEP 3", "Hold / DTMF / IM 交互", "约 35s", C_CYAN,
         "• 同学 A 点击【保持 Hold】触发 re-INVITE (a=sendonly)，再次点击恢复双向视频\n"
         "• 拨号盘按 123# 发送 RFC 2833 DTMF 信号\n"
         "• 切至“即时消息”标签页，AB 双向互发中文消息"),
        ("STEP 4", "实时 QoS 与信令监视", "约 30s", C_EMERALD,
         "• 切至“QoS 监控”展示 RTT (0.2ms)、Jitter (0.3ms)、0.00% 丢包与双码率动态曲线\n"
         "• 切回“SIP 信令抓包”勾选【仅显示含 SDP】，点选 INVITE/re-INVITE 展示语法高亮 SDP"),
        ("STEP 5", "双主题切换 & IVR 12345", "约 25s", C_AMBER,
         "• 同学 B 点击顶部【浅色主题】展示即时换肤效果\n"
         "• 挂断后点击【测试 IVR 12345】发起语音呼叫\n"
         "• 演示服务端 UAS 应答 PCMU 440/880Hz 欢迎音与语音回环测试"),
        ("STEP 6", "P2P 直连与 NAT 探测", "约 30s", C_ROSE,
         "• 双端切换“无代理 P2P 直连”预设，无需注册直接互拨 sip:<对方IP>:<端口> 建立视频通话\n"
         "• 打开【系统设置 → 内网穿透】点击【一键探测 NAT 类型】，展示反射地址与穿透策略建议"),
    ]

    cw = 4.02
    ch = 2.48
    gx = 0.215
    gy = 0.20
    for idx, (badge, title, dur, col, body) in enumerate(steps):
        r, c = divmod(idx, 3)
        cx = 0.42 + c * (cw + gx)
        cy = 1.72 + r * (ch + gy)

        add_rect(slide, cx, cy, cw, ch, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.05)
        add_rect(slide, cx, cy, cw, 0.08, fill_color=col)
        add_pill(slide, cx + 0.14, cy + 0.18, 0.88, 0.29, badge, bg_color=col, text_color=C_WHITE, size_pt=9.5, radius=0.35)
        add_textbox(slide, cx + 1.10, cy + 0.17, 2.25, 0.32, title, size_pt=12.2, color=C_NAVY_DEEP, bold=True)
        add_textbox(slide, cx + 3.25, cy + 0.19, 0.65, 0.26, dur, size_pt=9.2, color=C_TEXT_MUTED, align=PP_ALIGN.RIGHT)
        add_rect(slide, cx + 0.14, cy + 0.56, cw - 0.28, 0.015, fill_color=C_BORDER_LIGHT)
        add_textbox(slide, cx + 0.14, cy + 0.64, cw - 0.28, 1.74, body, size_pt=10.3, color=C_TEXT_BODY, line_spacing=1.30)


def build_slide_07_dev_stack(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "跨平台开发环境与开源技术栈选型",
        "统一 C++17 / CMake 工程，无缝覆盖 macOS ARM64 与 Windows x64，攻克 FFmpeg 9.0.2 编译兼容性难题",
        phase_idx=1,
        slide_num=7,
    )

    # Left: Clean styled tech stack table + FFmpeg 9 callout
    add_rect(slide, 0.42, 0.96, 6.12, 4.30, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_textbox(slide, 0.58, 1.05, 5.80, 0.32, "核心技术栈与版本清单（全部开源可复现）", size_pt=13.0, color=C_NAVY_DEEP, bold=True)

    rows = [
        ("层次", "选型组件与版本", "核心作用"),
        ("协议栈", "PJSIP 2.18 (静态库)", "SIP/SDP 信令、PJMEDIA 会议桥、PJNATH ICE"),
        ("GUI 框架", "Qt 6 (6.8.3 / 6.12.1)", "Widgets 界面、双主题 QSS、QPainter QoS 曲线"),
        ("视频编解码", "OpenH264 + libvpx + VideoToolbox", "H.264/VP8 编解码；SDL2 + Colorbar 无摄像头兜底"),
        ("音频编解码", "Opus 48kHz / Speex / G.722 / PCMU", "自适应抖动缓冲、RFC 2833 DTMF、WAV 混音录音"),
        ("服务端/中继", "Python 3 asyncio + coturn 3478", "RFC 3261 注册/代理/IVR 12345 + STUN/TURN"),
        ("构建与验证", "CMake + Ninja + Wireshark 4.6.9", "macOS Clang / Win64 MSVC CI + tshark 自动化拆包"),
    ]
    tbl_shape = slide.shapes.add_table(len(rows), 3, Inches(0.54), Inches(1.44), Inches(5.88), Inches(3.68))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(1.08)
    tbl.columns[1].width = Inches(2.22)
    tbl.columns[2].width = Inches(2.58)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            if r_idx == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = C_NAVY_DEEP
            else:
                cell.fill.solid()
                cell.fill.fore_color.rgb = C_WHITE if r_idx % 2 == 1 else C_SLATE_BG
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            run = p.add_run()
            run.text = val
            set_run_font(
                run,
                size_pt=9.8 if r_idx == 0 else 9.3,
                color=C_WHITE if r_idx == 0 else (C_NAVY_DEEP if c_idx == 0 else C_TEXT_BODY),
                bold=(r_idx == 0 or c_idx == 0),
            )

    # Bottom-left FFmpeg 9.0.2 pitfall callout
    add_accent_card(
        slide,
        0.42,
        5.42,
        6.12,
        1.48,
        "实战排障：Homebrew FFmpeg 9.0.2 (libavcodec 63) 兼容性解决",
        [
            [("• 报错根因：", 10.1, C_AMBER, True), ("FFmpeg 9 移除 AVCodec::pix_fmts，导致旧版 ffmpeg_vid_codecs.c 编译失败。", 9.9, C_TEXT_BODY, False)],
            [("• 优雅修复：", 10.1, C_EMERALD, True), ("保留 PJMEDIA_HAS_FFMPEG=1 (libswscale)，置 PJMEDIA_HAS_FFMPEG_VID_CODEC=0，切换 OpenH264 / VideoToolbox / VP8。", 9.9, C_TEXT_BODY, False)],
        ],
        accent_color=C_AMBER,
        title_size=11.6,
        bg_color=C_AMBER_TINT,
    )

    # Right Top: Real config_site.h dark Pygments code card + Bottom sync card
    add_image_fit(slide, cards["config_site"], 6.72, 0.96, 6.19, 4.74, valign="top")
    add_accent_card(
        slide,
        6.72,
        5.82,
        6.19,
        1.08,
        "跨平台构建一致性保障（macOS ARM64 & Windows x64）",
        [[("单一 config_site.h 通过宏条件编译适配双平台采集驱动；GitHub Actions 按 config_site.h 哈希自动缓存 PJSIP 2.18 静态库。", 9.9, C_TEXT_BODY, False)]],
        accent_color=C_PURPLE,
        title_size=11.2,
    )


def build_slide_08_gitflow(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "两人小组 GitFlow 分工协作与工程规范",
        "以 SipTypes.h 与 Qt 信号槽为接口契约并行开发，6 次规范 Conventional Commits 推进端到端联调",
        phase_idx=1,
        slide_num=8,
    )

    # Left Top: 2-person responsibility split
    add_rect(slide, 0.42, 0.96, 5.65, 3.00, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.05)
    add_textbox(slide, 0.58, 1.05, 5.35, 0.30, "两人小组模块化职责分工与接口契约", size_pt=13.0, color=C_NAVY_DEEP, bold=True)

    # Member 1 box
    add_rect(slide, 0.56, 1.43, 2.62, 2.38, fill_color=C_BLUE_TINT, line_color=C_BLUE_BRIGHT, line_pt=0.9, rounded=True, radius=0.06)
    add_pill(slide, 0.68, 1.53, 2.38, 0.30, "[成员1姓名] · 核心协议与服务端", bg_color=C_BLUE_BUPT, text_color=C_WHITE, size_pt=9.6)
    add_textbox(
        slide, 0.66, 1.90, 2.42, 1.84,
        "• 分支：feature/core-pjsip\n"
        "• C++17 SipEngine / Sniffer\n"
        "• MediaStatsCollector QoS\n"
        "• Python SIP 服务器与 IVR\n"
        "• coturn NAT 穿透与抓包分析",
        size_pt=10.0, color=C_TEXT_BODY, line_spacing=1.34,
    )

    # Member 2 box
    add_rect(slide, 3.30, 1.43, 2.62, 2.38, fill_color=C_PURPLE_TINT, line_color=C_PURPLE, line_pt=0.9, rounded=True, radius=0.06)
    add_pill(slide, 3.42, 1.53, 2.38, 0.30, "[成员2姓名] · 界面与 CI 交付", bg_color=C_PURPLE, text_color=C_WHITE, size_pt=9.6)
    add_textbox(
        slide, 3.40, 1.90, 2.42, 1.84,
        "• 分支：feature/ui-qt6\n"
        "• Qt 6 主窗口与双主题 QSS\n"
        "• VideoFrameSink 画中画渲染\n"
        "• QoS 双曲线 & 信令监视器\n"
        "• Win64 CI/CD 与实验报告 PPT",
        size_pt=10.0, color=C_TEXT_BODY, line_spacing=1.34,
    )

    # Left Bottom: Real git log timeline
    add_rect(slide, 0.42, 4.10, 5.65, 2.80, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.05)
    add_textbox(slide, 0.58, 4.18, 5.35, 0.30, "真实 Git 提交记录（main @ b162a71 · 6 次逻辑提交）", size_pt=12.0, color=C_NAVY_DEEP, bold=True)

    commits = [
        ("802ab2b", "chore", "跨平台 config_site.h 与 .gitignore 基线配置"),
        ("e5d59b0", "feat(server)", "自研 RFC 3261 SIP 代理、IVR 12345 与 coturn"),
        ("5bbf1e5", "feat(core)", "C++17 PJSIP 引擎、Sniffer、VideoSink 与 CMake"),
        ("952ebb9", "feat(ui)", "Qt 6 双主题界面、QoS 图表、信令窗与 CLI 钩子"),
        ("d78d764", "docs(diagrams)", "300 DPI 架构/信令/媒体/NAT/CI 六大原理图"),
        ("b162a71", "ci(windows)", "GitHub Actions MSVC x64 便携版构建与自检流水线"),
    ]
    for idx, (sha, tag, msg) in enumerate(commits):
        cy = 4.54 + idx * 0.375
        add_pill(slide, 0.56, cy, 0.80, 0.27, sha, bg_color=C_NAVY_DEEP, text_color=C_BLUE_LIGHT, size_pt=8.2, radius=0.25)
        add_pill(slide, 1.42, cy, 1.18, 0.27, tag, bg_color=C_BLUE_TINT, text_color=C_BLUE_BUPT, size_pt=8.2, radius=0.25)
        add_textbox(slide, 2.66, cy, 3.30, 0.28, msg, size_pt=9.4, color=C_TEXT_BODY)

    # Right: Crisp 06_dev_gitflow_cicd.png diagram
    add_rect(slide, 6.24, 0.96, 6.67, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "06_dev_gitflow_cicd.png", 6.34, 1.06, 6.47, 5.34, valign="middle")
    add_textbox(
        slide,
        6.36,
        6.48,
        6.43,
        0.34,
        "图 · 两人小组 GitFlow 分支协作、PR 互审门禁与 GitHub Actions 自动化 CI/CD 流水线",
        size_pt=9.5,
        color=C_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )


def build_slide_09_win_ci(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "Windows x64 MSVC 自动构建与双平台交付验证",
        "GitHub Actions 首次运行即 100% 绿灯通过，产出 73 MB 免安装便携包并通过隔离 PATH 自检",
        phase_idx=1,
        slide_num=9,
    )

    # Left Top: Real build-windows.yml syntax-highlighted code card
    add_image_fit(slide, cards["win_ci"], 0.42, 0.96, 6.42, 4.30, valign="top")

    # Left Bottom: Portable Bundle Manifest & SHA-256 Verification Card
    add_accent_card(
        slide,
        0.42,
        5.04,
        6.42,
        1.86,
        "便携包产物校验清单（Artifact ID: 17831968902 · 免安装双击即用）",
        [
            [("• 主程序校验：", 10.2, C_PURPLE, True), ("BUPT-SipPhone.exe (PE32+ x86-64, 4,512,256 B / 4.30 MiB) · SHA-256: 0635a164...dc4f6c", 9.8, C_TEXT_BODY, False)],
            [("• 30 个依赖 DLL：", 10.2, C_BLUE_BUPT, True), ("Qt6 Core/Gui/Widgets/Network + qwindows.dll + SDL2 (1.6MB) + OpenH264 (804KB) + Opus (437KB) + MSVC 14.52 CRT", 9.8, C_TEXT_BODY, False)],
            [("• 随包交付文档：", 10.2, C_EMERALD, True), ("附带 UTF-8《README_Windows使用说明.txt》，开箱支持 Win10/11 零环境配置运行。", 9.8, C_TEXT_BODY, False)],
        ],
        accent_color=C_PURPLE,
        title_size=11.5,
    )

    # Right Top: Verified Windows CI Run Card (exact facts from BUILD_VERIFICATION.txt!)
    add_rect(slide, 7.02, 0.96, 5.89, 3.74, fill_color=C_WHITE, line_color=C_EMERALD, line_pt=1.2, rounded=True, radius=0.05)
    add_rect(slide, 7.02, 0.96, 5.89, 0.46, fill_color=C_EMERALD_TINT, rounded=True, radius=0.04)
    add_textbox(slide, 7.18, 1.05, 4.10, 0.30, "Windows x64 CI 实测交付证据", size_pt=13.0, color=C_NAVY_DEEP, bold=True)
    add_pill(slide, 11.42, 1.04, 1.34, 0.28, "✓ 首跑绿灯 PASS", bg_color=C_EMERALD, text_color=C_WHITE, size_pt=9.2)

    add_rich_paragraphs(
        slide,
        7.18,
        1.52,
        5.58,
        3.08,
        [
            [("• CI Run 元数据：", 10.5, C_NAVY_DEEP, True), ("Run #51743236603 (b162a71) · 耗时 16m 55s (冷缓存)", 10.2, C_TEXT_BODY, False)],
            [("• 构建工具链：", 10.6, C_NAVY_DEEP, True), ("windows-latest (Server 2025) · VS 2026 MSVC 19.52 + Qt 6.8.3 + Ninja", 10.3, C_TEXT_BODY, False)],
            [("• PJSIP 2.18 校验：", 10.6, C_NAVY_DEEP, True), ("VIDEO / DSHOW / SDL / OPEN_H264 / VPX / OPUS 6 项全 ON，TLS 走 Schannel", 10.3, C_TEXT_BODY, False)],
            [("• 绿色便携包体积：", 10.6, C_NAVY_DEEP, True), ("解压 73 MB / Zip 31 MB（共 32 文件）：BUPT-SipPhone.exe (PE32+ x86-64, 4.30 MiB) + Qt6 / SDL2 / OpenH264 / Opus / MSVC CRT DLL", 10.3, C_TEXT_BODY, False)],
            [("• 隔离 PATH 自检：", 10.6, C_EMERALD, True), ("剥离 Qt/vcpkg 路径运行 --self-test --null-audio 退出码 0，检出 6 视频设备 (含 QtSink/Colorbar) 与 13 编解码 (H264/VP8/Opus)！", 10.3, C_TEXT_DARK, True)],
        ],
        line_spacing=1.20,
        space_after_pt=4.5,
    )

    # Right Bottom: macOS ARM64 & Cross-platform CMake insights
    add_accent_card(
        slide,
        7.02,
        4.86,
        5.89,
        2.04,
        "macOS ARM64 本地构建 & 跨平台 CMake 关键技巧",
        [
            [("• macOS Release 零警告：", 10.5, C_BLUE_BUPT, True), ("Apple Silicon Clang 编译 0 Error / 0 Warning；检出 11 视频设备 + 14 编解码（含 VideoToolbox 硬解）。", 10.2, C_TEXT_BODY, False)],
            [("• 避免 FindFFmpeg 遮蔽：", 10.5, C_BLUE_BUPT, True), ("macOS/Win 大小写不敏感，CMake 中必须先 find_package(Pj) 再 find_package(Qt6)。", 10.2, C_TEXT_BODY, False)],
            [("• 中文字符与控制台兼容：", 10.5, C_BLUE_BUPT, True), ("MSVC 强制 /utf-8 消除中文乱码；BUPT_WIN32_GUI=OFF 确保 --self-test 日志直出 CI 终端。", 10.2, C_TEXT_BODY, False)],
        ],
        accent_color=C_BLUE_BUPT,
        title_size=12.0,
    )


def build_slide_10_architecture(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "系统总体分层架构与端到端通信拓扑",
        "客户端采用四层松耦合架构（Qt 6 表现层 / C++17 核心层 / PJSIP 2.18 协议栈 / OS 驱动），配合双服务端闭环",
        phase_idx=2,
        slide_num=10,
    )

    # Left: Large crystal-clear system architecture diagram (ratio 1.613 -> 8.65 x 5.36)
    add_rect(slide, 0.42, 0.96, 8.76, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "01_system_architecture.png", 0.50, 1.04, 8.60, 5.45)
    add_textbox(
        slide, 0.52, 6.55, 8.56, 0.28,
        "图 · BUPT-SipPhone 四层分层架构与 SIP Registrar/Proxy + coturn TURN 端到端通信拓扑",
        size_pt=9.4, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER,
    )

    # Right: 4 crisp layer breakdown cards
    layers = [
        ("L1 · 表现层 (Qt 6 Widgets)", C_BLUE_BUPT,
         "3 栏响应式布局 + 深浅双主题 QSS；含 VideoStage、DialPad、QosChart、SipInspector 与 Settings 五大独立控件。"),
        ("L2 · 核心层 (C++17 PIMPL)", C_CYAN,
         "SipEngine 封装全部生命周期；以 Qt::QueuedConnection 隔离 PJSIP 后台线程与 UI 线程，实现零卡顿与 JSON 配置持久化。"),
        ("L3 · 协议栈 (PJSIP 2.18)", C_PURPLE,
         "PJSIP 处理 RFC 3261 事务/对话；PJMEDIA 音视频会议桥调度多路混音与分帧；PJNATH 负责 ICE/STUN/TURN 穿透。"),
        ("L4 · 服务端与中继基础设施", C_AMBER,
         "自研 bupt_sip_server.py 提供 MD5 注册、状态代理与 IVR 12345；coturn (3478) 提供 STUN 探测与对称 NAT 中继。"),
    ]
    lh = 1.38
    lgap = 0.14
    for idx, (title, col, desc) in enumerate(layers):
        ly = 0.96 + idx * (lh + lgap)
        add_accent_card(
            slide,
            9.34,
            ly,
            3.57,
            lh,
            title,
            [[(desc, 9.8, C_TEXT_BODY, False)]],
            accent_color=col,
            title_size=11.6,
        )


def build_slide_11_pjsip_sniffer(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "PJSIP 模块分发机制与底层信令拦截核心代码",
        "注册自定义 pjsip_module (mod_bupt_sniffer) 抢占传输层最前优先级，实现无侵入实时抓包",
        phase_idx=2,
        slide_num=11,
    )

    # Left Top: 02_pjsip_message_dispatch.png (ratio 1.613 -> 6.18 x 3.83)
    add_rect(slide, 0.42, 0.96, 6.28, 4.18, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "02_pjsip_message_dispatch.png", 0.50, 1.03, 6.12, 3.80)
    add_textbox(slide, 0.52, 4.86, 6.08, 0.24, "图 · PJSIP 2.18 协议栈模块分发优先级链与跨线程 Qt 桥接", size_pt=9.2, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER)

    # Left Bottom: Design rationale card
    add_accent_card(
        slide,
        0.42,
        5.26,
        6.28,
        1.64,
        "核心设计亮点：零侵入旁路 + 线程安全投递",
        [
            [("① 最高优先级旁路：", 10.4, C_CYAN, True), ("优先级 PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1，早于事务层与对话层捕获全量收发原始 SIP/SDP。", 10.1, C_TEXT_BODY, False)],
            [("② 放行与跨线程安全：", 10.4, C_BLUE_BUPT, True), ("onRx* 严格返回 PJ_FALSE 放行报文，经 Qt::QueuedConnection 异步投递主线程，杜绝死锁与 UI 崩溃。", 10.1, C_TEXT_BODY, False)],
        ],
        accent_color=C_CYAN,
        title_size=11.8,
    )

    # Right Top: Real SipPacketSniffer.cpp dark code card + Bottom verification card
    add_image_fit(slide, cards["sniffer"], 6.86, 0.96, 6.05, 4.18, valign="top")
    add_accent_card(
        slide,
        6.86,
        5.26,
        6.05,
        1.64,
        "联调实测效果：原生内置 Wireshark 级监视窗",
        [
            [("• 全量捕获无遗漏：", 10.4, C_BLUE_BUPT, True), ("单次呼叫稳定捕获 REGISTER/401/200/OPTIONS/INVITE/re-INVITE/MESSAGE/BYE 全部收发帧。", 10.0, C_TEXT_BODY, False)],
            [("• 教学验收友好：", 10.4, C_EMERALD, True), ("支持方法关键词过滤、“仅显示含 SDP”筛选、头部语法着色与日志导出，现场答辩即点即看。", 10.0, C_TEXT_BODY, False)],
        ],
        accent_color=C_BLUE_BUPT,
        title_size=11.8,
    )


def build_slide_12_media_pipeline(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "音视频媒体流水线与 Qt 无弹窗画中画渲染技术",
        "摒弃官方 vidgui 外弹 SDL 窗口方案，创新结合无头 QtSink 驱动与 PJSIP 2.18 视频会议桥实现跨平台嵌入渲染",
        phase_idx=2,
        slide_num=12,
    )

    # Left Top: 03_av_media_pipeline.png
    add_rect(slide, 0.42, 0.96, 6.28, 4.18, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "03_av_media_pipeline.png", 0.50, 1.03, 6.12, 3.80)
    add_textbox(slide, 0.52, 4.86, 6.08, 0.24, "图 · 视频 (H.264/VP8) 与音频 (Opus/Speex/PCMU) 双轨会议桥媒体流水线", size_pt=9.2, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER)

    # Left Bottom: Comparison callout (Why better than vidgui)
    add_accent_card(
        slide,
        0.42,
        5.26,
        6.28,
        1.64,
        "架构优势：为何远胜 PJSIP 官方示例 vidgui 的 SDL 弹窗？",
        [
            [("• 消除外部弹窗与主线程冲突：", 10.5, C_PURPLE, True), ("注册无头 QtSink Renderer 驱动并设 vid_in_auto_show=PJ_FALSE，规避 macOS SDL 主线程崩溃。", 10.2, C_TEXT_BODY, False)],
            [("• 统一会议桥分流：", 10.5, C_EMERALD, True), ("将自定义 pjmedia_port 同时挂载到远端解码槽 dec_slot 与本地预览槽，纯 C++ BT.601 I420→RGB32 零额外依赖渲染主画面+PiP。", 10.2, C_TEXT_BODY, False)],
        ],
        accent_color=C_PURPLE,
        title_size=11.8,
    )

    # Right Top: Real VideoFrameSink.cpp dark code card + Bottom performance card
    add_image_fit(slide, cards["video_sink"], 6.86, 0.96, 6.05, 4.18, valign="top")
    add_accent_card(
        slide,
        6.86,
        5.26,
        6.05,
        1.64,
        "工程健壮性：多格式兼容 + 异步组锁防崩溃",
        [
            [("• 8 种像素格式直出：", 10.4, C_CYAN, True), ("内置纯 C++ BT.601 转换，支持 I420/YV12/NV12/YUY2/UYVY/RGB24/RGBA/BGRA，零第三方渲染依赖。", 10.0, C_TEXT_BODY, False)],
            [("• 组锁生命周期管理：", 10.4, C_EMERALD, True), ("严格调用 pjmedia_port_init_grp_lock + onPortDestroy 异步释放内存池，挂断/热切换源 0 崩溃。", 10.0, C_TEXT_BODY, False)],
        ],
        accent_color=C_EMERALD,
        title_size=11.8,
    )


def build_slide_13_qos_and_server(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "实时 QoS 质量采集与本地 RFC 3261 呼叫中心技术",
        "客户端 500ms 轮询 RTCP/ICE 传输统计驱动双曲线监控；服务端纯 Python asyncio 实现完整注册、代理与 IVR 12345",
        phase_idx=2,
        slide_num=13,
    )

    # Left column: MediaStatsCollector.cpp
    add_pill(slide, 0.42, 0.96, 6.12, 0.34, "客户端核心 · MediaStatsCollector.cpp (500ms RTCP / ICE 实时采集)", bg_color=C_BLUE_BUPT, text_color=C_WHITE, size_pt=10.5, radius=0.22)
    add_image_fit(slide, cards["qos_collector"], 0.42, 1.38, 6.12, 3.20, valign="top")

    add_accent_card(
        slide,
        0.42,
        4.34,
        6.12,
        2.56,
        "客户端 QoS 实时监控闭环与实测表现",
        [
            [("• 500ms 双曲线驱动：", 10.6, C_BLUE_BUPT, True), ("增量计算音视频 TX/RX 码率 (kbps)，实时解析 RTCP SR/RR 提取往返时延 RTT 与 RFC 3550 到达间隔抖动。", 10.3, C_TEXT_BODY, False)],
            [("• ICE 路径可视回显：", 10.6, C_EMERALD, True), ("通过 pjsua_call_get_med_transport_info 读取胜出候选对 (如 ICE Connected: srflx <-> srflx) 直显于主界面 HUD。", 10.3, C_TEXT_BODY, False)],
            [("• 实机运行基准指标：", 10.6, C_PURPLE, True), ("代理视频通话实测 RTT 0.2 ms、Jitter 0.3 ms、丢包 0.00%，支持 Speex/16kHz + H.264 640×480@30fps。", 10.3, C_TEXT_BODY, False)],
        ],
        accent_color=C_BLUE_BUPT,
        title_size=12.0,
    )

    # Right column: bupt_sip_server.py
    add_pill(slide, 6.79, 0.96, 6.12, 0.34, "服务端核心 · bupt_sip_server.py (Digest MD5 + 状态代理 + IVR 12345)", bg_color=C_CYAN, text_color=C_WHITE, size_pt=10.5, radius=0.22)
    add_image_fit(slide, cards["sip_server"], 6.79, 1.38, 6.12, 2.86, valign="top")

    add_accent_card(
        slide,
        6.79,
        4.34,
        6.12,
        2.56,
        "自研本地呼叫中心架构与 RFC 3261 完整度",
        [
            [("• 零外部依赖高并发：", 10.6, C_CYAN, True), ("纯 Python 3 stdlib asyncio（UDP/TCP 双栈），兼容北邮校内 Freeiris2 (10.105.240.15) 鉴权与呼叫流程。", 10.3, C_TEXT_BODY, False)],
            [("• NAT 感知与状态代理：", 10.6, C_BLUE_BUPT, True), ("自动为 Via 注入 received/rport 对称路由，支持 Record-Route;lr 代理转发、re-INVITE 保持及 RFC 3428 IM。", 10.3, C_TEXT_BODY, False)],
            [("• 内置 IVR 12345 测试台：", 10.6, C_EMERALD, True), ("作为 UAS 响应 PCMU 欢迎音 (440/880Hz) 与对称 RTP 回环；配套 test_sip_server.py 全量测试 100% PASS。", 10.3, C_TEXT_BODY, False)],
        ],
        accent_color=C_CYAN,
        title_size=12.0,
    )


def build_slide_14_nat_theory(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "NAT 类型痛点与信令 / 媒体双层穿透方案",
        "针对四类 NAT 的映射与过滤差异，构建“信令层 RFC 3581 对称修复 + 媒体层 PJNATH ICE/STUN/TURN”双层纵深穿透体系",
        phase_idx=3,
        slide_num=14,
    )

    # Left: Large crisp 04_nat_traversal_ice.png (ratio 1.613 -> 8.60 x 5.33)
    add_rect(slide, 0.42, 0.96, 8.74, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "04_nat_traversal_ice.png", 0.50, 1.04, 8.58, 5.42)
    add_textbox(
        slide, 0.52, 6.54, 8.54, 0.28,
        "图 · RFC 3489 四类 NAT 穿透难度对比与 BUPT-SipPhone 信令/媒体双层穿透架构",
        size_pt=9.4, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER,
    )

    # Right: 3 deep takeaway cards
    nat_cards = [
        ("第一层：SIP 信令穿透", C_BLUE_BUPT, [
            [("• RFC 3581 对称响应：", 10.4, C_NAVY_DEEP, True), ("请求 Via 携带 rport，服务端注入真实公网 received 与 rport 原路回包。", 10.0, C_TEXT_BODY, False)],
            [("• Contact 自动重写：", 10.4, C_NAVY_DEEP, True), ("客户端解析 200 OK 公网映射后自动重写 Contact，并每 15s 发送 UDP CRLF 保活防映射老化。", 10.0, C_TEXT_BODY, False)],
        ]),
        ("第二层：RTP 媒体穿透 (ICE)", C_EMERALD, [
            [("• 三类候选并行收集：", 10.4, C_NAVY_DEEP, True), ("PJNATH (RFC 8445) 同步收集本地 Host、STUN 反射 Srflx 与 TURN 中继 Relay 写入 SDP。", 10.0, C_TEXT_BODY, False)],
            [("• 优先 P2P 低时延直连：", 10.4, C_NAVY_DEEP, True), ("双方交互 STUN 连通性检查，锥型 NAT 环境下自动提名 Host/Srflx 路径实现最低时延直通。", 10.0, C_TEXT_BODY, False)],
        ]),
        ("对称型 NAT 兜底：coturn", C_AMBER, [
            [("• 破解 Symmetric NAT：", 10.4, C_NAVY_DEEP, True), ("当不同目标触发不同外网端口导致打洞失败时，自动降级至 coturn (UDP 3478)。", 10.0, C_TEXT_BODY, False)],
            [("• 可靠媒体中继转发：", 10.4, C_NAVY_DEEP, True), ("执行 TURN ALLOCATE 分配中继端口 (49152–49300)，确保复杂校园/企业内网 100% 接通。", 10.0, C_TEXT_BODY, False)],
        ]),
    ]
    ch = 1.88
    cgap = 0.15
    for idx, (title, col, lines) in enumerate(nat_cards):
        cy = 0.96 + idx * (ch + cgap)
        add_accent_card(slide, 9.32, cy, 3.59, ch, title, lines, accent_color=col, title_size=12.0)


def build_slide_15_nat_code_pcap(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "内网穿透核心代码与 STUN / ICE / TURN 实测抓包验证",
        "代码级配置 ICE/STUN/TURN 与 rport 保活，并在场景 4 实测抓包中完整捕获 172 帧 STUN/TURN 与 4 类 ICE 候选",
        phase_idx=3,
        slide_num=15,
    )

    # Left Top: Real SipEngine.cpp NAT code card + Bottom engineering pitfall card
    add_image_fit(slide, cards["nat_code"], 0.42, 0.96, 5.92, 4.18, valign="top")
    add_accent_card(
        slide,
        0.42,
        5.26,
        5.92,
        1.64,
        "关键工程避坑：多网卡伪 IP 治理与 RFC 8445 合规",
        [
            [("• 跳过 VPN 伪网卡：", 10.2, C_BLUE_BUPT, True), ("自动识别并跳过 198.18.0.0/15 等代理 TUN 虚拟网段，防止错误私有地址写入 SIP Contact / SDP。", 9.9, C_TEXT_BODY, False)],
            [("• 保留非回环 Host 候选：", 10.2, C_EMERALD, True), ("启用 ICE 时将 rtp_cfg.bound_addr 保持 0.0.0.0，确保 PJNATH 按 RFC 8445 完整收集 Host/Srflx/Relay 候选。", 9.9, C_TEXT_BODY, False)],
        ],
        accent_color=C_BLUE_BUPT,
        title_size=11.4,
    )

    # Right Top: Real Wireshark plate wireshark_04_nat_stun_ice.png
    add_rect(slide, 6.50, 0.96, 6.41, 4.18, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, SHOTS_DIR / "wireshark_04_nat_stun_ice.png", 6.58, 1.03, 6.25, 3.84)
    add_textbox(
        slide, 6.60, 4.88, 6.21, 0.22,
        "Wireshark 实测抓包 (04_nat_stun_ice_turn.pcapng) · 聚焦 Frame #2 STUN XOR-MAPPED-ADDRESS",
        size_pt=9.0, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER,
    )

    # Right Bottom: Split metrics + settings NAT probe inset
    add_accent_card(
        slide,
        6.50,
        5.26,
        4.10,
        1.64,
        "场景 4 抓包量化实证（5/5 断言 PASS）",
        [
            [("• 172 帧 STUN/TURN：", 10.0, C_EMERALD, True), ("130 帧 STUN + 42 帧 Classic-STUN，含 ALLOCATE 中继。", 9.6, C_TEXT_BODY, False)],
            [("• 帧 #2 反射校验：", 10.0, C_BLUE_BUPT, True), ("XOR-MAPPED-ADDRESS 与 FINGERPRINT [correct]。", 9.6, C_TEXT_BODY, False)],
            [("• 四类 ICE 候选：", 9.8, C_PURPLE, True), ("含 host/srflx/prflx/relay 全候选。", 9.5, C_TEXT_BODY, False)],
        ],
        accent_color=C_EMERALD,
        title_size=11.2,
    )

    # Right sub-card: NAT probe UI inset
    add_rect(slide, 10.74, 5.26, 2.17, 1.64, fill_color=C_WHITE, line_color=C_EMERALD, line_pt=1.0, rounded=True, radius=0.05)
    add_image_fit(slide, SHOTS_DIR / "07_settings_nat_probe.png", 10.80, 5.31, 2.05, 1.32)
    add_textbox(slide, 10.78, 6.64, 2.09, 0.22, "实机 STUN 探测面板", size_pt=8.5, color=C_EMERALD, bold=True, align=PP_ALIGN.CENTER)


def build_slide_16_sequence(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "音视频通信全过程网络消息收发时序全景",
        "完整呈现注册鉴权、代理音视频呼叫协商、双向 RTP/RTCP 媒体传输与控制、对话释放拆线四大阶段",
        phase_idx=4,
        slide_num=16,
    )

    # Left: Large crisp 05_sip_protocol_sequence.png (ratio 1.613 -> 8.60 x 5.33)
    add_rect(slide, 0.42, 0.96, 8.74, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "05_sip_protocol_sequence.png", 0.50, 1.04, 8.58, 5.42)
    add_textbox(
        slide, 0.52, 6.54, 8.54, 0.28,
        "图 · 完整 SIP / SDP / RTP / RTCP 通信时序（含 Digest MD5 注册、OPTIONS 保活、Hold、IM 与 IVR 12345）",
        size_pt=9.4, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER,
    )

    # Right: 4 phase explanation cards
    phases_text = [
        ("阶段 1 · 注册鉴权与保活", C_BLUE_BUPT,
         "REGISTER → 401 (MD5 nonce) → REGISTER (Authorization) → 200 OK（平均 1.73 ms）；注册成功立即触发 OPTIONS 保活（1.23 ms）。"),
        ("阶段 2 · 呼叫建立与 SDP 协商", C_CYAN,
         "主叫 INVITE 携带音视频编解码与 ICE Offer；经代理 100 Trying / 180 Ringing → 200 OK (Answer) → ACK 完成三次握手。"),
        ("阶段 3 · 媒体流与会话控制", C_EMERALD,
         "双方直连或经 TURN 收发 H.264/Speex RTP 与 RTCP 报告；支持 re-INVITE (sendonly) 保持、RFC 2833 DTMF 与 MESSAGE IM。"),
        ("阶段 4 · 会话释放与资源回收", C_AMBER,
         "挂断方发 BYE 沿 Record-Route 路由至对端，收到 200 OK 后释放 RTP 端口与会议桥槽位（平均拆线时延 3.33 ms）。"),
    ]
    ph = 1.38
    pgap = 0.14
    for idx, (title, col, desc) in enumerate(phases_text):
        py = 0.96 + idx * (ph + pgap)
        add_accent_card(
            slide,
            9.32,
            py,
            3.59,
            ph,
            title,
            [[(desc, 9.8, C_TEXT_BODY, False)]],
            accent_color=col,
            title_size=11.6,
        )


def build_slide_17_pcap_part1(prs: Presentation, cards: dict[str, Path]):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "抓包深度解析（一）：Digest MD5 注册鉴权与 P2P 音视频协商",
        "基于真实 .pcapng 经 Wireshark 4.6.9 / tshark 解析，逐帧核验 401 质询、rport 注入与 H.264 SDP Offer",
        phase_idx=4,
        slide_num=17,
    )

    # Top row: Two Wireshark 3-pane plates side by side
    add_rect(slide, 0.42, 0.96, 6.14, 3.66, fill_color=C_WHITE, line_color=C_BLUE_BRIGHT, line_pt=1.0, rounded=True, radius=0.04)
    add_pill(slide, 0.54, 1.04, 5.90, 0.27, "场景 1 · 01_register_digest_md5.pcapng (20 帧 · 聚焦 Frame #2: 401 质询)", bg_color=C_BLUE_TINT, text_color=C_BLUE_BUPT, size_pt=9.3)
    add_image_fit(slide, SHOTS_DIR / "wireshark_01_register.png", 0.52, 1.36, 5.94, 3.20)

    add_rect(slide, 6.77, 0.96, 6.14, 3.66, fill_color=C_WHITE, line_color=C_PURPLE, line_pt=1.0, rounded=True, radius=0.04)
    add_pill(slide, 6.89, 1.04, 5.90, 0.27, "场景 2 · 02_p2p_av_call.pcapng (401 帧 · 音频 RTP 100 + H.264 270 + RTCP 24)", bg_color=C_PURPLE_TINT, text_color=C_PURPLE, size_pt=9.3)
    add_image_fit(slide, SHOTS_DIR / "wireshark_02_p2p_av.png", 6.87, 1.36, 5.94, 3.20)

    # Bottom-Left: Real SIP/SDP syntax-highlighted code excerpt
    add_image_fit(slide, cards["sip_sdp_wire"], 0.42, 4.74, 7.62, 2.16, align="left", valign="middle")

    # Bottom-Right: Real measured latency & protocol metrics card
    add_accent_card(
        slide,
        8.20,
        4.74,
        4.71,
        2.16,
        "实测抓包关键数值（11/11 断言全过）",
        [
            [("• 鉴权响应时延：", 10.2, C_BLUE_BUPT, True), ("REGISTER→401 平均 1.28 ms；携带 MD5 后 REGISTER→200 平均 1.73 ms", 10.0, C_TEXT_BODY, False)],
            [("• 保活与对称路由：", 10.2, C_EMERALD, True), ("OPTIONS→200 仅 1.23 ms；10 帧响应全部正确注入 received 与 rport", 10.0, C_TEXT_BODY, False)],
            [("• P2P 音视频指标：", 10.2, C_PURPLE, True), ("音频抖动 0.43 ms (p95 0.55 ms)，H.264 视频码率 66.34 kbps (270 帧)", 10.0, C_TEXT_BODY, False)],
        ],
        accent_color=C_AMBER,
        title_size=11.8,
    )


def build_slide_18_pcap_part2(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "抓包深度解析（二）：代理呼叫、Hold 保持、IM 与 DTMF / IVR",
        "单次 21.93 秒全流程联调捕获 970 帧真实报文，逐帧还原对话内 re-INVITE、RFC 2833 按键音与 IVR 12345",
        phase_idx=4,
        slide_num=18,
    )

    # Left: Large crisp wireshark_03_proxy_hold_im.png (ratio 1.538 -> 7.66 x 4.98)
    add_rect(slide, 0.42, 0.96, 7.82, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, SHOTS_DIR / "wireshark_03_proxy_hold_im.png", 0.50, 1.04, 7.66, 5.14)

    # Bottom summary pills inside left frame
    pills = [
        ("总计 970 帧", C_NAVY_DEEP),
        ("SIP/SDP 73", C_BLUE_BUPT),
        ("音频 RTP 378", C_EMERALD),
        ("H.264 视频 417", C_PURPLE),
        ("DTMF 40 + RTCP 62", C_AMBER),
    ]
    px = 0.56
    for txt, col in pills:
        pw = 1.44 if "DTMF" not in txt else 1.62
        add_pill(slide, px, 6.42, pw, 0.34, txt, bg_color=col, text_color=C_WHITE, size_pt=9.2, radius=0.35)
        px += pw + 0.08

    # Right: 5 crisp real-frame breakdown cards
    frames = [
        ("Frame #13 / #15 · Record-Route 代理", C_BLUE_BUPT,
         "代理转发 INVITE 时插入 Record-Route: <sip:127.0.0.1:5060;lr>，确保后续 ACK / re-INVITE / BYE 沿代理可控路由。"),
        ("Frame #349 / #351 · Hold re-INVITE", C_AMBER,
         "对话内重协商 SDP 修改方向属性为 a=sendonly，被叫回 200 OK (a=recvonly) 暂停流媒体；恢复切回 a=sendrecv。"),
        ("Frame #559 · RFC 2833 电话事件 DTMF", C_PURPLE,
         "全程捕获 40 个独立 RTP EVENT 数据包传递按键 '123#'，避免语音有损压缩导致带内双音多频失真。"),
        ("Frame #645 / #683 · RFC 3428 IM 消息", C_CYAN,
         "双向 SIP MESSAGE 承载 UTF-8 中文文本，经代理秒级转发并获 200 OK 确认，实测平均响应仅 0.99 ms。"),
        ("Frame #778–#956 · 内置 IVR 12345", C_EMERALD,
         "拨打 sip:12345@127.0.0.1:5060 由服务端 UAS 应答 PCMU SDP，下发 440/880Hz 欢迎音并执行对称 RTP 回环。"),
    ]
    fh = 1.10
    fgap = 0.11
    for idx, (title, col, desc) in enumerate(frames):
        fy = 0.96 + idx * (fh + fgap)
        add_accent_card(
            slide,
            8.40,
            fy,
            4.51,
            fh,
            title,
            [[(desc, 9.5, C_TEXT_BODY, False)]],
            accent_color=col,
            title_size=11.0,
        )


def build_slide_19_qos_eval(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_chrome(
        slide,
        "实测 RTP / RTCP 媒体流质量与端到端量化评估",
        "基于全部 4 组真实 .pcapng 抓包的离线 tshark 统计分析：高吞吐、低抖动、零丢包、毫秒级信令响应",
        phase_idx=4,
        slide_num=19,
    )

    # Left: Large 4-panel QoS analysis chart (ratio 1.600 -> 8.56 x 5.35)
    add_rect(slide, 0.42, 0.96, 8.70, 5.94, fill_color=C_WHITE, line_color=C_BORDER, line_pt=1.0, rounded=True, radius=0.04)
    add_image_fit(slide, DIAGS_DIR / "07_pcap_rtp_qos_analysis.png", 0.50, 1.04, 8.54, 5.42)
    add_textbox(
        slide, 0.52, 6.54, 8.50, 0.28,
        "图 · 4 场景真实 PCAPNG 量化分析：吞吐时间序列 (含 Hold 谷底与 IVR 脉冲)、RFC 3550 抖动、协议分布与信令时延",
        size_pt=9.2, color=C_TEXT_MUTED, align=PP_ALIGN.CENTER,
    )

    # Right Top: 2x2 KPI highlight grid
    kpis = [
        ("1,917", "4 场景总抓包帧数", C_BLUE_BUPT, C_BLUE_TINT),
        ("0.00%", "全场景 RTP 丢包率", C_EMERALD, C_EMERALD_TINT),
        ("0.22–0.59ms", "音频平均到达抖动", C_CYAN, C_CYAN_TINT),
        ("21 / 21", "协议自动化断言 PASS", C_PURPLE, C_PURPLE_TINT),
    ]
    kw = 1.75
    kh = 1.24
    for idx, (val, lbl, col, tint) in enumerate(kpis):
        r, c = divmod(idx, 2)
        kx = 9.28 + c * (kw + 0.13)
        ky = 0.96 + r * (kh + 0.13)
        add_rect(slide, kx, ky, kw, kh, fill_color=tint, line_color=col, line_pt=1.0, rounded=True, radius=0.08)
        add_textbox(slide, kx + 0.04, ky + 0.22, kw - 0.08, 0.46, val, size_pt=18.5 if len(val) < 8 else 15.0, color=col, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(slide, kx + 0.06, ky + 0.78, kw - 0.12, 0.36, lbl, size_pt=9.6, color=C_NAVY_DEEP, bold=True, align=PP_ALIGN.CENTER)

    # Right Bottom: Analytical conclusions card
    add_accent_card(
        slide,
        9.28,
        3.72,
        3.63,
        3.18,
        "实验量化结论与网络表现",
        [
            [("① Hold 控制曲线直观可验：", 10.4, C_AMBER, True), ("图 1 阴影区（6.3–9.0s）码率断崖式归零，恢复后瞬间回弹，与 re-INVITE 精确吻合。", 9.9, C_TEXT_BODY, False)],
            [("② 音视频质量远超 ITU 标准：", 10.4, C_EMERALD, True), ("音频抖动 0.22–0.59ms（远低于 30ms 门槛）；H.264 视频码率 60.9–191.1 kbps，抖动 1.03–4.32ms。", 9.9, C_TEXT_BODY, False)],
            [("③ 信令响应达毫秒级：", 10.4, C_BLUE_BUPT, True), ("REGISTER 1.73ms、MESSAGE 0.99ms、INVITE→100 2.01ms、BYE 3.33ms，交互体验极流畅。", 9.9, C_TEXT_BODY, False)],
        ],
        accent_color=C_NAVY_DEEP,
        title_size=12.0,
    )


def build_slide_20_summary_qa(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_NAVY_DEEP)

    # Subtle top & bottom bars
    add_rect(slide, 0.0, 0.0, SLIDE_W, 0.08, fill_color=C_BLUE_LIGHT)
    add_rect(slide, 0.0, 7.12, SLIDE_W, 0.38, fill_color=RGBColor(0x07, 0x15, 0x29))

    # Header
    add_textbox(slide, 0.56, 0.32, 9.0, 0.48, "项目总结、核心技术难点突破与致谢", size_pt=26.0, color=C_WHITE, bold=True)
    add_pill(slide, 10.15, 0.38, 2.62, 0.36, "20 / 20 · 汇报结束 & Q&A", bg_color=C_NAVY_MID, text_color=C_BLUE_LIGHT, size_pt=10.5, border_color=C_BLUE_BRIGHT)
    add_rect(slide, 0.56, 0.90, 12.21, 0.02, fill_color=RGBColor(0x28, 0x4B, 0x7A))

    # Left Card: 3 Engineering Highlights
    add_rect(slide, 0.56, 1.12, 5.95, 3.96, fill_color=C_NAVY_CARD, line_color=RGBColor(0x28, 0x4B, 0x7A), line_pt=1.0, rounded=True, radius=0.05)
    add_rect(slide, 0.56, 1.12, 5.95, 0.08, fill_color=C_BLUE_LIGHT)
    add_textbox(slide, 0.78, 1.32, 5.50, 0.38, "三大核心工程亮点", size_pt=16.0, color=C_BLUE_LIGHT, bold=True)

    add_rich_paragraphs(
        slide,
        0.78,
        1.82,
        5.50,
        3.10,
        [
            [("01  全栈协议贯通闭环", 12.5, C_WHITE, True)],
            [("从 RFC 3261/3581/3428/8445 协议原理出发，完整落地 C++17 客户端、Python asyncio 呼叫中心、IVR 12345 与 coturn 中继。", 10.8, C_TEXT_LIGHT, False)],
            [("02  真机可观可测可验", 12.5, C_WHITE, True)],
            [("客户端原生集成 SIP 监视器与 QoS 仪表盘；配合 4 场景 1,917 帧真实 Wireshark .pcapng、439 KB WAV 录音与 21/21 断言全通。", 10.8, C_TEXT_LIGHT, False)],
            [("03  双平台零警告一键交付", 12.5, C_WHITE, True)],
            [("macOS ARM64 0 警告编译，GitHub Actions Win64 MSVC 首跑绿灯，产出 73 MB 绿色便携包并通过隔离 PATH 自检。", 10.8, C_TEXT_LIGHT, False)],
        ],
        line_spacing=1.22,
        space_after_pt=6.5,
    )

    # Right Card: 3 Solved Technical Pitfalls
    add_rect(slide, 6.82, 1.12, 5.95, 3.96, fill_color=C_NAVY_CARD, line_color=RGBColor(0x28, 0x4B, 0x7A), line_pt=1.0, rounded=True, radius=0.05)
    add_rect(slide, 6.82, 1.12, 5.95, 0.08, fill_color=C_AMBER_LIGHT)
    add_textbox(slide, 7.04, 1.32, 5.50, 0.38, "三大关键技术难点攻坚", size_pt=16.0, color=C_AMBER_LIGHT, bold=True)

    add_rich_paragraphs(
        slide,
        7.04,
        1.82,
        5.50,
        3.10,
        [
            [("① FFmpeg 9.0.2 (libavcodec 63) API 破坏性变更", 12.2, C_WHITE, True)],
            [("精准定位 AVCodec::pix_fmts 移除引发的编译中断，通过保留 libswscale + 禁用旧包装器无缝切换 OpenH264 / VideoToolbox / VP8。", 10.8, C_TEXT_LIGHT, False)],
            [("② 跨平台嵌入式画中画渲染与异步生命周期", 12.2, C_WHITE, True)],
            [("摒弃易在 macOS 崩溃的外弹 SDL 窗口，首创无头 QtSink + 视频会议桥组锁 (grp_lock) + 纯 C++ BT.601 I420→RGB32 渲染。", 10.8, C_TEXT_LIGHT, False)],
            [("③ 双层 NAT 穿透与 VPN/Loopback 伪地址治理", 12.2, C_WHITE, True)],
            [("规避 198.18.0.0/15 虚拟网卡干扰并遵循 RFC 8445 保留有效 ICE 候选，打通 rport + Contact 重写 + STUN + coturn TURN 兜底。", 10.8, C_TEXT_LIGHT, False)],
        ],
        line_spacing=1.22,
        space_after_pt=6.5,
    )

    # Bottom Thank-You / Q&A Banner
    add_rect(slide, 0.56, 5.34, 12.21, 1.52, fill_color=C_BLUE_BUPT, rounded=True, radius=0.08)
    add_textbox(
        slide,
        0.88,
        5.52,
        11.55,
        0.58,
        "感谢各位老师聆听！欢迎批评指正与现场提问 (Q & A)",
        size_pt=24.0,
        color=C_WHITE,
        bold=True,
        align=PP_ALIGN.CENTER,
    )
    add_textbox(
        slide,
        0.88,
        6.22,
        11.55,
        0.40,
        "汇报小组：[成员1姓名 / 学号] · [成员2姓名 / 学号]   |   [班级]   |   指导教师：张海旸   |   北京邮电大学计算机学院",
        size_pt=12.0,
        color=RGBColor(0xDB, 0xEA, 0xFE),
        bold=True,
        align=PP_ALIGN.CENTER,
    )

    add_textbox(
        slide,
        0.56,
        7.17,
        12.21,
        0.26,
        "BUPT-SipPhone · 交付清单：源码 (macOS/Win64) · Win64 便携包 · 4 组真实 PCAPNG 抓包 · 完整实验报告与汇报 PPT",
        size_pt=9.3,
        color=C_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )


# =============================================================================
# Main Entrypoint
# =============================================================================

def main():
    PRES_DIR.mkdir(parents=True, exist_ok=True)
    print("[1/3] Rendering 300-DPI syntax-highlighted code cards...")
    cards = generate_all_code_cards()
    for k, p in cards.items():
        with Image.open(p) as im:
            print(f"      - {k}: {p.name} ({im.size[0]}x{im.size[1]})")

    print("[2/3] Building 20-slide 16:9 widescreen presentation...")
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    build_slide_01_cover(prs)
    build_slide_02_roadmap(prs)
    build_slide_03_features_overview(prs)
    build_slide_04_av_demo(prs)
    build_slide_05_extra_features(prs)
    build_slide_06_live_demo_script(prs)
    build_slide_07_dev_stack(prs, cards)
    build_slide_08_gitflow(prs)
    build_slide_09_win_ci(prs, cards)
    build_slide_10_architecture(prs)
    build_slide_11_pjsip_sniffer(prs, cards)
    build_slide_12_media_pipeline(prs, cards)
    build_slide_13_qos_and_server(prs, cards)
    build_slide_14_nat_theory(prs)
    build_slide_15_nat_code_pcap(prs, cards)
    build_slide_16_sequence(prs)
    build_slide_17_pcap_part1(prs, cards)
    build_slide_18_pcap_part2(prs)
    build_slide_19_qos_eval(prs)
    build_slide_20_summary_qa(prs)

    assert len(prs.slides) == TOTAL_SLIDES, f"Expected {TOTAL_SLIDES} slides, got {len(prs.slides)}"
    prs.save(str(OUTPUT_PPTX))
    size_mb = OUTPUT_PPTX.stat().st_size / (1024 * 1024)
    print(f"[3/3] Saved {OUTPUT_PPTX} ({len(prs.slides)} slides, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
