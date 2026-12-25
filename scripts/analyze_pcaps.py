#!/usr/bin/env python3
"""
PCAPNG Protocol Dissection, Quantitative RTP/RTCP/SIP QoS Analysis, and
Publication-Grade 300 DPI Wireshark 3-Pane Plate Renderer for BUPT-SipPhone.

Inputs:
  /Users/dony/Project/计网/captures/01_register_digest_md5.pcapng
  /Users/dony/Project/计网/captures/02_p2p_av_call.pcapng
  /Users/dony/Project/计网/captures/03_proxy_av_hold_im_dtmf.pcapng
  /Users/dony/Project/计网/captures/04_nat_stun_ice_turn.pcapng

Outputs:
  /Users/dony/Project/计网/captures/analysis_summary.json
  /Users/dony/Project/计网/docs/screenshots/wireshark_01_register.png
  /Users/dony/Project/计网/docs/screenshots/wireshark_02_p2p_av.png
  /Users/dony/Project/计网/docs/screenshots/wireshark_03_proxy_hold_im.png
  /Users/dony/Project/计网/docs/screenshots/wireshark_04_nat_stun_ice.png
  /Users/dony/Project/计网/docs/diagrams/07_pcap_rtp_qos_analysis.png

Run with:
  /Users/dony/Project/计网/.venv/bin/python scripts/analyze_pcaps.py
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import os
import re
import subprocess
import sys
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

FONT_W_BOLD = 600
FONT_W_REG = 400
MONO_W_BOLD = "bold"

# BUPT Tech Palette
C_NAVY = "#0F172A"
C_SLATE = "#334155"
C_MUTED = "#64748B"
C_BLUE = "#1D4ED8"
C_CYAN = "#0284C7"
C_GREEN = "#059669"
C_AMBER = "#D97706"
C_VIOLET = "#6D28D9"
C_RED = "#DC2626"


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
    """Extract per-packet summary rows via tshark -T fields."""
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


def extract_frame_dissection(pcap_path: str, frame_no: int) -> Tuple[str, str]:
    """Return (tshark -V verbose dissection text, tshark -x hex/ASCII dump) for one frame."""
    verbose = run_tshark(["-r", pcap_path, "-Y", f"frame.number == {frame_no}", "-V"])
    hexdump = run_tshark(["-r", pcap_path, "-Y", f"frame.number == {frame_no}", "-x"])
    return verbose, hexdump


def extract_all_sip_sdp_texts(pcap_path: str) -> List[Tuple[int, str]]:
    """Return list of (frame_no, tshark -V dissection) for SIP/STUN frames."""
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
# Quantitative PCAP Analysis (SIP Latency, RTP/RTCP Jitter & Bitrate)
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
    """Compute RFC 3550 inter-arrival jitter series (times_s, jitter_ms) using true codec clock rate."""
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
        # Skip Hold / VAD silence pauses (>0.45s) or clock switches so jitter reflects active media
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
    """Measure real SIP transaction response times (ms) from timestamps."""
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
                    label = f"{cseq_meth}->{p['sip_status']}"
                    latencies[label].append(round(dt_ms, 2))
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

    # Parse SDP payload types, true codec clock rates & protocol milestones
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

    # RTP & RTCP analysis (including H.264 / RTP EVENT sub-dissectors!)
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

    # Calculate bitrates & RFC 3550 jitter on dominant audio/video SSRCs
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

    audio_stats = stream_stats(audio_rtp, 8000.0)
    video_stats = stream_stats(video_rtp, 90000.0)
    sip_latencies = compute_sip_latencies(packets)
    duration_s = round(packets[-1]["time"] - packets[0]["time"], 3) if len(packets) >= 2 else 0.0

    # Scenario-specific protocol verification assertions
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
# Wireshark 3-Pane High-DPI Plate Renderer (300 DPI PNG)
# ---------------------------------------------------------------------------

def _wireshark_row_color(pkt: Dict[str, Any]) -> Tuple[str, str]:
    proto = pkt["protocol"].upper()
    info = pkt["info"]
    if "STUN" in proto or "TURN" in proto:
        return "#FFEDD5", "#9A3412"
    if "RTCP" in proto:
        return "#E0F2FE", "#075985"
    if "RTP" in proto:
        return "#F3E8FF", "#5B21B6"
    if pkt["sip_status"] >= 400:
        return "#FEF3C7", "#92400E"
    if pkt["sip_status"] == 200 or pkt["sip_method"] == "ACK":
        return "#DCFCE7", "#166534"
    if pkt["sip_method"] == "BYE":
        return "#FEE2E2", "#991B1B"
    if pkt["sip_method"] == "MESSAGE":
        return "#EDE9FE", "#5B21B6"
    if "SIP" in proto or "SDP" in proto:
        return "#DBEAFE", "#1E3A8A"
    return "#F8FAFC", "#334155"


def _curate_dissection_lines(verbose: str, max_lines: int = 20) -> List[str]:
    """Select the highest-signal protocol tree lines from real tshark -V output."""
    keep_prefixes = (
        "Frame ",
        "Internet Protocol",
        "User Datagram Protocol",
        "Transmission Control Protocol",
        "Session Initiation Protocol",
        "    Request-Line:",
        "    Status-Line:",
        "    Message Header",
        "        Via:",
        "        From:",
        "        To:",
        "        Call-ID:",
        "        CSeq:",
        "        Contact:",
        "        Record-Route:",
        "        Route:",
        "        WWW-Authenticate:",
        "        Authorization:",
        "        Content-Type:",
        "        Server:",
        "    Message Body",
        "        Session Description Protocol",
        "            Connection Information",
        "            Media Description",
        "Session Traversal Utilities for NAT",
        "    [Request In:",
        "    [Time:",
        "    Message Type:",
        "    Message Length:",
        "    Message Cookie:",
        "    Message Transaction ID:",
        "    [STUN Network Version:",
        "    Attributes",
        "        XOR-MAPPED-ADDRESS:",
        "        XOR-RELAYED-ADDRESS:",
        "        MAPPED-ADDRESS:",
        "        USERNAME:",
        "        REALM:",
        "        LIFETIME:",
        "        FINGERPRINT",
        "            Protocol Family:",
        "            [Port:",
        "            [IP:",
        "            CRC-32:",
        "            [CRC-32 Status:",
        "Real-Time Transport Protocol",
        "    Payload type:",
        "    Sequence number:",
        "    Timestamp:",
        "    Synchronization Source",
        "Real-time Transport Control Protocol",
        "Line-based text data",
    )
    high_value_media_attrs = (
        "sendonly",
        "recvonly",
        "sendrecv",
        "inactive",
        "h264",
        "vp8",
        "pcmu",
        "speex",
        "telephone-event",
        "candidate:",
        "ice-ufrag",
        "ice-pwd",
        "rtcp:",
    )
    selected: List[str] = []
    for raw_ln in verbose.splitlines():
        if not raw_ln.strip():
            continue
        low = raw_ln.lower()
        is_keep = any(raw_ln.startswith(pref) for pref in keep_prefixes)
        if not is_keep and raw_ln.startswith("            Media Attribute"):
            is_keep = any(tok in low for tok in high_value_media_attrs)
        if is_keep:
            ln = raw_ln.rstrip()
            if len(ln) > 122:
                ln = ln[:119] + "..."
            selected.append(ln)
            if len(selected) >= max_lines:
                break
    if not selected:
        selected = [ln[:122] for ln in verbose.splitlines() if ln.strip()][:max_lines]
    return selected


def _select_table_rows(
    packets: List[Dict[str, Any]],
    focus_no: int,
    prefer_protocols: Tuple[str, ...],
    milestone_nos: Optional[List[int]] = None,
    max_rows: int = 12,
) -> List[Dict[str, Any]]:
    """Pick a crisp, representative window of packets showcasing every scenario highlight."""
    if len(packets) <= max_rows:
        return packets

    by_no = {p["no"]: p for p in packets}
    chosen: List[Dict[str, Any]] = []
    seen: set = set()

    def add_no(no: int) -> None:
        if no in by_no and no not in seen and len(chosen) < max_rows:
            chosen.append(by_no[no])
            seen.add(no)

    # 1. Always include focus frame and explicitly requested milestone highlights first
    add_no(focus_no)
    for m_no in (milestone_nos or []):
        add_no(m_no)

    # 2. Fill remaining slots with preferred signaling/control frames, then representative media
    sig_pkts = [
        p for p in packets
        if any(tag in p["protocol"].upper() for tag in prefer_protocols)
    ]
    for p in sig_pkts:
        if len(chosen) >= max_rows - 2:
            break
        add_no(p["no"])

    media_pkts = [
        p for p in packets
        if any(tag in p["protocol"].upper() for tag in ("H.264", "RTP", "RTCP"))
    ]
    if media_pkts and len(chosen) < max_rows:
        step = max(1, len(media_pkts) // max(1, (max_rows - len(chosen))))
        for p in media_pkts[::step]:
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

    fig = plt.figure(figsize=(16.0, 10.4), dpi=300, facecolor="#F1F5F9")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 65)
    ax.axis("off")

    # Outer Wireshark macOS window chrome
    ax.add_patch(
        FancyBboxPatch(
            (1.0, 1.0), 98.0, 63.0,
            boxstyle="round,pad=0.0,rounding_size=0.8",
            fc="#FFFFFF", ec="#94A3B8", lw=1.3, zorder=1,
        )
    )
    # Top Titlebar
    ax.add_patch(Rectangle((1.0, 60.4), 98.0, 3.6, fc="#0F172A", ec="none", zorder=2))
    # Traffic light dots
    for dx, col in [(2.6, "#EF4444"), (4.0, "#F59E0B"), (5.4, "#10B981")]:
        ax.add_patch(plt.Circle((dx, 62.2), 0.45, fc=col, ec="none", zorder=3))
    ax.text(
        7.2, 62.2,
        f"Wireshark 4.6 抓包分析  —  {os.path.basename(pcap_path)}  |  {title}",
        fontsize=10.2, fontweight=FONT_W_BOLD, color="#F8FAFC", va="center", ha="left", zorder=3,
    )
    ax.text(
        97.8, 62.2,
        f"Packets: {analysis.get('total_packets', 0)}  |  Duration: {analysis.get('duration_s', 0.0):.2f}s",
        fontsize=8.3, color="#93C5FD", va="center", ha="right", zorder=3,
    )

    # Display Filter Toolbar
    ax.add_patch(Rectangle((1.0, 57.3), 98.0, 3.1, fc="#F8FAFC", ec="#CBD5E1", lw=0.8, zorder=2))
    ax.text(2.2, 58.85, "显示过滤器 (Display Filter):", fontsize=8.0, fontweight=FONT_W_BOLD, color=C_SLATE, va="center", ha="left", zorder=3)
    ax.add_patch(
        FancyBboxPatch(
            (18.0, 57.85), 58.0, 2.0,
            boxstyle="round,pad=0.0,rounding_size=0.35",
            fc="#ECFDF5", ec="#10B981", lw=1.0, zorder=3,
        )
    )
    ax.text(19.0, 58.85, display_filter, family="monospace", fontsize=8.2, color="#065F46", va="center", ha="left", zorder=4)
    ax.text(
        97.6, 58.85,
        f"聚焦分析帧: Frame #{focus_frame_no}",
        fontsize=8.0, fontweight=FONT_W_BOLD, color=C_BLUE, va="center", ha="right", zorder=3,
    )

    # --- Pane 1: Packet List Table (Y: 36.2 .. 57.0) ---
    ax.add_patch(Rectangle((1.2, 54.6), 97.6, 2.3, fc="#E2E8F0", ec="#CBD5E1", lw=0.7, zorder=2))
    col_specs = [
        (2.0, "No."),
        (6.4, "Time (s)"),
        (13.2, "Source"),
        (27.2, "Destination"),
        (41.2, "Protocol"),
        (49.4, "Len"),
        (54.2, "Info"),
    ]
    for cx, cname in col_specs:
        ax.text(cx, 55.75, cname, fontsize=7.9, fontweight=FONT_W_BOLD, color=C_NAVY, va="center", ha="left", zorder=3)

    rows = _select_table_rows(
        packets, focus_frame_no, prefer_protocols, milestone_nos=milestone_nos, max_rows=12
    )
    row_h = 1.50
    y_top = 54.55
    for idx, pkt in enumerate(rows):
        ry = y_top - (idx + 1) * row_h
        is_focus = pkt["no"] == focus_frame_no
        bg, fg = ("#1D4ED8", "#FFFFFF") if is_focus else _wireshark_row_color(pkt)
        ax.add_patch(Rectangle((1.2, ry), 97.6, row_h, fc=bg, ec="#E2E8F0", lw=0.4, zorder=2))
        info_txt = pkt["info"]
        if len(info_txt) > 58:
            info_txt = info_txt[:55] + "..."
        vals = [
            (2.0, str(pkt["no"])),
            (6.4, f"{pkt['time']:.4f}"),
            (13.2, pkt["src"]),
            (27.2, pkt["dst"]),
            (41.2, pkt["protocol"][:10]),
            (49.4, str(pkt["length"])),
            (54.2, info_txt),
        ]
        for cx, txt in vals:
            ax.text(
                cx, ry + row_h / 2.0, txt,
                family="monospace",
                fontsize=7.3,
                fontweight=MONO_W_BOLD if is_focus else FONT_W_REG,
                color=fg,
                va="center", ha="left", zorder=3,
            )

    # --- Pane 2: Protocol Tree Dissection (Y: 14.5 .. 35.8) ---
    ax.add_patch(Rectangle((1.2, 33.8), 97.6, 2.0, fc="#1E293B", ec="none", zorder=2))
    ax.text(
        2.2, 34.8,
        f"协议分层深度解析 (tshark -V · Frame #{focus_frame_no})",
        fontsize=8.0, fontweight=FONT_W_BOLD, color="#F8FAFC", va="center", ha="left", zorder=3,
    )
    ax.add_patch(Rectangle((1.2, 14.5), 97.6, 19.3, fc="#FFFFFF", ec="#CBD5E1", lw=0.8, zorder=2))

    verbose_txt, hex_txt = extract_frame_dissection(pcap_path, focus_frame_no) if focus_frame_no > 0 else ("", "")
    tree_lines = _curate_dissection_lines(verbose_txt, max_lines=20)
    ty = 33.1
    for ln in tree_lines:
        is_top = not ln.startswith(" ")
        ax.text(
            2.0, ty, ln,
            family="monospace",
            fontsize=7.0,
            fontweight=MONO_W_BOLD if is_top else FONT_W_REG,
            color=C_BLUE if is_top else C_NAVY,
            va="top", ha="left", zorder=3,
        )
        ty -= 0.92

    # --- Pane 3: Hex & ASCII Byte Dump (Y: 1.4 .. 14.1) ---
    ax.add_patch(Rectangle((1.2, 12.1), 97.6, 2.0, fc="#334155", ec="none", zorder=2))
    ax.text(
        2.2, 13.1,
        f"原始报文十六进制与 ASCII 字节视图 (tshark -x · Frame #{focus_frame_no})",
        fontsize=8.0, fontweight=FONT_W_BOLD, color="#F8FAFC", va="center", ha="left", zorder=3,
    )
    ax.add_patch(Rectangle((1.2, 1.4), 97.6, 10.7, fc="#0F172A", ec="#475569", lw=0.8, zorder=2))

    hex_lines = [ln.rstrip() for ln in hex_txt.splitlines() if ln.strip()][:11]
    hy = 11.55
    for ln in hex_lines:
        ax.text(
            2.2, hy, ln[:112],
            family="monospace",
            fontsize=7.2,
            color="#E2E8F0",
            va="top", ha="left", zorder=3,
        )
        hy -= 0.90

    fig.savefig(out_png, dpi=300, facecolor="#F1F5F9")
    plt.close(fig)
    return out_png


# ---------------------------------------------------------------------------
# Quantitative 4-Panel RTP/RTCP/SIP QoS Chart (300 DPI)
# ---------------------------------------------------------------------------

def render_qos_analysis_figure(all_analyses: Dict[str, Dict[str, Any]], out_png: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(16.0, 10.0), dpi=300, facecolor="#FFFFFF")
    fig.subplots_adjust(left=0.065, right=0.965, top=0.885, bottom=0.08, wspace=0.22, hspace=0.30)

    fig.text(
        0.065, 0.955,
        "基于真实 PCAPNG 抓包的 RTP / RTCP 媒体质量与 SIP 信令时延量化分析",
        fontsize=16.5, fontweight=FONT_W_BOLD, color=C_NAVY,
    )
    fig.text(
        0.065, 0.922,
        "Quantitative Analysis from Real Captured Packets: Throughput Timeline, RFC 3550 Jitter, Payload Distribution & SIP Latency",
        fontsize=9.5, color=C_MUTED,
    )

    # Pick richest media capture (Scenario 3 preferred, fallback Scenario 2)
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

    # Panel 1 (Top-Left): Audio vs Video Bitrate Timeline (0.5s bins)
    ax1 = axes[0, 0]
    ax1.set_facecolor("#F8FAFC")
    ax1.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1")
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
        ax1.plot(xs, v_kbps, color=C_BLUE, lw=2.0, label="视频 RTP 码率 (H.264)")
        ax1.fill_between(xs, v_kbps, color=C_BLUE, alpha=0.14)
        ax1.plot(xs, a_kbps, color=C_GREEN, lw=2.0, label="音频 RTP 码率 (Speex / PCMU)")
        ax1.fill_between(xs, a_kbps, color=C_GREEN, alpha=0.16)

        # Annotate Hold re-INVITE & IVR 12345 windows if present in Scenario 3
        hold_frames = media_src.get("milestones", {}).get("hold_reinvite", [])
        if hold_frames:
            hold_t = next((p["time"] - t0 for p in packets if p["no"] == hold_frames[0]), None)
            if hold_t is not None and 0 < hold_t < t_max:
                ax1.axvspan(hold_t, min(t_max, hold_t + 2.2), color=C_AMBER, alpha=0.16, label="Hold 保持 (re-INVITE)")
        ivr_frames = media_src.get("milestones", {}).get("ivr_12345", [])
        if ivr_frames:
            ivr_t = next((p["time"] - t0 for p in packets if p["no"] == ivr_frames[0]), None)
            if ivr_t is not None and 0 < ivr_t < t_max:
                ax1.axvspan(ivr_t, t_max, color=C_CYAN, alpha=0.12, label="IVR 12345 PCMU 测试")

        ax1.legend(loc="upper right", fontsize=7.6, framealpha=0.92, ncol=2)
    else:
        ax1.text(0.5, 0.5, "无 RTP 抓包数据", transform=ax1.transAxes, ha="center", va="center", color=C_MUTED)
    ax1.set_title("1. 音视频 RTP 实时吞吐码率时间序列 (0.5s 采样窗口)", fontsize=10.5, fontweight=FONT_W_BOLD, color=C_NAVY, pad=8)
    ax1.set_xlabel("通话经过时间 (s)", fontsize=8.8, color=C_SLATE)
    ax1.set_ylabel("码率 (kbps)", fontsize=8.8, color=C_SLATE)

    # Panel 2 (Top-Right): RFC 3550 Inter-Arrival Jitter Time Series (true codec clock!)
    ax2 = axes[0, 1]
    ax2.set_facecolor("#F8FAFC")
    ax2.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1")
    plotted_j = False
    for label, plist, clk, col in [
        ("音频流 Jitter (ms)", audio_rtp, 16000.0, C_GREEN),
        ("视频流 Jitter (ms)", video_rtp, 90000.0, C_CYAN),
    ]:
        if len(plist) >= 3:
            by_ssrc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            for p in plist:
                by_ssrc[p["rtp_ssrc"] or str(p["src_port"])].append(p)
            dom = max(by_ssrc.values(), key=len)
            ts, js = compute_rfc3550_jitter(dom, clk, pt_clock)
            if ts:
                t_start = dom[0]["time"]
                ax2.plot([t - t_start for t in ts], js, color=col, lw=1.8, label=f"{label} (均值 {sum(js)/len(js):.2f}ms)")
                plotted_j = True
    if plotted_j:
        ax2.legend(loc="upper right", fontsize=8.2, framealpha=0.92)
    else:
        ax2.text(0.5, 0.5, "无抖动统计样本", transform=ax2.transAxes, ha="center", va="center", color=C_MUTED)
    ax2.set_title("2. RFC 3550 到达间隔抖动 (Inter-Arrival Jitter) 曲线", fontsize=10.5, fontweight=FONT_W_BOLD, color=C_NAVY, pad=8)
    ax2.set_xlabel("媒体流时间 (s)", fontsize=8.8, color=C_SLATE)
    ax2.set_ylabel("抖动 Jitter (ms)", fontsize=8.8, color=C_SLATE)

    # Panel 3 (Bottom-Left): Protocol & Media Packet Breakdown across all 4 PCAPs
    ax3 = axes[1, 0]
    ax3.set_facecolor("#F8FAFC")
    ax3.grid(True, axis="y", linestyle="--", alpha=0.45, color="#CBD5E1")
    cat_labels = ["SIP/SDP 信令", "音频 RTP", "视频 RTP", "DTMF/RTCP", "STUN/TURN"]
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
    bar_cols = [C_BLUE, C_GREEN, C_VIOLET, C_CYAN, C_AMBER]
    bars = ax3.bar(cat_labels, counts, color=bar_cols, width=0.56, edgecolor="#FFFFFF", linewidth=1.0, zorder=3)
    for b, cnt in zip(bars, counts):
        ax3.text(
            b.get_x() + b.get_width() / 2.0,
            b.get_height() + max(counts + [1]) * 0.02,
            str(cnt),
            ha="center", va="bottom", fontsize=8.8, fontweight=FONT_W_BOLD, color=C_NAVY,
        )
    ax3.set_ylim(0, max(counts + [10]) * 1.18)
    ax3.set_title("3. 四组实验抓包各协议报文数量统计 (总计)", fontsize=10.5, fontweight=FONT_W_BOLD, color=C_NAVY, pad=8)
    ax3.set_ylabel("抓包帧数 (Packets)", fontsize=8.8, color=C_SLATE)
    ax3.tick_params(axis="x", labelsize=8.3)

    # Panel 4 (Bottom-Right): SIP Transaction Response Latencies (ms)
    ax4 = axes[1, 1]
    ax4.set_facecolor("#F8FAFC")
    ax4.grid(True, axis="x", linestyle="--", alpha=0.45, color="#CBD5E1")
    merged_lat: Dict[str, List[float]] = defaultdict(list)
    for a in all_analyses.values():
        if not a.get("exists"):
            continue
        for k, vals in a.get("sip_latencies_ms", {}).items():
            merged_lat[k].extend(vals)

    preferred_order = [
        "REGISTER->401",
        "REGISTER->200",
        "OPTIONS->200",
        "INVITE->100",
        "INVITE->180",
        "INVITE->200",
        "MESSAGE->200",
        "BYE->200",
    ]
    lat_keys = [k for k in preferred_order if k in merged_lat]
    for k in sorted(merged_lat):
        if k not in lat_keys and len(lat_keys) < 8:
            lat_keys.append(k)

    if lat_keys:
        means = [round(sum(merged_lat[k]) / len(merged_lat[k]), 2) for k in lat_keys]
        y_pos = list(range(len(lat_keys)))
        hbars = ax4.barh(y_pos, means, color=C_BLUE, height=0.58, alpha=0.88, zorder=3)
        ax4.set_yticks(y_pos)
        ax4.set_yticklabels(lat_keys, fontsize=8.4, color=C_NAVY)
        ax4.invert_yaxis()
        max_m = max(means + [1.0])
        ax4.set_xlim(0, max_m * 1.24)
        for b, mval in zip(hbars, means):
            ax4.text(
                mval + max_m * 0.02,
                b.get_y() + b.get_height() / 2.0,
                f"{mval:.2f} ms",
                va="center", ha="left", fontsize=8.2, fontweight=FONT_W_BOLD, color=C_NAVY,
            )
    else:
        ax4.text(0.5, 0.5, "无 SIP 事务时延样本", transform=ax4.transAxes, ha="center", va="center", color=C_MUTED)
    ax4.set_title("4. 实测 SIP 信令事务平均响应时延 (ms)", fontsize=10.5, fontweight=FONT_W_BOLD, color=C_NAVY, pad=8)
    ax4.set_xlabel("平均响应时间 (ms)", fontsize=8.8, color=C_SLATE)

    fig.savefig(out_png, dpi=300, facecolor="#FFFFFF")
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
            "场景 1：Digest MD5 注册鉴权与 OPTIONS 保活",
            "sip",
            ["401_digest_challenge", "register_with_auth", "REGISTER", "200"],
            ("SIP",),
        ),
        (
            "02_p2p_av_call",
            "02_p2p_av_call.pcapng",
            "wireshark_02_p2p_av.png",
            "场景 2：无代理 P2P 音视频直连呼叫与 RTP/RTCP",
            "sip || sdp || rtp || rtcp",
            ["INVITE", "200", "ACK"],
            ("SIP", "SDP", "RTCP"),
        ),
        (
            "03_proxy_av_hold_im_dtmf",
            "03_proxy_av_hold_im_dtmf.pcapng",
            "wireshark_03_proxy_hold_im.png",
            "场景 3：代理音视频呼叫、Hold re-INVITE、IM 与 IVR 12345",
            "sip || rtp || rtcp",
            ["hold_reinvite", "MESSAGE", "ivr_12345", "INVITE"],
            ("SIP", "SDP", "RTCP"),
        ),
        (
            "04_nat_stun_ice_turn",
            "04_nat_stun_ice_turn.pcapng",
            "wireshark_04_nat_stun_ice.png",
            "场景 4：ICE / STUN / TURN 内网穿透与 Via rport 抓包",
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
            # Curate high-signal milestone frame numbers for each scenario's packet list
            curated_nos: List[int] = []
            if key == "02_p2p_av_call":
                for mk in ("INVITE", "200", "ACK", "BYE"):
                    curated_nos.extend(ms.get(mk, [])[:2])
                h264 = [p["no"] for p in pkts if "H.264" in p["protocol"].upper()]
                if h264:
                    curated_nos.extend([h264[0], h264[len(h264) // 2]])
            elif key == "03_proxy_av_hold_im_dtmf":
                for mk in ("INVITE", "hold_reinvite", "MESSAGE", "BYE", "ivr_12345"):
                    curated_nos.extend(ms.get(mk, [])[:2])
                dtmf_nos = [p["no"] for p in pkts if "RTP EVENT" in p["protocol"].upper()]
                h264_nos = [p["no"] for p in pkts if "H.264" in p["protocol"].upper()]
                if dtmf_nos:
                    curated_nos.append(dtmf_nos[0])
                if h264_nos:
                    curated_nos.append(h264_nos[0])
            elif key == "04_nat_stun_ice_turn":
                for mk in ("STUN_TURN", "stun_xor_mapped", "401_digest_challenge", "turn_allocate", "sdp_ice_candidates", "INVITE", "BYE"):
                    curated_nos.extend(ms.get(mk, [])[:2])

            out_png = os.path.join(SCREENSHOTS_DIR, out_name)
            render_wireshark_plate(
                pcap_path, res, out_png, title, flt, focus_no, proto_pref,
                milestone_nos=curated_nos,
            )
            rendered_plates.append(out_png)
            print(
                f"  -> {res['total_packets']} pkts | assertions={res['assertions']} | "
                f"focus=#{focus_no} -> {out_png}"
            )
        else:
            print(f"  -> SKIPPED (file missing or empty: {pcap_path})")

    qos_png = os.path.join(DIAGRAMS_DIR, "07_pcap_rtp_qos_analysis.png")
    if any(a.get("exists") and a.get("total_packets", 0) > 0 for a in all_analyses.values()):
        render_qos_analysis_figure(all_analyses, qos_png)
        print(f"Rendered QoS analysis chart -> {qos_png}")

    # Strip private raw lists before writing JSON summary
    json_out: Dict[str, Any] = {
        "captures_dir": captures_dir,
        "rendered_plates": rendered_plates,
        "qos_chart": qos_png,
        "scenarios": {},
    }
    for key, val in all_analyses.items():
        json_out["scenarios"][key] = {
            k: v for k, v in val.items() if not k.startswith("_")
        }

    summary_path = os.path.join(captures_dir, "analysis_summary.json")
    os.makedirs(captures_dir, exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(json_out, f, indent=2, ensure_ascii=False)
    print(f"Saved JSON summary -> {summary_path}")
    return json_out


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Analyze BUPT-SipPhone PCAPNG captures and render 300 DPI Wireshark plates")
    p.add_argument("--captures-dir", default=CAPTURES_DIR, help="Directory containing the 4 .pcapng captures")
    args = p.parse_args(argv)
    analyze_all(args.captures_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
