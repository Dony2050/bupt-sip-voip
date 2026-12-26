#!/usr/bin/env python3
"""
PCAPNG Protocol Dissection, Quantitative RTP/RTCP/SIP QoS Analysis, and
Ultra-Sharp 450-DPI Academic Light-Mode Wireshark 2-Pane Plate Renderer.

Visual design (tuned for 1:1 sharpness inside A4 Word 6.25" & 16:9 PPT):
  - Wireshark plates: 7.6 x 4.6 in @ 450 DPI (3420 x 2070 px), crisp classic
    light Wireshark 2-pane layout (Top: 6-7 essential milestone frames;
    Bottom: 11-13 expanded tshark -V protocol tree lines; no cramped hex wall)
    with large 9.2-10.2pt Menlo monospace text.
  - QoS chart: 7.6 x 4.6 in @ 450 DPI (3420 x 2070 px), restrained academic
    ink-blue #1E3A5F + slate #475569 + dashed line distinctions (B&W print safe).

Run with:
  /Users/dony/Project/计网/.venv/bin/python -W error scripts/analyze_pcaps.py
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import os
import re
import subprocess
from typing import Any, Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CAPTURES_DIR = os.path.join(ROOT_DIR, "captures")
SCREENSHOTS_DIR = os.path.join(ROOT_DIR, "docs", "screenshots")
DIAGRAMS_DIR = os.path.join(ROOT_DIR, "docs", "diagrams")
TSHARK_BIN = "/Applications/Wireshark.app/Contents/MacOS/tshark"

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "Heiti SC",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["font.monospace"] = [
    "Menlo",
    "PingFang SC",
    "Hiragino Sans GB",
    "DejaVu Sans Mono",
]
plt.rcParams["axes.unicode_minus"] = False

FW_BOLD = 600
FW_REG = 400
MONO_BOLD = "bold"
DPI = 450

# Standard Academic Thesis Palette (Black / Slate + Single Deep Ink-Blue)
C_WHITE = "#FFFFFF"
C_INK = "#111827"
C_SLATE = "#334155"
C_MUTED = "#475569"
C_RULE = "#CBD5E1"
C_GRAY_BG = "#F4F6F8"
C_NAVY = "#1E3A5F"
C_NAVY_BG = "#EBF3FC"


# ---------------------------------------------------------------------------
# tshark Helpers
# ---------------------------------------------------------------------------

TSHARK_COMMON_OPTS = [
    "-o", "rtp.heuristic_rtp:TRUE",
    "-o", "rtcp.heuristic_rtcp:TRUE",
]


def run_tshark(args: List[str]) -> str:
    cmd = [TSHARK_BIN, *TSHARK_COMMON_OPTS, *args]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0 and not proc.stdout:
        raise RuntimeError(f"tshark failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


def extract_packet_list(pcap_path: str) -> List[Dict[str, Any]]:
    fields = [
        "frame.number",
        "frame.time_relative",
        "ip.src",
        "ip.dst",
        "udp.srcport",
        "udp.dstport",
        "tcp.srcport",
        "tcp.dstport",
        "_ws.col.Protocol",
        "frame.len",
        "_ws.col.Info",
        "sip.Method",
        "sip.Status-Code",
        "sip.Call-ID",
        "sip.CSeq.seq",
        "sip.CSeq.method",
        "rtp.ssrc",
        "rtp.p_type",
        "rtp.seq",
        "rtp.timestamp",
        "stun.type",
    ]
    args = ["-r", pcap_path, "-T", "fields", "-E", "separator=\t", "-E", "occurrence=f"]
    for f in fields:
        args.extend(["-e", f])

    raw = run_tshark(args)
    rows: List[Dict[str, Any]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        while len(cols) < len(fields):
            cols.append("")
        d = dict(zip(fields, cols))
        src_ip = d["ip.src"] or "127.0.0.1"
        dst_ip = d["ip.dst"] or "127.0.0.1"
        src_port = d["udp.srcport"] or d["tcp.srcport"] or ""
        dst_port = d["udp.dstport"] or d["tcp.dstport"] or ""
        rows.append(
            {
                "no": int(d["frame.number"]) if d["frame.number"].isdigit() else 0,
                "time": float(d["frame.time_relative"]) if d["frame.time_relative"] else 0.0,
                "src": f"{src_ip}:{src_port}" if src_port else src_ip,
                "dst": f"{dst_ip}:{dst_port}" if dst_port else dst_ip,
                "src_ip": src_ip,
                "dst_ip": dst_ip,
                "src_port": int(src_port) if src_port.isdigit() else 0,
                "dst_port": int(dst_port) if dst_port.isdigit() else 0,
                "protocol": d["_ws.col.Protocol"] or "UDP",
                "length": int(d["frame.len"]) if d["frame.len"].isdigit() else 0,
                "info": d["_ws.col.Info"] or "",
                "sip_method": d["sip.Method"],
                "sip_status": int(d["sip.Status-Code"]) if d["sip.Status-Code"].isdigit() else 0,
                "sip_call_id": d["sip.Call-ID"],
                "sip_cseq_seq": d["sip.CSeq.seq"],
                "sip_cseq_method": d["sip.CSeq.method"],
                "rtp_ssrc": d["rtp.ssrc"],
                "rtp_pt": int(d["rtp.p_type"]) if d["rtp.p_type"].isdigit() else -1,
                "rtp_seq": int(d["rtp.seq"]) if d["rtp.seq"].isdigit() else -1,
                "rtp_ts": int(d["rtp.timestamp"]) if d["rtp.timestamp"].isdigit() else -1,
                "stun_type": d["stun.type"],
            }
        )
    return rows


def extract_frame_verbose(pcap_path: str, frame_no: int) -> str:
    return run_tshark(["-r", pcap_path, "-Y", f"frame.number == {frame_no}", "-V"])


def extract_all_sip_sdp_texts(pcap_path: str) -> List[Tuple[int, str]]:
    raw = run_tshark(["-r", pcap_path, "-Y", "sip || stun", "-V"])
    blocks: List[Tuple[int, str]] = []
    current_no = 0
    current_lines: List[str] = []
    for line in raw.splitlines():
        m = re.match(r"^Frame\s+(\d+):", line)
        if m:
            if current_no and current_lines:
                blocks.append((current_no, "\n".join(current_lines)))
            current_no = int(m.group(1))
            current_lines = [line]
        elif current_no:
            current_lines.append(line)
    if current_no and current_lines:
        blocks.append((current_no, "\n".join(current_lines)))
    return blocks


# ---------------------------------------------------------------------------
# Quantitative PCAP Analysis
# ---------------------------------------------------------------------------

def classify_rtp_media(pkt: Dict[str, Any], sdp_video_pts: set, sdp_dtmf_pts: set) -> str:
    pt = pkt["rtp_pt"]
    proto_low = pkt["protocol"].lower()
    info_low = pkt["info"].lower()
    if pt in sdp_dtmf_pts or "telephone-event" in info_low or "rtp event" in proto_low or "dtmf" in info_low:
        return "dtmf"
    if "h.264" in proto_low or "h264" in proto_low or "vp8" in proto_low:
        return "video"
    if pt in sdp_video_pts or (pt in (97, 98, 99, 102, 103, 104, 125) and pkt["length"] > 220):
        return "video"
    if pt in (0, 8, 9, 18, 96, 106, 111, 120) and pkt["length"] <= 260:
        return "audio"
    return "video" if pkt["length"] > 300 else "audio"


def compute_rfc3550_jitter(
    packets: List[Dict[str, Any]],
    default_clock_hz: float,
    pt_clock_map: Optional[Dict[int, float]] = None,
) -> Tuple[List[float], List[float]]:
    times: List[float] = []
    jitters: List[float] = []
    if len(packets) < 2:
        return times, jitters

    pt_map = pt_clock_map or {}
    clk0 = pt_map.get(packets[0]["rtp_pt"], default_clock_hz)
    j = 0.0
    prev_t = packets[0]["time"]
    prev_r = prev_t * clk0
    prev_s = packets[0]["rtp_ts"]
    for p in packets[1:]:
        clk = pt_map.get(p["rtp_pt"], clk0)
        cur_t = p["time"]
        r = cur_t * clk
        s = p["rtp_ts"]
        dt = cur_t - prev_t
        if s >= 0 and prev_s >= 0 and clk == clk0 and 0.0 < dt < 0.45:
            ds = (s - prev_s) & 0xFFFFFFFF
            if ds < int(clk * 0.5):
                d = abs((r - prev_r) - ds)
                j += (d - j) / 16.0
                times.append(cur_t)
                jitters.append((j / clk) * 1000.0)
        clk0 = clk
        prev_t = cur_t
        prev_r = r
        prev_s = s
    return times, jitters


def compute_sip_latencies(packets: List[Dict[str, Any]]) -> Dict[str, List[float]]:
    req_times: Dict[Tuple[str, str, str], float] = {}
    latencies: Dict[str, List[float]] = defaultdict(list)

    for p in packets:
        cid = p["sip_call_id"]
        cseq_num = p["sip_cseq_seq"]
        cseq_meth = p["sip_cseq_method"]
        if not cid or not cseq_num:
            continue
        if p["sip_method"]:
            key = (cid, cseq_num, p["sip_method"])
            if key not in req_times:
                req_times[key] = p["time"]
        elif p["sip_status"] > 0 and cseq_meth:
            key = (cid, cseq_num, cseq_meth)
            t0 = req_times.get(key)
            if t0 is not None and p["time"] >= t0:
                dt_ms = (p["time"] - t0) * 1000.0
                if dt_ms < 10000.0:
                    latencies[f"{cseq_meth}->{p['sip_status']}"].append(round(dt_ms, 2))
    return dict(latencies)


def analyze_single_pcap(pcap_path: str, scenario_key: str) -> Dict[str, Any]:
    if not os.path.exists(pcap_path):
        return {"exists": False, "path": pcap_path, "assertions": {}}

    packets = extract_packet_list(pcap_path)
    dissections = extract_all_sip_sdp_texts(pcap_path)
    dissect_map = {no: text for no, text in dissections}

    proto_counts = Counter(p["protocol"] for p in packets)
    sip_methods = Counter(p["sip_method"] for p in packets if p["sip_method"])
    sip_statuses = Counter(str(p["sip_status"]) for p in packets if p["sip_status"] > 0)

    sdp_video_pts: set = set()
    sdp_dtmf_pts: set = set()
    sdp_pt_clock: Dict[int, float] = {0: 8000.0, 8: 8000.0, 9: 8000.0}
    milestones: Dict[str, List[int]] = defaultdict(list)
    ice_candidate_types: set = set()

    has_rport_value = False
    has_received = False
    has_xor_mapped = False
    has_turn_allocate = False
    has_hold_sendonly = False
    has_utf8_message = False
    has_www_auth_md5 = False
    has_auth_digest = False
    has_ivr_12345 = False

    for no, text in dissections:
        low = text.lower()
        if "www-authenticate:" in low and "bupt-voip" in low and "md5" in low:
            has_www_auth_md5 = True
            milestones["401_digest_challenge"].append(no)
        if "authorization:" in low and "digest" in low and "response=" in low:
            has_auth_digest = True
            milestones["register_with_auth"].append(no)
        if re.search(r"rport=\d+", low):
            has_rport_value = True
            milestones["via_rport_filled"].append(no)
        if re.search(r"received=\d+\.\d+\.\d+\.\d+", low):
            has_received = True
        if "a=sendonly" in low or "media attribute (a): sendonly" in low:
            has_hold_sendonly = True
            milestones["hold_reinvite"].append(no)
        if "12345@" in low:
            has_ivr_12345 = True
            milestones["ivr_12345"].append(no)
        if "xor-mapped-address" in low:
            has_xor_mapped = True
            milestones["stun_xor_mapped"].append(no)
        if "allocate" in low and ("stun" in low or "turn" in low):
            has_turn_allocate = True
            milestones["turn_allocate"].append(no)
        for m in re.finditer(r"typ\s+(host|srflx|relay|prflx)", low):
            ice_candidate_types.add(m.group(1))
            if no not in milestones["sdp_ice_candidates"]:
                milestones["sdp_ice_candidates"].append(no)
        for m in re.finditer(r"rtpmap:(\d+)\s+([a-z0-9_-]+)/(\d+)", low):
            pt_num = int(m.group(1))
            codec_nm = m.group(2)
            clk_hz = float(m.group(3))
            sdp_pt_clock[pt_num] = clk_hz
            if codec_nm in ("h264", "vp8", "vp9") and clk_hz == 90000.0:
                sdp_video_pts.add(pt_num)
            if codec_nm == "telephone-event":
                sdp_dtmf_pts.add(pt_num)

    for p in packets:
        if p["sip_method"] == "REGISTER":
            milestones["REGISTER"].append(p["no"])
        elif p["sip_method"] == "OPTIONS":
            milestones["OPTIONS"].append(p["no"])
        elif p["sip_method"] == "INVITE":
            milestones["INVITE"].append(p["no"])
        elif p["sip_method"] == "ACK":
            milestones["ACK"].append(p["no"])
        elif p["sip_method"] == "MESSAGE":
            milestones["MESSAGE"].append(p["no"])
            has_utf8_message = True
        elif p["sip_method"] == "BYE":
            milestones["BYE"].append(p["no"])
        if p["sip_status"] == 401:
            milestones["401"].append(p["no"])
        elif p["sip_status"] == 200:
            milestones["200"].append(p["no"])
        if "STUN" in p["protocol"] or "TURN" in p["protocol"] or p["stun_type"]:
            milestones["STUN_TURN"].append(p["no"])

    rtp_pkts = [
        p for p in packets
        if (
            ("RTP" in p["protocol"].upper() and "RTCP" not in p["protocol"].upper())
            or "H.264" in p["protocol"].upper()
            or p["rtp_pt"] >= 0
        )
    ]
    rtcp_pkts = [p for p in packets if "RTCP" in p["protocol"].upper()]
    audio_rtp = [p for p in rtp_pkts if classify_rtp_media(p, sdp_video_pts, sdp_dtmf_pts) == "audio"]
    video_rtp = [p for p in rtp_pkts if classify_rtp_media(p, sdp_video_pts, sdp_dtmf_pts) == "video"]
    dtmf_rtp = [p for p in rtp_pkts if classify_rtp_media(p, sdp_video_pts, sdp_dtmf_pts) == "dtmf"]

    def stream_stats(pkts: List[Dict[str, Any]], clock_hz: float) -> Dict[str, Any]:
        if not pkts:
            return {"count": 0, "bytes": 0, "duration_s": 0.0, "kbps": 0.0, "mean_jitter_ms": 0.0, "p95_jitter_ms": 0.0, "mean_len": 0.0}
        total_bytes = sum(p["length"] for p in pkts)
        dur = max(0.02, pkts[-1]["time"] - pkts[0]["time"])
        kbps = (total_bytes * 8.0) / (dur * 1000.0)
        by_ssrc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for p in pkts:
            by_ssrc[p["rtp_ssrc"] or f"{p['src_port']}->{p['dst_port']}"].append(p)
        dom_stream = max(by_ssrc.values(), key=len)
        _, j_list = compute_rfc3550_jitter(dom_stream, clock_hz, sdp_pt_clock)
        j_sorted = sorted(j_list)
        mean_j = sum(j_list) / len(j_list) if j_list else 0.0
        p95_j = j_sorted[int(0.95 * (len(j_sorted) - 1))] if j_sorted else 0.0
        return {
            "count": len(pkts),
            "bytes": total_bytes,
            "duration_s": round(dur, 3),
            "kbps": round(kbps, 2),
            "mean_jitter_ms": round(mean_j, 3),
            "p95_jitter_ms": round(p95_j, 3),
            "mean_len": round(total_bytes / len(pkts), 1),
        }

    audio_stats = stream_stats(audio_rtp, 16000.0)
    video_stats = stream_stats(video_rtp, 90000.0)
    sip_latencies = compute_sip_latencies(packets)
    duration_s = round(packets[-1]["time"] - packets[0]["time"], 3) if len(packets) >= 2 else 0.0

    assertions: Dict[str, bool] = {}
    if scenario_key == "01_register_digest_md5":
        assertions = {
            "has_register": sip_methods.get("REGISTER", 0) >= 2,
            "has_401_digest_md5": has_www_auth_md5 and sip_statuses.get("401", 0) >= 1,
            "has_auth_register": has_auth_digest,
            "has_200_ok": sip_statuses.get("200", 0) >= 2,
            "has_options_keepalive": sip_methods.get("OPTIONS", 0) >= 1,
            "has_via_received_and_rport": has_received and has_rport_value,
        }
    elif scenario_key == "02_p2p_av_call":
        assertions = {
            "has_invite_and_ack": sip_methods.get("INVITE", 0) >= 1 and sip_methods.get("ACK", 0) >= 1,
            "has_200_ok_and_bye": sip_statuses.get("200", 0) >= 2 and sip_methods.get("BYE", 0) >= 1,
            "has_audio_rtp": audio_stats["count"] >= 20,
            "has_video_rtp": video_stats["count"] >= 10,
            "has_rtcp": len(rtcp_pkts) >= 1,
        }
    elif scenario_key == "03_proxy_av_hold_im_dtmf":
        assertions = {
            "has_invite_ack_bye": sip_methods.get("INVITE", 0) >= 3 and sip_methods.get("BYE", 0) >= 1,
            "has_hold_reinvite_sendonly": has_hold_sendonly,
            "has_message_im": has_utf8_message and sip_methods.get("MESSAGE", 0) >= 1,
            "has_ivr_12345_call": has_ivr_12345,
            "has_audio_and_video_rtp": audio_stats["count"] >= 20 and video_stats["count"] >= 10,
        }
    elif scenario_key == "04_nat_stun_ice_turn":
        assertions = {
            "has_stun_packets": len(milestones["STUN_TURN"]) >= 2,
            "has_xor_mapped_address": has_xor_mapped,
            "has_turn_allocate": has_turn_allocate,
            "has_ice_candidates": len(ice_candidate_types) >= 2,
            "has_via_rport_received": has_received and has_rport_value,
        }

    return {
        "exists": True,
        "path": pcap_path,
        "total_packets": len(packets),
        "duration_s": duration_s,
        "protocols": dict(proto_counts),
        "sip_methods": dict(sip_methods),
        "sip_statuses": dict(sip_statuses),
        "milestones": {k: v[:10] for k, v in milestones.items()},
        "ice_candidate_types": sorted(ice_candidate_types),
        "rtp_audio": audio_stats,
        "rtp_video": video_stats,
        "rtp_dtmf_count": len(dtmf_rtp),
        "rtcp_count": len(rtcp_pkts),
        "sip_latencies_ms": sip_latencies,
        "assertions": assertions,
        "all_passed": all(assertions.values()) if assertions else True,
        "_packets": packets,
        "_dissect_map": dissect_map,
        "_sdp_video_pts": sdp_video_pts,
        "_sdp_dtmf_pts": sdp_dtmf_pts,
        "_sdp_pt_clock": sdp_pt_clock,
    }


# ---------------------------------------------------------------------------
# Ultra-Sharp Academic Light-Mode Wireshark 2-Pane Plate (7.6 x 4.6 in @ 450 DPI)
# ---------------------------------------------------------------------------

def _clean_info_summary(info: str, max_len: int = 34) -> str:
    txt = info.replace(" |", "").replace("Request: ", "").replace("Status: ", "").strip()
    txt = re.sub(r"\s{2,}", " ", txt)
    if len(txt) <= max_len:
        return txt
    cut = txt[: max_len - 1]
    for sep in (" ", ";", ",", ":"):
        pos = cut.rfind(sep)
        if pos >= max_len - 12:
            cut = cut[:pos]
            break
    return cut.rstrip() + "…"


def _curate_dissection_lines(verbose: str, max_lines: int = 13) -> List[str]:
    """Select the 12-13 most informative tshark -V lines at crisp 8.5pt Menlo, wrapping key auth/Via fields."""
    raw_lines = [ln.rstrip() for ln in verbose.splitlines() if ln.strip()]

    header_prefixes = (
        "Frame ",
        "User Datagram Protocol",
        "Transmission Control Protocol",
        "Session Initiation Protocol",
        "    Request-Line:",
        "    Status-Line:",
        "        Via:",
        "        From:",
        "        To:",
        "        CSeq:",
        "        Contact:",
        "        Route:",
        "        WWW-Authenticate:",
        "        Authorization:",
        "        Server:",
        "        Session Description Protocol",
        "            Media Description",
        "Session Traversal Utilities for NAT",
        "    Message Type:",
        "    Message Cookie:",
        "    Message Transaction ID:",
        "    [STUN Network Version:",
        "        XOR-MAPPED-ADDRESS:",
        "        XOR-RELAYED-ADDRESS:",
        "        USERNAME:",
        "        REALM:",
        "        FINGERPRINT",
        "            [Port:",
        "            [IP:",
        "            CRC-32:",
    )

    priority_sdp = ("sendonly", "recvonly", "h264", "candidate:")
    sdp_special: List[str] = []
    for ln in raw_lines:
        low = ln.lower()
        if ln.startswith("            Media Description") and ("video" in low or "audio" in low):
            if len(sdp_special) < 4:
                sdp_special.append(ln)
        elif ln.startswith("            Media Attribute") and any(t in low for t in priority_sdp):
            if len(sdp_special) < 4:
                sdp_special.append(ln)

    reserve = min(len(sdp_special), 3)
    budget = max_lines - reserve
    picked: List[str] = []
    for ln in raw_lines:
        if any(ln.startswith(p) for p in header_prefixes):
            if ln in sdp_special:
                continue
            picked.append(ln)
            if len(picked) >= budget:
                break
    for sp in sdp_special[:reserve]:
        if sp not in picked:
            picked.append(sp)

    max_chars = 82
    formatted: List[str] = []
    for ln in picked:
        if len(formatted) >= max_lines:
            break
        lead = len(ln) - len(ln.lstrip(" "))
        indent = " " * min(lead // 3, 4)
        body = ln.lstrip(" ")
        body = body.replace("Media Description, name and address (m):", "SDP m=")
        body = body.replace("Media Attribute (a):", "SDP a=")
        body = body.replace("on interface lo0-bupt-tap, id 0", "").rstrip()
        text = indent + body
        if len(text) > max_chars and any(k in body for k in ("Via:", "WWW-Authenticate:", "Authorization:")):
            # Split cleanly at a semicolon or comma so received=127.0.0.1 & algorithm=MD5 stay visible
            split_at = -1
            for sep in (";", ", "):
                pos = text.rfind(sep, 20, max_chars)
                if pos > split_at:
                    split_at = pos + len(sep)
            if split_at > 20:
                formatted.append(text[:split_at].rstrip())
                if len(formatted) < max_lines:
                    cont = indent + "    " + text[split_at:].lstrip()
                    if len(cont) > max_chars:
                        cont = cont[: max_chars - 1].rstrip() + "…"
                    formatted.append(cont)
                continue
        if len(text) > max_chars:
            text = text[: max_chars - 1].rstrip() + "…"
        formatted.append(text)
    return formatted[:max_lines]


def _select_table_rows(
    packets: List[Dict[str, Any]],
    focus_no: int,
    prefer_protocols: Tuple[str, ...],
    milestone_nos: Optional[List[int]] = None,
    max_rows: int = 7,
) -> List[Dict[str, Any]]:
    if len(packets) <= max_rows:
        return packets

    by_no = {p["no"]: p for p in packets}
    chosen: List[Dict[str, Any]] = []
    seen: set = set()

    def add_no(no: int) -> None:
        if no in by_no and no not in seen and len(chosen) < max_rows:
            chosen.append(by_no[no])
            seen.add(no)

    add_no(focus_no)
    for m_no in (milestone_nos or []):
        add_no(m_no)

    for p in packets:
        if len(chosen) >= max_rows:
            break
        if any(tag in p["protocol"].upper() for tag in prefer_protocols):
            add_no(p["no"])

    for p in packets:
        if len(chosen) >= max_rows:
            break
        add_no(p["no"])

    chosen.sort(key=lambda x: x["no"])
    return chosen[:max_rows]


def render_wireshark_plate(
    pcap_path: str,
    analysis: Dict[str, Any],
    out_png: str,
    title: str,
    display_filter: str,
    focus_frame_no: int,
    prefer_protocols: Tuple[str, ...],
    milestone_nos: Optional[List[int]] = None,
) -> str:
    packets: List[Dict[str, Any]] = analysis.get("_packets", [])
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)

    # Compact 7.6 x 4.6 in @ 450 DPI (3420 x 2070 px)
    fig = plt.figure(figsize=(7.6, 4.6), dpi=DPI, facecolor=C_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 60.5)
    ax.axis("off")

    # Outer crisp academic frame
    ax.add_patch(
        FancyBboxPatch(
            (0.8, 0.8), 98.4, 58.9,
            boxstyle="round,pad=0.0,rounding_size=0.55",
            fc=C_WHITE, ec=C_SLATE, lw=1.0, zorder=1,
        )
    )

    # Top Title Bar (Y: 55.6..59.7)
    ax.add_patch(Rectangle((0.8, 55.6), 98.4, 4.1, fc=C_NAVY, ec="none", zorder=2))
    ax.text(
        2.2, 57.65,
        f"{os.path.basename(pcap_path)}  |  {title}",
        fontsize=10.2, fontweight=FW_BOLD, color=C_WHITE, va="center", ha="left", zorder=3,
    )
    ax.text(
        97.8, 57.65,
        f"{analysis.get('total_packets', 0)} pkts · {analysis.get('duration_s', 0.0):.2f}s",
        fontsize=9.0, color="#DBEAFE", va="center", ha="right", zorder=3,
    )

    # Filter Bar (Y: 52.0..55.6)
    ax.add_patch(Rectangle((0.8, 52.0), 98.4, 3.6, fc=C_GRAY_BG, ec=C_RULE, lw=0.7, zorder=2))
    ax.text(2.2, 53.8, "Filter:", family="monospace", fontsize=9.2, fontweight=MONO_BOLD, color=C_SLATE, va="center", ha="left", zorder=3)
    ax.add_patch(
        FancyBboxPatch(
            (11.2, 52.65), 62.0, 2.3,
            boxstyle="round,pad=0.0,rounding_size=0.3",
            fc=C_WHITE, ec=C_NAVY, lw=0.8, zorder=3,
        )
    )
    ax.text(12.6, 53.8, display_filter, family="monospace", fontsize=9.2, color=C_NAVY, va="center", ha="left", zorder=4)
    ax.text(97.8, 53.8, f"Focus: Frame #{focus_frame_no}", fontsize=9.0, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="right", zorder=3)

    # --- Pane 1: Focused 7-Row Packet List (Y: 31.2..51.8) ---
    ax.add_patch(Rectangle((1.0, 48.8), 98.0, 3.0, fc="#E2E8F0", ec=C_RULE, lw=0.7, zorder=2))
    col_specs = [
        (1.8, "No."),
        (6.6, "Time"),
        (13.6, "Source"),
        (30.0, "Destination"),
        (46.4, "Proto"),
        (55.2, "Len"),
        (60.8, "Info"),
    ]
    for cx, cname in col_specs:
        ax.text(cx, 50.3, cname, fontsize=9.0, fontweight=FW_BOLD, color=C_INK, va="center", ha="left", zorder=3)

    rows = _select_table_rows(packets, focus_frame_no, prefer_protocols, milestone_nos=milestone_nos, max_rows=7)
    row_h = 2.48
    y_top = 48.75
    for idx, pkt in enumerate(rows):
        ry = y_top - (idx + 1) * row_h
        is_focus = pkt["no"] == focus_frame_no
        if is_focus:
            bg, fg = C_NAVY, C_WHITE
        else:
            bg = C_NAVY_BG if idx % 2 == 1 else C_WHITE
            fg = C_INK
        ax.add_patch(Rectangle((1.0, ry), 98.0, row_h, fc=bg, ec="#E2E8F0", lw=0.45, zorder=2))

        proto_raw = pkt["protocol"]
        if proto_raw == "CLASSIC-STUN":
            proto_short = "STUN-3489"
        elif proto_raw.upper() == "RTP EVENT":
            proto_short = "RTP-DTMF"
        else:
            proto_short = proto_raw[:8]

        vals = [
            (1.8, str(pkt["no"])),
            (6.6, f"{pkt['time']:.3f}"),
            (13.6, pkt["src"]),
            (30.0, pkt["dst"]),
            (46.4, proto_short),
            (55.2, str(pkt["length"])),
            (60.8, _clean_info_summary(pkt["info"], max_len=36)),
        ]
        for cx, txt in vals:
            ax.text(
                cx, ry + row_h / 2.0, txt,
                family="monospace",
                fontsize=8.3,
                fontweight=MONO_BOLD if is_focus else FW_REG,
                color=fg,
                va="center", ha="left", zorder=3,
            )

    # --- Pane 2: Spacious Expanded Protocol Tree (tshark -V, Y: 1.1..31.0) ---
    ax.add_patch(Rectangle((1.0, 28.0), 98.0, 3.0, fc="#E2E8F0", ec=C_RULE, lw=0.7, zorder=2))
    ax.text(
        2.0, 29.5,
        f"协议分层详情 (tshark -V · Frame #{focus_frame_no})",
        fontsize=9.2, fontweight=FW_BOLD, color=C_NAVY, va="center", ha="left", zorder=3,
    )
    ax.add_patch(Rectangle((1.0, 1.1), 98.0, 26.9, fc=C_WHITE, ec=C_RULE, lw=0.7, zorder=2))

    verbose_txt = extract_frame_verbose(pcap_path, focus_frame_no) if focus_frame_no > 0 else ""
    tree_lines = _curate_dissection_lines(verbose_txt, max_lines=13)
    ty = 27.15
    for ln in tree_lines:
        is_top = not ln.startswith(" ")
        ax.text(
            2.0, ty, ln,
            family="monospace",
            fontsize=8.45,
            fontweight=MONO_BOLD if is_top else FW_REG,
            color=C_NAVY if is_top else C_INK,
            va="top", ha="left", zorder=3,
        )
        ty -= 1.98

    fig.savefig(out_png, dpi=DPI, facecolor=C_WHITE)
    plt.close(fig)
    return out_png


# ---------------------------------------------------------------------------
# Quantitative 4-Panel QoS Analysis Chart (7.6 x 4.6 in @ 450 DPI, B&W Safe)
# ---------------------------------------------------------------------------

def render_qos_analysis_figure(all_analyses: Dict[str, Dict[str, Any]], out_png: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(7.6, 4.6), dpi=DPI, facecolor=C_WHITE)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.835, bottom=0.125, wspace=0.30, hspace=0.47)

    fig.text(
        0.04, 0.935,
        "实测 PCAPNG 抓包 RTP/RTCP 媒体质量与 SIP 信令时延分析",
        fontsize=12.5, fontweight=FW_BOLD, color=C_INK,
    )
    fig.text(
        0.04, 0.892,
        "Real Loopback Capture Metrics: Throughput, RFC 3550 Jitter, Packet Counts & SIP Latencies",
        fontsize=8.4, color=C_MUTED,
    )

    media_src = all_analyses.get("03_proxy_av_hold_im_dtmf", {})
    if not media_src.get("exists") or (
        media_src.get("rtp_audio", {}).get("count", 0) + media_src.get("rtp_video", {}).get("count", 0) == 0
    ):
        media_src = all_analyses.get("02_p2p_av_call", {})

    packets = media_src.get("_packets", [])
    v_pts = media_src.get("_sdp_video_pts", set())
    d_pts = media_src.get("_sdp_dtmf_pts", set())
    pt_clock = media_src.get("_sdp_pt_clock", {})
    rtp_pkts = [
        p for p in packets
        if (
            ("RTP" in p["protocol"].upper() and "RTCP" not in p["protocol"].upper())
            or "H.264" in p["protocol"].upper()
            or p["rtp_pt"] >= 0
        )
    ]
    audio_rtp = [p for p in rtp_pkts if classify_rtp_media(p, v_pts, d_pts) == "audio"]
    video_rtp = [p for p in rtp_pkts if classify_rtp_media(p, v_pts, d_pts) == "video"]

    for ax in axes.flat:
        ax.set_facecolor(C_WHITE)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(C_SLATE)
        ax.spines["bottom"].set_color(C_SLATE)
        ax.tick_params(colors=C_INK, labelsize=8.4)

    # Panel 1: Audio vs Video Throughput Timeline (ink-blue solid vs slate dashed)
    ax1 = axes[0, 0]
    ax1.grid(True, linestyle=":", alpha=0.55, color=C_RULE)
    if rtp_pkts:
        t0 = rtp_pkts[0]["time"]
        t_max = max(1.0, rtp_pkts[-1]["time"] - t0)
        bin_w = 0.5
        n_bins = int(math.ceil(t_max / bin_w))
        xs = [i * bin_w + bin_w / 2.0 for i in range(n_bins)]
        a_kbps = [0.0] * n_bins
        v_kbps = [0.0] * n_bins
        for p in audio_rtp:
            bi = min(n_bins - 1, max(0, int((p["time"] - t0) / bin_w)))
            a_kbps[bi] += (p["length"] * 8.0) / (bin_w * 1000.0)
        for p in video_rtp:
            bi = min(n_bins - 1, max(0, int((p["time"] - t0) / bin_w)))
            v_kbps[bi] += (p["length"] * 8.0) / (bin_w * 1000.0)

        ax1.plot(xs, v_kbps, color=C_NAVY, lw=1.6, ls="-", label="视频 H.264")
        ax1.fill_between(xs, v_kbps, color=C_NAVY, alpha=0.08)
        ax1.plot(xs, a_kbps, color=C_MUTED, lw=1.5, ls="--", label="音频 Speex/PCMU")

        hold_frames = media_src.get("milestones", {}).get("hold_reinvite", [])
        if hold_frames:
            hold_t = next((p["time"] - t0 for p in packets if p["no"] == hold_frames[0]), None)
            if hold_t is not None and 0 < hold_t < t_max:
                ax1.axvspan(hold_t, min(t_max, hold_t + 2.2), color="#CBD5E1", alpha=0.35, label="Hold 保持")

        peak_kbps = max(max(v_kbps, default=0.0), max(a_kbps, default=0.0), 10.0)
        ax1.set_ylim(0, peak_kbps * 1.46)
        ax1.legend(loc="upper right", fontsize=7.4, frameon=True, facecolor=C_WHITE, edgecolor=C_RULE, ncol=2)
    ax1.set_title("1. 音视频 RTP 实时吞吐码率", fontsize=9.8, fontweight=FW_BOLD, color=C_NAVY, pad=5)
    ax1.set_xlabel("时间 (s)", fontsize=8.6, color=C_SLATE)
    ax1.set_ylabel("码率 (kbps)", fontsize=8.6, color=C_SLATE)

    # Panel 2: RFC 3550 Jitter (ink-blue solid vs slate dashed)
    ax2 = axes[0, 1]
    ax2.grid(True, linestyle=":", alpha=0.55, color=C_RULE)
    for label, plist, clk, col, lstyle in [
        ("音频", audio_rtp, 16000.0, C_MUTED, "--"),
        ("视频", video_rtp, 90000.0, C_NAVY, "-"),
    ]:
        if len(plist) >= 3:
            by_ssrc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            for p in plist:
                by_ssrc[p["rtp_ssrc"] or str(p["src_port"])].append(p)
            dom = max(by_ssrc.values(), key=len)
            ts, js = compute_rfc3550_jitter(dom, clk, pt_clock)
            if ts:
                t_start = dom[0]["time"]
                ax2.plot([t - t_start for t in ts], js, color=col, lw=1.6, ls=lstyle, label=f"{label} (均值 {sum(js)/len(js):.2f}ms)")
    ax2.legend(loc="upper right", fontsize=7.8, frameon=True, facecolor=C_WHITE, edgecolor=C_RULE)
    ax2.set_title("2. RFC 3550 到达间隔抖动", fontsize=9.8, fontweight=FW_BOLD, color=C_NAVY, pad=5)
    ax2.set_xlabel("媒体时间 (s)", fontsize=8.6, color=C_SLATE)
    ax2.set_ylabel("抖动 (ms)", fontsize=8.6, color=C_SLATE)

    # Panel 3: Protocol Totals (monochrome ink-blue + slate shades + hatching for B&W clarity)
    ax3 = axes[1, 0]
    ax3.grid(True, axis="y", linestyle=":", alpha=0.55, color=C_RULE)
    cat_labels = ["SIP/SDP", "音频 RTP", "视频 RTP", "DTMF /\nRTCP", "STUN /\nTURN"]
    total_sip = sum(
        sum(v for k, v in a.get("protocols", {}).items() if "SIP" in k.upper() or "SDP" in k.upper())
        for a in all_analyses.values() if a.get("exists")
    )
    total_aud = sum(a.get("rtp_audio", {}).get("count", 0) for a in all_analyses.values() if a.get("exists"))
    total_vid = sum(a.get("rtp_video", {}).get("count", 0) for a in all_analyses.values() if a.get("exists"))
    total_ctrl = sum(
        a.get("rtcp_count", 0) + a.get("rtp_dtmf_count", 0)
        for a in all_analyses.values() if a.get("exists")
    )
    total_stun = sum(
        sum(v for k, v in a.get("protocols", {}).items() if "STUN" in k.upper() or "TURN" in k.upper())
        for a in all_analyses.values() if a.get("exists")
    )
    counts = [total_sip, total_aud, total_vid, total_ctrl, total_stun]
    bar_fills = [C_NAVY, "#475569", C_NAVY, "#94A3B8", "#64748B"]
    bar_hatches = ["", "", "//", "", ".."]
    bars = ax3.bar(cat_labels, counts, color=bar_fills, edgecolor=C_INK, linewidth=0.6, width=0.52, zorder=3)
    for b, h, cnt in zip(bars, bar_hatches, counts):
        if h:
            b.set_hatch(h)
        ax3.text(
            b.get_x() + b.get_width() / 2.0,
            b.get_height() + max(counts + [1]) * 0.03,
            str(cnt),
            ha="center", va="bottom", fontsize=8.4, fontweight=FW_BOLD, color=C_INK,
        )
    ax3.set_ylim(0, max(counts + [10]) * 1.24)
    ax3.set_title("3. 四组抓包协议报文数量汇总", fontsize=9.8, fontweight=FW_BOLD, color=C_NAVY, pad=5)
    ax3.set_ylabel("帧数 (Packets)", fontsize=8.6, color=C_SLATE)
    ax3.tick_params(axis="x", labelsize=7.9)

    # Panel 4: SIP Latencies
    ax4 = axes[1, 1]
    ax4.grid(True, axis="x", linestyle=":", alpha=0.55, color=C_RULE)
    merged_lat: Dict[str, List[float]] = defaultdict(list)
    for a in all_analyses.values():
        if not a.get("exists"):
            continue
        for k, vals in a.get("sip_latencies_ms", {}).items():
            merged_lat[k].extend(vals)

    preferred = [
        "REGISTER->401",
        "REGISTER->200",
        "OPTIONS->200",
        "INVITE->100",
        "INVITE->180",
        "INVITE->200",
        "MESSAGE->200",
        "BYE->200",
    ]
    lat_keys = [k for k in preferred if k in merged_lat]
    if lat_keys:
        means = [round(sum(merged_lat[k]) / len(merged_lat[k]), 2) for k in lat_keys]
        y_pos = list(range(len(lat_keys)))
        hbars = ax4.barh(y_pos, means, color=C_NAVY, edgecolor=C_INK, linewidth=0.5, height=0.58, zorder=3)
        ax4.set_yticks(y_pos)
        ax4.set_yticklabels(lat_keys, fontsize=7.9, color=C_INK)
        ax4.invert_yaxis()
        max_m = max(means + [1.0])
        ax4.set_xlim(0, max_m * 1.32)
        for b, mval in zip(hbars, means):
            ax4.text(
                mval + max_m * 0.025,
                b.get_y() + b.get_height() / 2.0,
                f"{mval:.2f} ms",
                va="center", ha="left", fontsize=8.0, fontweight=FW_BOLD, color=C_INK,
            )
    ax4.set_title("4. SIP 事务平均响应时延 (ms)", fontsize=9.8, fontweight=FW_BOLD, color=C_NAVY, pad=5)
    ax4.set_xlabel("平均时延 (ms)", fontsize=8.6, color=C_SLATE)

    fig.savefig(out_png, dpi=DPI, facecolor=C_WHITE)
    plt.close(fig)
    return out_png


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------

def pick_focus_frame(analysis: Dict[str, Any], preferred_milestones: List[str]) -> int:
    ms = analysis.get("milestones", {})
    for key in preferred_milestones:
        frames = ms.get(key)
        if frames:
            return int(frames[0])
    pkts = analysis.get("_packets", [])
    return int(pkts[0]["no"]) if pkts else 0


def analyze_all(captures_dir: str = CAPTURES_DIR) -> Dict[str, Any]:
    specs = [
        (
            "01_register_digest_md5",
            "01_register_digest_md5.pcapng",
            "wireshark_01_register.png",
            "Digest MD5 注册鉴权与保活",
            "sip",
            ["401_digest_challenge", "register_with_auth", "REGISTER", "200"],
            ("SIP",),
        ),
        (
            "02_p2p_av_call",
            "02_p2p_av_call.pcapng",
            "wireshark_02_p2p_av.png",
            "无代理 P2P 音视频呼叫",
            "sip || sdp || rtp || rtcp",
            ["INVITE", "200", "ACK"],
            ("SIP", "SDP", "RTCP"),
        ),
        (
            "03_proxy_av_hold_im_dtmf",
            "03_proxy_av_hold_im_dtmf.pcapng",
            "wireshark_03_proxy_hold_im.png",
            "代理呼叫、Hold、IM 与 IVR",
            "sip || rtp || rtcp",
            ["hold_reinvite", "MESSAGE", "ivr_12345", "INVITE"],
            ("SIP", "SDP", "RTCP"),
        ),
        (
            "04_nat_stun_ice_turn",
            "04_nat_stun_ice_turn.pcapng",
            "wireshark_04_nat_stun_ice.png",
            "ICE / STUN / TURN 穿透",
            "stun || sip",
            ["stun_xor_mapped", "turn_allocate", "sdp_ice_candidates", "STUN_TURN", "INVITE"],
            ("STUN", "TURN", "SIP", "SDP"),
        ),
    ]

    all_analyses: Dict[str, Dict[str, Any]] = {}
    rendered_plates: List[str] = []

    for key, pcap_name, out_name, title, flt, ms_pref, proto_pref in specs:
        pcap_path = os.path.join(captures_dir, pcap_name)
        print(f"Analyzing {pcap_path} ...")
        res = analyze_single_pcap(pcap_path, key)
        all_analyses[key] = res
        if res.get("exists") and res.get("total_packets", 0) > 0:
            focus_no = pick_focus_frame(res, ms_pref)
            ms = res.get("milestones", {})
            pkts = res.get("_packets", [])
            curated_nos: List[int] = []
            if key == "01_register_digest_md5":
                for mk in ("REGISTER", "401", "200", "OPTIONS"):
                    curated_nos.extend(ms.get(mk, [])[:2])
            elif key == "02_p2p_av_call":
                for mk in ("INVITE", "200", "ACK", "BYE"):
                    curated_nos.extend(ms.get(mk, [])[:1])
                h264 = [p["no"] for p in pkts if "H.264" in p["protocol"].upper()]
                if h264:
                    curated_nos.append(h264[0])
            elif key == "03_proxy_av_hold_im_dtmf":
                for mk in ("INVITE", "hold_reinvite", "MESSAGE", "BYE", "ivr_12345"):
                    curated_nos.extend(ms.get(mk, [])[:1])
                dtmf_nos = [p["no"] for p in pkts if "RTP EVENT" in p["protocol"].upper()]
                h264_nos = [p["no"] for p in pkts if "H.264" in p["protocol"].upper()]
                if dtmf_nos:
                    curated_nos.append(dtmf_nos[0])
                if h264_nos:
                    curated_nos.append(h264_nos[0])
            elif key == "04_nat_stun_ice_turn":
                for mk in ("STUN_TURN", "stun_xor_mapped", "401_digest_challenge", "turn_allocate", "sdp_ice_candidates", "INVITE", "BYE"):
                    curated_nos.extend(ms.get(mk, [])[:1])

            out_png = os.path.join(SCREENSHOTS_DIR, out_name)
            render_wireshark_plate(
                pcap_path, res, out_png, title, flt, focus_no, proto_pref,
                milestone_nos=curated_nos,
            )
            rendered_plates.append(out_png)
            print(f"  -> {res['total_packets']} pkts | all_passed={res['all_passed']} | focus=#{focus_no} -> {out_png}")

    qos_png = os.path.join(DIAGRAMS_DIR, "07_pcap_rtp_qos_analysis.png")
    if any(a.get("exists") and a.get("total_packets", 0) > 0 for a in all_analyses.values()):
        render_qos_analysis_figure(all_analyses, qos_png)
        print(f"Rendered QoS chart -> {qos_png}")

    json_out: Dict[str, Any] = {
        "captures_dir": captures_dir,
        "rendered_plates": rendered_plates,
        "qos_chart": qos_png,
        "scenarios": {
            key: {k: v for k, v in val.items() if not k.startswith("_")}
            for key, val in all_analyses.items()
        },
    }
    summary_path = os.path.join(captures_dir, "analysis_summary.json")
    os.makedirs(captures_dir, exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(json_out, f, indent=2, ensure_ascii=False)
    print(f"Saved JSON summary -> {summary_path}")
    return json_out


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Analyze BUPT-SipPhone PCAPNG captures and render 450-DPI academic Wireshark plates")
    p.add_argument("--captures-dir", default=CAPTURES_DIR)
    args = p.parse_args(argv)
    analyze_all(args.captures_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
