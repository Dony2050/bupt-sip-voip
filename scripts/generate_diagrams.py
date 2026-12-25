#!/usr/bin/env python3
"""
Generate 6 publication-grade 300 DPI engineering diagrams for the BUPT
Computer Networks VoIP/SIP Audio & Video Communication Project.

Output directory: /Users/dony/Project/计网/docs/diagrams/
Run with: /Users/dony/Project/计网/.venv/bin/python scripts/generate_diagrams.py
"""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

# ---------------------------------------------------------------------------
# Paths & Typography Configuration
# ---------------------------------------------------------------------------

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

# Modern BUPT Tech Palette
C_NAVY = "#0F172A"
C_SLATE = "#334155"
C_MUTED = "#64748B"
C_BORDER = "#CBD5E1"
C_BG_SUB = "#F8FAFC"
C_BG_CARD = "#FFFFFF"

C_BLUE = "#1D4ED8"
C_BLUE_BG = "#EFF6FF"
C_BLUE_BD = "#93C5FD"

C_CYAN = "#0284C7"
C_CYAN_BG = "#F0F9FF"
C_CYAN_BD = "#7DD3FC"

C_GREEN = "#059669"
C_GREEN_BG = "#ECFDF5"
C_GREEN_BD = "#6EE7B7"

C_AMBER = "#D97706"
C_AMBER_BG = "#FFFBEB"
C_AMBER_BD = "#FCD34D"

C_VIOLET = "#6D28D9"
C_VIOLET_BG = "#F5F3FF"
C_VIOLET_BD = "#C4B5FD"

C_RED = "#DC2626"
C_RED_BG = "#FEF2F2"
C_RED_BD = "#FCA5A5"

FONT_W_BOLD = 600  # PingFang SC Semibold (zero findfont warning on macOS)
FONT_W_REG = 400


# ---------------------------------------------------------------------------
# Reusable Canvas & Drawing Primitives (Normalized 100 x 62 Grid)
# ---------------------------------------------------------------------------

def new_canvas(
    title: str,
    subtitle: str,
    width: float = 16.0,
    height: float = 9.92,
    xlim: float = 100.0,
    ylim: float = 62.0,
) -> Tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(width, height), dpi=300, facecolor="#FFFFFF")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0, xlim)
    ax.set_ylim(0, ylim)
    ax.axis("off")
    ax.set_facecolor("#FFFFFF")

    # Top subtle header strip
    ax.add_patch(
        Rectangle((0, ylim - 7.8), xlim, 7.8, fc="#F8FAFC", ec="none", zorder=0)
    )
    ax.plot([0, xlim], [ylim - 7.8, ylim - 7.8], color="#E2E8F0", lw=1.2, zorder=1)

    # Left BUPT tech blue accent bar
    ax.add_patch(
        FancyBboxPatch(
            (2.0, ylim - 6.3),
            0.75,
            4.5,
            boxstyle="round,pad=0.0,rounding_size=0.35",
            fc=C_BLUE,
            ec="none",
            zorder=2,
        )
    )

    ax.text(
        3.6,
        ylim - 2.6,
        title,
        fontsize=17.5,
        fontweight=FONT_W_BOLD,
        color=C_NAVY,
        va="center",
        ha="left",
        zorder=3,
    )
    ax.text(
        3.6,
        ylim - 5.4,
        subtitle,
        fontsize=9.5,
        fontweight=FONT_W_REG,
        color=C_MUTED,
        va="center",
        ha="left",
        zorder=3,
    )

    # Subtle top-right project tag
    draw_pill(
        ax,
        xlim - 14.5,
        ylim - 5.1,
        12.5,
        2.6,
        "BUPT · 计算机网络大作业",
        fc=C_BLUE_BG,
        ec=C_BLUE_BD,
        tc=C_BLUE,
        fontsize=8.2,
    )
    return fig, ax


def draw_footer(
    ax: plt.Axes,
    items: List[Tuple[str, str, str]],
    right_note: str = "",
    xlim: float = 100.0,
) -> None:
    """Draw a clean legend bar at Y=0..3.4."""
    ax.add_patch(Rectangle((0, 0), xlim, 3.5, fc="#F8FAFC", ec="none", zorder=0))
    ax.plot([0, xlim], [3.5, 3.5], color="#E2E8F0", lw=1.0, zorder=1)
    x = 2.4
    for color, style, label in items:
        if style == "box":
            ax.add_patch(
                FancyBboxPatch(
                    (x, 1.15),
                    1.5,
                    1.15,
                    boxstyle="round,pad=0.0,rounding_size=0.25",
                    fc=color,
                    ec="none",
                    zorder=2,
                )
            )
            x += 2.1
        else:
            ls = "--" if style == "dashed" else "-"
            ax.plot([x, x + 2.6], [1.72, 1.72], color=color, lw=2.0, ls=ls, zorder=2)
            x += 3.2
        ax.text(
            x,
            1.72,
            label,
            fontsize=8.2,
            color=C_SLATE,
            va="center",
            ha="left",
            zorder=2,
        )
        # Estimate horizontal advance cleanly
        char_w = sum(0.88 if ord(ch) > 127 else 0.48 for ch in label)
        x += char_w + 2.2

    if right_note:
        ax.text(
            xlim - 2.2,
            1.72,
            right_note,
            fontsize=8.0,
            color=C_MUTED,
            va="center",
            ha="right",
            zorder=2,
        )


def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    fc: str = C_BG_CARD,
    ec: str = C_BORDER,
    lw: float = 1.2,
    radius: float = 0.65,
    ls: str = "-",
    shadow: bool = False,
    zorder: int = 2,
) -> None:
    if shadow:
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.28, y - 0.28),
                w,
                h,
                boxstyle=f"round,pad=0.0,rounding_size={radius}",
                fc="#E2E8F0",
                ec="none",
                alpha=0.55,
                zorder=max(1, zorder - 1),
            )
        )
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


def draw_pill(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    fc: str = C_BLUE,
    ec: str = "none",
    tc: str = "#FFFFFF",
    fontsize: float = 8.0,
    zorder: int = 6,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0.0,rounding_size={min(h * 0.45, 0.7)}",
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
        fontweight=FONT_W_BOLD,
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
    accent: str = C_BLUE,
    fc: str = "#FFFFFF",
    ec: Optional[str] = None,
    title_size: float = 9.0,
    body_size: float = 7.6,
    header_bar: bool = True,
    zorder: int = 4,
) -> None:
    border = ec if ec is not None else accent
    draw_box(ax, x, y, w, h, fc=fc, ec=border, lw=1.15, radius=0.55, shadow=True, zorder=zorder)

    if header_bar:
        bar_h = min(2.05, h * 0.34)
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.12, y + h - bar_h - 0.08),
                w - 0.24,
                bar_h,
                boxstyle="round,pad=0.0,rounding_size=0.4",
                fc=accent,
                ec="none",
                zorder=zorder + 1,
            )
        )
        ax.text(
            x + w / 2.0,
            y + h - bar_h / 2.0 - 0.08,
            title,
            fontsize=title_size,
            fontweight=FONT_W_BOLD,
            color="#FFFFFF",
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        body_top = y + h - bar_h - 0.25
        body_mid = (y + 0.15 + body_top) / 2.0
    else:
        ax.text(
            x + w / 2.0,
            y + h - 1.25,
            title,
            fontsize=title_size,
            fontweight=FONT_W_BOLD,
            color=accent,
            va="center",
            ha="center",
            zorder=zorder + 2,
        )
        body_mid = y + (h - 2.2) / 2.0 + 0.15

    if lines:
        ax.text(
            x + w / 2.0,
            body_mid,
            "\n".join(lines),
            fontsize=body_size,
            fontweight=FONT_W_REG,
            color=C_SLATE,
            va="center",
            ha="center",
            linespacing=1.35,
            zorder=zorder + 2,
        )


def draw_arrow(
    ax: plt.Axes,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color: str = C_BLUE,
    lw: float = 1.6,
    ls: str = "-",
    style: str = "-|>",
    rad: float = 0.0,
    label: Optional[str] = None,
    label_pos: float = 0.5,
    label_offset: Tuple[float, float] = (0.0, 0.0),
    label_size: float = 7.6,
    label_color: Optional[str] = None,
    zorder: int = 8,
) -> None:
    arr = FancyArrowPatch(
        p1,
        p2,
        arrowstyle=style,
        mutation_scale=12,
        lw=lw,
        ls=ls,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=0,
        shrinkB=0,
        zorder=zorder,
    )
    ax.add_patch(arr)
    if label:
        mx = p1[0] + (p2[0] - p1[0]) * label_pos + label_offset[0]
        my = p1[1] + (p2[1] - p1[1]) * label_pos + label_offset[1]
        ax.text(
            mx,
            my,
            label,
            fontsize=label_size,
            fontweight=FONT_W_BOLD,
            color=label_color or color,
            va="center",
            ha="center",
            bbox=dict(
                boxstyle="round,pad=0.22,rounding_size=0.25",
                fc="#FFFFFF",
                ec=color,
                lw=0.6,
                alpha=0.96,
            ),
            zorder=zorder + 2,
        )


def save_fig(fig: plt.Figure, filename: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=300, facecolor="#FFFFFF")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Diagram 1: System Architecture & Communication Topology
# ---------------------------------------------------------------------------

def gen_01_system_architecture() -> str:
    fig, ax = new_canvas(
        "BUPT-SipPhone 总体分层架构与通信拓扑图",
        "Layered Client Architecture (Qt 6 + C++17 + PJSIP 2.18) & End-to-End VoIP/Video Communication Topology",
    )

    # Left master container: Client Architecture
    draw_box(ax, 1.8, 5.0, 62.4, 47.6, fc="#F8FAFC", ec="#94A3B8", lw=1.3, radius=0.9, zorder=1)
    draw_pill(ax, 3.0, 50.8, 25.0, 2.4, "BUPT-SipPhone 客户端分层架构 (macOS / Win64)", fc=C_NAVY, fontsize=8.4)

    # Layer helper with colored left vertical strip
    def layer_band(y: float, h: float, label: str, accent: str, bg: str, bd: str) -> None:
        draw_box(ax, 2.8, y, 60.4, h, fc=bg, ec=bd, lw=1.1, radius=0.6, zorder=2)
        draw_box(ax, 2.8, y, 3.5, h, fc=accent, ec="none", radius=0.55, zorder=3)
        ax.text(
            4.55,
            y + h / 2.0,
            label,
            fontsize=8.2,
            fontweight=FONT_W_BOLD,
            color="#FFFFFF",
            va="center",
            ha="center",
            linespacing=1.25,
            zorder=4,
        )

    # Layer 1: Qt 6 GUI Layer
    layer_band(41.2, 8.8, "表现层\nQt 6\nGUI", C_BLUE, C_BLUE_BG, C_BLUE_BD)
    ui_cards = [
        ("VideoStageWidget", ["远程视频主舞台", "本地 PiP 预览", "HUD 码率/ICE 叠层"]),
        ("DialPadWidget", ["SIP URI 拨号盘", "快捷分机 / IVR", "RFC 2833 DTMF"]),
        ("IM & 通讯录", ["RFC 3428 即时消息", "联系人通讯录", "通话记录管理"]),
        ("QosChartWidget", ["RTT / 抖动 / 丢包", "音视频码率曲线", "500ms 实时刷新"]),
        ("SipInspector", ["Wireshark 级抓包", "SIP/SDP 高亮过滤", "原始报文导出"]),
    ]
    cw = 10.6
    gap = 0.65
    sx = 7.1
    for i, (t, ls) in enumerate(ui_cards):
        draw_card(ax, sx + i * (cw + gap), 41.9, cw, 7.4, t, ls, accent=C_BLUE, title_size=7.9, body_size=7.0)

    # Connector L1 <-> L2
    for cx in [14.0, 34.0, 54.0]:
        draw_arrow(ax, (cx, 41.15), (cx, 39.25), color=C_BLUE, lw=1.4, style="<|-|>")
    ax.text(
        34.0,
        40.2,
        "Qt 信号 / 槽 (Qt::QueuedConnection 跨线程安全绑定)",
        fontsize=7.4,
        fontweight=FONT_W_BOLD,
        color=C_BLUE,
        va="center",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.2", fc="#FFFFFF", ec=C_BLUE_BD, lw=0.7),
        zorder=10,
    )

    # Layer 2: C++17 Core Layer
    layer_band(30.2, 8.8, "核心层\nC++17\nCore", C_CYAN, C_CYAN_BG, C_CYAN_BD)
    core_cards = [
        ("SipEngine", ["PJSUA 生命周期", "账号注册 / Hold", "呼叫 / 录音控制"]),
        ("SipPacketSniffer", ["mod_bupt_sniffer", "TX/RX 原始钩子", "传输层全量拦截"]),
        ("VideoFrameSink", ["视频会议桥抽帧", "I420 → RGB32", "无弹窗嵌入式渲染"]),
        ("MediaStats", ["RTCP 流统计采集", "RTT / Jitter / 丢包", "增量码率计算"]),
        ("CallStorage", ["JSON 配置文件", "三场景一键预设", "聊天与历史持久化"]),
    ]
    for i, (t, ls) in enumerate(core_cards):
        draw_card(ax, sx + i * (cw + gap), 30.9, cw, 7.4, t, ls, accent=C_CYAN, title_size=7.9, body_size=7.0)

    # Connector L2 <-> L3
    for cx in [14.0, 34.0, 54.0]:
        draw_arrow(ax, (cx, 30.15), (cx, 27.65), color=C_VIOLET, lw=1.4, style="<|-|>")
    ax.text(
        34.0,
        28.9,
        "PJSUA C/C++ API 调用  &  异步协议/媒体事件回调",
        fontsize=7.4,
        fontweight=FONT_W_BOLD,
        color=C_VIOLET,
        va="center",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.2", fc="#FFFFFF", ec=C_VIOLET_BD, lw=0.7),
        zorder=10,
    )

    # Layer 3: PJSIP 2.18 Stack
    layer_band(15.2, 12.2, "协议栈\nPJSIP\n2.18", C_VIOLET, C_VIOLET_BG, C_VIOLET_BD)
    # PJSUA-LIB full-width bar
    draw_box(ax, 7.1, 24.3, 55.6, 2.4, fc=C_VIOLET, ec="none", radius=0.45, zorder=4)
    ax.text(
        34.9,
        25.5,
        "PJSUA-LIB  ·  高层会话控制 / 账号管理 / 音视频媒体协调 / 录制与会议桥调度",
        fontsize=8.3,
        fontweight=FONT_W_BOLD,
        color="#FFFFFF",
        va="center",
        ha="center",
        zorder=5,
    )
    pj_cards = [
        ("PJSIP 信令引擎", ["RFC 3261 事务/对话", "Digest MD5 / rport", "UDP & TCP 传输层"]),
        ("PJMEDIA 媒体引擎", ["音视频会议桥", "Opus / G.722 / PCMU", "OpenH264 / VP8 / VT"]),
        ("PJNATH 穿透引擎", ["RFC 8445 ICE 引擎", "STUN / TURN 协议栈", "NAT 探测与打洞"]),
        ("PJLIB & Util", ["高性能内存池", "定时器 / 线程池", "Socket / 加密哈希"]),
    ]
    pw = 13.35
    pgap = 0.73
    for i, (t, ls) in enumerate(pj_cards):
        draw_card(ax, 7.1 + i * (pw + pgap), 15.9, pw, 7.7, t, ls, accent=C_VIOLET, title_size=8.0, body_size=7.1)

    # Layer 4: OS & Hardware Abstraction
    layer_band(6.1, 7.9, "系统层\nOS /\n驱动", C_SLATE, "#F1F5F9", C_BORDER)
    os_cards = [
        ("音视频硬件与测试源", ["macOS: AVFoundation / CoreAudio", "Win64: DirectShow / WASAPI", "无设备回退: Colorbar / Null Audio"]),
        ("编解码与图形底座", ["OpenH264 / libvpx / VideoToolbox", "FFmpeg libswscale / SDL2", "Qt 6 QPainter / OpenGL / Metal"]),
        ("操作系统网络协议栈", ["UDP / TCP Socket (动态端口)", "Loopback / LAN 网卡接口", "Wireshark / tshark 实时抓包"]),
    ]
    ow = 18.0
    ogap = 0.8
    for i, (t, ls) in enumerate(os_cards):
        draw_card(ax, 7.1 + i * (ow + ogap), 6.8, ow, 6.5, t, ls, accent=C_SLATE, title_size=7.9, body_size=6.9)

    # Right master container: Network & Server Topology
    draw_box(ax, 69.2, 5.0, 29.0, 47.6, fc="#F8FAFC", ec="#94A3B8", lw=1.3, radius=0.9, zorder=1)
    draw_pill(ax, 70.4, 50.8, 22.0, 2.4, "服务端基础设施与通信拓扑", fc=C_NAVY, fontsize=8.4)

    # Server 1: SIP Registrar / Proxy
    draw_card(
        ax,
        70.4,
        36.8,
        24.6,
        12.8,
        "SIP 呼叫中心服务端 (UDP/TCP 5060)",
        [
            "本地: bupt_sip_server.py (asyncio)",
            "校内: Freeiris2 (10.105.240.15:5060)",
            "• Digest MD5 鉴权 + OPTIONS 保活",
            "• 有状态代理 (Record-Route / rport)",
            "• 内置 IVR 12345 (PCMU 440/880Hz 回环)",
        ],
        accent=C_BLUE,
        fc="#FFFFFF",
        title_size=8.2,
        body_size=7.3,
    )

    # Server 2: coturn STUN/TURN
    draw_card(
        ax,
        70.4,
        21.4,
        24.6,
        11.6,
        "coturn STUN / TURN 服务器 (3478)",
        [
            "UDP/TCP 3478 · realm=bupt-voip.local",
            "静态凭证: bupt / bupt2026 (lt-cred)",
            "• STUN Binding 反射公网映射地址",
            "• TURN Allocate 中继 (49152-49300)",
            "• allow-loopback-peers 本地回环中继",
        ],
        accent=C_AMBER,
        fc="#FFFFFF",
        title_size=8.2,
        body_size=7.3,
    )

    # Peer UAC
    draw_card(
        ax,
        70.4,
        6.4,
        24.6,
        11.4,
        "对端 SIP 终端 (Peer BUPT-SipPhone)",
        [
            "账号 3002 / bob (本机双端或跨机联调)",
            "• 服务器代理模式 & 无代理 P2P 直连",
            "• 双向音视频 RTP/RTCP 流",
            "• 支持来电接听 / Hold / IM / DTMF",
        ],
        accent=C_GREEN,
        fc="#FFFFFF",
        title_size=8.2,
        body_size=7.3,
    )

    # Inter-panel Network Connections (in the clean channel X=64.2..70.4)
    # 1. Client <-> SIP Server
    draw_arrow(
        ax,
        (64.2, 43.2),
        (70.3, 43.2),
        color=C_BLUE,
        lw=2.0,
        style="<|-|>",
        label="SIP/SDP\n5060",
        label_pos=0.5,
        label_size=7.0,
    )
    # 2. Client <-> coturn STUN/TURN
    draw_arrow(
        ax,
        (64.2, 27.2),
        (70.3, 27.2),
        color=C_AMBER,
        lw=2.0,
        style="<|-|>",
        label="STUN/TURN\n3478",
        label_pos=0.5,
        label_size=7.0,
    )
    # 3. Client <-> Peer Direct P2P RTP/RTCP
    draw_arrow(
        ax,
        (64.2, 12.0),
        (70.3, 12.0),
        color=C_GREEN,
        lw=2.2,
        style="<|-|>",
        label="RTP/RTCP\nP2P 媒体",
        label_pos=0.5,
        label_size=7.0,
    )
    # 4. SIP Server <-> Peer (proxied signaling, cleanly inside right container)
    draw_arrow(
        ax,
        (95.1, 41.0),
        (95.1, 14.5),
        color=C_BLUE,
        lw=1.6,
        ls="--",
        style="<|-|>",
        rad=-0.10,
    )
    ax.text(
        97.1,
        27.8,
        "代理信令",
        fontsize=7.2,
        fontweight=FONT_W_BOLD,
        color=C_BLUE,
        rotation=90,
        va="center",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.15", fc="#F8FAFC", ec="none"),
        zorder=10,
    )
    # 5. coturn <-> Peer (TURN Relay fallback)
    draw_arrow(
        ax,
        (82.7, 21.3),
        (82.7, 17.9),
        color=C_AMBER,
        lw=1.7,
        ls="--",
        style="<|-|>",
        label="TURN 中继回退",
        label_pos=0.5,
        label_offset=(0.0, 0.0),
        label_size=6.9,
    )

    draw_footer(
        ax,
        [
            (C_BLUE, "solid", "SIP/SDP 信令流 (UDP/TCP 5060)"),
            (C_GREEN, "solid", "P2P RTP/RTCP 音视频媒体流"),
            (C_AMBER, "dashed", "ICE/STUN 探测与 TURN 中继路径"),
            (C_VIOLET, "box", "PJSIP 2.18 核心协议栈"),
        ],
        right_note="图 1 · BUPT-SipPhone 系统总体架构",
    )
    return save_fig(fig, "01_system_architecture.png")


# ---------------------------------------------------------------------------
# Diagram 2: PJSIP 2.18 Module Architecture & mod_bupt_sniffer Flow
# ---------------------------------------------------------------------------

def gen_02_pjsip_message_dispatch() -> str:
    fig, ax = new_canvas(
        "PJSIP 2.18 模块架构与 mod_bupt_sniffer 信令拦截分发流程图",
        "PJSIP Layered Module Dispatch Priority Chain, Non-Intrusive Raw SIP/SDP Sniffer Hook & Thread-Safe Qt Bridging",
    )

    # Upper zone: PJSIP Module Dispatch Pipeline (Y: 30.5..52.5)
    draw_box(ax, 1.8, 30.5, 96.4, 22.0, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 50.6, 35.0, 2.3, "PJSIP 2.18 协议栈模块分发链 (pjsip_endpt_register_module)", fc=C_NAVY, fontsize=8.3)

    # RX banner arrow above cards
    draw_arrow(
        ax,
        (4.0, 48.3),
        (95.5, 48.3),
        color=C_BLUE,
        lw=2.0,
        style="-|>",
        label="RX 接收路径：网络报文 → 传输层 → mod_bupt_sniffer 抓包 → 事务层 → 对话层 → PJSUA 应用回调",
        label_pos=0.5,
        label_size=7.6,
    )

    # 6 Pipeline Modules
    mods = [
        (3.2, 13.0, "1. 传输层", C_SLATE, C_BG_CARD, "PRIORITY: 8", ["UDP / TCP 传输", "Socket 收发字节", "TLS / 保活维护", "5062 / 5060"]),
        (18.5, 13.0, "2. Endpoint", C_CYAN, C_BG_CARD, "核心分发调度", ["pjsip_endpt", "报文词法解析", "构造 rdata/tdata", "按优先级分发"]),
        (33.8, 16.5, "3. mod_bupt_sniffer", C_AMBER, C_AMBER_BG, "TRANSPORT - 1 (最高拦截)", ["on_rx_request / response", "on_tx_request / response", "完整提取原始 SIP + SDP", "只读复制，返回 PJ_FALSE"]),
        (52.6, 13.2, "4. 事务层", C_VIOLET, C_BG_CARD, "PRIORITY: 48", ["pjsip_tsx_layer", "INVITE/Non-INVITE", "T1/T2 重传定时", "branch 匹配"]),
        (68.1, 13.2, "5. 对话 / UA 层", C_BLUE, C_BG_CARD, "PRIORITY: 32", ["pjsip_ua_layer", "inv_session / SDP", "Call-ID / Tag 维护", "Route 路由集"]),
        (83.6, 13.2, "6. PJSUA 应用层", C_GREEN, C_BG_CARD, "PRIORITY: 64", ["pjsua_callback", "on_reg_state2", "on_call_state", "on_pager2 (IM)"]),
    ]

    for x, w, title, accent, fc, prio, lines in mods:
        lw_val = 2.2 if "sniffer" in title else 1.2
        draw_box(ax, x, 34.4, w, 12.2, fc=fc, ec=accent, lw=lw_val, radius=0.55, shadow=True, zorder=3)
        # Header bar
        ax.add_patch(
            FancyBboxPatch(
                (x + 0.12, 44.3),
                w - 0.24,
                2.15,
                boxstyle="round,pad=0.0,rounding_size=0.4",
                fc=accent,
                ec="none",
                zorder=4,
            )
        )
        ax.text(
            x + w / 2.0,
            45.38,
            title,
            fontsize=8.3,
            fontweight=FONT_W_BOLD,
            color="#FFFFFF",
            va="center",
            ha="center",
            zorder=5,
        )
        # Priority sub-pill
        draw_pill(
            ax,
            x + 0.8,
            42.25,
            w - 1.6,
            1.65,
            prio,
            fc="#FFFFFF" if "sniffer" in title else "#F1F5F9",
            ec=accent,
            tc=accent,
            fontsize=6.8,
            zorder=5,
        )
        ax.text(
            x + w / 2.0,
            38.3,
            "\n".join(lines),
            fontsize=7.3,
            color=C_SLATE,
            va="center",
            ha="center",
            linespacing=1.35,
            zorder=5,
        )

    # Short connectors between modules
    for x1, x2 in [(16.25, 18.45), (31.55, 33.75), (50.35, 52.55), (65.85, 68.05), (81.35, 83.55)]:
        draw_arrow(ax, (x1, 40.5), (x2, 40.5), color=C_SLATE, lw=1.4, style="<|-|>")

    # TX banner arrow below cards
    draw_arrow(
        ax,
        (95.5, 32.3),
        (4.0, 32.3),
        color=C_CYAN,
        lw=2.0,
        style="-|>",
        label="TX 发送路径：应用发起呼叫/消息 → 对话/事务封装 → mod_bupt_sniffer 捕获 TX 报文 → 传输层发送",
        label_pos=0.5,
        label_size=7.6,
    )

    # Lower zone: Thread Boundary & Qt GUI Delivery (Y: 5.0..28.2)
    # Left half: PJSIP Worker Thread (X: 1.8..47.4)
    draw_box(ax, 1.8, 5.0, 45.6, 23.0, fc="#FFFBEB", ec=C_AMBER_BD, lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 26.2, 23.8, 2.3, "PJSIP 后台工作线程 (Worker Thread)", fc=C_AMBER, fontsize=8.1)

    # Stacked vertically inside Worker Thread so outgoing arrows NEVER cross each other!
    draw_card(
        ax,
        3.4,
        18.6,
        42.4,
        6.5,
        "SipPacketSniffer 抓包封装 (独立只读旁路)",
        [
            "• 拦截全部 RX/TX 原始 SIP + SDP 报文，提取方法/状态/源目的 IP:Port",
            "• 组装值类型 bupt::SipPacketRecord，始终返回 PJ_FALSE 放行原报文",
        ],
        accent=C_AMBER,
        fc="#FFFFFF",
        title_size=8.1,
        body_size=7.2,
    )

    draw_card(
        ax,
        3.4,
        11.2,
        42.4,
        6.4,
        "SipEngine 协议与会话回调适配层",
        [
            "• on_reg_state2 / on_incoming_call / on_call_state / on_call_media_state",
            "• on_pager2 / on_pager_status2 (IM 收发)  &  NAT 探测结果汇总",
        ],
        accent=C_GREEN,
        fc="#FFFFFF",
        title_size=8.1,
        body_size=7.2,
    )

    draw_box(ax, 3.4, 5.9, 42.4, 4.3, fc="#FFFFFF", ec=C_BORDER, lw=1.0, radius=0.45, zorder=3)
    ax.text(
        24.6,
        8.05,
        "线程安全隔离：底层 pj_thread 严禁直接操作 Qt Widget，全部数据按值注册\n"
        "Q_DECLARE_METATYPE 后经 Qt 事件队列异步投递至主线程，彻底消除锁死与竞态。",
        fontsize=7.25,
        color=C_SLATE,
        va="center",
        ha="center",
        linespacing=1.38,
        zorder=4,
    )

    # Vertical dashed thread boundary wall in clean channel (X=51.8)
    ax.plot([51.8, 51.8], [5.0, 28.0], color=C_RED, lw=1.8, ls="--", zorder=5)
    ax.text(
        51.8,
        29.0,
        "线程安全边界",
        fontsize=7.4,
        fontweight=FONT_W_BOLD,
        color=C_RED,
        va="center",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.18", fc=C_RED_BG, ec=C_RED_BD, lw=0.7),
        zorder=6,
    )

    # Center Bridge Card (X: 56.2..70.2)
    draw_card(
        ax,
        56.2,
        11.8,
        14.0,
        12.4,
        "跨线程队列桥接",
        [
            "QMetaObject::",
            "invokeMethod(...)",
            "Qt::QueuedConnection",
            "异步无锁投递",
            "零 UI 卡顿 / 零竞态",
        ],
        accent=C_BLUE,
        fc=C_BLUE_BG,
        title_size=8.1,
        body_size=7.2,
        zorder=5,
    )

    # Right half: Qt 6 Main GUI Thread (X: 73.2..98.2)
    draw_box(ax, 73.2, 5.0, 25.0, 23.0, fc=C_BLUE_BG, ec=C_BLUE_BD, lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 74.4, 26.2, 21.6, 2.3, "Qt 6 主事件循环线程 (GUI Thread)", fc=C_BLUE, fontsize=8.1)

    draw_card(
        ax,
        74.6,
        17.8,
        22.2,
        7.3,
        "SipInspectorWidget 信令抓包器",
        [
            "实时追加抓包表格 (方法/状态着色)",
            "关键字 & 仅 SDP 过滤 · 报文高亮 · 导出",
        ],
        accent=C_AMBER,
        fc="#FFFFFF",
        title_size=7.9,
        body_size=7.1,
    )
    draw_card(
        ax,
        74.6,
        6.2,
        22.2,
        9.8,
        "MainWindow & 业务视图刷新",
        [
            "• 顶部注册状态徽章 & NAT 信息更新",
            "• 来电横幅 / 通话控制栏 / 计时器",
            "• IM 气泡渲染 & CallStorage 历史落盘",
        ],
        accent=C_BLUE,
        fc="#FFFFFF",
        title_size=7.9,
        body_size=7.1,
    )

    # Clean non-overlapping vertical connections from upper pipeline to lower worker thread
    # 1. mod_bupt_sniffer (X=41.5) drops straight down into SipPacketSniffer (X=38.5) — well right of the left Worker pill!
    draw_arrow(
        ax,
        (41.5, 34.3),
        (38.5, 25.2),
        color=C_AMBER,
        lw=1.9,
        ls="--",
        label="实时钩子回调",
        label_pos=0.45,
        label_offset=(0.0, 0.0),
        label_size=7.2,
    )
    # 2. PJSUA App Layer (X=90.2) routes cleanly down & left into right side of SipEngine
    ax.plot([90.2, 90.2, 48.8, 48.8], [34.3, 29.8, 29.8, 16.2], color=C_GREEN, lw=1.8, ls="--", zorder=7)
    draw_arrow(ax, (48.8, 16.2), (45.9, 16.2), color=C_GREEN, lw=1.8, ls="--")
    ax.text(
        70.5,
        29.8,
        "PJSUA 业务状态回调 (on_call_state / on_reg_state2 / on_pager2)",
        fontsize=7.2,
        fontweight=FONT_W_BOLD,
        color=C_GREEN,
        va="center",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.18", fc="#FFFFFF", ec=C_GREEN_BD, lw=0.7),
        zorder=9,
    )

    # Clean parallel horizontal arrows across thread boundary
    draw_arrow(ax, (45.9, 21.4), (56.1, 21.4), color=C_AMBER, lw=1.8, label="sipPacket\nCaptured", label_pos=0.48, label_size=6.8)
    draw_arrow(ax, (45.9, 14.4), (56.1, 14.4), color=C_GREEN, lw=1.8, label="状态 / 通话\nIM 信号", label_pos=0.48, label_size=6.8)
    draw_arrow(ax, (70.3, 21.4), (74.5, 21.4), color=C_AMBER, lw=1.8)
    draw_arrow(ax, (70.3, 14.4), (74.5, 11.4), color=C_BLUE, lw=1.8)

    draw_footer(
        ax,
        [
            (C_BLUE, "solid", "RX 入站信令流"),
            (C_CYAN, "solid", "TX 出站信令流"),
            (C_AMBER, "dashed", "mod_bupt_sniffer 非侵入抓包路径"),
            (C_GREEN, "dashed", "PJSUA 业务回调路径"),
        ],
        right_note="图 2 · PJSIP 2.18 模块分发与信令拦截架构",
    )
    return save_fig(fig, "02_pjsip_message_dispatch.png")


# ---------------------------------------------------------------------------
# Diagram 3: Audio/Video Media Pipeline & Qt PiP Rendering
# ---------------------------------------------------------------------------

def gen_03_av_media_pipeline() -> str:
    fig, ax = new_canvas(
        "音视频采集、编解码、传输与 Qt 画中画渲染流水线",
        "End-to-End Dual-Track Audio/Video Processing via PJMEDIA Conference Bridges, ICE/RTP Transport & VideoFrameSink",
    )

    # Track A container: Video Pipeline (Y: 32.5..52.2)
    draw_box(ax, 1.8, 32.5, 96.4, 19.7, fc=C_BLUE_BG, ec=C_BLUE_BD, lw=1.15, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 50.3, 27.5, 2.3, "视频媒体处理流水线 (Video Track · H.264 / VP8)", fc=C_BLUE, fontsize=8.3)

    # Track B container: Audio Pipeline (Y: 13.0..30.6)
    draw_box(ax, 1.8, 13.0, 96.4, 17.6, fc=C_GREEN_BG, ec=C_GREEN_BD, lw=1.15, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 28.7, 29.0, 2.3, "音频媒体处理流水线 (Audio Track · Opus / G.722 / PCMU)", fc=C_GREEN, fontsize=8.3)

    # Center Vertical Network Bus spanning BOTH tracks (X: 52.8..64.2, Y: 14.2..48.4)
    draw_box(ax, 52.8, 14.2, 11.4, 34.2, fc=C_AMBER_BG, ec=C_AMBER, lw=1.8, radius=0.7, shadow=True, zorder=5)
    ax.add_patch(
        FancyBboxPatch(
            (52.95, 45.95),
            11.1,
            2.35,
            boxstyle="round,pad=0.0,rounding_size=0.45",
            fc=C_AMBER,
            ec="none",
            zorder=6,
        )
    )
    ax.text(58.5, 47.12, "ICE / RTP 传输总线", fontsize=8.2, fontweight=FONT_W_BOLD, color="#FFFFFF", va="center", ha="center", zorder=7)
    ax.text(
        58.5,
        40.0,
        "视频 RTP 载荷\nH.264 (PT 97/98)\nVP8 (PT 102)\n640×480 @ 15fps\n~512 kbps",
        fontsize=7.25,
        color=C_NAVY,
        va="center",
        ha="center",
        linespacing=1.32,
        zorder=7,
    )
    ax.plot([54.2, 62.8], [33.5, 33.5], color=C_AMBER_BD, lw=1.1, ls="--", zorder=6)
    ax.text(
        58.5,
        29.2,
        "PJNATH ICE\n候选对选路\nHost / Srflx /\nTURN Relay",
        fontsize=7.3,
        fontweight=FONT_W_BOLD,
        color=C_AMBER,
        va="center",
        ha="center",
        linespacing=1.35,
        zorder=7,
    )
    ax.plot([54.2, 62.8], [24.6, 24.6], color=C_AMBER_BD, lw=1.1, ls="--", zorder=6)
    ax.text(
        58.5,
        19.4,
        "音频 RTP 载荷\nOpus / G.722 /\nPCMU / PCMA\n+ RFC 2833 DTMF\n+ RTCP SR / RR",
        fontsize=7.3,
        color=C_NAVY,
        va="center",
        ha="center",
        linespacing=1.35,
        zorder=7,
    )

    # Video Cards (Left: TX, Right: RX)
    draw_card(
        ax, 3.2, 34.4, 14.0, 14.0, "1. 视频采集源",
        ["macOS: AVFoundation", "Win64: DirectShow", "内置测试源: Colorbar", "自动降级无摄像头", "输出 I420 原始帧"],
        accent=C_BLUE, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 19.6, 34.4, 14.4, 14.0, "2. 视频会议桥",
        ["PJMEDIA Video Conf", "pjsua_vid_conf_connect", "多路分发与格式适配", "• 上行至编码器", "• 分路至本地 PiP"],
        accent=C_CYAN, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 36.4, 34.4, 14.0, 14.0, "3. 视频编码打包",
        ["OpenH264 软件编码", "VideoToolbox 硬件加速", "libvpx (VP8 备选)", "RFC 6184 NAL 分片", "码率与关键帧控制"],
        accent=C_VIOLET, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 66.6, 34.4, 14.0, 14.0, "4. 视频解码与桥接",
        ["RTP 乱序重组", "H.264 / VP8 解码", "远端视频桥槽位", "slot_id 接入自定义", "pjmedia_port Sink"],
        accent=C_VIOLET, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 83.0, 34.4, 13.8, 14.0, "5. Qt 画中画渲染",
        ["VideoFrameSink 抽帧", "BT.601 I420→RGB32", "emit QImage 信号", "主画面: 远端视频", "右下角: 本地 PiP + HUD"],
        accent=C_BLUE, title_size=8.1, body_size=7.2,
    )

    # Video horizontal arrows
    for x1, x2 in [(17.25, 19.55), (34.05, 36.35), (50.45, 52.75), (64.25, 66.55), (80.65, 82.95)]:
        draw_arrow(ax, (x1, 41.4), (x2, 41.4), color=C_BLUE, lw=1.8)

    # Local PiP bypass arc cleanly above all Video cards & bus
    draw_arrow(
        ax,
        (26.8, 48.5),
        (89.9, 48.5),
        color=C_CYAN,
        lw=1.6,
        ls="--",
        rad=-0.065,
        label="本地预览分路 (localVideoFrame → PiP 右下角叠层，不占外部 SDL 弹窗)",
        label_pos=0.55,
        label_offset=(0.0, 2.0),
        label_size=7.2,
    )

    # Audio Cards (Left: TX, Right: RX)
    draw_card(
        ax, 3.2, 14.6, 14.0, 12.6, "1. 音频采集",
        ["CoreAudio / WASAPI", "自动化: Null Snd Dev", "回声消除 AEC / 降噪", "PCM 采样帧输出"],
        accent=C_GREEN, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 19.6, 14.6, 14.4, 12.6, "2. 音频会议桥",
        ["PJMEDIA Audio Conf", "麦克风静音 / 增益", "TX/RX 电平实时监测", "混音分路至录音器"],
        accent=C_GREEN, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 36.4, 14.6, 14.0, 12.6, "3. 音频编码",
        ["Opus (48kHz 高清)", "G.722 / PCMU / PCMA", "RFC 2833 DTMF 注入", "20ms RTP 音频打包"],
        accent=C_VIOLET, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 66.6, 14.6, 14.0, 12.6, "4. 抖动缓冲与解码",
        ["自适应 Jitter Buffer", "丢包补偿 (PLC)", "多编码解码还原 PCM", "接入远端音频桥槽位"],
        accent=C_VIOLET, title_size=8.1, body_size=7.2,
    )
    draw_card(
        ax, 83.0, 14.6, 13.8, 12.6, "5. 播放与 WAV 录音",
        ["本地扬声器实时播放", "软件增益调节 (0-2x)", "pjsua_recorder 混音", "一键落盘 .wav 文件"],
        accent=C_GREEN, title_size=8.1, body_size=7.2,
    )

    # Audio horizontal arrows
    for x1, x2 in [(17.25, 19.55), (34.05, 36.35), (50.45, 52.75), (64.25, 66.55), (80.65, 82.95)]:
        draw_arrow(ax, (x1, 20.9), (x2, 20.9), color=C_GREEN, lw=1.8)

    # Bottom Telemetry / QoS Bar (Y: 5.0..11.2)
    draw_box(ax, 1.8, 5.0, 96.4, 6.2, fc=C_VIOLET_BG, ec=C_VIOLET_BD, lw=1.2, radius=0.7, zorder=2)
    draw_pill(ax, 3.0, 6.9, 17.5, 2.4, "QoS 质量监控旁路", fc=C_VIOLET, fontsize=8.3)
    ax.text(
        22.5,
        8.1,
        "MediaStatsCollector (500ms 定时调用 pjsua_call_get_stream_stat)  →  实时解析 RTCP SR/RR 与 RTP 计数增量\n"
        "计算网络时延 RTT (ms)、抖动 Jitter (ms)、丢包率 (%)、音视频 TX/RX 码率 (kbps) 与 ICE 候选对信息  →  驱动 QosChartWidget 双图渲染",
        fontsize=7.9,
        color=C_NAVY,
        va="center",
        ha="left",
        linespacing=1.45,
        zorder=4,
    )
    draw_arrow(ax, (58.5, 14.1), (58.5, 11.3), color=C_VIOLET, lw=1.8, ls="--")

    draw_footer(
        ax,
        [
            (C_BLUE, "solid", "视频媒体主链路"),
            (C_CYAN, "dashed", "本地预览 PiP 旁路"),
            (C_GREEN, "solid", "音频媒体主链路"),
            (C_AMBER, "box", "PJNATH ICE / RTP / RTCP 传输"),
            (C_VIOLET, "dashed", "RTCP QoS 实时遥测采集"),
        ],
        right_note="图 3 · 音视频媒体流水线与渲染机制",
    )
    return save_fig(fig, "03_av_media_pipeline.png")


# ---------------------------------------------------------------------------
# Diagram 4: NAT Types Comparison & Dual-Layer ICE/STUN/TURN Traversal
# ---------------------------------------------------------------------------

def gen_04_nat_traversal_ice() -> str:
    fig, ax = new_canvas(
        "NAT 四种类型对比与信令层 + 媒体层双层内网穿透原理图",
        "RFC 3489 NAT Taxonomy Comparison & Dual-Layer Traversal Architecture (SIP rport/Contact + PJNATH ICE/STUN/TURN)",
    )

    # Left Panel: 4 NAT Types (X: 1.8..45.8, Y: 5.0..52.4)
    draw_box(ax, 1.8, 5.0, 44.0, 47.4, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.85, zorder=1)
    draw_pill(ax, 3.0, 50.6, 26.0, 2.3, "RFC 3489 四种 NAT 类型特性与穿透难度", fc=C_NAVY, fontsize=8.3)

    nat_types = [
        (
            39.2,
            "1. Full Cone NAT (完全锥型)",
            "STUN 直接穿透",
            C_GREEN,
            C_GREEN_BG,
            C_GREEN_BD,
            "映射规则：内网 (IP_in, Port_in) 恒定映射至单一 (IP_pub, Port_pub)\n"
            "过滤规则：任意外部主机均可直接向 (IP_pub, Port_pub) 发送数据包\n"
            "穿透策略：仅需 STUN 探测公网地址即可直接建立 P2P 媒体连接",
        ),
        (
            28.1,
            "2. Restricted Cone NAT (地址受限锥型)",
            "ICE 双向打洞",
            C_CYAN,
            C_CYAN_BG,
            C_CYAN_BD,
            "映射规则：映射恒定不变 (Endpoint-Independent Mapping)\n"
            "过滤规则：仅放行内网曾发送过报文的外部 IP (不限外部端口)\n"
            "穿透策略：通过 SIP 交换候选地址后，双方互发 STUN 包打开放行规则",
        ),
        (
            17.0,
            "3. Port Restricted Cone NAT (端口受限锥型)",
            "ICE 精准打洞",
            C_AMBER,
            C_AMBER_BG,
            C_AMBER_BD,
            "映射规则：映射恒定不变；家用 / 校园路由器最常见类型\n"
            "过滤规则：严格校验外部源 (IP, Port) 必须与出站目的完全匹配\n"
            "穿透策略：PJNATH ICE 并发连通性检查精确匹配端口完成打洞",
        ),
        (
            5.9,
            "4. Symmetric NAT (对称型 NAT)",
            "TURN 中继回退",
            C_RED,
            C_RED_BG,
            C_RED_BD,
            "映射规则：访问不同目标 (DstIP, DstPort) 分配不同公网端口\n"
            "过滤规则：端口严格受限，STUN 反射端口无法被对端复用\n"
            "穿透策略：P2P 打洞失效，自动回退至 coturn TURN 服务器中继转发",
        ),
    ]

    for y, title, badge, accent, bg, bd, desc in nat_types:
        draw_box(ax, 3.0, y, 41.6, 9.8, fc="#FFFFFF", ec=bd, lw=1.3, radius=0.6, shadow=True, zorder=3)
        # Left accent bar
        ax.add_patch(
            FancyBboxPatch(
                (3.0, y),
                0.75,
                9.8,
                boxstyle="round,pad=0.0,rounding_size=0.35",
                fc=accent,
                ec="none",
                zorder=4,
            )
        )
        ax.text(4.6, y + 8.1, title, fontsize=9.1, fontweight=FONT_W_BOLD, color=C_NAVY, va="center", ha="left", zorder=5)
        draw_pill(ax, 33.4, y + 7.1, 10.2, 2.0, badge, fc=bg, ec=accent, tc=accent, fontsize=7.4, zorder=5)
        ax.text(
            4.6,
            y + 3.5,
            desc,
            fontsize=7.35,
            color=C_SLATE,
            va="center",
            ha="left",
            linespacing=1.42,
            zorder=5,
        )

    # Right Panel: Dual-Layer NAT Traversal (X: 48.0..98.2, Y: 5.0..52.4)
    draw_box(ax, 48.0, 5.0, 50.2, 47.4, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.85, zorder=1)
    draw_pill(ax, 49.2, 50.6, 30.0, 2.3, "BUPT-SipPhone 双层内网穿透体系", fc=C_NAVY, fontsize=8.3)

    # Layer A: Signaling Layer Traversal (Y: 34.5..49.2)
    draw_box(ax, 49.4, 34.4, 47.4, 14.6, fc=C_BLUE_BG, ec=C_BLUE_BD, lw=1.2, radius=0.7, zorder=2)
    draw_pill(ax, 50.6, 46.8, 25.5, 2.1, "第一层：SIP 信令层穿透 (RFC 3581 + Contact 重写)", fc=C_BLUE, fontsize=7.9)

    draw_card(
        ax, 50.6, 35.8, 13.8, 9.8, "NAT 内网客户端",
        ["私有地址 192.168.x.x", "REGISTER 携带 ;rport", "15s UDP CRLF 保活", "保持 NAT 会话表项"],
        accent=C_BLUE, title_size=7.9, body_size=7.0,
    )
    draw_card(
        ax, 66.8, 35.8, 14.2, 9.8, "SIP 服务器 NAT 感知",
        ["提取真实源 IP:Port", "注入 received & rport", "对称响应路由回源口", "记录 NAT Contact 绑定"],
        accent=C_CYAN, title_size=7.9, body_size=7.0,
    )
    draw_card(
        ax, 83.4, 35.8, 12.2, 9.8, "Contact 自愈",
        ["解析 200 OK Via", "发现公网映射变更", "自动触发 Contact 重写", "保障后续呼入可达"],
        accent=C_GREEN, title_size=7.9, body_size=7.0,
    )
    draw_arrow(ax, (64.45, 41.6), (66.75, 41.6), color=C_BLUE, lw=1.6)
    draw_arrow(ax, (66.75, 39.2), (64.45, 39.2), color=C_CYAN, lw=1.6)
    draw_arrow(ax, (81.05, 40.4), (83.35, 40.4), color=C_GREEN, lw=1.6)

    # Layer B: Media Layer Traversal (Y: 6.2..32.6)
    draw_box(ax, 49.4, 6.2, 47.4, 26.4, fc="#FFFFFF", ec=C_GREEN_BD, lw=1.2, radius=0.7, zorder=2)
    draw_pill(ax, 50.6, 30.3, 28.5, 2.1, "第二层：RTP 媒体层穿透 (PJNATH ICE / STUN / TURN)", fc=C_GREEN, fontsize=7.9)

    # Stage 1: Candidate Gathering
    ax.text(50.8, 28.6, "阶段 1 · ICE 候选地址收集 (Candidate Gathering)", fontsize=8.0, fontweight=FONT_W_BOLD, color=C_NAVY, va="center", ha="left", zorder=4)
    cands = [
        (50.6, "Host 候选 (优先级最高)", ["本地网卡 IP:Port", "局域网内直连零中转"], C_GREEN, C_GREEN_BG),
        (65.9, "Srflx 候选 (STUN 3478)", ["STUN Binding Request", "获取反射公网 IP:Port"], C_CYAN, C_CYAN_BG),
        (81.2, "Relay 候选 (TURN 3478)", ["coturn ALLOCATE 分配", "中继端口 49152-49300"], C_AMBER, C_AMBER_BG),
    ]
    for cx, ct, cl, ca, cbg in cands:
        draw_card(ax, cx, 21.4, 14.4, 6.1, ct, cl, accent=ca, fc=cbg, title_size=7.4, body_size=6.9)

    # Stage 2: SDP Exchange & Connectivity Checks
    draw_arrow(ax, (73.1, 21.3), (73.1, 19.6), color=C_SLATE, lw=1.5)
    draw_box(ax, 50.6, 14.3, 45.0, 5.2, fc=C_VIOLET_BG, ec=C_VIOLET_BD, lw=1.1, radius=0.5, zorder=3)
    ax.text(
        73.1,
        16.9,
        "阶段 2 · SDP 候选交换与双向连通性检查 (Connectivity Checks)\n"
        "INVITE / 200 OK 携带 a=candidate、ice-ufrag、ice-pwd  →  按优先级配对发起 STUN 打洞测试",
        fontsize=7.6,
        fontweight=FONT_W_REG,
        color=C_NAVY,
        va="center",
        ha="center",
        linespacing=1.45,
        zorder=4,
    )

    # Stage 3: Split Outcome (P2P vs TURN Relay)
    draw_arrow(ax, (63.0, 14.2), (61.5, 12.2), color=C_GREEN, lw=1.8)
    draw_arrow(ax, (83.2, 14.2), (84.7, 12.2), color=C_AMBER, lw=1.8, ls="--")

    draw_card(
        ax, 50.6, 7.1, 21.8, 5.0, "P2P 打洞成功 (优先提名)",
        ["Host / Srflx 候选对直连传输 RTP", "端到端最低时延，无服务器带宽开销"],
        accent=C_GREEN, fc=C_GREEN_BG, title_size=7.7, body_size=6.9,
    )
    draw_card(
        ax, 73.8, 7.1, 21.8, 5.0, "Symmetric NAT 回退 TURN 中继",
        ["coturn CREATE_PERMISSION 授权", "经 3478 / 49152-49300 稳定转发 RTP"],
        accent=C_AMBER, fc=C_AMBER_BG, title_size=7.7, body_size=6.9,
    )

    draw_footer(
        ax,
        [
            (C_BLUE, "solid", "SIP 信令层 NAT 修复 (rport/received)"),
            (C_GREEN, "solid", "ICE P2P 打洞直连路径"),
            (C_AMBER, "dashed", "coturn TURN 中继回退路径"),
            (C_RED, "box", "对称型 NAT (必须中继)"),
        ],
        right_note="图 4 · NAT 分类与双层内网穿透原理",
    )
    return save_fig(fig, "04_nat_traversal_ice.png")


# ---------------------------------------------------------------------------
# Diagram 5: Complete SIP / SDP / RTP / RTCP Protocol Sequence Diagram
# ---------------------------------------------------------------------------

def gen_05_sip_protocol_sequence() -> str:
    fig, ax = new_canvas(
        "完整 SIP / SDP / RTP / RTCP 通信时序图",
        "Complete Protocol Sequence: Digest MD5 Registration + OPTIONS Keep-Alive, Proxied A/V Call, Hold re-INVITE, IM/DTMF & BYE",
    )

    # --- Panel A: Registration & OPTIONS Keep-Alive (X: 1.8..38.8) ---
    draw_box(ax, 1.8, 5.0, 37.0, 47.5, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 50.7, 29.0, 2.3, "A. Digest MD5 注册鉴权与 OPTIONS 保活", fc=C_BLUE, fontsize=8.2)

    ax1, ax2 = 9.8, 30.8
    # Actor headers
    draw_pill(ax, ax1 - 5.8, 46.8, 11.6, 2.7, "UAC 客户端\n(3001:5062)", fc=C_NAVY, fontsize=7.6)
    draw_pill(ax, ax2 - 6.2, 46.8, 12.4, 2.7, "SIP Registrar\n(127.0.0.1:5060)", fc=C_BLUE, fontsize=7.6)
    # Lifelines
    ax.plot([ax1, ax1], [15.5, 46.7], color="#94A3B8", lw=1.4, ls="--", zorder=2)
    ax.plot([ax2, ax2], [15.5, 46.7], color="#94A3B8", lw=1.4, ls="--", zorder=2)

    def seq_msg(x_from: float, x_to: float, y: float, text: str, color: str = C_BLUE, ls: str = "-", fontsize: float = 7.3) -> None:
        draw_arrow(ax, (x_from, y), (x_to, y), color=color, lw=1.6, ls=ls)
        mx = (x_from + x_to) / 2.0
        ax.text(
            mx,
            y + 0.58,
            text,
            fontsize=fontsize,
            fontweight=FONT_W_BOLD,
            color=color,
            va="bottom",
            ha="center",
            bbox=dict(boxstyle="round,pad=0.14", fc="#F8FAFC", ec="none", alpha=0.9),
            zorder=9,
        )

    seq_msg(ax1, ax2, 43.8, "1. REGISTER (无鉴权, Via;rport)", C_BLUE)
    seq_msg(ax2, ax1, 39.8, "2. 401 Unauthorized (realm, nonce, MD5)", C_AMBER, ls="--")

    # Digest calculation box on UAC
    draw_box(ax, 3.0, 34.4, 15.2, 3.8, fc=C_VIOLET_BG, ec=C_VIOLET_BD, lw=1.0, radius=0.45, zorder=5)
    ax.text(10.6, 36.3, "计算 Digest MD5 摘要\nHA1 / HA2 / response", fontsize=7.1, fontweight=FONT_W_BOLD, color=C_VIOLET, va="center", ha="center", linespacing=1.3, zorder=6)

    seq_msg(ax1, ax2, 31.8, "3. REGISTER (Authorization: Digest)", C_BLUE)

    # Binding verify box on Server
    draw_box(ax, 22.8, 26.8, 14.8, 3.4, fc=C_GREEN_BG, ec=C_GREEN_BD, lw=1.0, radius=0.45, zorder=5)
    ax.text(30.2, 28.5, "校验 MD5 并存储 NAT 绑定\n3001 → 127.0.0.1:5062", fontsize=7.0, fontweight=FONT_W_BOLD, color=C_GREEN, va="center", ha="center", linespacing=1.3, zorder=6)

    seq_msg(ax2, ax1, 24.3, "4. 200 OK (expires=300, received/rport)", C_GREEN)
    seq_msg(ax2, ax1, 20.5, "5. OPTIONS Keep-Alive (立即 + 30s 周期)", C_CYAN)
    seq_msg(ax1, ax2, 17.0, "6. 200 OK (维持 NAT 映射表项)", C_CYAN, ls="--")

    # Bottom IVR 12345 highlight note in Panel A
    draw_box(ax, 3.2, 6.2, 34.2, 7.8, fc=C_AMBER_BG, ec=C_AMBER_BD, lw=1.1, radius=0.55, zorder=3)
    ax.text(
        20.3,
        10.1,
        "内置 IVR 测试分机 (sip:12345@127.0.0.1:5060)\n"
        "INVITE → 100 Trying → 180 Ringing → 200 OK (PCMU SDP)\n"
        "→ ACK → 播放 440Hz/880Hz 欢迎音 & 对称 RTP 语音回环 → BYE",
        fontsize=7.2,
        color=C_NAVY,
        va="center",
        ha="center",
        linespacing=1.45,
        zorder=4,
    )

    # --- Panel B: Dual-Client Proxied Call + Hold + IM + BYE (X: 40.6..98.2) ---
    draw_box(ax, 40.6, 5.0, 57.6, 47.5, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 41.8, 50.7, 37.5, 2.3, "B. 代理音视频呼叫、Hold、IM/DTMF 与拆线完整时序", fc=C_NAVY, fontsize=8.2)

    bx1, bx2, bx3 = 48.0, 69.4, 90.8
    draw_pill(ax, bx1 - 6.0, 46.8, 12.0, 2.7, "主叫 UAC 3001\n(127.0.0.1:5062)", fc=C_NAVY, fontsize=7.6)
    draw_pill(ax, bx2 - 6.5, 46.8, 13.0, 2.7, "BUPT SIP Proxy\n(Record-Route;lr)", fc=C_BLUE, fontsize=7.6)
    draw_pill(ax, bx3 - 6.0, 46.8, 12.0, 2.7, "被叫 UAS 3002\n(127.0.0.1:5064)", fc=C_GREEN, fontsize=7.6)

    for bx in (bx1, bx2, bx3):
        ax.plot([bx, bx], [6.2, 46.7], color="#94A3B8", lw=1.4, ls="--", zorder=2)

    # Call setup
    seq_msg(bx1, bx2, 44.1, "1. INVITE (Audio+Video+ICE SDP)", C_BLUE, fontsize=7.1)
    seq_msg(bx2, bx1, 41.4, "2. 100 Trying", C_MUTED, ls="--", fontsize=7.0)
    seq_msg(bx2, bx3, 41.4, "3. INVITE (+Via, Record-Route)", C_BLUE, fontsize=7.1)

    seq_msg(bx3, bx2, 38.5, "4. 180 Ringing", C_AMBER, ls="--", fontsize=7.0)
    seq_msg(bx2, bx1, 38.5, "4. 180 Ringing", C_AMBER, ls="--", fontsize=7.0)

    seq_msg(bx3, bx2, 35.6, "5. 200 OK (Answer SDP)", C_GREEN, fontsize=7.1)
    seq_msg(bx2, bx1, 35.6, "5. 200 OK (Answer SDP)", C_GREEN, fontsize=7.1)

    seq_msg(bx1, bx2, 32.7, "6. ACK (via Route)", C_GREEN, fontsize=7.0)
    seq_msg(bx2, bx3, 32.7, "6. ACK (剥离 Route)", C_GREEN, fontsize=7.0)

    # Bidirectional RTP/RTCP Media Band
    draw_box(ax, 43.2, 26.8, 52.4, 4.4, fc=C_GREEN_BG, ec=C_GREEN, lw=1.4, radius=0.55, zorder=5)
    draw_arrow(ax, (bx1, 29.8), (bx3, 29.8), color=C_GREEN, lw=2.0, style="<|-|>", zorder=6)
    ax.text(
        bx2,
        28.15,
        "双向 RTP/RTCP 音视频媒体流 (Opus/PCMU + H.264/VP8 + RFC 2833 DTMF · 经 ICE P2P 或 coturn TURN)",
        fontsize=7.3,
        fontweight=FONT_W_BOLD,
        color=C_GREEN,
        va="center",
        ha="center",
        zorder=7,
    )

    # Hold re-INVITE
    seq_msg(bx1, bx2, 23.6, "7. re-INVITE (Hold: a=sendonly)", C_AMBER, fontsize=7.0)
    seq_msg(bx2, bx3, 23.6, "7. re-INVITE (a=sendonly)", C_AMBER, fontsize=7.0)
    seq_msg(bx3, bx2, 20.8, "8. 200 OK (a=recvonly) / ACK", C_AMBER, ls="--", fontsize=7.0)
    seq_msg(bx2, bx1, 20.8, "8. 200 OK (a=recvonly) / ACK", C_AMBER, ls="--", fontsize=7.0)

    # Resume re-INVITE
    seq_msg(bx1, bx2, 17.9, "9. re-INVITE (Resume: a=sendrecv)", C_CYAN, fontsize=7.0)
    seq_msg(bx2, bx3, 17.9, "9. re-INVITE + 200 OK + ACK", C_CYAN, fontsize=7.0)

    # RFC 3428 IM MESSAGE
    seq_msg(bx1, bx2, 14.9, "10. MESSAGE (UTF-8 即时消息)", C_VIOLET, fontsize=7.0)
    seq_msg(bx2, bx3, 14.9, "10. MESSAGE → 200 OK", C_VIOLET, fontsize=7.0)
    seq_msg(bx2, bx1, 12.3, "11. 200 OK (IM 送达确认)", C_VIOLET, ls="--", fontsize=7.0)

    # BYE teardown
    seq_msg(bx3, bx2, 9.5, "12. BYE (挂断拆线)", C_RED, fontsize=7.1)
    seq_msg(bx2, bx1, 9.5, "12. BYE (沿对话路由)", C_RED, fontsize=7.1)
    seq_msg(bx1, bx2, 6.8, "13. 200 OK", C_RED, ls="--", fontsize=7.0)
    seq_msg(bx2, bx3, 6.8, "13. 200 OK (释放对话与媒体)", C_RED, ls="--", fontsize=7.0)

    draw_footer(
        ax,
        [
            (C_BLUE, "solid", "注册与呼叫建立信令"),
            (C_GREEN, "solid", "200 OK / ACK 与 RTP 媒体流"),
            (C_AMBER, "solid", "401 鉴权挑战 / Hold 保持"),
            (C_VIOLET, "solid", "RFC 3428 即时消息"),
            (C_RED, "solid", "BYE 拆线释放"),
        ],
        right_note="图 5 · 完整 SIP/SDP/RTP 通信时序",
    )
    return save_fig(fig, "05_sip_protocol_sequence.png")


# ---------------------------------------------------------------------------
# Diagram 6: Development Environment, GitFlow & GitHub Actions Windows CI/CD
# ---------------------------------------------------------------------------

def gen_06_dev_gitflow_cicd() -> str:
    fig, ax = new_canvas(
        "开发环境、两人小组 GitFlow 协作与 GitHub Actions 自动构建流水线图",
        "Dual-Developer GitFlow Branching Model & Automated Windows x64 MSVC CI/CD Build, Packaging & Self-Test Pipeline",
    )

    # --- Top Panel: GitFlow Branching Model (Y: 31.8..52.5) ---
    draw_box(ax, 1.8, 31.8, 96.4, 20.7, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 50.6, 36.0, 2.3, "两人小组 GitFlow 分支协作与代码评审流程", fc=C_NAVY, fontsize=8.3)

    lanes = [
        (47.8, "main", "发布主分支 (Tag 触发 CI)", C_NAVY),
        (44.2, "develop", "联调集成分支", C_BLUE),
        (40.6, "feature/core-pjsip", "成员 A：PJSIP 核心与 CMake", C_VIOLET),
        (37.0, "feature/ui-qt6", "成员 B：Qt 6 界面与交互", C_CYAN),
        (33.4, "feature/server-capture", "共同：SIP/TURN 服务端与抓包", C_GREEN),
    ]

    # Branch name pills & horizontal rails
    for y, bname, role, col in lanes:
        draw_pill(ax, 3.0, y - 1.1, 14.5, 2.15, bname, fc=col, fontsize=7.5, zorder=4)
        ax.text(18.2, y, role, fontsize=7.3, color=C_SLATE, va="center", ha="left", zorder=4)
        ax.plot([36.2, 95.8], [y, y], color=col, lw=2.2, alpha=0.35, zorder=2)

    def node(x: float, y: float, col: str, label: str = "", label_dy: float = 1.35) -> None:
        ax.add_patch(Circle((x, y), 0.72, fc="#FFFFFF", ec=col, lw=2.2, zorder=8))
        ax.add_patch(Circle((x, y), 0.28, fc=col, ec="none", zorder=9))
        if label:
            ax.text(
                x,
                y + label_dy,
                label,
                fontsize=6.9,
                fontweight=FONT_W_BOLD,
                color=col,
                va="center",
                ha="center",
                bbox=dict(boxstyle="round,pad=0.16", fc="#FFFFFF", ec="none", alpha=1.0),
                zorder=11,
            )

    # Commits on main & develop
    node(37.6, 47.8, C_NAVY, "v0.1 初始化")
    node(41.2, 44.2, C_BLUE, "基线")
    draw_arrow(ax, (38.1, 47.2), (40.7, 44.8), color=C_BLUE, lw=1.5, zorder=5)

    # Clean stepped fork rails so diagonal lines NEVER collide with commit labels
    ax.plot([41.2, 43.4, 48.0], [43.5, 40.6, 40.6], color=C_VIOLET, lw=1.8, zorder=4)
    ax.plot([41.2, 43.4, 48.0], [43.5, 37.0, 37.0], color=C_CYAN, lw=1.8, zorder=4)
    ax.plot([41.2, 43.4, 48.0], [43.5, 33.4, 33.4], color=C_GREEN, lw=1.8, zorder=4)

    # feature/core-pjsip commits
    node(48.8, 40.6, C_VIOLET, "SipTypes/Engine")
    node(58.4, 40.6, C_VIOLET, "Sniffer/VideoSink")
    node(67.2, 40.6, C_VIOLET, "QoS/CMake")
    ax.plot([48.8, 67.2], [40.6, 40.6], color=C_VIOLET, lw=2.2, zorder=4)

    # feature/ui-qt6 commits
    node(48.8, 37.0, C_CYAN, "QSS/双主题")
    node(58.4, 37.0, C_CYAN, "VideoStage/QoS图")
    node(67.2, 37.0, C_CYAN, "Inspector/联调")
    ax.plot([48.8, 67.2], [37.0, 37.0], color=C_CYAN, lw=2.2, zorder=4)

    # feature/server-capture commits
    node(48.8, 33.4, C_GREEN, "SIP/IVR 12345")
    node(58.4, 33.4, C_GREEN, "coturn/单测通过")
    node(67.2, 33.4, C_GREEN, "pcapng 抓包")
    ax.plot([48.8, 67.2], [33.4, 33.4], color=C_GREEN, lw=2.2, zorder=4)

    # Clean merge into PR Review Gate on develop (starting after X=70.5 so zero label overlap!)
    ax.plot([67.9, 71.2], [40.6, 40.6], color=C_VIOLET, lw=1.6, zorder=4)
    ax.plot([67.9, 71.2], [37.0, 37.0], color=C_CYAN, lw=1.6, zorder=4)
    ax.plot([67.9, 71.2], [33.4, 33.4], color=C_GREEN, lw=1.6, zorder=4)
    draw_arrow(ax, (71.2, 40.6), (74.2, 43.8), color=C_VIOLET, lw=1.6, zorder=5)
    draw_arrow(ax, (71.2, 37.0), (74.5, 43.3), color=C_CYAN, lw=1.6, zorder=5)
    draw_arrow(ax, (71.2, 33.4), (74.9, 42.9), color=C_GREEN, lw=1.6, zorder=5)

    draw_pill(ax, 73.6, 42.9, 10.2, 2.6, "PR Review 互审", fc=C_AMBER, fontsize=7.6, zorder=9)
    ax.plot([41.9, 85.0], [44.2, 44.2], color=C_BLUE, lw=2.2, zorder=4)
    node(85.8, 44.2, C_BLUE, "端到端联调", label_dy=-1.35)

    # Merge develop -> main (Release)
    draw_arrow(ax, (86.4, 44.8), (89.7, 47.3), color=C_NAVY, lw=2.0, zorder=5)
    ax.plot([38.3, 94.0], [47.8, 47.8], color=C_NAVY, lw=2.4, zorder=4)
    node(90.6, 47.8, C_NAVY, "v1.0.0 Release")

    # Trigger arrow from main Release down to GitHub Actions CI/CD
    draw_arrow(
        ax,
        (90.6, 47.0),
        (90.6, 29.5),
        color=C_RED,
        lw=2.0,
        ls="--",
        label="Push / Workflow Dispatch\n自动触发 Windows CI",
        label_pos=0.45,
        label_offset=(-6.8, 0.0),
        label_size=7.2,
    )

    # --- Bottom Panel: GitHub Actions Windows x64 MSVC Pipeline (Y: 5.0..29.6) ---
    draw_box(ax, 1.8, 5.0, 96.4, 24.6, fc="#F8FAFC", ec="#94A3B8", lw=1.2, radius=0.8, zorder=1)
    draw_pill(ax, 3.0, 27.6, 46.5, 2.3, "GitHub Actions Windows x64 自动构建流水线 (.github/workflows/build-windows.yml)", fc=C_BLUE, fontsize=8.1)
    draw_pill(ax, 51.0, 27.6, 26.0, 2.3, "Runner: windows-latest · MSVC 2022 x64", fc=C_BLUE_BG, ec=C_BLUE_BD, tc=C_BLUE, fontsize=7.6)

    stages = [
        (3.2, "1. 工具链准备", C_SLATE, "#FFFFFF", ["Checkout 源码", "install-qt-action", "Qt 6 (msvc2022_64)", "CMake & Ninja"]),
        (19.1, "2. 多媒体依赖", C_CYAN, "#FFFFFF", ["拉取 SDL2 预编译包", "拉取 OpenH264 库", "配置头文件路径", "准备运行时 DLL"]),
        (35.0, "3. 编译 PJSIP 2.18", C_VIOLET, "#FFFFFF", ["Clone pjproject 2.18", "注入 config_site.h", "DirectShow + Colorbar", "MSVC 静态库编译安装"]),
        (50.9, "4. 构建客户端", C_BLUE, "#FFFFFF", ["CMake 发现 Qt6+PJSIP", "MSVC Release 编译", "链接系统音频/视频库", "生成 BUPT-SipPhone.exe"]),
        (66.8, "5. 绿色免安装打包", C_AMBER, "#FFFFFF", ["运行 windeployqt", "复制 SDL2 / OpenH264", "打包 VC++ 运行库", "附 Windows 使用说明"]),
        (82.7, "6. 自检与产物归档", C_GREEN, C_GREEN_BG, ["运行 --self-test 校验", "确认退出码为 0", "验证 H.264/VP8/设备", "上传 win64.zip 产物"]),
    ]

    sw = 14.1
    for idx, (sx, stitle, saccent, sfc, slines) in enumerate(stages):
        draw_card(ax, sx, 12.2, sw, 13.6, stitle, slines, accent=saccent, fc=sfc, title_size=7.9, body_size=7.05)
        if idx < len(stages) - 1:
            draw_arrow(ax, (sx + sw + 0.1, 19.0), (stages[idx + 1][0] - 0.1, 19.0), color=C_BLUE, lw=1.7)

    # Bottom parity bar: macOS Local Dev <-> Windows CI Delivery (vector arrow, zero missing glyphs)
    draw_box(ax, 3.2, 6.2, 93.6, 4.4, fc="#FFFFFF", ec=C_BORDER, lw=1.0, radius=0.5, zorder=3)
    draw_pill(ax, 4.4, 7.25, 13.8, 2.3, "macOS 本地研发环境", fc=C_NAVY, fontsize=7.5, zorder=4)
    ax.text(
        19.2,
        8.4,
        "Apple Silicon ARM64 · Clang + Qt 6.12 + PJSIP 2.18 + coturn + Wireshark",
        fontsize=7.3,
        color=C_SLATE,
        va="center",
        ha="left",
        zorder=4,
    )
    draw_arrow(ax, (51.0, 8.4), (54.4, 8.4), color=C_BLUE, lw=1.8, style="<|-|>", zorder=5)
    draw_pill(ax, 55.2, 7.25, 13.8, 2.3, "Win64 CI 自动交付", fc=C_GREEN, fontsize=7.5, zorder=4)
    ax.text(
        70.0,
        8.4,
        "Windows 10/11 x64 · MSVC 2022 + Qt 6 + BUPT-SipPhone-win64.zip",
        fontsize=7.3,
        color=C_SLATE,
        va="center",
        ha="left",
        zorder=4,
    )

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "main 稳定发布分支"),
            (C_BLUE, "solid", "develop 集成分支 / 构建链路"),
            (C_AMBER, "box", "PR Code Review 门禁"),
            (C_RED, "dashed", "CI/CD 自动触发"),
            (C_GREEN, "box", "自检通过与制品上传"),
        ],
        right_note="图 6 · 协作开发与跨平台 CI/CD 流水线",
    )
    return save_fig(fig, "06_dev_gitflow_cicd.png")


def main() -> int:
    generators = [
        gen_01_system_architecture,
        gen_02_pjsip_message_dispatch,
        gen_03_av_media_pipeline,
        gen_04_nat_traversal_ice,
        gen_05_sip_protocol_sequence,
        gen_06_dev_gitflow_cicd,
    ]
    for fn in generators:
        out = fn()
        size_kb = os.path.getsize(out) / 1024.0
        print(f"Generated: {out} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
