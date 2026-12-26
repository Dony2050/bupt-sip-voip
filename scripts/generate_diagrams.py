#!/usr/bin/env python3
"""Rebuild the architecture figures and quantitative exhibits in the Chinese report.

Run after scripts/build_evidence.py --recheck. Needs matplotlib, numpy,
a Chinese font and TShark. Never creates or changes a packet capture.
"""

from __future__ import annotations

import os
import hashlib
import wave
from pathlib import Path

import numpy as np
from build_evidence import load_verified
from analyze_pcaps import find_tshark
from lab_packets import analyze, dissect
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
    "Microsoft YaHei",
    "Noto Sans CJK SC",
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
DPI = 320


# ---------------------------------------------------------------------------
# Compact 100 x 58.33 Grid Helpers (7.2 x 4.2 in @ 320 DPI)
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
        ("SipTrace", ["信令记录与脱敏"]),
        ("VideoSink / QoS", ["StudioCam / 统计"]),
    ]
    cw, cg = 15.9, 0.8
    for i, (ct, cb) in enumerate(core_items):
        draw_card(ax, sx + i * (cw + cg), 29.8, cw, 6.9, ct, cb, fc=C_GRAY_BG, ec=C_SLATE, title_size=9.2, body_size=8.6, solid_header=False)

    draw_arrow(ax, (34.8, 28.9), (34.8, 27.0), color=C_NAVY, lw=1.3, style="<|-|>")

    # L3: PJSIP 2.18
    layer(15.4, 11.5, "协议栈\nPJSIP", bar_fc=C_NAVY, fill=C_NAVY_BG)
    draw_box(ax, sx, 23.4, 49.3, 2.7, fc=C_NAVY, ec="none", radius=0.4, zorder=4)
    ax.text(sx + 24.65, 24.75, "PJSUA-LIB  注册、呼叫与媒体桥调度", fontsize=9.4, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", zorder=5)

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
        ("媒体设备", ["音频 / 摄像头"]),
        ("网络接口", ["UDP / TCP"]),
    ]
    for i, (ot, ob) in enumerate(os_items):
        draw_card(ax, sx + i * (cw + cg), 6.6, cw, 6.6, ot, ob, fc=C_GRAY_BG, ec=C_SLATE, title_size=9.1, body_size=8.6, solid_header=False)

    # Right: Server & Peer Topology
    draw_box(ax, 70.6, 4.8, 27.4, 45.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(72.0, 49.0, "服务端与对端拓扑", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(
        ax, 71.8, 34.4, 25.0, 12.6, "SIP 服务器 (5060)",
        ["本地 Python 测试床", "Digest 注册与 OPTIONS", "分机代理与语音 IVR"],
        header_fill=C_NAVY, title_size=9.7, body_size=9.0,
    )
    draw_card(
        ax, 71.8, 20.0, 25.0, 12.0, "coturn (3478)",
        ["STUN 地址映射", "TURN 中继候选", "按授权转发媒体"],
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
        right_note="测试床使用默认端口",
    )
    return save_fig(fig, "01_system_architecture.png")


# ---------------------------------------------------------------------------
# 02. PJSIP 2.18 Module Dispatch & mod_bupt_sniffer
# ---------------------------------------------------------------------------

def gen_02_pjsip_message_dispatch() -> str:
    fig, ax = new_canvas("PJSIP 模块分发和 Qt 事件投递")

    # Top Zone: Module Chain
    draw_box(ax, 2.0, 29.0, 96.0, 21.6, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 49.0, "PJSIP 模块分发链 (pjsip_endpt_register_module)", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_arrow(ax, (3.3, 46.2), (96.7, 46.2), color=C_NAVY, lw=1.7, label="接收路径　传输层 → 只读信令记录 → 事务与对话 → PJSUA 回调", label_size=8.8)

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

    draw_arrow(ax, (96.7, 31.1), (3.3, 31.1), color=C_MUTED, lw=1.5, ls="--", label="发送路径　应用发起请求 → 事务封装 → 记录信令 → 传输层发出", label_size=8.8)

    # Bottom Zone: Cross-thread Bridge
    draw_box(ax, 2.0, 4.8, 45.2, 21.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.3, 25.0, "PJSIP 回调上下文", fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(ax, 3.3, 15.6, 42.6, 7.8, "SipPacketSniffer 信令记录", ["提取地址、事务和 SDP 摘要，隐藏鉴权头与私信"], fc=C_WHITE, ec=C_NAVY, lw=1.2, title_size=9.6, body_size=8.9, solid_header=False)
    draw_card(ax, 3.3, 6.2, 42.6, 8.0, "SipEngine 回调适配层", ["复制注册、呼叫、媒体和消息事件参数"], fc=C_WHITE, ec=C_SLATE, title_size=9.6, body_size=8.9, solid_header=False)

    # Thread boundary wall
    ax.plot([50.8, 50.8], [4.8, 26.4], color=C_INK, lw=1.4, ls="--", zorder=4)
    ax.text(50.8, 27.6, "线程边界", fontsize=8.8, fontweight=FW_BOLD, color=C_INK, va="center", ha="center",
            bbox=dict(boxstyle="round,pad=0.18", fc=C_WHITE, ec=C_SLATE, lw=0.8), zorder=6)

    # Center Bridge
    draw_card(ax, 54.0, 9.4, 16.4, 13.0, "跨线程队列", ["QMetaObject", "Queued", "Connection", "按值异步投递"], header_fill=C_NAVY, fc=C_NAVY_BG, ec=C_NAVY, title_size=9.6, body_size=8.9, zorder=5)

    # Right Qt GUI Thread
    draw_box(ax, 73.2, 4.8, 24.8, 21.8, fc=C_NAVY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(74.5, 25.0, "Qt 6 主事件线程", fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(ax, 74.5, 15.6, 22.2, 7.8, "诊断页信令列表", ["会话过滤与请求关联"], fc=C_WHITE, ec=C_SLATE, title_size=9.5, body_size=8.9, solid_header=False)
    draw_card(ax, 74.5, 6.2, 22.2, 8.0, "通话与消息界面", ["状态更新与历史落盘"], fc=C_WHITE, ec=C_SLATE, title_size=9.5, body_size=8.9, solid_header=False)

    # Connections
    draw_arrow(ax, (46.0, 33.3), (38.0, 23.6), color=C_NAVY, lw=1.5, ls="--", label="只读观察", label_pos=0.62, label_offset=(-5.5, 0.0), label_size=8.6)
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
            (C_NAVY, "solid", "接收与记录"),
            (C_MUTED, "dashed", "TX 路径与异步回调"),
            (C_NAVY_BG, "box", "跨线程队列"),
        ],
        right_note="应用记录与网卡抓包分开",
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
    draw_tag(ax, 3.2, 26.2, 29.0, 2.7, "音频 (Opus / Speex / G.711)", fc=C_SLATE, fontsize=9.2)

    # Center Vertical ICE/RTP Bus
    draw_box(ax, 44.8, 13.4, 13.4, 32.8, fc=C_WHITE, ec=C_NAVY, lw=1.5, radius=0.65, zorder=5)
    draw_tag(ax, 44.95, 43.2, 13.1, 2.9, "网络传输", fc=C_NAVY, fontsize=9.0, zorder=6)
    ax.text(51.5, 37.6, "视频 RTP\nH.264 / VP8", fontsize=9.0, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)
    ax.plot([46.4, 56.6], [33.2, 33.2], color=C_RULE, lw=1.0, ls="--", zorder=6)
    ax.text(51.5, 28.8, "PJNATH ICE\nHost / Srflx\nTURN Relay", fontsize=8.8, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", linespacing=1.32, zorder=7)
    ax.plot([46.4, 56.6], [24.2, 24.2], color=C_RULE, lw=1.0, ls="--", zorder=6)
    ax.text(51.5, 18.8, "音频 RTP\nDTMF 4733\nRTCP SR/RR", fontsize=9.0, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)

    # Video cards
    draw_card(ax, 3.2, 32.2, 18.0, 13.2, "1. 视频采集", ["Studio Cam", "AVF / DShow", "640×480 I420"], header_fill=C_NAVY, title_size=9.6, body_size=9.0)
    draw_card(ax, 23.6, 32.2, 18.8, 13.2, "2. 桥接与编码", ["视频会议桥", "H.264 / VP8", "分路本地预览"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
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
    draw_card(ax, 3.2, 13.4, 18.0, 11.6, "1. 音频采集", ["声卡或测试音", "PCM 输入", "桥上调节增益"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 23.6, 13.4, 18.8, 11.6, "2. 桥接与编码", ["音频会议桥", "协商编码", "RFC 4733 按键"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 60.6, 13.4, 17.0, 11.6, "3. 缓冲解码", ["Jitter Buffer", "PLC 丢包补偿", "还原 PCM 流"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)
    draw_card(ax, 79.8, 13.4, 17.0, 11.6, "4. 播放录音", ["扬声器播放", "pjsua_recorder", "保存 WAV 录音"], header_fill=C_SLATE, title_size=9.6, body_size=9.0)

    for x1, x2 in [(21.25, 23.55), (42.45, 44.75), (58.25, 60.55), (77.65, 79.75)]:
        draw_arrow(ax, (x1, 19.2), (x2, 19.2), color=C_INK, lw=1.6)

    # Bottom QoS Strip (fits cleanly inside X: 2..98 with comfortable margin)
    draw_box(ax, 2.0, 4.8, 96.0, 5.6, fc=C_WHITE, ec=C_SLATE, lw=0.95, radius=0.55, zorder=2)
    draw_tag(ax, 3.2, 6.2, 17.2, 2.8, "QoS 质量统计", fc=C_NAVY, fontsize=8.9)
    ax.text(22.2, 7.6, "每 500 ms 读取流统计，按实际时间差计算码率，显示最近的 RTCP 采样",
            fontsize=8.9, color=C_INK, va="center", ha="left", zorder=4)
    draw_arrow(ax, (51.5, 13.3), (51.5, 10.5), color=C_NAVY, lw=1.5, ls="--")

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "视频媒体主链"),
            (C_INK, "solid", "音频媒体主链"),
            (C_MUTED, "dashed", "本地 PiP 预览与 RTCP 采集"),
        ],
        right_note="ICE 按账号配置启用",
    )
    return save_fig(fig, "03_av_media_pipeline.png")


def sequence_chart(case):
    """One observation per message, without treating two proxy hops as one."""
    inv = next(record for record in case["sip"] if record["method"] == "INVITE")
    fwd = next(record for record in case["sip"] if record.get("callId") == inv["callId"]
               and record["method"] == "INVITE" and not record["status"] and record["src"] == inv["dst"])
    lanes = {inv["src"]: 20, inv["dst"]: 56, fwd["dst"]: 92}
    rows = [r for r in case["sip"] if r["callId"] == inv["callId"] and
            (r["method"] == "BYE" or (r["method"] in ("ACK", "INVITE") and r["cseq"] == inv["cseq"]))]
    fig, ax = new_canvas("代理呼叫的建立与拆线")
    for (address, x), name in zip(lanes.items(), ("主叫 3001", "SIP 代理", "被叫 3002")):
        ax.text(x, 48.8, name, ha="center", fontsize=10, color=C_NAVY, fontweight=FW_BOLD)
        ax.text(x, 46.6, "端口 " + address.split(":")[-1], ha="center", fontsize=8.5, color=C_MUTED)
        ax.plot([x, x], [4.8, 46], lw=.9, color=C_RULE, zorder=0)
    ax.text(2.0, 46.6, "帧号", fontsize=9.2, color=C_MUTED)
    split = next(i for i, r in enumerate(rows) if r["method"] == "BYE")
    step = 38.9 / (len(rows) + .5)
    for i, r in enumerate(rows):
        y = 44.6 - (i + (1.5 if i >= split else 0)) * step
        if i == split:
            ax.text(55, y+1.32*step, "中间省略媒体、消息、按键和两次重邀请", fontsize=8.5,
                    color=C_MUTED, ha="center", va="center", bbox=dict(color="white", pad=0))
        ax.text(2.0, y, "#" + str(r["frame"]), va="center", color=C_MUTED, fontsize=8.4)
        label = str(r["status"]) + " " + r["method"] if r["status"] else r["method"]
        if "sdp" in r:
            label += " + SDP"
        draw_arrow(ax, (lanes[r["src"]], y), (lanes[r["dst"]], y),
                   color=C_SLATE if r["status"] else C_NAVY, lw=1,
                   style="-|>", ls="--" if r["status"] else "-", label=label, label_size=8)
    draw_footer(ax, [(C_NAVY, "solid", "请求"), (C_SLATE, "dashed", "响应")],
                right_note="03 号文件，按帧排序，纵轴非等时刻度")
    return save_fig(fig, "04_proxy_signals.png")


def style_axes(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#98A5B0")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E1E6EB", lw=.6)
    ax.tick_params(length=2, labelsize=9, colors=C_SLATE)


def interruption_chart(data, folder):
    forward = next(item for item in data["captures"].values() if item["filename"].endswith("13_loss_sender.pcapng"))
    at_peer = next(item for item in data["captures"].values() if item["filename"].endswith("14_loss_receiver.pcapng"))
    observations = []
    for capture in (forward, at_peer):
        _, packets = dissect(find_tshark(), folder / capture["filename"])
        frames = {}
        analyze(packets, frames)
        observations.append({key[1]: value[0] for key, value in frames.items()})
        if capture is forward:
            packets_tx = packets
            clock = {hashlib.sha256(p.data).digest(): p.us*1e-6 for p in packets}
    sender, receiver = observations
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 4.5), dpi=DPI, sharex=True)
    fig.subplots_adjust(left=.105, right=.965, top=.84, bottom=.15, hspace=.45)
    for ax, (kind, title) in zip(axes, [("audio", "音频"), ("video", "视频")]):
        stream = next(s for s in data["linkComparison"]["streams"] if s["kind"] == kind and s["user"] == "3002")
        # Derive times by re-decoding matching RTP data, not by sampling a drawing.
        hashes = {hashlib.sha256(p.data).digest() for p in packets_tx if len(p.data)>=12 and
                  int.from_bytes(p.data[8:12], "big") == stream["ssrc"] and p.data[0] >> 6 == 2 and
                  not 192 <= p.data[1] <= 223}
        hashes &= sender.keys()
        ordered = sorted(hashes, key=clock.get)
        seen = [p in receiver for p in ordered]
        if (len(ordered),sum(seen)) != (stream["sent"],stream["received"]):
            raise ValueError("Unexpected RTP membership in comparison plot")
        times = [clock[p] for p in ordered]
        ax.step(times, np.arange(1, len(ordered)+1), where="post", lw=1.75, c=C_NAVY, label="3002 发送")
        ax.step(times, np.cumsum(seen), where="post", lw=1.7, ls="--", c="#047D70", label="3001 收到")
        absent = [t for t, arrived in zip(times,seen) if not arrived]
        ax.axvspan(min(absent), max(absent), color="#F9DDCF", alpha=.65, lw=0, label="未在接收侧匹配")
        ax.set_title(f"{title}    发送 {len(ordered)}，收到 {sum(seen)}，差 {len(absent)} 包", loc="left", fontsize=10.3, color=C_INK)
        ax.set_ylabel("累计包数", fontsize=9.8)
        ax.set_ylim(bottom=0)
        style_axes(ax)
    axes[1].set_xlabel("按发送侧到达时间对齐（相对 13 号文件起点，秒）", fontsize=9.5)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False, fontsize=9.7)
    return save_fig(fig, "05_interruption.png")


def tone_chart(data, folder):
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9), dpi=DPI, sharey=True)
    fig.subplots_adjust(left=.115, right=.98, top=.84, bottom=.18, wspace=.14)
    for ax, (key, name) in zip(axes, (("recording", "双方通话时录制"), ("muted_at_receiver", "3001 静音后在 3002 录制"))):
        recording = data["recordings"][key]
        with wave.open(str(folder / recording["filename"]), "rb") as src:
            rate = src.getframerate()
            samples = rate // 10
            src.setpos((src.getnframes() - samples*6)//2)
            blocks = np.frombuffer(src.readframes(samples*6), dtype="<i2").reshape((6, samples))
        amps = np.abs(np.fft.rfft(blocks))*2 / samples
        spectrum = amps.mean(axis=0)
        freqs = np.fft.rfftfreq(samples, 1 / rate)
        ax.plot(freqs, spectrum, color=C_NAVY, lw=1.15)
        for hz in [440, 660]:
            y = spectrum[hz//10]
            if abs(recording[str(hz)] - y) > 0.006:
                raise ValueError("WAV projection and FFT disagree")
            ax.scatter([hz],[y],s=14,color="#047D70", zorder=5)
            ax.text(hz,y+260,str(hz)+" Hz",ha="center",fontsize=8.4,color=C_SLATE)
        ax.set_xlabel("频率（Hz）", fontsize=9.4)
        ax.set_title(name, fontsize=10.5, loc="left", color=C_INK)
        ax.set_xlim(100,1000)
        ax.set_ylim(-100, 6500)
        style_axes(ax)
    axes[0].set_ylabel("平均幅值（PCM 计数）", fontsize=9.5)
    return save_fig(fig, "06_audio_spectrum.png")


if __name__ == "__main__":
    folder = Path(ROOT_DIR) / "captures"
    data = load_verified(folder)
    for generator in (gen_01_system_architecture, gen_02_pjsip_message_dispatch, gen_03_av_media_pipeline):
        print(generator())
    print(sequence_chart(data["captures"]["03_proxy_av_hold_im_dtmf"]))
    print(interruption_chart(data, folder))
    print(tone_chart(data, folder))
