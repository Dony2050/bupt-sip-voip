#!/usr/bin/env python3
"""
Generate 6 minimalist, high-readability academic engineering diagrams (300 DPI)
for the BUPT Computer Networks VoIP/SIP Audio & Video Communication Project.

Design specifications:
  - Compact 10.5 x 5.8 inch canvas @ 300 DPI (3150 x 1740 px) for 1:1 legibility
    in both 16:9 PowerPoint slides and A4 Word reports.
  - Restrained BUPT academic palette: Deep Navy #1B3B6F, Steel Blue #2E6DA4,
    Soft Ice #F0F5FA, Neutral Slate #1F2937/#4B5563/#CBD5E1, plus at most two
    muted semantic accents (Teal #0F766E for RTP media, Amber #B45309 for NAT/STUN).
  - Large crisp typography: titles 14.5pt, headers 11-11.5pt, body 9.5-10.5pt.

Run with:
  /Users/dony/Project/计网/.venv/bin/python -W error scripts/generate_diagrams.py
"""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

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

# Restrained BUPT Academic Palette
C_NAVY = "#1B3B6F"
C_STEEL = "#2E6DA4"
C_ICE = "#F0F5FA"
C_SUB = "#F8FAFC"
C_WHITE = "#FFFFFF"

C_INK = "#1F2937"
C_MUTED = "#4B5563"
C_LINE = "#CBD5E1"
C_RULE = "#E2E8F0"

# Muted semantic accents (used sparingly for media / NAT distinction)
C_TEAL = "#0F766E"
C_TEAL_BG = "#F0FDFA"
C_TEAL_BD = "#99F6E4"

C_AMBER = "#B45309"
C_AMBER_BG = "#FFFBEB"
C_AMBER_BD = "#FDE68A"

FW_BOLD = 600  # PingFang SC Semibold
FW_REG = 400


# ---------------------------------------------------------------------------
# Compact 100 x 55.2 Grid Helpers (10.5 x 5.8 in @ 300 DPI)
# ---------------------------------------------------------------------------

def new_canvas(title: str, subtitle: str) -> Tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(10.5, 5.8), dpi=300, facecolor=C_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 55.2)
    ax.axis("off")
    ax.set_facecolor(C_WHITE)

    # Clean academic top rule + left navy accent bar
    ax.add_patch(
        FancyBboxPatch(
            (2.0, 50.0),
            0.75,
            3.7,
            boxstyle="round,pad=0.0,rounding_size=0.25",
            fc=C_NAVY,
            ec="none",
            zorder=2,
        )
    )
    ax.text(
        3.6,
        52.45,
        title,
        fontsize=14.5,
        fontweight=FW_BOLD,
        color=C_NAVY,
        va="center",
        ha="left",
        zorder=3,
    )
    ax.text(
        3.6,
        50.25,
        subtitle,
        fontsize=9.2,
        fontweight=FW_REG,
        color=C_MUTED,
        va="center",
        ha="left",
        zorder=3,
    )
    ax.plot([2.0, 98.0], [48.7, 48.7], color=C_RULE, lw=1.0, zorder=1)
    return fig, ax


def draw_footer(
    ax: plt.Axes,
    items: List[Tuple[str, str, str]],
    right_note: str = "",
) -> None:
    ax.plot([2.0, 98.0], [3.4, 3.4], color=C_RULE, lw=0.9, zorder=1)
    x = 2.2
    for color, style, label in items:
        if style == "box":
            ax.add_patch(
                FancyBboxPatch(
                    (x, 1.15),
                    1.6,
                    1.1,
                    boxstyle="round,pad=0.0,rounding_size=0.2",
                    fc=color,
                    ec="none",
                    zorder=2,
                )
            )
            x += 2.2
        else:
            ls = "--" if style == "dashed" else "-"
            ax.plot([x, x + 2.8], [1.7, 1.7], color=color, lw=2.0, ls=ls, zorder=2)
            x += 3.4
        ax.text(x, 1.7, label, fontsize=8.8, color=C_MUTED, va="center", ha="left", zorder=2)
        adv = sum(1.18 if ord(ch) > 127 else 0.65 for ch in label)
        x += adv + 2.5

    if right_note:
        ax.text(98.0, 1.7, right_note, fontsize=8.6, color=C_MUTED, va="center", ha="right", zorder=2)


def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    fc: str = C_WHITE,
    ec: str = C_LINE,
    lw: float = 1.0,
    radius: float = 0.6,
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
            boxstyle=f"round,pad=0.0,rounding_size={min(h * 0.4, 0.55)}",
            fc=fc,
            ec=ec,
            lw=0.9 if ec != "none" else 0.0,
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
    accent: str = C_NAVY,
    fc: str = C_WHITE,
    ec: str = C_LINE,
    title_size: float = 10.2,
    body_size: float = 9.2,
    top_strip: bool = True,
    zorder: int = 3,
) -> None:
    draw_box(ax, x, y, w, h, fc=fc, ec=ec, lw=1.05, radius=0.55, zorder=zorder)
    if top_strip:
        strip_h = min(2.4, h * 0.34)
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.08, y + h - strip_h - 0.06),
                w - 0.16,
                strip_h,
                boxstyle="round,pad=0.0,rounding_size=0.4",
                fc=accent,
                ec="none",
                zorder=zorder + 1,
            )
        )
        ax.text(
            x + w / 2.0,
            y + h - strip_h / 2.0 - 0.06,
            title,
            fontsize=title_size,
            fontweight=FW_BOLD,
            color=C_WHITE,
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        mid_y = (y + 0.15 + (y + h - strip_h - 0.12)) / 2.0
    else:
        # Thin top accent rule inside white card (clean academic style)
        ax.plot([x + 0.5, x + w - 0.5], [y + h - 0.12, y + h - 0.12], color=accent, lw=2.4, solid_capstyle="round", zorder=zorder + 1)
        ax.text(
            x + w / 2.0,
            y + h - 1.55,
            title,
            fontsize=title_size,
            fontweight=FW_BOLD,
            color=accent,
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        mid_y = (y + 0.25 + (y + h - 2.7)) / 2.0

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
            linespacing=1.35,
            zorder=zorder + 2,
        )


def draw_arrow(
    ax: plt.Axes,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color: str = C_STEEL,
    lw: float = 1.6,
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
            mutation_scale=11,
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
            bbox=dict(boxstyle="round,pad=0.18", fc=C_WHITE, ec="none", alpha=0.95),
            zorder=zorder + 2,
        )


def save_fig(fig: plt.Figure, filename: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=300, facecolor=C_WHITE)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# 01. System Architecture & Communication Topology
# ---------------------------------------------------------------------------

def gen_01_system_architecture() -> str:
    fig, ax = new_canvas(
        "BUPT-SipPhone 系统分层架构与通信拓扑",
        "Client Layered Architecture (Qt 6 + C++17 + PJSIP 2.18) & SIP/STUN/TURN/Peer Topology",
    )

    # Left client zone
    draw_box(ax, 2.0, 4.6, 62.0, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 45.7, "BUPT-SipPhone 客户端软件架构 (macOS ARM64 / Windows x64)", fontsize=10.5, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    def layer_row(y: float, h: float, tag: str, fill: str = C_ICE, bar: str = C_NAVY) -> None:
        draw_box(ax, 3.0, y, 60.0, h, fc=fill, ec=C_LINE, lw=0.9, radius=0.5, zorder=2)
        draw_box(ax, 3.0, y, 5.0, h, fc=bar, ec="none", radius=0.45, zorder=3)
        ax.text(5.5, y + h / 2.0, tag, fontsize=9.2, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", linespacing=1.25, zorder=4)

    # L1: Qt 6 5-Page GUI
    layer_row(36.2, 7.8, "表现层\nQt 6", fill=C_ICE, bar=C_NAVY)
    l1_items = [
        ("通话舞台", ["音视频 / PiP"]),
        ("拨号联系人", ["通讯录 / DTMF"]),
        ("即时消息", ["SIP IM 会话"]),
        ("网络诊断", ["QoS / 信令"]),
        ("账号设置", ["预设 / NAT"]),
    ]
    w1, g1, sx = 10.1, 0.7, 8.8
    for i, (t, b) in enumerate(l1_items):
        draw_card(ax, sx + i * (w1 + g1), 37.0, w1, 6.2, t, b, accent=C_NAVY, title_size=9.5, body_size=8.6, top_strip=False)

    # Connector L1 <-> L2
    draw_arrow(ax, (35.5, 36.15), (35.5, 34.45), color=C_STEEL, lw=1.4, style="<|-|>")
    ax.text(49.0, 35.3, "Qt::QueuedConnection 跨线程信号槽", fontsize=8.4, color=C_MUTED, va="center", ha="center", zorder=5)

    # L2: C++17 Core
    layer_row(26.5, 7.8, "核心层\nC++17", fill=C_WHITE, bar=C_STEEL)
    l2_items = [
        ("SipEngine", ["会话 / 录音"]),
        ("PacketSniffer", ["信令拦截钩子"]),
        ("VideoFrameSink", ["抽帧/StudioCam"]),
        ("Stats & Storage", ["QoS 与配置"]),
    ]
    w2, g2 = 12.85, 0.65
    for i, (t, b) in enumerate(l2_items):
        draw_card(ax, sx + i * (w2 + g2), 27.3, w2, 6.2, t, b, accent=C_STEEL, title_size=9.5, body_size=8.6, top_strip=False)

    # Connector L2 <-> L3
    draw_arrow(ax, (35.5, 26.45), (35.5, 24.75), color=C_STEEL, lw=1.4, style="<|-|>")
    ax.text(49.0, 25.6, "PJSUA C/C++ API 与异步回调", fontsize=8.4, color=C_MUTED, va="center", ha="center", zorder=5)

    # L3: PJSIP 2.18 Stack
    layer_row(14.5, 10.1, "协议栈\nPJSIP\n2.18", fill=C_ICE, bar=C_NAVY)
    draw_box(ax, sx, 21.7, 53.3, 2.2, fc=C_NAVY, ec="none", radius=0.4, zorder=4)
    ax.text(sx + 26.65, 22.8, "PJSUA-LIB · 账号注册 / 呼叫会话 / 媒体桥调度", fontsize=9.4, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", zorder=5)

    l3_items = [
        ("PJSIP", ["RFC 3261 信令"]),
        ("PJMEDIA", ["H.264/VP8/Opus"]),
        ("PJNATH", ["ICE/STUN/TURN"]),
        ("PJLIB", ["内存池 / Socket"]),
    ]
    for i, (t, b) in enumerate(l3_items):
        draw_card(ax, sx + i * (w2 + g2), 15.2, w2, 5.9, t, b, accent=C_NAVY, title_size=9.5, body_size=8.6, top_strip=False)

    # L4: OS & Hardware
    layer_row(5.6, 7.3, "系统层\nOS", fill=C_WHITE, bar=C_MUTED)
    l4_items = [
        ("音视频采集", ["AVF / DShow / StudioCam"]),
        ("编解码与渲染", ["OpenH264 / VT / Qt"]),
        ("网络协议栈", ["UDP / TCP / 抓包"]),
    ]
    w4, g4 = 17.2, 0.85
    for i, (t, b) in enumerate(l4_items):
        draw_card(ax, sx + i * (w4 + g4), 6.3, w4, 5.9, t, b, accent=C_MUTED, title_size=9.5, body_size=8.5, top_strip=False)

    # Right network & server topology zone
    draw_box(ax, 70.2, 4.6, 27.8, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(71.6, 45.7, "服务端与对端网络拓扑", fontsize=10.5, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(
        ax, 71.5, 32.8, 25.2, 11.4, "SIP 呼叫中心 (5060)",
        ["bupt_sip_server.py / 校内代理", "Digest MD5 鉴权 + OPTIONS 保活", "有状态代理 + IVR 分机 12345"],
        accent=C_NAVY, title_size=10.2, body_size=9.0, top_strip=True,
    )
    draw_card(
        ax, 71.5, 19.2, 25.2, 11.0, "coturn STUN/TURN (3478)",
        ["RFC 5389 公网地址探测 (srflx)", "RFC 5766 中继端口 49152–49300", "凭据 bupt:bupt2026 (本地回环)"],
        accent=C_AMBER, fc=C_WHITE, ec=C_LINE, title_size=10.2, body_size=9.0, top_strip=True,
    )
    draw_card(
        ax, 71.5, 5.6, 25.2, 11.0, "对端终端 (Peer 3002)",
        ["本机双端或 Win64/macOS 联调", "支持代理呼叫与 P2P 无代理直连", "双向 RTP/RTCP 音视频流"],
        accent=C_TEAL, fc=C_WHITE, ec=C_LINE, title_size=10.2, body_size=9.0, top_strip=True,
    )

    # Clean inter-panel arrows
    draw_arrow(ax, (64.1, 38.5), (71.4, 38.5), color=C_NAVY, lw=1.9, style="<|-|>", label="SIP/SDP\n5060", label_size=8.4)
    draw_arrow(ax, (64.1, 24.7), (71.4, 24.7), color=C_AMBER, lw=1.9, style="<|-|>", label="STUN/TURN\n3478", label_size=8.3)
    draw_arrow(ax, (64.1, 11.1), (71.4, 11.1), color=C_TEAL, lw=2.0, style="<|-|>", label="RTP/RTCP\nP2P 媒体", label_size=8.3)
    draw_arrow(ax, (84.1, 19.1), (84.1, 16.7), color=C_AMBER, lw=1.6, ls="--", style="<|-|>")
    ax.text(85.2, 17.9, "TURN 中继回退", fontsize=8.2, fontweight=FW_BOLD, color=C_AMBER, va="center", ha="left", zorder=6)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP/SDP 信令"),
            (C_TEAL, "solid", "P2P RTP/RTCP 媒体"),
            (C_AMBER, "dashed", "STUN/TURN 穿透与中继"),
        ],
        right_note="图 1 · BUPT-SipPhone 系统总体架构",
    )
    return save_fig(fig, "01_system_architecture.png")


# ---------------------------------------------------------------------------
# 02. PJSIP 2.18 Module Dispatch & mod_bupt_sniffer
# ---------------------------------------------------------------------------

def gen_02_pjsip_message_dispatch() -> str:
    fig, ax = new_canvas(
        "PJSIP 2.18 模块分发链与 mod_bupt_sniffer 拦截机制",
        "PJSIP Layered Module Priority Chain, Non-Intrusive SIP/SDP Hook & Thread-Safe Qt Signal Delivery",
    )

    # Upper zone: Module chain
    draw_box(ax, 2.0, 27.6, 96.0, 19.8, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 45.9, "PJSIP 2.18 模块注册与优先级分发链 (pjsip_endpt_register_module)", fontsize=10.3, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_arrow(
        ax, (3.4, 43.3), (96.6, 43.3),
        color=C_NAVY, lw=1.8,
        label="RX 接收路径：网络报文 → 传输层 → mod_bupt_sniffer 抓包 → 事务/对话层 → PJSUA 回调",
        label_size=8.8,
    )

    mods = [
        (3.4, 16.2, "1. 传输层", C_NAVY, C_WHITE, ["UDP / TCP 传输", "Socket 字节收发", "优先级: 8"]),
        (21.8, 16.2, "2. Endpoint", C_STEEL, C_WHITE, ["pjsip_endpt 调度", "解析 rdata / tdata", "按优先级遍历模块"]),
        (40.2, 20.0, "3. mod_bupt_sniffer", C_AMBER, C_AMBER_BG, ["优先级: TRANSPORT - 1", "拦截全部 RX/TX 原始报文", "只读拷贝，返回 PJ_FALSE"]),
        (62.4, 16.2, "4. 事务与对话层", C_STEEL, C_WHITE, ["RFC 3261 状态机", "重传定时与 branch", "Call-ID / SDP 协商"]),
        (80.8, 15.8, "5. PJSUA 应用层", C_TEAL, C_WHITE, ["on_reg_state2", "on_call_state", "on_pager2 (IM)"]),
    ]
    for mx, mw, mt, ma, mfc, mlines in mods:
        ec = C_AMBER if "sniffer" in mt else C_LINE
        draw_card(ax, mx, 31.6, mw, 10.2, mt, mlines, accent=ma, fc=mfc, ec=ec, title_size=9.8, body_size=8.9, top_strip=True)

    for x1, x2 in [(19.65, 21.75), (38.05, 40.15), (60.25, 62.35), (78.65, 80.75)]:
        draw_arrow(ax, (x1, 36.7), (x2, 36.7), color=C_MUTED, lw=1.4, style="<|-|>")

    draw_arrow(
        ax, (96.6, 29.8), (3.4, 29.8),
        color=C_STEEL, lw=1.8,
        label="TX 发送路径：应用发起信令 → 对话/事务封装 → mod_bupt_sniffer 记录 TX → 传输层发出",
        label_size=8.8,
    )

    # Lower zone: Thread boundary & Qt Main Thread
    draw_box(ax, 2.0, 4.8, 46.5, 20.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 23.9, "PJSIP 后台工作线程 (pj_thread)", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(
        ax, 3.4, 15.2, 43.7, 7.2, "SipPacketSniffer 原始报文封装",
        ["提取方法/状态码、源目的 IP:Port 与完整 SDP，组装 SipPacketRecord"],
        accent=C_AMBER, fc=C_WHITE, ec=C_LINE, title_size=9.8, body_size=9.0, top_strip=False,
    )
    draw_card(
        ax, 3.4, 6.2, 43.7, 7.6, "SipEngine 业务回调适配",
        ["转换注册状态、来电、通话媒体、IM 与 NAT 结果为值类型信号"],
        accent=C_TEAL, fc=C_WHITE, ec=C_LINE, title_size=9.8, body_size=9.0, top_strip=False,
    )

    # Thread boundary wall
    ax.plot([52.2, 52.2], [4.8, 25.4], color=C_AMBER, lw=1.6, ls="--", zorder=4)
    ax.text(52.2, 26.4, "线程边界", fontsize=8.8, fontweight=FW_BOLD, color=C_AMBER, va="center", ha="center",
            bbox=dict(boxstyle="round,pad=0.16", fc=C_AMBER_BG, ec=C_AMBER_BD, lw=0.7), zorder=6)

    # Center Bridge
    draw_card(
        ax, 54.6, 9.8, 16.0, 11.4, "跨线程安全桥接",
        ["QMetaObject::", "invokeMethod", "Qt::QueuedConnection", "按值异步投递"],
        accent=C_NAVY, fc=C_ICE, ec=C_NAVY, title_size=9.8, body_size=8.9, top_strip=True, zorder=5,
    )

    # Right Qt GUI Thread
    draw_box(ax, 73.0, 4.8, 25.0, 20.6, fc=C_ICE, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(74.4, 23.9, "Qt 6 主事件循环线程", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    draw_card(
        ax, 74.4, 15.2, 22.2, 7.2, "诊断页 · 信令抓包器",
        ["过滤检索与 SIP/SDP 高亮"],
        accent=C_NAVY, fc=C_WHITE, ec=C_LINE, title_size=9.6, body_size=8.9, top_strip=False,
    )
    draw_card(
        ax, 74.4, 6.2, 22.2, 7.6, "主界面与历史持久化",
        ["更新通话/IM/注册状态与日志"],
        accent=C_STEEL, fc=C_WHITE, ec=C_LINE, title_size=9.6, body_size=8.9, top_strip=False,
    )

    # Connections
    draw_arrow(ax, (48.0, 31.5), (41.0, 22.5), color=C_AMBER, lw=1.7, ls="--", label="抓包回调", label_pos=0.58, label_offset=(-4.6, 0.0), label_size=8.4)
    ax.plot([88.7, 88.7, 49.4, 49.4], [31.5, 26.8, 26.8, 10.6], color=C_TEAL, lw=1.6, ls="--", zorder=5)
    draw_arrow(ax, (49.4, 10.6), (47.2, 10.6), color=C_TEAL, lw=1.6, ls="--")
    ax.text(71.5, 26.8, "PJSUA 业务回调", fontsize=8.4, fontweight=FW_BOLD, color=C_TEAL, va="center", ha="center",
            bbox=dict(boxstyle="round,pad=0.15", fc=C_WHITE, ec="none"), zorder=7)

    draw_arrow(ax, (47.2, 18.8), (54.5, 18.8), color=C_AMBER, lw=1.7)
    draw_arrow(ax, (47.2, 11.4), (54.5, 11.4), color=C_TEAL, lw=1.7)
    draw_arrow(ax, (70.7, 18.8), (74.3, 18.8), color=C_AMBER, lw=1.7)
    draw_arrow(ax, (70.7, 11.4), (74.3, 10.4), color=C_STEEL, lw=1.7)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "RX 入站信令"),
            (C_STEEL, "solid", "TX 出站信令"),
            (C_AMBER, "dashed", "mod_bupt_sniffer 旁路抓包"),
            (C_TEAL, "dashed", "PJSUA 业务回调"),
        ],
        right_note="图 2 · PJSIP 模块架构与信令分发",
    )
    return save_fig(fig, "02_pjsip_message_dispatch.png")


# ---------------------------------------------------------------------------
# 03. Audio/Video Media Pipeline & Qt PiP Rendering
# ---------------------------------------------------------------------------

def gen_03_av_media_pipeline() -> str:
    fig, ax = new_canvas(
        "音视频采集、编解码、传输与嵌入式渲染流水线",
        "Dual-Track Audio/Video Processing via PJMEDIA Conference Bridges, ICE/RTP Transport & VideoFrameSink",
    )

    # Track A: Video (Y: 29.0..47.2)
    draw_box(ax, 2.0, 29.0, 96.0, 18.2, fc=C_ICE, ec=C_LINE, lw=1.0, radius=0.7, zorder=1)
    draw_tag(ax, 3.2, 44.7, 29.0, 2.4, "视频处理通道 (H.264 / VP8 · 640×480)", fc=C_NAVY, fontsize=9.2)

    # Track B: Audio (Y: 11.4..27.4)
    draw_box(ax, 2.0, 11.4, 96.0, 16.0, fc=C_TEAL_BG, ec=C_TEAL_BD, lw=1.0, radius=0.7, zorder=1)
    draw_tag(ax, 3.2, 24.9, 31.5, 2.4, "音频处理通道 (Opus / Speex / G.722 / PCMU)", fc=C_TEAL, fontsize=9.2)

    # Center Vertical ICE/RTP Bus (X: 46.5..58.5, Y: 12.6..43.6)
    draw_box(ax, 46.5, 12.6, 12.0, 31.0, fc=C_WHITE, ec=C_AMBER, lw=1.6, radius=0.65, zorder=5)
    ax.add_patch(FancyBboxPatch((46.6, 40.9), 11.8, 2.6, boxstyle="round,pad=0.0,rounding_size=0.45", fc=C_AMBER, ec="none", zorder=6))
    ax.text(52.5, 42.2, "ICE / RTP 总线", fontsize=9.6, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", zorder=7)
    ax.text(52.5, 35.6, "视频 RTP\nH.264 / VP8\nRFC 6184", fontsize=8.8, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)
    ax.plot([47.8, 57.2], [30.8, 30.8], color=C_AMBER_BD, lw=1.1, ls="--", zorder=6)
    ax.text(52.5, 27.0, "PJNATH ICE\nHost / Srflx\nTURN Relay", fontsize=8.8, fontweight=FW_BOLD, color=C_AMBER, va="center", ha="center", linespacing=1.35, zorder=7)
    ax.plot([47.8, 57.2], [23.2, 23.2], color=C_AMBER_BD, lw=1.1, ls="--", zorder=6)
    ax.text(52.5, 17.8, "音频 RTP\nDTMF 2833\nRTCP SR/RR", fontsize=8.8, color=C_INK, va="center", ha="center", linespacing=1.35, zorder=7)

    # Video cards (4 cards)
    draw_card(ax, 3.2, 30.5, 18.8, 12.2, "1. 视频采集源", ["AVFoundation / DirectShow", "内置 BUPT Studio Cam", "输出 640×480 I420 帧"], accent=C_NAVY, title_size=9.8, body_size=8.9)
    draw_card(ax, 24.4, 30.5, 19.6, 12.2, "2. 视频桥与编码", ["PJMEDIA Video Conf Bridge", "OpenH264 / VideoToolbox", "同步分路至本地 PiP"], accent=C_STEEL, title_size=9.8, body_size=8.9)
    draw_card(ax, 61.0, 30.5, 16.8, 12.2, "3. 解码与抽帧", ["H.264 / VP8 解码", "VideoFrameSink", "BT.601 I420→RGB32"], accent=C_STEEL, title_size=9.8, body_size=8.9)
    draw_card(ax, 80.0, 30.5, 16.8, 12.2, "4. Qt 嵌入式渲染", ["QtSink 无弹窗渲染", "远端主画面 + 本地 PiP", "HUD 码率与时延叠层"], accent=C_NAVY, title_size=9.8, body_size=8.9)

    for x1, x2 in [(22.05, 24.35), (44.05, 46.45), (58.55, 60.95), (77.85, 79.95)]:
        draw_arrow(ax, (x1, 36.6), (x2, 36.6), color=C_NAVY, lw=1.8)

    # Local PiP bypass arc cleanly above cards
    draw_arrow(
        ax, (34.2, 42.8), (88.4, 42.8),
        color=C_STEEL, lw=1.5, ls="--", rad=-0.065,
        label="本地预览分路 (localVideoFrame → 右下角 PiP)",
        label_pos=0.58, label_offset=(0.0, 2.55), label_size=8.5,
    )

    # Audio cards (4 cards)
    draw_card(ax, 3.2, 12.7, 18.8, 11.2, "1. 音频采集", ["CoreAudio / WASAPI", "无硬件回退 Null 音频", "回声消除 AEC / 降噪"], accent=C_TEAL, title_size=9.8, body_size=8.9)
    draw_card(ax, 24.4, 12.7, 19.6, 11.2, "2. 音频桥与编码", ["Audio Conf 静音 / 增益", "Opus / G.722 / PCMU", "RFC 2833 DTMF 注入"], accent=C_TEAL, title_size=9.8, body_size=8.9)
    draw_card(ax, 61.0, 12.7, 16.8, 11.2, "3. 缓冲与解码", ["自适应 Jitter Buffer", "丢包补偿 (PLC)", "解码还原 PCM 接入桥"], accent=C_TEAL, title_size=9.8, body_size=8.9)
    draw_card(ax, 80.0, 12.7, 16.8, 11.2, "4. 播放与 WAV 录音", ["扬声器播放与音量调节", "pjsua_recorder 双向混音", "落盘保存标准 .wav"], accent=C_TEAL, title_size=9.8, body_size=8.9)

    for x1, x2 in [(22.05, 24.35), (44.05, 46.45), (58.55, 60.95), (77.85, 79.95)]:
        draw_arrow(ax, (x1, 18.3), (x2, 18.3), color=C_TEAL, lw=1.8)

    # Bottom QoS Strip
    draw_box(ax, 2.0, 4.6, 96.0, 5.2, fc=C_SUB, ec=C_LINE, lw=1.0, radius=0.6, zorder=2)
    draw_tag(ax, 3.2, 6.0, 19.5, 2.4, "QoS 质量监测旁路", fc=C_NAVY, fontsize=9.0)
    ax.text(
        24.5, 7.2,
        "MediaStatsCollector 每 500ms 读取 RTCP SR/RR 与 RTP 计数，计算 RTT、抖动、丢包率及音视频码率 → 驱动诊断页曲线。",
        fontsize=9.1, color=C_INK, va="center", ha="left", zorder=4,
    )
    draw_arrow(ax, (52.5, 12.5), (52.5, 9.9), color=C_NAVY, lw=1.6, ls="--")

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "视频媒体通道"),
            (C_STEEL, "dashed", "本地 PiP 预览分路"),
            (C_TEAL, "solid", "音频媒体通道"),
            (C_AMBER, "box", "ICE / RTP / RTCP 传输"),
        ],
        right_note="图 3 · 音视频媒体处理与渲染流水线",
    )
    return save_fig(fig, "03_av_media_pipeline.png")


# ---------------------------------------------------------------------------
# 04. NAT Taxonomy & Dual-Layer ICE/STUN/TURN Traversal
# ---------------------------------------------------------------------------

def gen_04_nat_traversal_ice() -> str:
    fig, ax = new_canvas(
        "NAT 四种类型对比与信令 / 媒体双层内网穿透原理",
        "RFC 3489 NAT Taxonomy & Dual-Layer Traversal (SIP rport/Contact Rewrite + PJNATH ICE/STUN/TURN)",
    )

    # Left Panel: 4 NAT Types
    draw_box(ax, 2.0, 4.8, 44.5, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 45.8, "RFC 3489 四种 NAT 类型特性对比", fontsize=10.5, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    nat_rows = [
        (35.0, "1. Full Cone (完全锥型)", "STUN 直连", C_TEAL, C_TEAL_BG, "映射恒定；任意外部主机均可向公网端口回包"),
        (25.2, "2. Restricted Cone (地址受限)", "ICE 打洞", C_STEEL, C_ICE, "映射恒定；仅放行内网曾通信过的外部 IP"),
        (15.4, "3. Port Restricted (端口受限)", "ICE 打洞", C_STEEL, C_ICE, "映射恒定；需匹配外部 IP 与端口 (家用常见)"),
        (5.6, "4. Symmetric NAT (对称型)", "TURN 中继", C_AMBER, C_AMBER_BG, "不同目的分配不同公网端口；须经 TURN 中继"),
    ]
    for ry, rtitle, rbadge, rcol, rbg, rdesc in nat_rows:
        draw_box(ax, 3.2, ry, 42.1, 8.6, fc=C_WHITE, ec=C_LINE, lw=1.0, radius=0.55, zorder=3)
        ax.add_patch(FancyBboxPatch((3.2, ry), 0.7, 8.6, boxstyle="round,pad=0.0,rounding_size=0.3", fc=rcol, ec="none", zorder=4))
        ax.text(4.9, ry + 6.3, rtitle, fontsize=10.0, fontweight=FW_BOLD, color=C_INK, va="center", ha="left", zorder=5)
        draw_tag(ax, 33.8, ry + 5.1, 10.5, 2.3, rbadge, fc=rbg, ec=rcol, tc=rcol, fontsize=8.6, zorder=5)
        ax.text(4.9, ry + 2.4, rdesc, fontsize=8.9, color=C_MUTED, va="center", ha="left", zorder=5)

    # Right Panel: Dual-Layer Traversal
    draw_box(ax, 48.5, 4.8, 49.5, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(49.9, 45.8, "BUPT-SipPhone 双层内网穿透机制", fontsize=10.5, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    # Signaling layer
    draw_box(ax, 49.8, 30.8, 46.9, 13.4, fc=C_ICE, ec=C_LINE, lw=1.0, radius=0.6, zorder=2)
    ax.text(51.0, 42.7, "第一层：SIP 信令层穿透 (RFC 3581 + Contact 自动重写)", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=4)

    draw_card(ax, 50.8, 32.0, 13.8, 9.2, "内网终端", ["Via 携带 ;rport", "15s UDP 保活"], accent=C_NAVY, title_size=9.5, body_size=8.7, top_strip=False)
    draw_card(ax, 66.5, 32.0, 14.2, 9.2, "SIP 服务器", ["注入 received/rport", "对称路由回源口"], accent=C_STEEL, title_size=9.5, body_size=8.7, top_strip=False)
    draw_card(ax, 82.6, 32.0, 13.0, 9.2, "Contact 重写", ["解析 200 OK Via", "更新公网绑定"], accent=C_TEAL, title_size=9.5, body_size=8.7, top_strip=False)
    draw_arrow(ax, (64.65, 36.6), (66.45, 36.6), color=C_NAVY, lw=1.6, style="<|-|>")
    draw_arrow(ax, (80.75, 36.6), (82.55, 36.6), color=C_TEAL, lw=1.6)

    # Media layer
    draw_box(ax, 49.8, 5.8, 46.9, 23.6, fc=C_WHITE, ec=C_LINE, lw=1.0, radius=0.6, zorder=2)
    ax.text(51.0, 27.9, "第二层：RTP 媒体层穿透 (PJNATH ICE / STUN / TURN)", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=4)

    # Stage 1: Candidates
    cands = [
        (50.8, "Host 候选", ["本地网卡地址"], C_TEAL),
        (66.4, "Srflx 候选", ["STUN 3478 反射"], C_STEEL),
        (82.0, "Relay 候选", ["TURN 3478 分配"], C_AMBER),
    ]
    for cx, ct, cl, cc in cands:
        draw_card(ax, cx, 20.0, 13.6, 6.4, ct, cl, accent=cc, title_size=9.3, body_size=8.6, top_strip=True)

    # Stage 2: SDP & Checks
    draw_arrow(ax, (73.2, 19.9), (73.2, 18.1), color=C_MUTED, lw=1.5)
    draw_box(ax, 50.8, 13.2, 44.8, 4.8, fc=C_ICE, ec=C_LINE, lw=1.0, radius=0.45, zorder=3)
    ax.text(73.2, 15.6, "SDP 交换 a=candidate / ice-ufrag / ice-pwd  →  并发 STUN 连通性打洞检查",
            fontsize=9.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", zorder=4)

    # Stage 3: Outcome
    draw_arrow(ax, (63.0, 13.1), (61.5, 11.4), color=C_TEAL, lw=1.6)
    draw_arrow(ax, (83.4, 13.1), (84.9, 11.4), color=C_AMBER, lw=1.6, ls="--")

    draw_card(ax, 50.8, 6.7, 21.4, 4.6, "P2P 打洞成功 (低时延)", ["Host / Srflx 直连传输 RTP"], accent=C_TEAL, fc=C_TEAL_BG, ec=C_TEAL_BD, title_size=9.2, body_size=8.4, top_strip=False)
    draw_card(ax, 74.2, 6.7, 21.4, 4.6, "对称 NAT 回退 TURN", ["coturn 授权稳定转发 RTP"], accent=C_AMBER, fc=C_AMBER_BG, ec=C_AMBER_BD, title_size=9.2, body_size=8.4, top_strip=False)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP 信令穿透"),
            (C_TEAL, "solid", "ICE P2P 直连"),
            (C_AMBER, "dashed", "coturn TURN 中继回退"),
        ],
        right_note="图 4 · NAT 类型与双层内网穿透原理",
    )
    return save_fig(fig, "04_nat_traversal_ice.png")


# ---------------------------------------------------------------------------
# 05. Complete SIP / SDP / RTP / RTCP Protocol Sequence Diagram
# ---------------------------------------------------------------------------

def gen_05_sip_protocol_sequence() -> str:
    fig, ax = new_canvas(
        "完整 SIP / SDP / RTP / RTCP 通信时序图",
        "Digest MD5 Registration + OPTIONS Keep-Alive, Proxied A/V Call, Hold re-INVITE, IM/DTMF & Teardown",
    )

    # Panel A: Registration (X: 2.0..37.0)
    draw_box(ax, 2.0, 4.8, 35.0, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.3, 45.8, "A. Digest MD5 注册鉴权与保活", fontsize=10.3, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    ax1, ax2 = 9.5, 29.5
    draw_tag(ax, ax1 - 6.0, 41.4, 12.0, 2.9, "终端 3001", fc=C_NAVY, fontsize=9.2)
    draw_tag(ax, ax2 - 6.5, 41.4, 13.0, 2.9, "Registrar 5060", fc=C_STEEL, fontsize=9.2)
    ax.plot([ax1, ax1], [13.5, 41.3], color=C_LINE, lw=1.4, ls="--", zorder=2)
    ax.plot([ax2, ax2], [13.5, 41.3], color=C_LINE, lw=1.4, ls="--", zorder=2)

    def smsg(x1: float, x2: float, y: float, txt: str, col: str = C_NAVY, ls: str = "-", fs: float = 8.6) -> None:
        draw_arrow(ax, (x1, y), (x2, y), color=col, lw=1.6, ls=ls)
        ax.text(
            (x1 + x2) / 2.0,
            y + 0.55,
            txt,
            fontsize=fs,
            fontweight=FW_BOLD,
            color=col,
            va="bottom",
            ha="center",
            bbox=dict(boxstyle="round,pad=0.12", fc=C_SUB, ec="none", alpha=0.92),
            zorder=9,
        )

    smsg(ax1, ax2, 38.0, "1. REGISTER (Via;rport)", C_NAVY)
    smsg(ax2, ax1, 33.8, "2. 401 (realm, nonce, MD5)", C_AMBER, ls="--")
    smsg(ax1, ax2, 29.4, "3. REGISTER (Digest 响应)", C_NAVY)
    smsg(ax2, ax1, 25.0, "4. 200 OK (expires=300)", C_TEAL)
    smsg(ax2, ax1, 20.6, "5. OPTIONS (保活心跳)", C_STEEL)
    smsg(ax1, ax2, 16.2, "6. 200 OK (NAT 续期)", C_STEEL, ls="--")

    draw_box(ax, 3.2, 6.0, 32.6, 6.4, fc=C_WHITE, ec=C_LINE, lw=1.0, radius=0.5, zorder=3)
    ax.text(
        19.5, 9.2,
        "内置测试分机 IVR 12345\nINVITE → 180 → 200 (PCMU SDP)\n→ ACK → 440/880Hz RTP 回环 → BYE",
        fontsize=8.6, color=C_INK, va="center", ha="center", linespacing=1.4, zorder=4,
    )

    # Panel B: Call + Hold + IM + BYE (X: 39.2..98.0)
    draw_box(ax, 39.2, 4.8, 58.8, 42.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(40.6, 45.8, "B. 代理音视频呼叫、Hold、IM/DTMF 与拆线流程", fontsize=10.3, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    bx1, bx2, bx3 = 46.8, 68.6, 90.4
    draw_tag(ax, bx1 - 6.0, 41.4, 12.0, 2.9, "主叫 3001", fc=C_NAVY, fontsize=9.2)
    draw_tag(ax, bx2 - 6.8, 41.4, 13.6, 2.9, "SIP Proxy 5060", fc=C_STEEL, fontsize=9.2)
    draw_tag(ax, bx3 - 6.0, 41.4, 12.0, 2.9, "被叫 3002", fc=C_TEAL, fontsize=9.2)

    for bx in (bx1, bx2, bx3):
        ax.plot([bx, bx], [5.8, 41.3], color=C_LINE, lw=1.4, ls="--", zorder=2)

    smsg(bx1, bx2, 38.4, "1. INVITE (A/V + ICE SDP)", C_NAVY, fs=8.4)
    smsg(bx2, bx1, 35.3, "2. 100 Trying", C_MUTED, ls="--", fs=8.3)
    smsg(bx2, bx3, 35.3, "3. INVITE (+Record-Route)", C_NAVY, fs=8.4)
    smsg(bx3, bx2, 32.1, "4. 180 Ringing", C_AMBER, ls="--", fs=8.3)
    smsg(bx2, bx1, 32.1, "4. 180 Ringing", C_AMBER, ls="--", fs=8.3)
    smsg(bx3, bx2, 28.9, "5. 200 OK (Answer SDP)", C_TEAL, fs=8.4)
    smsg(bx2, bx1, 28.9, "5. 200 OK (Answer SDP)", C_TEAL, fs=8.4)
    smsg(bx1, bx2, 25.8, "6. ACK (via Route)", C_TEAL, fs=8.4)
    smsg(bx2, bx3, 25.8, "6. ACK (剥离 Route)", C_TEAL, fs=8.4)

    # Media band
    draw_box(ax, 41.4, 20.0, 54.4, 4.2, fc=C_TEAL_BG, ec=C_TEAL, lw=1.3, radius=0.5, zorder=5)
    draw_arrow(ax, (bx1, 22.8), (bx3, 22.8), color=C_TEAL, lw=1.9, style="<|-|>", zorder=6)
    ax.text(bx2, 21.15, "双向 RTP / RTCP (H.264 + Speex/Opus + RFC 2833 DTMF · ICE / TURN)",
            fontsize=8.6, fontweight=FW_BOLD, color=C_TEAL, va="center", ha="center", zorder=7)

    smsg(bx1, bx2, 16.7, "7. re-INVITE (Hold: sendonly)", C_AMBER, fs=8.3)
    smsg(bx2, bx3, 16.7, "7. re-INVITE + 200 OK + ACK", C_AMBER, fs=8.3)
    smsg(bx1, bx2, 13.4, "8. re-INVITE (Resume)", C_STEEL, fs=8.3)
    smsg(bx2, bx3, 13.4, "8. re-INVITE + 200 OK + ACK", C_STEEL, fs=8.3)
    smsg(bx1, bx2, 10.1, "9. MESSAGE (UTF-8 IM)", C_NAVY, fs=8.3)
    smsg(bx2, bx3, 10.1, "9. MESSAGE → 200 OK", C_NAVY, fs=8.3)
    smsg(bx3, bx2, 6.8, "10. BYE → 200 OK", C_AMBER, fs=8.3)
    smsg(bx2, bx1, 6.8, "10. BYE → 200 OK (拆线)", C_AMBER, fs=8.3)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "注册 / 呼叫 / IM 请求"),
            (C_TEAL, "solid", "200 OK / ACK 与 RTP 媒体"),
            (C_AMBER, "solid", "401 鉴权 / Hold / BYE"),
        ],
        right_note="图 5 · 完整 SIP/SDP/RTP 通信时序",
    )
    return save_fig(fig, "05_sip_protocol_sequence.png")


# ---------------------------------------------------------------------------
# 06. GitFlow Collaboration & Windows x64 MSVC CI/CD Pipeline
# ---------------------------------------------------------------------------

def gen_06_dev_gitflow_cicd() -> str:
    fig, ax = new_canvas(
        "两人小组 GitFlow 协作与 Windows MSVC 自动构建流水线",
        "Dual-Developer GitFlow Branching Model & GitHub Actions Windows x64 MSVC CI/CD Pipeline",
    )

    # Top Panel: GitFlow (Y: 28.0..47.5)
    draw_box(ax, 2.0, 28.0, 96.0, 19.5, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 46.0, "两人小组 GitFlow 分支协作与代码评审", fontsize=10.3, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    lanes = [
        (42.5, "main", "发布主线", C_NAVY),
        (38.4, "develop", "集成分支", C_STEEL),
        (34.3, "feat/core-pjsip", "成员 A (核心)", C_NAVY),
        (30.2, "feat/ui & server", "成员 B (界面/服务端)", C_TEAL),
    ]
    for y, bname, role, col in lanes:
        draw_tag(ax, 3.2, y - 1.15, 16.5, 2.3, bname, fc=col, fontsize=8.8, zorder=4)
        ax.text(20.6, y, role, fontsize=8.8, color=C_MUTED, va="center", ha="left", zorder=4)
        ax.plot([36.8, 95.8], [y, y], color=col, lw=1.8, alpha=0.28, zorder=2)

    def cnode(x: float, y: float, col: str, label: str = "", dy: float = 1.45) -> None:
        ax.add_patch(Circle((x, y), 0.72, fc=C_WHITE, ec=col, lw=2.2, zorder=8))
        ax.add_patch(Circle((x, y), 0.28, fc=col, ec="none", zorder=9))
        if label:
            ax.text(
                x, y + dy, label, fontsize=8.4, fontweight=FW_BOLD, color=col,
                va="center", ha="center",
                bbox=dict(boxstyle="round,pad=0.14", fc=C_WHITE, ec="none", alpha=0.96),
                zorder=10,
            )

    cnode(38.6, 42.5, C_NAVY, "v0.1")
    cnode(42.5, 38.4, C_STEEL, "基线")
    draw_arrow(ax, (39.1, 41.9), (41.9, 39.0), color=C_STEEL, lw=1.5, zorder=5)

    ax.plot([42.5, 45.2, 49.5], [37.7, 34.3, 34.3], color=C_NAVY, lw=1.8, zorder=4)
    ax.plot([42.5, 45.2, 49.5], [37.7, 30.2, 30.2], color=C_TEAL, lw=1.8, zorder=4)

    cnode(50.2, 34.3, C_NAVY, "SipEngine")
    cnode(60.5, 34.3, C_NAVY, "Sniffer/Sink")
    ax.plot([50.2, 70.0], [34.3, 34.3], color=C_NAVY, lw=2.0, zorder=4)

    cnode(50.2, 30.2, C_TEAL, "Qt6 五页界面")
    cnode(60.5, 30.2, C_TEAL, "SIP/TURN/抓包")
    ax.plot([50.2, 70.0], [30.2, 30.2], color=C_TEAL, lw=2.0, zorder=4)

    draw_arrow(ax, (70.0, 34.3), (73.4, 37.8), color=C_NAVY, lw=1.6, zorder=5)
    draw_arrow(ax, (70.0, 30.2), (73.8, 37.3), color=C_TEAL, lw=1.6, zorder=5)
    draw_tag(ax, 72.5, 37.1, 11.4, 2.6, "PR 交叉评审", fc=C_AMBER, fontsize=8.8, zorder=9)

    ax.plot([43.2, 86.2], [38.4, 38.4], color=C_STEEL, lw=2.0, zorder=4)
    cnode(86.4, 38.4, C_STEEL, "联调", dy=-1.8)
    draw_arrow(ax, (87.0, 39.0), (90.4, 41.9), color=C_NAVY, lw=1.9, zorder=5)

    ax.plot([39.3, 94.5], [42.5, 42.5], color=C_NAVY, lw=2.2, zorder=4)
    cnode(91.2, 42.5, C_NAVY, "v1.0.0")

    draw_arrow(
        ax, (91.2, 41.7), (91.2, 26.2),
        color=C_AMBER, lw=1.9, ls="--",
        label="Push 触发 CI", label_pos=0.58, label_offset=(-7.4, 0.0), label_size=8.4,
    )

    # Bottom Panel: GitHub Actions Windows CI (Y: 4.8..26.4)
    draw_box(ax, 2.0, 4.8, 96.0, 21.6, fc=C_SUB, ec=C_LINE, lw=1.1, radius=0.7, zorder=1)
    ax.text(3.4, 24.8, "GitHub Actions 自动构建流水线 (.github/workflows/build-windows.yml)", fontsize=10.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)
    draw_tag(ax, 66.0, 23.6, 22.8, 2.3, "windows-latest · MSVC 2022", fc=C_ICE, ec=C_STEEL, tc=C_NAVY, fontsize=8.4)

    stages = [
        (3.4, "1. 工具链准备", C_NAVY, C_WHITE, ["安装 Qt 6 MSVC", "CMake 与 Ninja"]),
        (22.2, "2. 依赖与 PJSIP", C_STEEL, C_WHITE, ["vcpkg SDL2/H264", "编译 PJSIP 2.18"]),
        (41.0, "3. 构建客户端", C_NAVY, C_WHITE, ["MSVC Release 编译", "生成主程序 .exe"]),
        (59.8, "4. 绿色打包", C_STEEL, C_WHITE, ["windeployqt 收集", "Qt / 编解码 / CRT"]),
        (78.6, "5. 自检与发布", C_TEAL, C_TEAL_BG, ["--self-test 退出 0", "上传 win64.zip"]),
    ]
    sw = 16.8
    for i, (sx, st, sa, sfc, sl) in enumerate(stages):
        draw_card(ax, sx, 11.4, sw, 11.2, st, sl, accent=sa, fc=sfc, ec=sa if i == 4 else C_LINE, title_size=9.6, body_size=8.9, top_strip=True)
        if i < len(stages) - 1:
            draw_arrow(ax, (sx + sw + 0.15, 17.0), (stages[i + 1][0] - 0.15, 17.0), color=C_STEEL, lw=1.7)

    # Clean bottom environment parity strip
    draw_box(ax, 3.4, 6.0, 93.2, 4.0, fc=C_WHITE, ec=C_LINE, lw=0.9, radius=0.45, zorder=3)
    ax.text(
        50.0, 8.0,
        "双平台一致性：本地 macOS ARM64 (Clang + Qt 6.12 + PJSIP 2.18)  →  云端 Windows x64 (MSVC 2022 + 绿色免安装包)",
        fontsize=9.1, color=C_INK, va="center", ha="center", zorder=4,
    )

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "主干与核心开发"),
            (C_STEEL, "solid", "集成与构建流水线"),
            (C_AMBER, "dashed", "评审门禁与 CI 触发"),
            (C_TEAL, "box", "自检通过与制品上传"),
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
