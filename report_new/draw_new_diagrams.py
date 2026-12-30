#!/usr/bin/env python3
"""Generate 5 v2.2.0-aligned high-DPI explanatory diagrams with masked IPs and clean Chinese labels."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(__file__).resolve().parent / "diagrams"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Heiti SC",
    "Hiragino Sans GB",
    "Noto Sans CJK SC",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

C_WHITE = "#FFFFFF"
C_INK = "#111827"
C_SLATE = "#334155"
C_MUTED = "#475569"
C_RULE = "#CBD5E1"
C_GRAY_BG = "#F4F6F8"
C_NAVY = "#1E3A5F"
C_NAVY_BG = "#EEF2F7"
C_TEAL = "#0F665E"
C_TEAL_BG = "#E6F4F1"

FW_BOLD = 600
FW_REG = 400
DPI = 320


def new_canvas(title: str, w_in: float = 8.8, h_in: float = 5.1) -> Tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(w_in, h_in), dpi=DPI, facecolor=C_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 58.5)
    ax.axis("off")
    ax.set_facecolor(C_WHITE)

    ax.add_patch(
        FancyBboxPatch(
            (1.6, 53.5), 0.85, 3.2,
            boxstyle="round,pad=0.0,rounding_size=0.2",
            fc=C_NAVY, ec="none", zorder=2,
        )
    )
    ax.text(3.3, 55.1, title, fontsize=13.2, fontweight=FW_BOLD, color=C_INK, va="center", ha="left", zorder=3)
    ax.plot([1.6, 98.4], [52.2, 52.2], color=C_RULE, lw=0.9, zorder=1)
    return fig, ax


def draw_footer(ax: plt.Axes, items: List[Tuple[str, str, str]], right_note: str = "") -> None:
    ax.plot([1.6, 98.4], [3.8, 3.8], color=C_RULE, lw=0.8, zorder=1)
    x = 1.8
    for color, style, label in items:
        if style == "box":
            ax.add_patch(
                FancyBboxPatch(
                    (x, 1.35), 1.8, 1.15,
                    boxstyle="round,pad=0.0,rounding_size=0.2",
                    fc=color, ec=C_SLATE, lw=0.7, zorder=2,
                )
            )
            x += 2.35
        else:
            ls = "--" if style == "dashed" else "-"
            ax.plot([x, x + 2.8], [1.95, 1.95], color=color, lw=1.7, ls=ls, zorder=2)
            x += 3.35
        ax.text(x, 1.95, label, fontsize=8.4, color=C_MUTED, va="center", ha="left", zorder=2)
        adv = sum(1.38 if ord(ch) > 127 else 0.76 for ch in label)
        x += adv + 2.2
    if right_note:
        ax.text(98.4, 1.95, right_note, fontsize=8.2, color=C_MUTED, va="center", ha="right", zorder=2)


def draw_box(
    ax: plt.Axes, x: float, y: float, w: float, h: float,
    fc: str = C_WHITE, ec: str = C_SLATE, lw: float = 0.95,
    radius: float = 0.55, ls: str = "-", zorder: int = 2,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle=f"round,pad=0.0,rounding_size={radius}",
            fc=fc, ec=ec, lw=lw, ls=ls, zorder=zorder,
        )
    )


def draw_card(
    ax: plt.Axes, x: float, y: float, w: float, h: float,
    title: str, lines: List[str],
    header_fill: str = C_NAVY, header_text: str = C_WHITE,
    fc: str = C_WHITE, ec: str = C_SLATE, lw: float = 0.95,
    title_size: float = 8.8, body_size: float = 7.7, zorder: int = 3,
) -> None:
    draw_box(ax, x, y, w, h, fc=fc, ec=ec, lw=lw, radius=0.5, zorder=zorder)
    bar_h = min(3.0, h * 0.32)
    ax.add_patch(
        FancyBboxPatch(
            (x + 0.08, y + h - bar_h - 0.05), w - 0.16, bar_h,
            boxstyle="round,pad=0.0,rounding_size=0.38",
            fc=header_fill, ec="none", zorder=zorder + 1,
        )
    )
    ax.text(
        x + w / 2.0, y + h - bar_h / 2.0 - 0.05, title,
        fontsize=title_size, fontweight=FW_BOLD, color=header_text,
        va="center", ha="center", zorder=zorder + 2,
    )
    if lines:
        body_top = y + h - bar_h - 0.45
        body_bot = y + 0.45
        ys = np.linspace(body_top - 0.95, body_bot + 0.95, len(lines)) if len(lines) > 1 else [(body_top + body_bot) / 2.0]
        for yy, ln in zip(ys, lines):
            ax.text(
                x + w / 2.0, yy, ln,
                fontsize=body_size, color=C_INK, va="center", ha="center", zorder=zorder + 2,
            )


def draw_arrow(
    ax: plt.Axes, x1: float, y1: float, x2: float, y2: float,
    color: str = C_NAVY, ls: str = "-", lw: float = 1.45,
    duplex: bool = False, rad: float = 0.0, zorder: int = 6,
) -> None:
    style = "<|-|>" if duplex else "-|>"
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle=style,
        mutation_scale=10.5,
        lw=lw,
        ls=ls,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        zorder=zorder,
    )
    ax.add_patch(arr)


def fig_architecture_v2() -> None:
    """Figure 2-1: 4-layer architecture + three deployment topologies (masked IPs, clean Chinese names)."""
    fig, ax = new_canvas("BUPT-SipPhone 系统分层架构与多模式部署拓扑", w_in=8.8, h_in=5.1)

    draw_box(ax, 1.6, 5.2, 58.6, 45.6, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.1, 49.0, "客户端分层架构（C++17 + Qt 6 图形界面 + PJSIP 2.18）",
            fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=2)

    layers = [
        (39.4, 7.6, "表现层\nQt 6", [
            ("通话舞台", "音视频 / 引导"),
            ("拨号联系", "历史 / 按键"),
            ("即时消息", "双向文本"),
            ("网络诊断", "质量 / 抓包"),
            ("账号设置", "探测 / 编码"),
        ]),
        (29.0, 9.0, "核心层\nC++17", [
            ("信令媒体引擎", "会话 / 租期 / 升级"),
            ("抓包与解析", "脱敏 / 选卡 / 导出"),
            ("渲染与统计", "虚拟源 / 实时曲线"),
            ("引导与双开", "模式切换 / 进程托管"),
        ]),
        (16.6, 11.0, "协议栈\nPJSIP", None),
        (6.6, 8.6, "系统层\nOS", [
            ("音视频采集", "摄像头与声卡驱动"),
            ("编解码库", "OpenH264 / VP8 / Opus"),
            ("网络与抓包", "UDP / TCP / 底层抓包"),
        ]),
    ]

    for ly, lh, tag, items in layers:
        draw_box(ax, 2.8, ly, 56.2, lh, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.5, zorder=2)
        draw_box(ax, 3.1, ly + 0.35, 7.6, lh - 0.7, fc=C_NAVY, ec="none", radius=0.4, zorder=3)
        ax.text(6.9, ly + lh / 2.0, tag, fontsize=8.6, fontweight=FW_BOLD, color=C_WHITE,
                va="center", ha="center", linespacing=1.25, zorder=4)
        if items is not None:
            n = len(items)
            avail = 46.8
            gap = 0.8
            bw = (avail - gap * (n - 1)) / n
            sx = 11.6
            for idx, (t, sub) in enumerate(items):
                bx = sx + idx * (bw + gap)
                draw_box(ax, bx, ly + 0.65, bw, lh - 1.3, fc=C_NAVY_BG, ec=C_SLATE, lw=0.75, radius=0.4, zorder=3)
                t_sz = 8.0 if n == 5 else (8.2 if n == 4 else 8.8)
                s_sz = 7.0 if n == 5 else (7.1 if n == 4 else 7.6)
                ax.text(bx + bw / 2.0, ly + lh * 0.64, t, fontsize=t_sz,
                        fontweight=FW_BOLD, color=C_INK, va="center", ha="center", zorder=4)
                ax.text(bx + bw / 2.0, ly + lh * 0.30, sub, fontsize=s_sz,
                        color=C_MUTED, va="center", ha="center", zorder=4)
        else:
            draw_box(ax, 11.6, ly + 7.2, 46.8, 3.0, fc=C_NAVY, ec="none", radius=0.38, zorder=3)
            ax.text(35.0, ly + 8.7, "PJSUA-LIB　账号注册、呼叫控制、媒体桥与 ICE 调度",
                    fontsize=8.6, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="center", zorder=4)
            subs = [
                ("PJSIP", "RFC 3261 / 3581"),
                ("PJMEDIA", "会议桥 / RTP"),
                ("PJNATH", "STUN / ICE / TURN"),
                ("PJLIB", "事件池 / 套接字"),
            ]
            bw = (46.8 - 0.8 * 3) / 4
            for idx, (t, sub) in enumerate(subs):
                bx = 11.6 + idx * (bw + 0.8)
                draw_box(ax, bx, ly + 0.85, bw, 5.6, fc=C_GRAY_BG, ec=C_SLATE, lw=0.75, radius=0.4, zorder=3)
                ax.text(bx + bw / 2.0, ly + 4.55, t, fontsize=8.5, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="center", zorder=4)
                ax.text(bx + bw / 2.0, ly + 2.35, sub, fontsize=7.1, color=C_MUTED, va="center", ha="center", zorder=4)

    for y_top, y_bot in [(39.4, 38.0), (29.0, 27.6), (16.6, 15.2)]:
        ax.add_patch(FancyArrowPatch((34.2, y_top), (34.2, y_bot), arrowstyle="-|>", mutation_scale=7.5, lw=1.05, color=C_SLATE, zorder=5))
        ax.add_patch(FancyArrowPatch((35.8, y_bot), (35.8, y_top), arrowstyle="-|>", mutation_scale=7.5, lw=1.05, color=C_SLATE, zorder=5))

    draw_box(ax, 68.4, 5.2, 30.0, 45.6, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(69.8, 49.0, "服务端与多模式通信拓扑", fontsize=10.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=2)

    draw_card(
        ax, 69.8, 35.6, 27.2, 11.4,
        "1. 局域网 / 本地 SIP 呼叫中心",
        [
            "自主 Python 异步呼叫服务（5060）",
            "校内代理 10.29.*.*:5060",
            "摘要鉴权 · 代理转发 · 12345 回声",
        ],
        header_fill=C_NAVY, title_size=8.7, body_size=7.6,
    )
    draw_card(
        ax, 69.8, 19.8, 27.2, 14.0,
        "2. 公网 VPS 跨 NAT 服务节点",
        [
            "Kamailio SIP 代理（23.95.*.*:15060）",
            "coturn STUN / TURN 中继（3478）",
            "A 端 3001 用 TCP · B 端 3004 用 UDP",
            "强制双端中继与 RTCP 复用转发",
        ],
        header_fill=C_TEAL, fc=C_TEAL_BG, ec=C_TEAL, title_size=8.7, body_size=7.5,
    )
    draw_card(
        ax, 69.8, 6.6, 27.2, 11.4,
        "3. 对端终端与无代理 P2P 直连",
        [
            "macOS / Windows 跨系统终端",
            "免注册服务器，按完整 URI 直拨",
            "局域网 / P2P 音视频端到端直传",
        ],
        header_fill=C_SLATE, title_size=8.7, body_size=7.6,
    )

    draw_arrow(ax, 60.5, 41.3, 69.5, 41.3, color=C_NAVY, lw=1.5, duplex=True)
    ax.text(65.0, 43.2, "SIP 5060", fontsize=7.9, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")
    ax.text(65.0, 39.5, "UDP / TCP", fontsize=7.2, color=C_MUTED, ha="center", va="center")

    draw_arrow(ax, 60.5, 29.0, 69.5, 29.0, color=C_NAVY, lw=1.5, duplex=True)
    ax.text(65.0, 30.8, "SIP 15060", fontsize=7.8, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")

    draw_arrow(ax, 60.5, 23.6, 69.5, 23.6, color=C_TEAL, ls="--", lw=1.5, duplex=True)
    ax.text(65.0, 25.4, "TURN 3478", fontsize=7.8, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center")
    ax.text(65.0, 21.8, "中继封装", fontsize=7.0, color=C_TEAL, ha="center", va="center")

    draw_arrow(ax, 60.5, 12.2, 69.5, 12.2, color=C_SLATE, ls="--", lw=1.5, duplex=True)
    ax.text(65.0, 14.0, "直连 RTP", fontsize=7.9, fontweight=FW_BOLD, color=C_SLATE, ha="center", va="center")
    ax.text(65.0, 10.4, "P2P / 局域网", fontsize=7.1, color=C_MUTED, ha="center", va="center")

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP/SDP 信令通路"),
            (C_TEAL, "dashed", "TURN 中继媒体通路"),
            (C_SLATE, "dashed", "端到端直连 RTP/RTCP"),
        ],
        right_note="图中校内与公网地址均已做掩码脱敏处理",
    )
    fig.savefig(OUT_DIR / "01_system_architecture_v2.png", dpi=DPI)
    plt.close(fig)


def fig_dispatch_v2() -> None:
    """Figure 2-2: Updated PJSIP dispatch, live capture, and Qt thread isolation (v2.2.0)."""
    fig, ax = new_canvas("PJSIP 协议栈分发、旁路抓包与 Qt 跨线程投递机制", w_in=8.8, h_in=5.1)

    # Top container: PJSIP module pipeline
    draw_box(ax, 1.6, 30.8, 96.8, 19.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.2, 48.9, "PJSIP 协议栈模块分发链（工作线程上下文）", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    # Forward RX direction bar
    ax.text(50.0, 46.2, "接收路径：网络收包 -> 报文解析 -> 只读旁路观察 -> 事务与对话状态机 -> 高层状态回调",
            fontsize=8.0, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")
    draw_arrow(ax, 4.0, 44.5, 96.0, 44.5, color=C_NAVY, lw=1.35, duplex=False)

    steps = [
        (3.4, "1. 传输层", "UDP / TCP 套接字\n断连事件监听"),
        (22.4, "2. 端点分发", "首行与头域解析\n按优先级路由"),
        (41.4, "3. 旁路观察模块", "只读复制并脱敏\n透传交由后续层"),
        (60.4, "4. 事务与对话层", "重传与定时器管理\nSDP 提议应答"),
        (79.4, "5. PJSUA 接口层", "注册租期 / 来电槽\n媒体与重协商回调"),
    ]
    bw = 17.2
    for idx, (bx, title, body) in enumerate(steps):
        fc = C_NAVY_BG if idx == 2 else C_WHITE
        ec = C_NAVY if idx == 2 else C_SLATE
        draw_box(ax, bx, 34.8, bw, 8.6, fc=fc, ec=ec, lw=1.0, radius=0.48, zorder=3)
        ax.text(bx + bw / 2.0, 41.3, title, fontsize=8.4, fontweight=FW_BOLD, color=C_NAVY if idx == 2 else C_INK, ha="center", va="center", zorder=4)
        ax.text(bx + bw / 2.0, 37.5, body, fontsize=7.4, color=C_MUTED, ha="center", va="center", linespacing=1.35, zorder=4)
        if idx < len(steps) - 1:
            ax.add_patch(FancyArrowPatch((bx + bw + 0.15, 39.1), (bx + bw + 1.65, 39.1), arrowstyle="-|>", mutation_scale=8.5, lw=1.2, color=C_SLATE, zorder=5))

    # Reverse TX path cleanly inside top box
    draw_arrow(ax, 96.0, 33.1, 4.0, 33.1, color=C_MUTED, ls="--", lw=1.25, duplex=False)
    ax.text(50.0, 31.8, "发送路径：界面指令 -> 事务封装 -> 旁路记录出站首包时刻 -> 传输层发出",
            fontsize=7.8, color=C_MUTED, ha="center", va="center")

    # Bottom left: Callback adapters (side-by-side) + parallel wire capture
    draw_box(ax, 1.6, 5.2, 41.6, 21.4, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.0, 24.9, "回调适配与抓包", fontsize=9.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    draw_box(ax, 3.0, 12.2, 18.8, 10.6, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.45, zorder=3)
    ax.text(12.4, 20.6, "应用层信令观察", fontsize=8.2, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center", zorder=4)
    ax.text(12.4, 15.8, "提取事务标识与 SDP\n脱敏鉴权与私信正文\n监控注册租期与重传", fontsize=7.1, color=C_MUTED, ha="center", va="center", linespacing=1.42, zorder=4)

    draw_box(ax, 23.0, 12.2, 18.8, 10.6, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.45, zorder=3)
    ax.text(32.4, 20.6, "呼叫与升级适配", fontsize=8.2, fontweight=FW_BOLD, color=C_INK, ha="center", va="center", zorder=4)
    ax.text(32.4, 15.8, "深拷贝并占单呼叫槽\n捕获 491/480 与断连\n状态驱动防升级冲突", fontsize=7.1, color=C_MUTED, ha="center", va="center", linespacing=1.42, zorder=4)

    draw_box(ax, 3.0, 6.4, 38.8, 4.4, fc=C_TEAL_BG, ec=C_TEAL, lw=0.9, radius=0.45, zorder=3)
    ax.text(22.4, 8.6, "并行实时网卡抓包（自动选卡 · IP 分片重组 · 导出 pcapng）", fontsize=7.4, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center", zorder=4)

    # Vertical thread boundary (below routing bus)
    ax.plot([46.2, 46.2], [5.2, 23.8], color=C_NAVY, lw=1.2, ls=":", zorder=2)
    ax.text(46.2, 25.0, "线程隔离边界", fontsize=7.6, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.2", fc=C_WHITE, ec=C_NAVY, lw=0.7), zorder=5)

    # Center queue box
    draw_box(ax, 49.0, 10.0, 15.8, 11.8, fc=C_NAVY, ec="none", radius=0.55, zorder=3)
    ax.text(56.9, 18.7, "跨线程异步队列", fontsize=8.5, fontweight=FW_BOLD, color=C_WHITE, ha="center", va="center", zorder=4)
    ax.text(56.9, 14.0, "按值拷贝事件对象\n投递至界面事件循环\n销毁时清空迟到事件", fontsize=7.2, color="#E2E8F0", ha="center", va="center", linespacing=1.42, zorder=4)

    # Bottom right: Qt Main Thread UI
    draw_box(ax, 67.6, 5.2, 30.8, 21.4, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(69.2, 24.8, "Qt 6 主事件线程（界面安全区）", fontsize=9.1, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    ui_cards = [
        (17.7, 5.2, "诊断页与抓包梯形图", "按对话筛选 · 中文协议解读"),
        (11.6, 5.2, "通话与顶栏状态徽章", "租期倒计时 · 换网自动重绑"),
        (6.4, 4.3, "多账号持久化存储", "联系人、历史与消息原子落盘"),
    ]
    for cy, ch, ct, cb in ui_cards:
        draw_box(ax, 69.0, cy, 28.0, ch, fc=C_WHITE, ec=C_SLATE, lw=0.9, radius=0.45, zorder=3)
        ax.text(83.0, cy + ch * 0.67, ct, fontsize=8.1, fontweight=FW_BOLD, color=C_INK, ha="center", va="center", zorder=4)
        ax.text(83.0, cy + ch * 0.27, cb, fontsize=7.1, color=C_MUTED, ha="center", va="center", zorder=4)

    # Clean orthogonal routing in the whitespace channel y=27.4..30.6 (zero crossings!)
    # 3. 旁路观察模块 (x=50.0, y=34.8 -> bottom border 30.8) -> left to x=19.2 -> down to card 1 top (22.9)
    ax.plot([50.0, 50.0, 19.2], [30.8, 29.4, 29.4], color=C_NAVY, lw=1.35, zorder=5)
    ax.add_patch(FancyArrowPatch((19.2, 29.4), (19.2, 22.9), arrowstyle="-|>", mutation_scale=9.5, lw=1.35, color=C_NAVY, zorder=5))
    ax.plot([50.0, 50.0], [34.8, 30.8], color=C_NAVY, lw=1.35, ls=":", zorder=2)

    # 5. PJSUA 接口层 (x=88.0, y=34.8 -> bottom border 30.8) -> left to x=32.4 -> down to card 2 top (22.9)
    ax.plot([88.0, 88.0, 32.4], [30.8, 28.0, 28.0], color=C_MUTED, lw=1.3, ls="--", zorder=5)
    ax.add_patch(FancyArrowPatch((32.4, 28.0), (32.4, 22.9), arrowstyle="-|>", mutation_scale=9.5, lw=1.3, ls="--", color=C_MUTED, zorder=5))
    ax.plot([88.0, 88.0], [34.8, 30.8], color=C_MUTED, lw=1.3, ls=":", zorder=2)

    # Clean arrows across thread boundary into queue
    draw_arrow(ax, 42.0, 17.5, 48.8, 17.5, color=C_NAVY, lw=1.4)
    draw_arrow(ax, 42.0, 8.6, 48.8, 12.6, color=C_TEAL, lw=1.4)
    # Queue -> Qt UI cards
    draw_arrow(ax, 65.0, 18.6, 68.8, 20.3, color=C_NAVY, lw=1.35)
    draw_arrow(ax, 65.0, 15.8, 68.8, 14.2, color=C_NAVY, lw=1.35)
    draw_arrow(ax, 65.0, 12.6, 68.8, 8.6, color=C_NAVY, lw=1.35)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "只读旁路观察与主线程投递"),
            (C_MUTED, "dashed", "协议栈异步状态回调"),
            (C_TEAL, "solid", "独立底层网卡抓包路径"),
        ],
        right_note="严禁在工作线程直接操作图形界面控件",
    )
    fig.savefig(OUT_DIR / "02_pjsip_message_dispatch_v2.png", dpi=DPI)
    plt.close(fig)


def fig_media_pipeline_v2() -> None:
    """Figure 2-3: Updated audio/video media pipeline (v2.2.0: 3-condition auth, RTCP mux, bitrate cap)."""
    fig, ax = new_canvas("音视频采集、编解码、授权控制、传输与渲染管线", w_in=8.8, h_in=5.1)

    # Top: Video channel
    draw_box(ax, 1.6, 30.8, 96.8, 19.6, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.2, 48.6, "视频通路（H.264 / VP8 · 640×480）", fontsize=9.4, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    vid_boxes = [
        (3.0, 16.5, "1. 视频采集源", "实体摄像头\n内置虚拟视频源\n彩条测试源"),
        (21.4, 18.8, "2. 授权与编码控制", "三条件独立授权开关\n中继 TCP 限速 256k/448k\n分路输出本地画中画"),
        (60.2, 17.5, "3. 解码与格式转换", "H.264 / VP8 解码\nI420 转 RGB32\n单帧背压 + 代际过滤"),
        (79.6, 17.2, "4. 界面渲染舞台", "主画面 + 画中画\n状态叠层显示帧率\n无积压低时延渲染"),
    ]
    for bx, bw, title, body in vid_boxes:
        draw_box(ax, bx, 32.4, bw, 13.8, fc=C_WHITE, ec=C_SLATE, lw=0.95, radius=0.5, zorder=3)
        draw_box(ax, bx + 0.08, 43.2, bw - 0.16, 2.9, fc=C_NAVY, ec="none", radius=0.38, zorder=4)
        ax.text(bx + bw / 2.0, 44.65, title, fontsize=8.1, fontweight=FW_BOLD, color=C_WHITE, ha="center", va="center", zorder=5)
        ax.text(bx + bw / 2.0, 37.7, body, fontsize=7.4, color=C_INK, ha="center", va="center", linespacing=1.45, zorder=4)

    # Local PiP dashed bypass arrow cleanly above boxes with non-overlapping label
    draw_arrow(ax, 30.8, 46.3, 88.2, 46.3, color=C_MUTED, ls="--", lw=1.2, rad=-0.038)
    ax.text(59.5, 49.05, "本地预览分路（关闭视频发送时同步停显）", fontsize=7.5, color=C_MUTED, ha="center", va="center")

    # Bottom: Audio channel
    draw_box(ax, 1.6, 11.4, 96.8, 17.8, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, radius=0.7, zorder=1)
    ax.text(3.2, 27.4, "音频通路（16 kHz 内部会议桥 · Opus / Speex / G.711）", fontsize=9.4, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    aud_boxes = [
        (3.0, 16.5, "1. 音频输入路由", "系统麦克风\nWAV 测试音文件\n空声卡媒体时钟"),
        (21.4, 18.8, "2. 会议桥与静音", "单次增益防削波\n静音直接切断上行\nRFC 4733 / INFO 按键"),
        (60.2, 17.5, "3. 抖动缓冲与解码", "自适应抖动缓冲\n丢包补偿还原 PCM\n按 SSRC 统计质量"),
        (79.6, 17.2, "4. 播放与混音录音", "系统扬声器输出\n双路混音 WAV 录制\n保持停录与防覆盖"),
    ]
    for bx, bw, title, body in aud_boxes:
        draw_box(ax, bx, 12.8, bw, 13.0, fc=C_WHITE, ec=C_SLATE, lw=0.95, radius=0.5, zorder=3)
        draw_box(ax, bx + 0.08, 22.9, bw - 0.16, 2.8, fc=C_SLATE, ec="none", radius=0.38, zorder=4)
        ax.text(bx + bw / 2.0, 24.3, title, fontsize=8.1, fontweight=FW_BOLD, color=C_WHITE, ha="center", va="center", zorder=5)
        ax.text(bx + bw / 2.0, 17.8, body, fontsize=7.4, color=C_INK, ha="center", va="center", linespacing=1.45, zorder=4)

    # Center spanning network transport column
    draw_box(ax, 42.2, 12.8, 16.0, 33.4, fc=C_TEAL_BG, ec=C_TEAL, lw=1.15, radius=0.55, zorder=4)
    draw_box(ax, 42.28, 43.2, 15.84, 2.9, fc=C_TEAL, ec="none", radius=0.38, zorder=5)
    ax.text(50.2, 44.65, "网络传输与穿透", fontsize=8.2, fontweight=FW_BOLD, color=C_WHITE, ha="center", va="center", zorder=6)
    ax.text(50.2, 38.0, "视频 RTP / RTCP\n单帧多包切片封装\nMarker 位标识帧尾",
            fontsize=7.3, color=C_INK, ha="center", va="center", linespacing=1.45, zorder=5)
    ax.plot([43.6, 56.8], [32.6, 32.6], color=C_TEAL, lw=0.8, ls=":", zorder=5)
    ax.text(50.2, 27.6, "ICE 候选协商\n局域网 / P2P 直传\n强制 TURN 中继\nRTCP 复用单分配",
            fontsize=7.4, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center", linespacing=1.42, zorder=5)
    ax.plot([43.6, 56.8], [22.4, 22.4], color=C_TEAL, lw=0.8, ls=":", zorder=5)
    ax.text(50.2, 17.6, "音频 RTP / RTCP\n20 ms 帧长封装\nSR / RR 质量回报",
            fontsize=7.3, color=C_INK, ha="center", va="center", linespacing=1.45, zorder=5)

    # Horizontal arrows across both lanes
    for y_lane, col in [(38.8, C_NAVY), (18.8, C_SLATE)]:
        draw_arrow(ax, 19.6, y_lane, 21.3, y_lane, color=col, lw=1.35)
        draw_arrow(ax, 40.3, y_lane, 42.1, y_lane, color=col, lw=1.35)
        draw_arrow(ax, 58.3, y_lane, 60.1, y_lane, color=col, lw=1.35)
        draw_arrow(ax, 77.8, y_lane, 79.5, y_lane, color=col, lw=1.35)

    # Bottom QoS bar
    draw_box(ax, 1.6, 5.2, 96.8, 4.7, fc=C_NAVY_BG, ec=C_NAVY, lw=0.9, radius=0.48, zorder=2)
    ax.text(50.0, 7.55, "媒体质量监测（每 500 ms 采样）：按真实时间差计算收发码率、提取 RTCP 抖动与丢包、全预期流停收 2.5 s 触发中断告警",
            fontsize=7.9, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center", zorder=3)
    draw_arrow(ax, 50.2, 12.7, 50.2, 10.0, color=C_NAVY, lw=1.25)

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "视频媒体主链"),
            (C_SLATE, "solid", "音频会议桥主链"),
            (C_TEAL, "box", "网络传输与 ICE/TURN 选路"),
        ],
        right_note="渲染层丢帧仅抑制界面延迟，不影响网络层 RTP 丢包统计",
    )
    fig.savefig(OUT_DIR / "03_av_media_pipeline_v2.png", dpi=DPI)
    plt.close(fig)


def fig_vps_cross_nat_topology() -> None:
    """Figure 5-1: Public VPS cross-NAT topology with masked VPS IP 23.95.*.*."""
    fig, ax = new_canvas("基于公网 VPS 的跨 NAT 音视频通信拓扑与转发路径", w_in=8.8, h_in=5.2)

    draw_box(ax, 1.6, 6.0, 26.8, 44.2, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, ls="--", radius=0.7, zorder=1)
    ax.text(15.0, 48.3, "网络 A（校园网私网与 NAT 出口）", fontsize=8.8, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")

    draw_card(
        ax, 2.8, 27.6, 24.4, 18.6,
        "Apple Silicon Mac A（3001）",
        [
            "SIP 信令：TCP -> 15060",
            "TURN 接入：TCP -> 3478",
            "策略：强制中继 + RTCP 复用",
            "视频限速：256 / 448 kbps",
            "注册租期：180 s（约 30 s 续约）",
        ],
        header_fill=C_NAVY, title_size=8.6, body_size=7.6,
    )
    draw_card(
        ax, 2.8, 7.8, 24.4, 13.0,
        "NAT 网关 A（校园网出口）",
        [
            "仅允许内网主动出站建立映射",
            "外网无法直接访问私网端口",
            "TCP 长连接维持信令与中继通路",
        ],
        header_fill=C_SLATE, fc=C_WHITE, title_size=8.6, body_size=7.5,
    )
    draw_arrow(ax, 15.0, 27.5, 15.0, 20.9, color=C_NAVY, lw=1.4, duplex=True)
    ax.text(16.0, 24.2, "主动出站\n10 s 保活", fontsize=7.4, color=C_MUTED, ha="left", va="center")

    draw_box(ax, 35.6, 6.0, 28.8, 44.2, fc=C_NAVY_BG, ec=C_NAVY, lw=1.2, radius=0.7, zorder=1)
    ax.text(50.0, 48.3, "公网 VPS（23.95.*.*）", fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")

    draw_card(
        ax, 37.0, 31.4, 26.0, 14.8,
        "Kamailio SIP 代理（15060）",
        [
            "支持 TCP 与 UDP 异构传输转换",
            "摘要鉴权并记录 NAT 公网源端",
            "按活跃绑定与 rport/TCP 转呼叫",
            "记录路由保障重协商经过代理",
        ],
        header_fill=C_NAVY, title_size=8.6, body_size=7.5,
    )
    draw_card(
        ax, 37.0, 7.8, 26.0, 19.2,
        "coturn TURN 中继（3478）",
        [
            "为 A(TCP) 与 B(UDP) 分别分配中继",
            "仅保留中继候选，跳过独立 STUN",
            "VPS 双中继端口间以 UDP 互转 RTP",
            "音视频各自 RTCP 复用，每路单分配",
            "端口例：音 32225/32207 · 视 32250/32177",
        ],
        header_fill=C_TEAL, fc=C_TEAL_BG, ec=C_TEAL, title_size=8.6, body_size=7.3,
    )

    ax.text(50.0, 29.2, "SDP 交换中继候选与 ICE 凭据", fontsize=7.5, fontweight=FW_BOLD,
            color=C_MUTED, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc=C_WHITE, ec=C_RULE, lw=0.7))

    draw_box(ax, 71.6, 6.0, 26.8, 44.2, fc=C_GRAY_BG, ec=C_RULE, lw=1.0, ls="--", radius=0.7, zorder=1)
    ax.text(85.0, 48.3, "网络 B（异网与手机热点出口）", fontsize=8.8, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")

    draw_card(
        ax, 72.8, 27.6, 24.4, 18.6,
        "Apple Silicon Mac B（3004）",
        [
            "SIP 信令：UDP -> 15060",
            "TURN 接入：UDP -> 3478",
            "策略：强制中继 + RTCP 复用",
            "紧凑 SIP/SDP（1254 / 1363 B）",
            "空闲路由探测，换网自动重绑",
        ],
        header_fill=C_NAVY, title_size=8.6, body_size=7.6,
    )
    draw_card(
        ax, 72.8, 7.8, 24.4, 13.0,
        "NAT 网关 B（蜂窝 / 异网出口）",
        [
            "UDP 映射寿命短，换网旧映射失效",
            "需周期续注册（30 s）与保活（10 s）",
            "拒绝未打洞外部主机直接入站",
        ],
        header_fill=C_SLATE, fc=C_WHITE, title_size=8.6, body_size=7.5,
    )
    draw_arrow(ax, 85.0, 27.5, 85.0, 20.9, color=C_NAVY, lw=1.4, duplex=True)
    ax.text(84.0, 24.2, "主动出站\n10 s 保活", fontsize=7.4, color=C_MUTED, ha="right", va="center")

    draw_arrow(ax, 27.3, 39.0, 36.9, 39.0, color=C_NAVY, lw=1.6, duplex=True)
    ax.text(32.1, 41.2, "SIP / TCP", fontsize=7.9, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")
    ax.text(32.1, 37.1, "15060", fontsize=7.4, color=C_MUTED, ha="center", va="center")

    draw_arrow(ax, 63.1, 39.0, 72.7, 39.0, color=C_NAVY, lw=1.6, duplex=True)
    ax.text(67.9, 41.2, "SIP / UDP", fontsize=7.9, fontweight=FW_BOLD, color=C_NAVY, ha="center", va="center")
    ax.text(67.9, 37.1, "15060", fontsize=7.4, color=C_MUTED, ha="center", va="center")

    draw_arrow(ax, 27.3, 14.5, 36.9, 14.5, color=C_TEAL, ls="--", lw=1.6, duplex=True)
    ax.text(32.1, 16.8, "TURN/TCP", fontsize=7.3, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center")
    ax.text(32.1, 12.4, "3478 封装", fontsize=7.1, color=C_TEAL, ha="center", va="center")

    draw_arrow(ax, 63.1, 14.5, 72.7, 14.5, color=C_TEAL, ls="--", lw=1.6, duplex=True)
    ax.text(67.9, 16.8, "TURN/UDP", fontsize=7.3, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center")
    ax.text(67.9, 12.4, "3478 封装", fontsize=7.1, color=C_TEAL, ha="center", va="center")

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP/SDP 信令"),
            (C_TEAL, "dashed", "TURN 中继媒体"),
        ],
        right_note="公网 IP 已掩码脱敏；端口示例取自真实公网 TURN 受控对照实验",
    )
    fig.savefig(OUT_DIR / "09_vps_cross_nat_topology.png", dpi=DPI)
    plt.close(fig)


def fig_vps_video_upgrade_flow() -> None:
    """Figure 5-2: 16:26 voice-to-video upgrade timeline + server TURN TCP byte growth."""
    data = json.loads((ROOT / "docs" / "双机通话实验.json").read_text(encoding="utf-8"))
    vu = data["videoUpgrade"]["two_devices_R3"]
    rev = data["videoUpgrade"]["two_devices_R3_reverse"]

    fig = plt.figure(figsize=(8.8, 5.0), dpi=DPI, facecolor=C_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 58.5)
    ax.axis("off")

    ax.add_patch(
        FancyBboxPatch(
            (1.6, 53.5), 0.85, 3.2,
            boxstyle="round,pad=0.0,rounding_size=0.2",
            fc=C_NAVY, ec="none", zorder=2,
        )
    )
    ax.text(3.3, 55.1, "16:26 两台 Mac 经 VPS 语音升级双向视频时序与 TURN 视频流量实测",
            fontsize=12.6, fontweight=FW_BOLD, color=C_INK, va="center", ha="left")
    ax.plot([1.6, 98.4], [52.2, 52.2], color=C_RULE, lw=0.9)

    ax.text(2.0, 49.8, "（a）16:26:15–16:26:34 语音升级双向视频信令时序",
            fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    xa, xv, xb = 16.5, 33.2, 49.8
    ax.text(5.8, 46.3, "北京时间", fontsize=8.0, color=C_MUTED, ha="center", va="center")
    for xx, lbl in [(xa, "Mac A (3001)\nTCP"), (xv, "VPS\nKamailio / coturn"), (xb, "Mac B (3004)\nUDP")]:
        ax.text(xx, 46.3, lbl, fontsize=8.1, fontweight=FW_BOLD, color=C_INK, ha="center", va="center", linespacing=1.2)
    for xx in (xa, xv, xb):
        ax.plot([xx, xx], [6.6, 43.8], color=C_RULE, lw=1.15, zorder=1)

    events = [
        (41.4, vu["B_R3_registered"], xb, xv, C_SLATE, "REGISTER 200 OK（B 端注册在线）"),
        (36.0, vu["voice_connected"], xa, xb, C_TEAL, "A -> B 语音接通（音频经 TURN 双向中继）"),
        (29.8, vu["video_change_1"]["time"], xa, xb, C_NAVY,
         f"A 发起视频升级 re-INVITE -> B 回 200（UDP {vu['video_change_1']['B_udp_response_bytes']} B）"),
        (23.6, vu["video_change_2"]["time"], xb, xa, C_NAVY,
         f"B 开启本机视频 re-INVITE（UDP {vu['video_change_2']['B_udp_request_bytes']} B）-> 200"),
        (17.4, "16:26:30–32", xa, xb, C_TEAL, "双向音视频持续转发（两端确认画音正常）"),
        (11.6, vu["normal_bye"], xa, xb, C_SLATE, "BYE / 200 OK 正常挂断（通话 19 s）"),
        (7.7, vu["B_refresh"], xb, xv, C_SLATE, "B 续注册；16:26:39 B 反拨视频（5 s）"),
    ]
    for y, ts, x1, x2, col, desc in events:
        ax.text(2.0, y, ts, fontsize=7.6, color=C_MUTED, ha="left", va="center")
        if ts == "16:26:30–32" or ts == vu["voice_connected"]:
            draw_box(ax, xa + 0.6, y - 1.65, xb - xa - 1.2, 3.3, fc=C_TEAL_BG, ec=C_TEAL, lw=0.85, radius=0.4, zorder=3)
            ax.text((xa + xb) / 2.0, y, desc, fontsize=7.6, fontweight=FW_BOLD, color=C_TEAL, ha="center", va="center", zorder=4)
        else:
            draw_arrow(ax, x1, y, x2, y, color=col, lw=1.4, duplex=False, zorder=4)
            if abs(x2 - x1) > 25:
                ax.scatter([xv], [y], s=20, color=col, zorder=5)
            ax.text((x1 + x2) / 2.0, y + 1.6, desc, fontsize=7.3,
                    fontweight=FW_BOLD if col == C_NAVY else FW_REG,
                    color=col, ha="center", va="center", zorder=5)

    ax.plot([54.6, 54.6], [5.8, 50.6], color=C_RULE, lw=0.9, ls="--")

    ax.text(56.6, 49.8, "（b）VPS 视频 TURN/TCP 字节计数器实测增量",
            fontsize=9.6, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left")

    bar_ax = fig.add_axes([0.608, 0.175, 0.365, 0.59])
    bar_ax.set_facecolor(C_WHITE)

    labels = [
        "16:26:30\n(升级后)",
        "16:26:32\n(升级+2s)",
        "16:26:44\n(B反拨)",
        "16:26:46\n(反拨+2s)",
    ]
    acked = [
        vu["turn_video_tcp_counters"]["16:26:30"]["acked"] / 1000.0,
        vu["turn_video_tcp_counters"]["16:26:32"]["acked"] / 1000.0,
        rev["video_turn_tcp_counters"]["16:26:44"]["acked"] / 1000.0,
        rev["video_turn_tcp_counters"]["16:26:46"]["acked"] / 1000.0,
    ]
    recvd = [
        vu["turn_video_tcp_counters"]["16:26:30"]["received"] / 1000.0,
        vu["turn_video_tcp_counters"]["16:26:32"]["received"] / 1000.0,
        rev["video_turn_tcp_counters"]["16:26:44"]["received"] / 1000.0,
        rev["video_turn_tcp_counters"]["16:26:46"]["received"] / 1000.0,
    ]

    x = np.arange(len(labels))
    w = 0.35
    b1 = bar_ax.bar(x - w / 2, acked, width=w, color=C_NAVY, label="已确认发送字节")
    b2 = bar_ax.bar(x + w / 2, recvd, width=w, color=C_TEAL, label="已接收字节")

    for bars in (b1, b2):
        for rect in bars:
            h = rect.get_height()
            bar_ax.text(
                rect.get_x() + rect.get_width() / 2.0, h + 5.5,
                f"{h:.1f}", ha="center", va="bottom", fontsize=7.4, color=C_INK, fontweight=FW_BOLD,
            )

    bar_ax.axvline(1.5, color=C_RULE, ls="--", lw=1.0)
    bar_ax.text(0.5, 316, "通话 1：语音升级视频 (19 s)", ha="center", va="center", fontsize=7.6, color=C_MUTED, fontweight=FW_BOLD)
    bar_ax.text(2.5, 316, "通话 2：B 反拨视频 (5 s)", ha="center", va="center", fontsize=7.6, color=C_MUTED, fontweight=FW_BOLD)

    bar_ax.set_xticks(x)
    bar_ax.set_xticklabels(labels, fontsize=7.6, color=C_INK)
    bar_ax.set_ylabel("累计字节数（KB，10³ B）", fontsize=8.4, color=C_INK)
    bar_ax.set_ylim(0, 345)
    bar_ax.grid(axis="y", color=C_RULE, linestyle=":", linewidth=0.7)
    bar_ax.set_axisbelow(True)
    bar_ax.spines["top"].set_visible(False)
    bar_ax.spines["right"].set_visible(False)
    bar_ax.spines["left"].set_color(C_SLATE)
    bar_ax.spines["bottom"].set_color(C_SLATE)
    bar_ax.tick_params(axis="y", labelsize=7.8, colors=C_SLATE)
    bar_ax.legend(
        frameon=False, fontsize=7.8, ncol=2,
        loc="lower center", bbox_to_anchor=(0.48, 1.01), columnspacing=1.2, handlelength=1.4,
    )

    draw_footer(
        ax,
        [
            (C_NAVY, "solid", "SIP re-INVITE / 200 OK"),
            (C_TEAL, "box", "TURN 视频中继活动区间"),
        ],
        right_note="数据来源：2026-12-29 两台 Mac 实测与 VPS 服务端计数器",
    )
    fig.savefig(OUT_DIR / "10_vps_video_upgrade_flow.png", dpi=DPI)
    plt.close(fig)


if __name__ == "__main__":
    fig_architecture_v2()
    fig_dispatch_v2()
    fig_media_pipeline_v2()
    fig_vps_cross_nat_topology()
    fig_vps_video_upgrade_flow()
    print("Generated all 5 v2.2.0 diagrams in", OUT_DIR)
