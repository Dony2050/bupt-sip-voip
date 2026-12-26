#!/usr/bin/env python3
"""
Generate 6 crisp Chinese university thesis-grade engineering diagrams
at 7.2 x 4.2 inches @ 450 DPI (3240 x 1890 px).

Visual system:
  - Compact 7.2" physical width scales cleanly (~0.87x) into A4 Word (6.25")
    so 9.5-10.5pt labels stay as sharp as Word body text, and project at
    14-18pt in 16:9 PowerPoint slides.
  - Restrained academic palette: pure white #FFFFFF background, crisp black
    ink #111827, slate #475569/#334155, subtle light gray #F4F6F8, and ONE
    understated academic deep ink-blue #1E3A5F (pale tint #EEF2F7).
  - ZERO orange, green, yellow, or purple blocks; 100% legible in B&W print.

Run with:
  /Users/dony/Project/计网/.venv/bin/python -W error scripts/generate_diagrams.py
"""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(ROOT_DIR, "docs", "diagrams")

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "Heiti SC",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

# Standard Academic Thesis Palette (Black / Slate + Single Deep Ink-Blue)
C_WHITE = "#FFFFFF"
C_INK = "#111827"       # primary text & lines
C_SLATE = "#334155"     # crisp card borders
C_MUTED = "#475569"     # secondary text & dashed paths
C_RULE = "#CBD5E1"      # subtle dividers & outer frames
C_GRAY_BG = "#F4F6F8"   # neutral light gray structural fill
C_NAVY = "#1E3A5F"      # single academic deep ink-blue accent
C_NAVY_BG = "#EEF2F7"   # very pale ink-blue tint

FW_BOLD = 600           # PingFang SC Semibold (zero findfont warnings)
FW_REG = 400
DPI = 450


# ---------------------------------------------------------------------------
# Compact 100 x 58.33 Grid Helpers (7.2 x 4.2 in @ 450 DPI)
# ---------------------------------------------------------------------------

def new_canvas(title: str) -> Tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(7.2, 4.2), dpi=DPI, facecolor=C_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 58.33)
    ax.axis("off")
    ax.set_facecolor(C_WHITE)

    # Clean thesis figure title bar (no subtitle bloat, maximum vertical room)
    ax.add_patch(
        FancyBboxPatch(
            (2.0, 53.3),
            0.85,
            3.3,
            boxstyle="round,pad=0.0,rounding_size=0.2",
            fc=C_NAVY,
            ec="none",
            zorder=2,
        )
    )
    ax.text(
        3.8,
        54.95,
        title,
        fontsize=13.2,
        fontweight=FW_BOLD,
        color=C_INK,
        va="center",
        ha="left",
        zorder=3,
    )
    ax.plot([2.0, 98.0], [52.0, 52.0], color=C_RULE, lw=0.9, zorder=1)
    return fig, ax


def draw_footer(
    ax: plt.Axes,
    items: List[Tuple[str, str, str]],
    right_note: str = "",
) -> None:
    ax.plot([2.0, 98.0], [3.6, 3.6], color=C_RULE, lw=0.8, zorder=1)
    x = 2.2
    for color, style, label in items:
        if style == "box":
            ax.add_patch(
                FancyBboxPatch(
                    (x, 1.2),
                    1.9,
                    1.2,
                    boxstyle="round,pad=0.0,rounding_size=0.2",
                    fc=color,
                    ec=C_SLATE,
                    lw=0.7,
                    zorder=2,
                )
            )
            x += 2.6
        else:
            ls = "--" if style == "dashed" else "-"
            ax.plot([x, x + 3.2], [1.8, 1.8], color=color, lw=1.7, ls=ls, zorder=2)
            x += 3.9
        ax.text(x, 1.8, label, fontsize=8.8, color=C_MUTED, va="center", ha="left", zorder=2)
        adv = sum(1.72 if ord(ch) > 127 else 0.96 for ch in label)
        x += adv + 2.6

    if right_note:
        ax.text(98.0, 1.8, right_note, fontsize=8.6, color=C_MUTED, va="center", ha="right", zorder=2)


def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    fc: str = C_WHITE,
    ec: str = C_SLATE,
    lw: float = 1.0,
    radius: float = 0.65,
    ls: str = "-",
    zorder: int = 2,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0.0,rounding_size={radius}",
            fc=fc,
            ec=ec,
            lw=lw,
            ls=ls,
            zorder=zorder,
        )
    )


def draw_tag(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    fc: str = C_NAVY,
    ec: str = "none",
    tc: str = C_WHITE,
    fontsize: float = 9.2,
    zorder: int = 5,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0.0,rounding_size={min(h * 0.35, 0.5)}",
            fc=fc,
            ec=ec,
            lw=0.85 if ec != "none" else 0.0,
            zorder=zorder,
        )
    )
    ax.text(
        x + w / 2.0,
        y + h / 2.0,
        text,
        fontsize=fontsize,
        fontweight=FW_BOLD,
        color=tc,
        va="center",
        ha="center",
        zorder=zorder + 1,
    )


def draw_card(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lines: List[str],
    header_fill: str = C_NAVY,
    header_text: str = C_WHITE,
    fc: str = C_WHITE,
    ec: str = C_SLATE,
    lw: float = 1.0,
    title_size: float = 10.0,
    body_size: float = 9.2,
    solid_header: bool = True,
    zorder: int = 3,
) -> None:
    draw_box(ax, x, y, w, h, fc=fc, ec=ec, lw=lw, radius=0.55, zorder=zorder)
    if solid_header:
        bar_h = min(3.1, h * 0.36)
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.08, y + h - bar_h - 0.06),
                w - 0.16,
                bar_h,
                boxstyle="round,pad=0.0,rounding_size=0.4",
                fc=header_fill,
                ec="none",
                zorder=zorder + 1,
            )
        )
        ax.text(
            x + w / 2.0,
            y + h - bar_h / 2.0 - 0.06,
            title,
            fontsize=title_size,
            fontweight=FW_BOLD,
            color=header_text,
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        mid_y = (y + 0.15 + (y + h - bar_h - 0.12)) / 2.0
    else:
        ax.text(
            x + w / 2.0,
            y + h - 1.85,
            title,
            fontsize=title_size,
            fontweight=FW_BOLD,
            color=C_NAVY,
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        ax.plot([x + 0.6, x + w - 0.6], [y + h - 3.2, y + h - 3.2], color=C_RULE, lw=0.7, zorder=zorder + 1)
        mid_y = (y + 0.25 + (y + h - 3.3)) / 2.0

    if lines:
        ax.text(
            x + w / 2.0,
            mid_y,
            "\n".join(lines),
            fontsize=body_size,
            fontweight=FW_REG,
            color=C_INK,
            va="center",
            ha="center",
            linespacing=1.32,
            zorder=zorder + 2,
        )


def draw_arrow(
    ax: plt.Axes,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color: str = C_INK,
    lw: float = 1.35,
    ls: str = "-",
    style: str = "-|>",
    rad: float = 0.0,
    label: Optional[str] = None,
    label_pos: float = 0.5,
    label_offset: Tuple[float, float] = (0.0, 0.0),
    label_size: float = 8.8,
    zorder: int = 8,
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            p1,
            p2,
            arrowstyle=style,
            mutation_scale=10.5,
            lw=lw,
            ls=ls,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=0,
            shrinkB=0,
            zorder=zorder,
        )
    )
    if label:
        mx = p1[0] + (p2[0] - p1[0]) * label_pos + label_offset[0]
        my = p1[1] + (p2[1] - p1[1]) * label_pos + label_offset[1]
        ax.text(
            mx,
            my,
            label,
            fontsize=label_size,
            fontweight=FW_BOLD,
            color=color,
            va="center",
            ha="center",
            bbox=dict(boxstyle="round,pad=0.18", fc=C_WHITE, ec="none", alpha=0.96),
            zorder=zorder + 2,
        )


def save_fig(fig: plt.Figure, filename: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=DPI, facecolor=C_WHITE)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# 01. System Architecture & Communication Topology
# ---------------------------------------------------------------------------

def gen_01_system_architecture() -> str:
    fig, ax = new_canvas("BUPT-SipPhone 系统分层架构与通信拓扑")

    # Left: Client Layered Architecture
    draw_box(ax, 2.0, 4.8, 59.0, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 49.0, "客户端分层架构 (Qt 6 + C++17 + PJSIP 2.18)", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    def layer(y: float, h: float, name: str, bar_fc: str = C_NAVY, fill: str = C_WHITE) -> None:
        draw_box(ax, 3.0, y, 57.0, h, fc=fill, ec=C_SLATE, lw=0.9, radius=0.5, zorder=2)
        draw_box(ax, 3.0, y, 6.0, h, fc=bar_fc, ec="none", radius=0.45, zorder=3)
        ax.text(6.0, y + h / 2.0, name, fontsize=9.2, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", linespacing=1.2, zorder=4)

    # L1: Qt 6 5-Page GUI
    layer(39.6, 7.6, "表现层\nQt 6", bar_fc=C_NAVY, fill=C_NAVY_BG)
    sx = 9.8
    pages = ["通话舞台", "拨号联系", "即时消息", "网络诊断", "账号设置"]
    pw, pg = 9.3, 0.72
    for i, pname in enumerate(pages):
        draw_box(ax, sx + i * (pw + pg), 40.7, pw, 5.4, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.45, zorder=4)
        ax.text(sx + i * (pw + pg) + pw / 2.0, 43.4, pname, fontsize=9.0, fontweight=FW_BOLD, color=C_INK, va="center", ha="center", zorder=5)

    draw_arrow(ax, (34.8, 39.5), (34.8, 37.6), color=C_NAVY, lw=1.3, style="<|-|>")

    # L2: C++17 Core
    layer(29.0, 8.5, "核心层\nC++17", bar_fc=C_SLATE, fill=C_WHITE)
    core_items = [
        ("SipEngine", ["会话 / 录音"]),
        ("PacketSniffer", ["信令拦截钩子"]),
        ("VideoSink / QoS", ["StudioCam / 统计"]),
    ]
    cw, cg = 15.9, 0.8
    for i, (ct, cb) in enumerate(core_items):
        draw_card(ax, sx + i * (cw + cg), 29.8, cw, 6.9, ct, cb, fc=C_GRAY_BG, ec=C_SLATE, title_size=9.2, body_size=8.6, solid_header=False)

    draw_arrow(ax, (34.8, 28.9), (34.8, 27.0), color=C_NAVY, lw=1.3, style="<|-|>")

    # L3: PJSIP 2.18
    layer(15.4, 11.5, "协议栈\nPJSIP", bar_fc=C_NAVY, fill=C_NAVY_BG)
    draw_box(ax, sx, 23.4, 49.3, 2.7, fc=C_NAVY, ec="none", radius=0.4, zorder=4)
    ax.text(sx + 24.65, 24.75, "PJSUA-LIB · 注册 / 呼叫 / 媒体桥调度", fontsize=9.4, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", zorder=5)

    pj_items = [
        ("PJSIP", ["RFC 3261"]),
        ("PJMEDIA", ["H.264/Opus"]),
        ("PJNATH", ["ICE/TURN"]),
        ("PJLIB", ["网络/池"]),
    ]
    jw, jg = 11.8, 0.70
    for i, (jt, jb) in enumerate(pj_items):
        draw_card(ax, sx + i * (jw + jg), 16.1, jw, 6.6, jt, jb, fc=C_WHITE, ec=C_SLATE, title_size=9.1, body_size=8.5, solid_header=False)

    # L4: OS & Hardware
    layer(5.8, 8.2, "系统层\nOS", bar_fc=C_MUTED, fill=C_WHITE)
    os_items = [
        ("音视频采集", ["AVF / DShow"]),
        ("编解码渲染", ["OpenH264 / Qt"]),
        ("网络接口", ["UDP / TCP"]),
    ]
    for i, (ot, ob) in enumerate(os_items):
        draw_card(ax, sx + i * (cw + cg), 6.6, cw, 6.6, ot, ob, fc=C_GRAY_BG, ec=C_SLATE, title_size=9.1, body_size=8.6, solid_header=False)

    # Right: Server & Peer Topology
    draw_box(ax, 70.6, 4.8, 27.4, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(72.0, 49.0, "服务端与对端拓扑", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(
        ax, 71.8, 34.4, 25.0, 12.6, "SIP 服务器 (5060)",
        ["bupt_sip_server / 校内", "MD5 鉴权 · OPTIONS", "代理 · IVR 12345"],
        header_fill=C_NAVY, title_size=9.7, body_size=9.0,
    )
    draw_card(
        ax, 71.8, 20.0, 25.0, 12.0, "coturn (3478)",
        ["STUN 反射 (srflx)", "TURN 中继 49152-49300", "凭据 bupt:bupt2026"],
        header_fill=C_SLATE, title_size=9.7, body_size=9.0,
    )
    draw_card(
        ax, 71.8, 5.8, 25.0, 11.6, "对端终端 (3002)",
        ["本机双端 / 跨机联调", "支持代理与 P2P 直连", "双向 RTP / RTCP 流"],
        header_fill=C_NAVY_BG, header_text=C_NAVY, title_size=9.7, body_size=9.0,
    )

    # Inter-panel connections (clean 2-line labels so arrowheads are 100% visible)
    draw_arrow(ax, (61.2, 40.8), (71.7, 40.8), color=C_NAVY, lw=1.6, style="<|-|>", label="SIP\n5060", label_size=8.2)
    draw_arrow(ax, (61.2, 26.0), (71.7, 26.0), color=C_MUTED, lw=1.5, ls="--", style="<|-|>", label="STUN\nTURN", label_size=8.0)
    draw_arrow(ax, (61.2, 11.6), (71.7, 11.6), color=C_INK, lw=1.7, style="<|-|>", label="RTP\nRTCP", label_size=8.2)
    draw_arrow(ax, (84.3, 19.9), (84.3, 17.5), color=C_MUTED, lw=1.4, ls="--", style="<|-|>")
    ax.text(85.5, 18.7, "TURN 中继", fontsize=8.3, fontweight=FW_BOLD, color=C_MUTED, va="center", ha="left", zorder=6)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP/SDP 信令"),
            (C_INK, "solid", "RTP/RTCP 媒体"),
            (C_MUTED, "dashed", "STUN/TURN 穿透"),
        ],
        right_note="图 1 · 系统分层架构与通信拓扑",
    )
    return save_fig(fig, "01_system_architecture.png")


# ---------------------------------------------------------------------------
# 02. PJSIP 2.18 Module Dispatch & mod_bupt_sniffer
# ---------------------------------------------------------------------------

def gen_02_pjsip_message_dispatch() -> str:
    fig, ax = new_canvas("PJSIP 2.18 模块分发链与信令拦截机制")

    # Top Zone: Module Chain
    draw_box(ax, 2.0, 29.0, 96.0, 21.6, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 49.0, "PJSIP 模块分发链 (pjsip_endpt_register_module)", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_arrow(ax, (3.3, 46.2), (96.7, 46.2), color=C_NAVY, lw=1.7, label="RX 入站：传输层 → mod_bupt_sniffer 抓包 → 事务/对话层 → PJSUA 回调", label_size=8.8)

    mods = [
        (3.3, 15.6, "1. 传输层", C_SLATE, C_WHITE, ["UDP / TCP", "Socket 收发"]),
        (21.1, 15.6, "2. Endpoint", C_SLATE, C_WHITE, ["报文解析", "按优先级分发"]),
        (38.9, 22.0, "3. mod_bupt_sniffer", C_NAVY, C_NAVY_BG, ["优先级 TRANSPORT-1", "只读复制，返回 PJ_FALSE"]),
        (63.1, 16.0, "4. 事务/对话", C_SLATE, C_WHITE, ["状态机/重传", "SDP 协商"]),
        (81.3, 15.4, "5. PJSUA", C_SLATE, C_WHITE, ["reg / call", "pager 回调"]),
    ]
    for mx, mw, mt, mhf, mfc, mls in mods:
        lw = 1.6 if "sniffer" in mt else 1.0
        ec = C_NAVY if "sniffer" in mt else C_SLATE
        draw_card(ax, mx, 33.4, mw, 11.0, mt, mls, header_fill=mhf, fc=mfc, ec=ec, lw=lw, title_size=9.5, body_size=8.9)

    for x1, x2 in [(18.95, 21.05), (36.75, 38.85), (60.95, 63.05), (79.15, 81.25)]:
        draw_arrow(ax, (x1, 38.9), (x2, 38.9), color=C_SLATE, lw=1.3, style="<|-|>")

    draw_arrow(ax, (96.7, 31.1), (3.3, 31.1), color=C_MUTED, lw=1.5, ls="--", label="TX 出站：应用发起信令 → 事务封装 → sniffer 记录 TX → 传输层发出", label_size=8.8)

    # Bottom Zone: Cross-thread Bridge
    draw_box(ax, 2.0, 4.8, 45.2, 21.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 25.0, "PJSIP 后台线程 (pj_thread)", fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(ax, 3.3, 15.6, 42.6, 7.8, "SipPacketSniffer 抓包封装", ["提取原报文与源目的地址，构造 SipPacketRecord"], fc=C_WHITE, ec=C_NAVY, lw=1.2, title_size=9.6, body_size=8.9, solid_header=False)
    draw_card(ax, 3.3, 6.2, 42.6, 8.0, "SipEngine 回调适配层", ["封装注册、呼叫、媒体、IM 与 NAT 结果信号"], fc=C_WHITE, ec=C_SLATE, title_size=9.6, body_size=8.9, solid_header=False)

    # Thread boundary wall
    ax.plot([50.8, 50.8], [4.8, 26.4], color=C_INK, lw=1.4, ls="--", zorder=4)
    ax.text(50.8, 27.6, "线程边界", fontsize=8.8, fontweight=FW_BOLD, color=C_INK, va="center", ha="center",
            bbox=dict(boxstyle="round,pad=0.18", fc=C_WHITE, ec=C_SLATE, lw=0.8), zorder=6)

    # Center Bridge
    draw_card(ax, 54.0, 9.4, 16.4, 13.0, "跨线程队列", ["QMetaObject", "Queued", "Connection", "按值异步投递"], header_fill=C_NAVY, fc=C_NAVY_BG, ec=C_NAVY, title_size=9.6, body_size=8.9, zorder=5)

    # Right Qt GUI Thread
    draw_box(ax, 73.2, 4.8, 24.8, 21.8, fc=C_NAVY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(74.5, 25.0, "Qt 6 主事件线程", fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(ax, 74.5, 15.6, 22.2, 7.8, "诊断页信令抓包", ["过滤检索与原文高亮"], fc=C_WHITE, ec=C_SLATE, title_size=9.5, body_size=8.9, solid_header=False)
    draw_card(ax, 74.5, 6.2, 22.2, 8.0, "通话与消息界面", ["状态更新与历史落盘"], fc=C_WHITE, ec=C_SLATE, title_size=9.5, body_size=8.9, solid_header=False)

    # Connections
    draw_arrow(ax, (46.0, 33.3), (38.0, 23.6), color=C_NAVY, lw=1.5, ls="--", label="抓包钩子", label_pos=0.62, label_offset=(-5.5, 0.0), label_size=8.6)
    ax.plot([89.0, 89.0, 48.8, 48.8], [33.3, 27.6, 27.6, 10.2], color=C_MUTED, lw=1.4, ls="--", zorder=5)
    draw_arrow(ax, (48.8, 10.2), (46.0, 10.2), color=C_MUTED, lw=1.4, ls="--")
    ax.text(71.5, 27.6, "PJSUA 状态回调", fontsize=8.6, fontweight=FW_BOLD, color=C_MUTED, va="center", ha="center",
            bbox=dict(boxstyle="round,pad=0.15", fc=C_WHITE, ec="none"), zorder=7)

    draw_arrow(ax, (46.0, 19.5), (53.9, 19.5), color=C_NAVY, lw=1.5)
    draw_arrow(ax, (46.0, 11.4), (53.9, 11.4), color=C_SLATE, lw=1.5)
    draw_arrow(ax, (70.5, 19.5), (74.4, 19.5), color=C_NAVY, lw=1.5)
    draw_arrow(ax, (70.5, 11.4), (74.4, 10.6), color=C_SLATE, lw=1.5)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "RX 主链与抓包流"),
            (C_MUTED, "dashed", "TX 路径与异步回调"),
            (C_NAVY_BG, "box", "自定义拦截与队列桥接"),
        ],
        right_note="图 2 · PJSIP 模块分发与信令拦截",
    )
    return save_fig(fig, "02_pjsip_message_dispatch.png")


# ---------------------------------------------------------------------------
# 03. Audio/Video Media Pipeline & Qt Rendering
# ---------------------------------------------------------------------------

def gen_03_av_media_pipeline() -> str:
    fig, ax = new_canvas("音视频采集、编解码、传输与渲染流水线")

    # Track A: Video
    draw_box(ax, 2.0, 30.8, 96.0, 19.8, fc=C_NAVY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    draw_tag(ax, 3.2, 47.6, 26.5, 2.7, "视频通道 (H.264 / VP8)", fc=C_NAVY, fontsize=9.2)

    # Track B: Audio
    draw_box(ax, 2.0, 12.2, 96.0, 17.0, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    draw_tag(ax, 3.2, 26.2, 29.0, 2.7, "音频通道 (Opus / Speex / PCMU)", fc=C_SLATE, fontsize=9.2)

    # Center Vertical ICE/RTP Bus
    draw_box(ax, 44.8, 13.4, 13.4, 32.8, fc=C_WHITE, ec=C_NAVY, lw=1.5, radius=0.65, zorder=5)
    draw_tag(ax, 44.95, 43.2, 13.1, 2.9, "ICE/RTP 总线", fc=C_NAVY, fontsize=9.0, zorder=6)
    ax.text(51.5, 37.6, "视频 RTP\nH.264 / VP8", fontsize=9.0, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)
    ax.plot([46.4, 56.6], [33.2, 33.2], color=C_RULE, lw=1.0, ls="--", zorder=6)
    ax.text(51.5, 28.8, "PJNATH ICE\nHost / Srflx\nTURN Relay", fontsize=8.8, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", linespacing=1.32, zorder=7)
    ax.plot([46.4, 56.6], [24.2, 24.2], color=C_RULE, lw=1.0, ls="--", zorder=6)
    ax.text(51.5, 18.8, "音频 RTP\nDTMF 2833\nRTCP SR/RR", fontsize=9.0, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)

    # Video cards
    draw_card(ax, 3.2, 32.2, 18.0, 13.2, "1. 视频采集", ["Studio Cam", "AVF / DShow", "640×480 I420"], header_fill=C_NAVY, title_size=9.6, body_size=9.0)
    draw_card(ax, 23.6, 32.2, 18.8, 13.2, "2. 桥接与编码", ["Video Conf 桥", "OpenH264 / VT", "分路本地预览"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 60.6, 32.2, 17.0, 13.2, "3. 解码抽帧", ["H.264 / VP8", "VideoFrameSink", "I420 → RGB32"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 79.8, 32.2, 17.0, 13.2, "4. Qt 渲染", ["QtSink 嵌入", "远端 + PiP", "HUD 状态叠层"], header_fill=C_NAVY, title_size=9.6, body_size=9.0)

    for x1, x2 in [(21.25, 23.55), (42.45, 44.75), (58.25, 60.55), (77.65, 79.75)]:
        draw_arrow(ax, (x1, 38.8), (x2, 38.8), color=C_NAVY, lw=1.6)

    # Local PiP arc cleanly above cards
    draw_arrow(
        ax, (33.0, 45.5), (88.3, 45.5),
        color=C_MUTED, lw=1.4, ls="--", rad=-0.065,
        label="本地预览分路 (localVideoFrame → PiP)",
        label_pos=0.58, label_offset=(0.0, 2.85), label_size=8.6,
    )

    # Audio cards
    draw_card(ax, 3.2, 13.4, 18.0, 11.6, "1. 音频采集", ["CoreAudio", "WASAPI / Null", "AEC 回声消除"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 23.6, 13.4, 18.8, 11.6, "2. 桥接与编码", ["Audio Conf 桥", "Opus / PCMU", "RFC 2833 DTMF"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 60.6, 13.4, 17.0, 11.6, "3. 缓冲解码", ["Jitter Buffer", "PLC 丢包补偿", "还原 PCM 流"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 79.8, 13.4, 17.0, 11.6, "4. 播放录音", ["扬声器播放", "pjsua_recorder", "保存 WAV 录音"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)

    for x1, x2 in [(21.25, 23.55), (42.45, 44.75), (58.25, 60.55), (77.65, 79.75)]:
        draw_arrow(ax, (x1, 19.2), (x2, 19.2), color=C_INK, lw=1.6)

    # Bottom QoS Strip (fits cleanly inside X: 2..98 with comfortable margin)
    draw_box(ax, 2.0, 4.8, 96.0, 5.6, fc=C_WHITE, ec=C_SLATE, lw=0.95, radius=0.55, zorder=2)
    draw_tag(ax, 3.2, 6.2, 17.2, 2.8, "QoS 质量统计", fc=C_NAVY, fontsize=8.9)
    ax.text(22.2, 7.6, "MediaStatsCollector (500ms RTCP 采样) → 计算 RTT / 抖动 / 丢包 / 码率 → 诊断页",
            fontsize=8.9, color=C_INK, va="center", ha="left", zorder=4)
    draw_arrow(ax, (51.5, 13.3), (51.5, 10.5), color=C_NAVY, lw=1.5, ls="--")

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "视频媒体主链"),
            (C_INK, "solid", "音频媒体主链"),
            (C_MUTED, "dashed", "本地 PiP 预览与 RTCP 采集"),
        ],
        right_note="图 3 · 音视频媒体处理流水线",
    )
    return save_fig(fig, "03_av_media_pipeline.png")


# ---------------------------------------------------------------------------
# 04. NAT Taxonomy & Dual-Layer ICE/STUN/TURN Traversal
# ---------------------------------------------------------------------------

def gen_04_nat_traversal_ice() -> str:
    fig, ax = new_canvas("NAT 四种类型对比与双层内网穿透原理")

    # Left: 4 NAT Types
    draw_box(ax, 2.0, 4.8, 45.0, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 49.0, "RFC 3489 四种 NAT 类型对比", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    nat_rows = [
        (37.2, "1. Full Cone (完全锥型)", "STUN 直连", False, "映射恒定；任意外网主机均可回包"),
        (26.8, "2. Restricted (地址受限)", "ICE 打洞", False, "映射恒定；仅放行已通信外网 IP"),
        (16.4, "3. Port Restricted (端口受限)", "ICE 打洞", False, "映射恒定；须匹配外网 IP 与端口"),
        (6.0, "4. Symmetric (对称型 NAT)", "TURN 中继", True, "不同目标分配不同端口；须中继转发"),
    ]
    for ry, rtitle, rbadge, is_hard, rdesc in nat_rows:
        fill = C_NAVY_BG if is_hard else C_WHITE
        ec = C_NAVY if is_hard else C_SLATE
        draw_box(ax, 3.2, ry, 42.6, 9.2, fc=fill, ec=ec, lw=1.2 if is_hard else 0.95, radius=0.55, zorder=3)
        ax.text(4.6, ry + 6.6, rtitle, fontsize=9.6, fontweight=FW_BOLD, color=C_INK, va="center", ha="left", zorder=5)
        draw_tag(
            ax, 33.4, ry + 5.2, 11.2, 2.7, rbadge,
            fc=C_NAVY if is_hard else C_WHITE,
            ec=C_NAVY,
            tc=C_WHITE if is_hard else C_NAVY,
            fontsize=8.6, zorder=5,
        )
        ax.text(4.6, ry + 2.5, rdesc, fontsize=9.0, color=C_MUTED, va="center", ha="left", zorder=5)

    # Right: Dual-Layer Traversal
    draw_box(ax, 49.0, 4.8, 49.0, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(50.3, 49.0, "信令层 + 媒体层双层穿透架构", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    # Layer 1: Signaling
    draw_box(ax, 50.3, 32.6, 46.4, 14.4, fc=C_WHITE, ec=C_SLATE, lw=1.0, radius=0.6, zorder=2)
    ax.text(51.6, 45.2, "一、信令层穿透 (RFC 3581 + Contact 重写)", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=4)

    draw_card(ax, 51.4, 33.8, 13.4, 9.6, "内网终端", ["Via ;rport", "15s 保活"], fc=C_GRAY_BG, ec=C_SLATE, title_size=9.3, body_size=8.8, solid_header=False)
    draw_card(ax, 66.8, 33.8, 13.8, 9.6, "SIP 服务器", ["received/rport", "对称回源"], fc=C_NAVY_BG, ec=C_NAVY, title_size=9.3, body_size=8.8, solid_header=False)
    draw_card(ax, 82.6, 33.8, 13.0, 9.6, "Contact 重写", ["解析 200 OK", "更新绑定"], fc=C_GRAY_BG, ec=C_SLATE, title_size=9.3, body_size=8.8, solid_header=False)
    draw_arrow(ax, (64.85, 38.6), (66.75, 38.6), color=C_NAVY, lw=1.4, style="<|-|>")
    draw_arrow(ax, (80.65, 38.6), (82.55, 38.6), color=C_INK, lw=1.4)

    # Layer 2: Media ICE
    draw_box(ax, 50.3, 6.0, 46.4, 25.0, fc=C_WHITE, ec=C_SLATE, lw=1.0, radius=0.6, zorder=2)
    ax.text(51.6, 29.2, "二、媒体层穿透 (PJNATH ICE / STUN / TURN)", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=4)

    cands = [
        (51.4, "Host 候选", ["本地网卡"], C_SLATE),
        (66.8, "Srflx 候选", ["STUN 3478"], C_NAVY),
        (82.2, "Relay 候选", ["TURN 3478"], C_SLATE),
    ]
    for cx, ct, cl, ch in cands:
        draw_card(ax, cx, 20.6, 13.4, 7.0, ct, cl, header_fill=ch, title_size=9.2, body_size=8.8)

    draw_arrow(ax, (73.5, 20.5), (73.5, 18.6), color=C_INK, lw=1.4)
    draw_box(ax, 51.4, 13.8, 44.2, 4.7, fc=C_NAVY_BG, ec=C_NAVY, lw=0.95, radius=0.45, zorder=3)
    ax.text(73.5, 16.15, "SDP 交换 a=candidate  →  双向 STUN 连通性检查", fontsize=9.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", zorder=4)

    draw_arrow(ax, (63.5, 13.7), (62.0, 11.8), color=C_NAVY, lw=1.5)
    draw_arrow(ax, (83.5, 13.7), (85.0, 11.8), color=C_MUTED, lw=1.5, ls="--")

    draw_box(ax, 51.4, 7.0, 21.0, 4.7, fc=C_NAVY_BG, ec=C_NAVY, lw=1.1, radius=0.45, zorder=3)
    ax.text(61.9, 9.35, "P2P 直连 RTP (优先)", fontsize=9.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", zorder=4)

    draw_box(ax, 74.6, 7.0, 21.0, 4.7, fc=C_GRAY_BG, ec=C_SLATE, lw=1.0, ls="--", radius=0.45, zorder=3)
    ax.text(85.1, 9.35, "TURN 中继回退 (兜底)", fontsize=9.2, fontweight=FW_BOLD, color=C_INK, va="center", ha="center", zorder=4)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "主穿透路径"),
            (C_MUTED, "dashed", "TURN 中继回退"),
            (C_NAVY_BG, "box", "关键协商节点"),
        ],
        right_note="图 4 · NAT 类型与双层穿透原理",
    )
    return save_fig(fig, "04_nat_traversal_ice.png")


# ---------------------------------------------------------------------------
# 05. Complete SIP / SDP / RTP / RTCP Protocol Sequence
# ---------------------------------------------------------------------------

def gen_05_sip_protocol_sequence() -> str:
    fig, ax = new_canvas("完整 SIP / SDP / RTP / RTCP 通信时序图")

    # Panel A: Registration (X: 2.0..36.2)
    draw_box(ax, 2.0, 4.8, 34.2, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.2, 49.0, "A. MD5 注册鉴权与保活", fontsize=10.1, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    ax1, ax2 = 9.0, 29.2
    draw_tag(ax, ax1 - 5.8, 44.0, 11.6, 3.2, "终端 3001", fc=C_NAVY, fontsize=9.2)
    draw_tag(ax, ax2 - 6.0, 44.0, 12.0, 3.2, "服务器 5060", fc=C_SLATE, fontsize=9.2)
    ax.plot([ax1, ax1], [14.2, 43.9], color=C_RULE, lw=1.3, ls="--", zorder=2)
    ax.plot([ax2, ax2], [14.2, 43.9], color=C_RULE, lw=1.3, ls="--", zorder=2)

    def smsg(x1: float, x2: float, y: float, txt: str, col: str = C_INK, ls: str = "-", fs: float = 8.6) -> None:
        draw_arrow(ax, (x1, y), (x2, y), color=col, lw=1.45, ls=ls)
        ax.text(
            (x1 + x2) / 2.0, y + 0.5, txt,
            fontsize=fs, fontweight=FW_BOLD, color=col,
            va="bottom", ha="center",
            bbox=dict(boxstyle="round,pad=0.1", fc=C_GRAY_BG, ec="none", alpha=0.95),
            zorder=9,
        )

    smsg(ax1, ax2, 40.3, "1. REGISTER (rport)", C_NAVY)
    smsg(ax2, ax1, 35.6, "2. 401 (realm, MD5)", C_MUTED, ls="--")
    smsg(ax1, ax2, 30.9, "3. REGISTER (Auth)", C_NAVY)
    smsg(ax2, ax1, 26.2, "4. 200 OK (300s)", C_INK)
    smsg(ax2, ax1, 21.5, "5. OPTIONS 保活", C_MUTED)
    smsg(ax1, ax2, 16.8, "6. 200 OK", C_MUTED, ls="--")

    draw_box(ax, 3.2, 6.0, 31.8, 6.8, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.5, zorder=3)
    ax.text(19.1, 9.4, "内置 IVR 12345 测试分机\nINVITE → 200 → RTP → BYE",
            fontsize=8.6, color=C_INK, va="center", ha="center", linespacing=1.45, zorder=4)

    # Panel B: Proxied Call + Hold + IM + BYE (X: 38.4..98.0)
    draw_box(ax, 38.4, 4.8, 59.6, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(39.8, 49.0, "B. 代理音视频呼叫、Hold、IM/DTMF 与拆线", fontsize=10.1, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    bx1, bx2, bx3 = 46.2, 68.2, 90.2
    draw_tag(ax, bx1 - 6.0, 44.0, 12.0, 3.2, "主叫 3001", fc=C_NAVY, fontsize=9.2)
    draw_tag(ax, bx2 - 6.2, 44.0, 12.4, 3.2, "代理 5060", fc=C_SLATE, fontsize=9.2)
    draw_tag(ax, bx3 - 6.0, 44.0, 12.0, 3.2, "被叫 3002", fc=C_NAVY, fontsize=9.2)

    for bx in (bx1, bx2, bx3):
        ax.plot([bx, bx], [5.8, 43.9], color=C_RULE, lw=1.3, ls="--", zorder=2)

    smsg(bx1, bx2, 40.6, "1. INVITE (A/V SDP)", C_NAVY, fs=8.5)
    smsg(bx2, bx1, 37.0, "2. 100 Trying", C_MUTED, ls="--", fs=8.4)
    smsg(bx2, bx3, 37.0, "3. INVITE (+RR)", C_NAVY, fs=8.5)
    smsg(bx3, bx2, 33.4, "4. 180 Ringing", C_MUTED, ls="--", fs=8.4)
    smsg(bx2, bx1, 33.4, "4. 180 Ringing", C_MUTED, ls="--", fs=8.4)
    smsg(bx3, bx2, 29.8, "5. 200 OK (SDP)", C_INK, fs=8.5)
    smsg(bx2, bx1, 29.8, "5. 200 OK (SDP)", C_INK, fs=8.5)
    smsg(bx1, bx2, 26.2, "6. ACK (Route)", C_INK, fs=8.5)
    smsg(bx2, bx3, 26.2, "6. ACK", C_INK, fs=8.5)

    # Media band
    draw_box(ax, 40.4, 20.0, 55.6, 4.5, fc=C_NAVY_BG, ec=C_NAVY, lw=1.2, radius=0.45, zorder=5)
    draw_arrow(ax, (bx1, 23.1), (bx3, 23.1), color=C_NAVY, lw=1.7, style="<|-|>", zorder=6)
    ax.text(bx2, 21.3, "双向 RTP/RTCP (H.264 + Speex + DTMF 2833 · ICE/TURN)", fontsize=8.8, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", zorder=7)

    smsg(bx1, bx2, 16.4, "7. re-INVITE (Hold)", C_NAVY, fs=8.4)
    smsg(bx2, bx3, 16.4, "7. Hold / Resume + ACK", C_NAVY, fs=8.4)
    smsg(bx1, bx2, 12.2, "8. MESSAGE (IM)", C_INK, fs=8.4)
    smsg(bx2, bx3, 12.2, "8. MESSAGE → 200 OK", C_INK, fs=8.4)
    smsg(bx3, bx2, 7.6, "9. BYE → 200 OK", C_MUTED, fs=8.4)
    smsg(bx2, bx1, 7.6, "9. BYE → 200 OK (拆线)", C_MUTED, fs=8.4)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "请求与媒体协商"),
            (C_INK, "solid", "确认与即时消息"),
            (C_MUTED, "dashed", "临时响应 / 鉴权挑战 / 拆线"),
        ],
        right_note="图 5 · 完整 SIP/SDP/RTP 通信时序",
    )
    return save_fig(fig, "05_sip_protocol_sequence.png")


# ---------------------------------------------------------------------------
# 06. GitFlow Collaboration & Windows x64 MSVC CI/CD Pipeline
# ---------------------------------------------------------------------------

def gen_06_dev_gitflow_cicd() -> str:
    fig, ax = new_canvas("GitFlow 两人协作与 Windows MSVC 自动构建流水线")

    # Top Panel: GitFlow
    draw_box(ax, 2.0, 29.6, 96.0, 21.0, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 49.0, "两人小组 GitFlow 分支模型与代码评审", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    lanes = [
        (45.1, "main", "发布主干", C_NAVY),
        (40.7, "develop", "集成分支", C_SLATE),
        (36.3, "feat/core", "成员 A (核心)", C_NAVY),
        (31.9, "feat/ui & srv", "成员 B (界面/服务端)", C_SLATE),
    ]
    for y, bname, role, col in lanes:
        draw_tag(ax, 3.2, y - 1.3, 14.8, 2.6, bname, fc=col, fontsize=8.8, zorder=4)
        ax.text(18.8, y, role, fontsize=8.8, color=C_MUTED, va="center", ha="left", zorder=4)
        ax.plot([36.8, 95.8], [y, y], color=C_RULE, lw=1.6, zorder=2)

    def cnode(x: float, y: float, col: str, label: str = "", dy: float = 1.75) -> None:
        ax.add_patch(Circle((x, y), 0.78, fc=C_WHITE, ec=col, lw=2.0, zorder=8))
        ax.add_patch(Circle((x, y), 0.30, fc=col, ec="none", zorder=9))
        if label:
            ax.text(
                x, y + dy, label, fontsize=8.6, fontweight=FW_BOLD, color=col,
                va="center", ha="center",
                bbox=dict(boxstyle="round,pad=0.14", fc=C_GRAY_BG, ec="none", alpha=0.95),
                zorder=10,
            )

    cnode(38.6, 45.1, C_NAVY, "v0.1")
    cnode(42.5, 40.7, C_SLATE, "基线")
    draw_arrow(ax, (39.1, 44.5), (41.9, 41.3), color=C_SLATE, lw=1.4, zorder=5)

    ax.plot([42.5, 45.2, 50.0], [40.0, 36.3, 36.3], color=C_NAVY, lw=1.6, zorder=4)
    ax.plot([42.5, 45.2, 50.0], [40.0, 31.9, 31.9], color=C_SLATE, lw=1.6, zorder=4)

    cnode(50.6, 36.3, C_NAVY, "SipEngine")
    cnode(61.2, 36.3, C_NAVY, "Sniffer/Sink")
    ax.plot([50.6, 69.5], [36.3, 36.3], color=C_NAVY, lw=1.8, zorder=4)

    cnode(50.6, 31.9, C_SLATE, "Qt6 五页")
    cnode(61.2, 31.9, C_SLATE, "SIP/TURN")
    ax.plot([50.6, 69.5], [31.9, 31.9], color=C_SLATE, lw=1.8, zorder=4)

    draw_arrow(ax, (69.5, 36.3), (73.0, 40.0), color=C_NAVY, lw=1.4, zorder=5)
    draw_arrow(ax, (69.5, 31.9), (73.4, 39.5), color=C_SLATE, lw=1.4, zorder=5)
    draw_tag(ax, 72.0, 39.3, 11.4, 2.8, "PR 评审", fc=C_NAVY_BG, ec=C_NAVY, tc=C_NAVY, fontsize=8.8, zorder=9)

    ax.plot([43.2, 85.8], [40.7, 40.7], color=C_SLATE, lw=1.8, zorder=4)
    cnode(86.2, 40.7, C_SLATE, "联调", dy=-2.0)
    draw_arrow(ax, (86.8, 41.3), (90.3, 44.5), color=C_NAVY, lw=1.7, zorder=5)

    ax.plot([39.3, 94.6], [45.1, 45.1], color=C_NAVY, lw=2.0, zorder=4)
    cnode(91.2, 45.1, C_NAVY, "v1.0.0")

    draw_arrow(
        ax, (91.2, 44.2), (91.2, 27.6),
        color=C_NAVY, lw=1.6, ls="--",
        label="Push 触发 CI", label_pos=0.60, label_offset=(-8.4, 0.0), label_size=8.6,
    )

    # Bottom Panel: GitHub Actions Windows CI
    draw_box(ax, 2.0, 4.8, 96.0, 23.0, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 26.2, "GitHub Actions Windows x64 自动构建 (.github/workflows/build-windows.yml)", fontsize=9.8, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    stages = [
        (3.2, "1. 工具链", C_SLATE, C_WHITE, ["Qt 6 MSVC", "CMake/Ninja"]),
        (22.1, "2. 依赖/PJSIP", C_SLATE, C_WHITE, ["vcpkg H264", "PJSIP 2.18"]),
        (41.0, "3. 客户端编译", C_NAVY, C_WHITE, ["MSVC Release", "生成 .exe"]),
        (59.9, "4. 绿色打包", C_SLATE, C_WHITE, ["windeployqt", "收集 DLL"]),
        (78.8, "5. 自检发布", C_NAVY, C_NAVY_BG, ["--self-test 0", "win64.zip"]),
    ]
    sw = 16.8
    for i, (sx, st, shf, sfc, sl) in enumerate(stages):
        draw_card(ax, sx, 11.8, sw, 12.2, st, sl, header_fill=shf, fc=sfc, ec=C_NAVY if i == 4 else C_SLATE, title_size=9.4, body_size=8.9)
        if i < len(stages) - 1:
            draw_arrow(ax, (sx + sw + 0.15, 17.9), (stages[i + 1][0] - 0.15, 17.9), color=C_NAVY, lw=1.5)

    draw_box(ax, 3.2, 6.0, 93.6, 4.2, fc=C_WHITE, ec=C_RULE, lw=0.9, radius=0.45, zorder=3)
    ax.text(50.0, 8.1, "双平台交付：本地 macOS ARM64 (Clang + Qt 6.12)  →  云端 Windows x64 (MSVC 2022 免安装版)",
            fontsize=9.2, color=C_INK, va="center", ha="center", zorder=4)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "主干与构建流水线"),
            (C_SLATE, "solid", "特性开发分支"),
            (C_NAVY, "dashed", "推送触发自动构建"),
        ],
        right_note="图 6 · 协作开发与跨平台 CI/CD",
    )
    return save_fig(fig, "06_dev_gitflow_cicd.png")


def main() -> int:
    for fn in (
        gen_01_system_architecture,
        gen_02_pjsip_message_dispatch,
        gen_03_av_media_pipeline,
        gen_04_nat_traversal_ice,
        gen_05_sip_protocol_sequence,
        gen_06_dev_gitflow_cicd,
    ):
        out = fn()
        print(f"Generated: {out} ({os.path.getsize(out) / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
