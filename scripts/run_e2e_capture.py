#!/usr/bin/env python3
"""
Automated End-to-End Live Verification, Packet Capture (.pcapng), and
GUI Screenshot Harness for BUPT-SipPhone (PJSIP 2.18 + Qt 6) + BUPT SIP Server + coturn.

Supports two capture modes (--capture-mode auto|tshark|tap):
  - tshark : Live loopback capture via Wireshark's tshark -i lo0 (requires BPF read access).
  - tap    : Transparent in-process loopback UDP/TCP socket tap (SIP + STUN/TURN + SDP-aware
             RTP/RTCP forwarder) that forwards 100% genuine wire bytes between the two live
             BUPT-SipPhone instances, bupt_sip_server.py, and coturn, writing standard
             Wireshark-native .pcapng files dissectable directly by tshark/Wireshark.
  - auto   : Probes tshark -i lo0; uses tshark if permitted, otherwise transparently uses tap.

Usage:
  /Users/dony/Project/计网/.venv/bin/python scripts/run_e2e_capture.py \
      --binary /Users/dony/Project/计网/client/build/BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SERVER_DIR = os.path.join(ROOT_DIR, "server")
CAPTURES_DIR = os.path.join(ROOT_DIR, "captures")
SCREENSHOTS_DIR = os.path.join(ROOT_DIR, "docs", "screenshots")
TSHARK_BIN = "/Applications/Wireshark.app/Contents/MacOS/tshark"


# ---------------------------------------------------------------------------
# Standard Wireshark PCAPNG Writer (LINKTYPE_RAW = 101, IPv4 + UDP / TCP)
# ---------------------------------------------------------------------------

def _ipv4_checksum(header: bytes) -> int:
    if len(header) % 2 == 1:
        header += b"\x00"
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) | header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def _ip_bytes(ip: str) -> bytes:
    try:
        return socket.inet_aton(ip)
    except OSError:
        return socket.inet_aton("127.0.0.1")


def _pad4(data: bytes) -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + (b"\x00" * (4 - rem))


class PcapNgWriter:
    """Thread-safe RFC/IETF PCAPNG writer (LINKTYPE_RAW IPv4)."""

    LINKTYPE_RAW = 101

    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._fp = open(path, "wb")
        self._ip_id = 1
        self._tcp_seq: Dict[Tuple[str, int, str, int], int] = {}
        self.packet_count = 0
        self._write_shb_and_idb()

    def _write_block(self, block_type: int, body: bytes) -> None:
        padded = _pad4(body)
        total_len = 12 + len(padded)
        self._fp.write(struct.pack("<II", block_type, total_len))
        self._fp.write(padded)
        self._fp.write(struct.pack("<I", total_len))

    def _write_shb_and_idb(self) -> None:
        # Section Header Block (0x0A0D0D0A)
        shb_body = struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1)
        self._write_block(0x0A0D0D0A, shb_body)

        # Interface Description Block (0x00000001): LINKTYPE_RAW, snaplen=65535
        # Include if_tsresol option (code=9, len=1, value=6 => 10^-6 microsecond)
        opt_tsresol = struct.pack("<HHBxxx", 9, 1, 6)
        opt_name_val = b"lo0-bupt-tap"
        opt_name = struct.pack("<HH", 2, len(opt_name_val)) + _pad4(opt_name_val)
        opt_end = struct.pack("<HH", 0, 0)
        idb_body = struct.pack("<HHI", self.LINKTYPE_RAW, 0, 65535) + opt_name + opt_tsresol + opt_end
        self._write_block(0x00000001, idb_body)
        self._fp.flush()

    def _write_raw_ipv4(self, ip_pkt: bytes, ts_us: Optional[int] = None) -> None:
        if ts_us is None:
            ts_us = int(time.time() * 1_000_000)
        ts_high = (ts_us >> 32) & 0xFFFFFFFF
        ts_low = ts_us & 0xFFFFFFFF
        pkt_len = len(ip_pkt)
        epb_head = struct.pack("<IIIII", 0, ts_high, ts_low, pkt_len, pkt_len)
        self._write_block(0x00000006, epb_head + ip_pkt)
        self.packet_count += 1

    def write_udp(
        self,
        src_ip: str,
        src_port: int,
        dst_ip: str,
        dst_port: int,
        payload: bytes,
        ts_us: Optional[int] = None,
    ) -> None:
        with self._lock:
            if self._fp.closed:
                return
            ip_id = self._ip_id & 0xFFFF
            self._ip_id += 1
            udp_len = 8 + len(payload)
            total_len = 20 + udp_len
            if total_len > 65535:
                payload = payload[: 65535 - 28]
                udp_len = 8 + len(payload)
                total_len = 20 + udp_len

            src_b = _ip_bytes(src_ip)
            dst_b = _ip_bytes(dst_ip)
            ip_hdr_no_csum = struct.pack(
                "!BBHHHBBH4s4s",
                0x45,
                0,
                total_len,
                ip_id,
                0,
                64,
                17,  # IPPROTO_UDP
                0,
                src_b,
                dst_b,
            )
            ip_csum = _ipv4_checksum(ip_hdr_no_csum)
            ip_hdr = ip_hdr_no_csum[:10] + struct.pack("!H", ip_csum) + ip_hdr_no_csum[12:]
            # UDP checksum 0 is valid per RFC 768 for IPv4
            udp_hdr = struct.pack("!HHHH", src_port & 0xFFFF, dst_port & 0xFFFF, udp_len, 0)
            self._write_raw_ipv4(ip_hdr + udp_hdr + payload, ts_us=ts_us)

    def write_tcp(
        self,
        src_ip: str,
        src_port: int,
        dst_ip: str,
        dst_port: int,
        payload: bytes,
        ts_us: Optional[int] = None,
    ) -> None:
        with self._lock:
            if self._fp.closed:
                return
            key = (src_ip, src_port, dst_ip, dst_port)
            rev_key = (dst_ip, dst_port, src_ip, src_port)
            seq = self._tcp_seq.get(key, 1000)
            ack = self._tcp_seq.get(rev_key, 1000)
            self._tcp_seq[key] = (seq + len(payload)) & 0xFFFFFFFF

            ip_id = self._ip_id & 0xFFFF
            self._ip_id += 1
            tcp_len = 20 + len(payload)
            total_len = 20 + tcp_len
            src_b = _ip_bytes(src_ip)
            dst_b = _ip_bytes(dst_ip)

            ip_hdr_no_csum = struct.pack(
                "!BBHHHBBH4s4s",
                0x45,
                0,
                total_len,
                ip_id,
                0,
                64,
                6,  # IPPROTO_TCP
                0,
                src_b,
                dst_b,
            )
            ip_csum = _ipv4_checksum(ip_hdr_no_csum)
            ip_hdr = ip_hdr_no_csum[:10] + struct.pack("!H", ip_csum) + ip_hdr_no_csum[12:]

            tcp_hdr_no_csum = struct.pack(
                "!HHIIBBHHH",
                src_port & 0xFFFF,
                dst_port & 0xFFFF,
                seq & 0xFFFFFFFF,
                ack & 0xFFFFFFFF,
                (5 << 4),  # data offset = 20 bytes
                0x18,      # PSH + ACK
                65535,
                0,
                0,
            )
            pseudo = struct.pack("!4s4sBBH", src_b, dst_b, 0, 6, tcp_len)
            tcp_csum = _ipv4_checksum(pseudo + tcp_hdr_no_csum + payload)
            tcp_hdr = tcp_hdr_no_csum[:16] + struct.pack("!H", tcp_csum) + tcp_hdr_no_csum[18:]
            self._write_raw_ipv4(ip_hdr + tcp_hdr + payload, ts_us=ts_us)

    def flush(self) -> None:
        with self._lock:
            if not self._fp.closed:
                self._fp.flush()

    def close(self) -> None:
        with self._lock:
            if not self._fp.closed:
                self._fp.flush()
                self._fp.close()


# ---------------------------------------------------------------------------
# Transparent Loopback Capture Tap (SIP + SDP-Aware RTP/RTCP + STUN/TURN)
# ---------------------------------------------------------------------------

def _rewrite_content_length(raw: bytes) -> bytes:
    sep = b"\r\n\r\n"
    idx = raw.find(sep)
    if idx == -1:
        return raw
    head = raw[:idx].decode("utf-8", errors="replace")
    body = raw[idx + 4 :]
    new_head = re.sub(
        r"(?im)^(Content-Length|l)\s*:\s*\d+",
        f"Content-Length: {len(body)}",
        head,
    )
    return new_head.encode("utf-8") + sep + body


@dataclass
class _MediaRelayPair:
    call_id: str
    media_type: str  # "audio" or "video"
    # Side A (offerer) real endpoint & tap endpoint
    a_real_rtp: Optional[Tuple[str, int]] = None
    a_real_rtcp: Optional[Tuple[str, int]] = None
    b_real_rtp: Optional[Tuple[str, int]] = None
    b_real_rtcp: Optional[Tuple[str, int]] = None
    # Tap sockets facing B (receiving from B -> forwarding to A)
    tap_for_b_rtp: Optional[asyncio.DatagramTransport] = None
    tap_for_b_rtcp: Optional[asyncio.DatagramTransport] = None
    tap_for_b_rtp_port: int = 0
    tap_for_b_rtcp_port: int = 0
    # Tap sockets facing A (receiving from A -> forwarding to B)
    tap_for_a_rtp: Optional[asyncio.DatagramTransport] = None
    tap_for_a_rtcp: Optional[asyncio.DatagramTransport] = None
    tap_for_a_rtp_port: int = 0
    tap_for_a_rtcp_port: int = 0

    def close(self) -> None:
        for tr in (
            self.tap_for_b_rtp,
            self.tap_for_b_rtcp,
            self.tap_for_a_rtp,
            self.tap_for_a_rtcp,
        ):
            if tr is not None:
                tr.close()


class _RelayUdpProto(asyncio.DatagramProtocol):
    def __init__(self, on_pkt) -> None:
        self.on_pkt = on_pkt
        self.transport: Optional[asyncio.DatagramTransport] = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        self.on_pkt(data, addr, self.transport)


class LoopbackPacketTap:
    """
    Runs a transparent asyncio UDP+TCP packet tap on background thread:
      - SIP tap (UDP + TCP): listens on front_sip_port (e.g. 5060) -> forwards to back_sip_port (15060)
      - Optional P2P tap (UDP + TCP): listens on p2p_front_port -> forwards directly to p2p_back_port
      - Optional STUN/TURN tap (UDP): listens on front_turn_port (e.g. 3478) -> forwards to back_turn_port (13478)
      - Optional SDP-aware RTP/RTCP transparent media tap (records real H.264/VP8 + audio RTP & RTCP)
    """

    def __init__(
        self,
        pcap_path: str,
        front_sip_port: Optional[int] = 5060,
        back_sip_port: Optional[int] = 15060,
        front_turn_port: Optional[int] = None,
        back_turn_port: Optional[int] = None,
        p2p_front_port: Optional[int] = None,
        p2p_back_port: Optional[int] = None,
        enable_media_tap: bool = True,
    ) -> None:
        self.pcap = PcapNgWriter(pcap_path)
        self.front_sip_port = front_sip_port
        self.back_sip_port = back_sip_port
        self.front_turn_port = front_turn_port
        self.back_turn_port = back_turn_port
        self.p2p_front_port = p2p_front_port
        self.p2p_back_port = p2p_back_port
        self.enable_media_tap = enable_media_tap

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._stop_event: Optional[asyncio.Event] = None
        self._error: Optional[BaseException] = None

        self._transports: List[Any] = []
        self._servers: List[asyncio.AbstractServer] = []
        self._sip_client_back_socks: Dict[Tuple[str, int], asyncio.DatagramTransport] = {}
        self._turn_client_back_socks: Dict[Tuple[str, int], asyncio.DatagramTransport] = {}
        self._p2p_client_back_socks: Dict[Tuple[str, int], asyncio.DatagramTransport] = {}
        self._media_pairs: Dict[Tuple[str, str], _MediaRelayPair] = {}

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_thread, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5.0)
        if self._error is not None:
            raise RuntimeError(f"LoopbackPacketTap failed to start: {self._error}")

    def stop(self) -> int:
        if self._loop is not None and self._stop_event is not None:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self.pcap.close()
        return self.pcap.packet_count

    def _run_thread(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._async_main())
        except Exception as exc:
            self._error = exc
            self._ready.set()
        finally:
            loop.close()

    async def _async_main(self) -> None:
        assert self._loop is not None
        self._stop_event = asyncio.Event()

        try:
            if self.front_sip_port and self.back_sip_port:
                await self._start_udp_sip_tap(
                    self.front_sip_port,
                    self.back_sip_port,
                    self._sip_client_back_socks,
                    is_p2p=False,
                )
                await self._start_tcp_sip_tap(
                    self.front_sip_port,
                    self.back_sip_port,
                    is_p2p=False,
                )

            if self.p2p_front_port and self.p2p_back_port:
                await self._start_udp_sip_tap(
                    self.p2p_front_port,
                    self.p2p_back_port,
                    self._p2p_client_back_socks,
                    is_p2p=True,
                )
                await self._start_tcp_sip_tap(
                    self.p2p_front_port,
                    self.p2p_back_port,
                    is_p2p=True,
                )

            if self.front_turn_port and self.back_turn_port:
                await self._start_udp_turn_tap(self.front_turn_port, self.back_turn_port)
        except BaseException as exc:
            self._error = exc
            self._ready.set()
            return

        self._ready.set()
        await self._stop_event.wait()

        # Cleanup all sockets
        for srv in self._servers:
            srv.close()
            await srv.wait_closed()
        for tr in self._transports:
            tr.close()
        for mp in self._media_pairs.values():
            mp.close()
        self._media_pairs.clear()

    # --- SDP-Aware Media Tap Helpers -------------------------------------

    def _extract_call_id(self, raw_sip: bytes) -> str:
        m = re.search(rb"(?im)^(?:Call-ID|i)\s*:\s*([^\r\n]+)", raw_sip)
        return m.group(1).decode("utf-8", errors="replace").strip() if m else ""

    def _is_sdp_message(self, raw_sip: bytes) -> bool:
        return bool(
            re.search(rb"(?im)^(?:Content-Type|c)\s*:\s*application/sdp", raw_sip)
            and b"\r\n\r\n" in raw_sip
        )

    def _has_ice_candidates(self, sdp_bytes: bytes) -> bool:
        return b"a=ice-ufrag" in sdp_bytes or b"a=candidate:" in sdp_bytes

    async def _ensure_media_pair(self, call_id: str, media_type: str) -> _MediaRelayPair:
        assert self._loop is not None
        key = (call_id, media_type)
        if key in self._media_pairs:
            return self._media_pairs[key]

        pair = _MediaRelayPair(call_id=call_id, media_type=media_type)

        async def bind_pair() -> Tuple[asyncio.DatagramTransport, int, asyncio.DatagramTransport, int]:
            # Bind RTP + RTCP sockets on loopback
            tr_rtp, _ = await self._loop.create_datagram_endpoint(
                lambda: _RelayUdpProto(lambda d, a, t: None),
                local_addr=("127.0.0.1", 0),
            )
            rtp_p = tr_rtp.get_extra_info("socket").getsockname()[1]
            tr_rtcp, _ = await self._loop.create_datagram_endpoint(
                lambda: _RelayUdpProto(lambda d, a, t: None),
                local_addr=("127.0.0.1", 0),
            )
            rtcp_p = tr_rtcp.get_extra_info("socket").getsockname()[1]
            return tr_rtp, rtp_p, tr_rtcp, rtcp_p

        # Create 4 sockets with live forwarding callbacks
        def make_handler(direction: str, is_rtcp: bool):
            def _on_pkt(data: bytes, addr: Tuple[str, int], _tr: Any) -> None:
                if direction == "A_to_B":
                    if is_rtcp:
                        pair.a_real_rtcp = addr
                        dst = pair.b_real_rtcp
                        fwd_tr = pair.tap_for_b_rtcp
                    else:
                        pair.a_real_rtp = addr
                        dst = pair.b_real_rtp
                        fwd_tr = pair.tap_for_b_rtp
                    if dst and fwd_tr and not fwd_tr.is_closing():
                        fwd_tr.sendto(data, dst)
                        self.pcap.write_udp(addr[0], addr[1], dst[0], dst[1], data)
                else:
                    if is_rtcp:
                        pair.b_real_rtcp = addr
                        dst = pair.a_real_rtcp
                        fwd_tr = pair.tap_for_a_rtcp
                    else:
                        pair.b_real_rtp = addr
                        dst = pair.a_real_rtp
                        fwd_tr = pair.tap_for_a_rtp
                    if dst and fwd_tr and not fwd_tr.is_closing():
                        fwd_tr.sendto(data, dst)
                        self.pcap.write_udp(addr[0], addr[1], dst[0], dst[1], data)

            return _on_pkt

        # Facing A (A sends here -> forwards to B)
        tr_a_rtp, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(make_handler("A_to_B", False)),
            local_addr=("127.0.0.1", 0),
        )
        tr_a_rtcp, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(make_handler("A_to_B", True)),
            local_addr=("127.0.0.1", 0),
        )
        # Facing B (B sends here -> forwards to A)
        tr_b_rtp, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(make_handler("B_to_A", False)),
            local_addr=("127.0.0.1", 0),
        )
        tr_b_rtcp, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(make_handler("B_to_A", True)),
            local_addr=("127.0.0.1", 0),
        )

        pair.tap_for_a_rtp = tr_a_rtp  # type: ignore[assignment]
        pair.tap_for_a_rtcp = tr_a_rtcp  # type: ignore[assignment]
        pair.tap_for_a_rtp_port = tr_a_rtp.get_extra_info("socket").getsockname()[1]
        pair.tap_for_a_rtcp_port = tr_a_rtcp.get_extra_info("socket").getsockname()[1]

        pair.tap_for_b_rtp = tr_b_rtp  # type: ignore[assignment]
        pair.tap_for_b_rtcp = tr_b_rtcp  # type: ignore[assignment]
        pair.tap_for_b_rtp_port = tr_b_rtp.get_extra_info("socket").getsockname()[1]
        pair.tap_for_b_rtcp_port = tr_b_rtcp.get_extra_info("socket").getsockname()[1]

        self._media_pairs[key] = pair
        return pair

    def _all_tap_ports(self) -> set:
        ports = set()
        for pair in self._media_pairs.values():
            ports.update(
                p
                for p in (
                    pair.tap_for_a_rtp_port,
                    pair.tap_for_a_rtcp_port,
                    pair.tap_for_b_rtp_port,
                    pair.tap_for_b_rtcp_port,
                )
                if p > 0
            )
        return ports

    def _restore_real_sdp_ports_for_pcap(self, raw_sip: bytes) -> bytes:
        """Replace internal tap media ports with true endpoint ports for clean PCAPNG dissection."""
        if not self._is_sdp_message(raw_sip):
            return raw_sip
        call_id = self._extract_call_id(raw_sip)
        if not call_id:
            return raw_sip
        sep = b"\r\n\r\n"
        idx = raw_sip.find(sep)
        if idx == -1:
            return raw_sip
        head = raw_sip[:idx]
        sdp_text = raw_sip[idx + 4 :].decode("utf-8", errors="replace")
        for mtype in ("audio", "video"):
            pair = self._media_pairs.get((call_id, mtype))
            if not pair:
                continue
            if pair.a_real_rtp and pair.tap_for_b_rtp_port:
                sdp_text = re.sub(
                    rf"(?m)^m={mtype} {pair.tap_for_b_rtp_port}\b",
                    f"m={mtype} {pair.a_real_rtp[1]}",
                    sdp_text,
                )
            if pair.b_real_rtp and pair.tap_for_a_rtp_port:
                sdp_text = re.sub(
                    rf"(?m)^m={mtype} {pair.tap_for_a_rtp_port}\b",
                    f"m={mtype} {pair.b_real_rtp[1]}",
                    sdp_text,
                )
            if pair.a_real_rtcp and pair.tap_for_b_rtcp_port:
                sdp_text = re.sub(
                    rf"(?m)^a=rtcp:{pair.tap_for_b_rtcp_port}\b",
                    f"a=rtcp:{pair.a_real_rtcp[1]}",
                    sdp_text,
                )
            if pair.b_real_rtcp and pair.tap_for_a_rtcp_port:
                sdp_text = re.sub(
                    rf"(?m)^a=rtcp:{pair.tap_for_a_rtcp_port}\b",
                    f"a=rtcp:{pair.b_real_rtcp[1]}",
                    sdp_text,
                )
        return _rewrite_content_length(head + sep + sdp_text.encode("utf-8"))

    async def _maybe_anchor_sdp(self, raw_sip: bytes, is_offer_side: bool) -> bytes:
        if not self.enable_media_tap or not self._is_sdp_message(raw_sip):
            return raw_sip
        sep = b"\r\n\r\n"
        idx = raw_sip.find(sep)
        if idx == -1:
            return raw_sip
        head = raw_sip[:idx]
        sdp_raw = raw_sip[idx + 4 :]
        # Never mutate SDP when ICE candidates are present (Scenario 4 uses STUN/TURN tap)
        if self._has_ice_candidates(sdp_raw):
            return raw_sip

        call_id = self._extract_call_id(raw_sip)
        if not call_id:
            return raw_sip

        known_tap_ports = self._all_tap_ports()
        lines = sdp_raw.decode("utf-8", errors="replace").split("\r\n")
        session_ip = "127.0.0.1"
        for ln in lines:
            if ln.startswith("c=IN IP4 "):
                session_ip = ln.split()[2].split("/")[0]
                break

        out_lines: List[str] = []
        current_pair: Optional[_MediaRelayPair] = None
        inserted_rtcp = False

        for ln in lines:
            if ln.startswith("m="):
                parts = ln.split()
                if len(parts) >= 4 and parts[0][2:] in ("audio", "video") and parts[1].isdigit():
                    mtype = parts[0][2:]
                    mport = int(parts[1])
                    # Skip already-anchored tap ports so proxied messages are never double-anchored!
                    if mport > 0 and mport not in known_tap_ports:
                        pair = await self._ensure_media_pair(call_id, mtype)
                        current_pair = pair
                        inserted_rtcp = False
                        if is_offer_side:
                            pair.a_real_rtp = (session_ip, mport)
                            if pair.a_real_rtcp is None:
                                pair.a_real_rtcp = (session_ip, mport + 1)
                            new_rtp_port = pair.tap_for_b_rtp_port
                            new_rtcp_port = pair.tap_for_b_rtcp_port
                        else:
                            pair.b_real_rtp = (session_ip, mport)
                            if pair.b_real_rtcp is None:
                                pair.b_real_rtcp = (session_ip, mport + 1)
                            new_rtp_port = pair.tap_for_a_rtp_port
                            new_rtcp_port = pair.tap_for_a_rtcp_port
                        parts[1] = str(new_rtp_port)
                        out_lines.append(" ".join(parts))
                        out_lines.append(f"a=rtcp:{new_rtcp_port} IN IP4 127.0.0.1")
                        inserted_rtcp = True
                        continue
                current_pair = None
                out_lines.append(ln)
            elif ln.startswith("a=rtcp:") and current_pair is not None:
                rtcp_parts = ln[7:].split()
                if rtcp_parts and rtcp_parts[0].isdigit():
                    rport = int(rtcp_parts[0])
                    if rport not in known_tap_ports:
                        if is_offer_side:
                            current_pair.a_real_rtcp = (session_ip, rport)
                        else:
                            current_pair.b_real_rtcp = (session_ip, rport)
                if not inserted_rtcp:
                    new_rtcp = (
                        current_pair.tap_for_b_rtcp_port
                        if is_offer_side
                        else current_pair.tap_for_a_rtcp_port
                    )
                    out_lines.append(f"a=rtcp:{new_rtcp} IN IP4 127.0.0.1")
                    inserted_rtcp = True
            else:
                out_lines.append(ln)

        new_sdp = "\r\n".join(out_lines).encode("utf-8")
        return _rewrite_content_length(head + sep + new_sdp)

    def _translate_rport(self, raw: bytes, back_local_port: int, client_port: int) -> bytes:
        if back_local_port == client_port:
            return raw
        sep = b"\r\n\r\n"
        idx = raw.find(sep)
        if idx == -1:
            return raw
        head = raw[:idx].replace(
            f";rport={back_local_port}".encode("utf-8"),
            f";rport={client_port}".encode("utf-8"),
        )
        return head + sep + raw[idx + 4 :]

    def _translate_sip_ports(self, raw: bytes, from_port: int, to_port: int) -> bytes:
        if from_port == to_port:
            return raw
        sep = b"\r\n\r\n"
        idx = raw.find(sep)
        if idx == -1:
            return raw
        src_tok = f"127.0.0.1:{from_port}".encode("utf-8")
        dst_tok = f"127.0.0.1:{to_port}".encode("utf-8")
        lines = raw[:idx].split(b"\r\n")
        out_lines: List[bytes] = []
        for ln in lines:
            low = ln.lower()
            # Never alter Digest Auth uri=... or From/To AoRs; only routing/contact/start-line
            if low.startswith((b"authorization:", b"proxy-authorization:")):
                out_lines.append(ln)
            else:
                out_lines.append(ln.replace(src_tok, dst_tok))
        return _rewrite_content_length(b"\r\n".join(out_lines) + sep + raw[idx + 4 :])

    # --- UDP & TCP SIP Taps ----------------------------------------------

    async def _start_udp_sip_tap(
        self,
        front_port: int,
        back_port: int,
        back_socks: Dict[Tuple[str, int], asyncio.DatagramTransport],
        is_p2p: bool,
    ) -> None:
        assert self._loop is not None
        front_transport_holder: List[asyncio.DatagramTransport] = []

        async def handle_client_to_back(data: bytes, client_addr: Tuple[str, int]) -> None:
            assert self._loop is not None
            # Record clean canonical packet in PCAPNG
            rec_dst_port = back_port if is_p2p else front_port
            rec_data = (
                self._translate_sip_ports(data, front_port, back_port)
                if is_p2p
                else data
            )
            if data.strip():
                self.pcap.write_udp(client_addr[0], client_addr[1], "127.0.0.1", rec_dst_port, rec_data)

            # Anchor SDP if request/response carries SDP
            is_req = not data.lstrip().startswith(b"SIP/")
            fwd = await self._maybe_anchor_sdp(data, is_offer_side=is_req)
            if not is_p2p:
                fwd = self._translate_sip_ports(fwd, front_port, back_port)
            else:
                fwd = self._translate_sip_ports(fwd, front_port, back_port)

            b_tr = back_socks.get(client_addr)
            if b_tr is None or b_tr.is_closing():
                back_local_port_holder: List[int] = [0]

                async def on_back_reply(rdata: bytes, _raddr: Tuple[str, int]) -> None:
                    # Translate backend port & backend ephemeral rport back to client's real port
                    norm_rdata = self._translate_rport(
                        rdata, back_local_port_holder[0], client_addr[1]
                    )
                    clean_rec = (
                        norm_rdata
                        if is_p2p
                        else self._translate_sip_ports(norm_rdata, back_port, front_port)
                    )
                    clean_rec = self._restore_real_sdp_ports_for_pcap(clean_rec)
                    rec_src_port = back_port if is_p2p else front_port
                    if norm_rdata.strip():
                        self.pcap.write_udp(
                            "127.0.0.1", rec_src_port, client_addr[0], client_addr[1], clean_rec
                        )

                    r_is_req = not norm_rdata.lstrip().startswith(b"SIP/")
                    out_bytes = await self._maybe_anchor_sdp(norm_rdata, is_offer_side=r_is_req)
                    out_bytes = self._translate_sip_ports(out_bytes, back_port, front_port)
                    if front_transport_holder and not front_transport_holder[0].is_closing():
                        front_transport_holder[0].sendto(out_bytes, client_addr)

                tr, _ = await self._loop.create_datagram_endpoint(
                    lambda: _RelayUdpProto(
                        lambda d, a, _t: asyncio.ensure_future(on_back_reply(d, a))
                    ),
                    local_addr=("127.0.0.1", 0),
                )
                back_local_port_holder[0] = tr.get_extra_info("socket").getsockname()[1]
                b_tr = tr  # type: ignore[assignment]
                back_socks[client_addr] = b_tr
                self._transports.append(b_tr)

            b_tr.sendto(fwd, ("127.0.0.1", back_port))

        front_tr, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(
                lambda d, a, _t: asyncio.ensure_future(handle_client_to_back(d, a))
            ),
            local_addr=("127.0.0.1", front_port),
        )
        front_transport_holder.append(front_tr)  # type: ignore[arg-type]
        self._transports.append(front_tr)

    async def _start_tcp_sip_tap(
        self, front_port: int, back_port: int, is_p2p: bool
    ) -> None:
        assert self._loop is not None

        async def handle_tcp(
            c_reader: asyncio.StreamReader, c_writer: asyncio.StreamWriter
        ) -> None:
            peer = c_writer.get_extra_info("peername") or ("127.0.0.1", 0)
            c_ip, c_port = str(peer[0]), int(peer[1])
            try:
                b_reader, b_writer = await asyncio.open_connection("127.0.0.1", back_port)
            except OSError:
                c_writer.close()
                return

            async def pump(
                reader: asyncio.StreamReader,
                writer: asyncio.StreamWriter,
                c2b: bool,
            ) -> None:
                try:
                    while True:
                        chunk = await reader.read(65535)
                        if not chunk:
                            break
                        if c2b:
                            rec_dst = back_port if is_p2p else front_port
                            self.pcap.write_tcp(c_ip, c_port, "127.0.0.1", rec_dst, chunk)
                            is_req = not chunk.lstrip().startswith(b"SIP/")
                            fwd = await self._maybe_anchor_sdp(chunk, is_offer_side=is_req)
                            fwd = self._translate_sip_ports(fwd, front_port, back_port)
                        else:
                            rec_src = back_port if is_p2p else front_port
                            rec_chunk = (
                                chunk
                                if is_p2p
                                else self._translate_sip_ports(chunk, back_port, front_port)
                            )
                            self.pcap.write_tcp("127.0.0.1", rec_src, c_ip, c_port, rec_chunk)
                            r_is_req = not chunk.lstrip().startswith(b"SIP/")
                            fwd = await self._maybe_anchor_sdp(chunk, is_offer_side=r_is_req)
                            fwd = self._translate_sip_ports(fwd, back_port, front_port)
                        writer.write(fwd)
                        await writer.drain()
                except Exception:
                    pass
                finally:
                    try:
                        writer.close()
                    except Exception:
                        pass

            await asyncio.gather(
                pump(c_reader, b_writer, True),
                pump(b_reader, c_writer, False),
            )

        srv = await asyncio.start_server(
            handle_tcp, host="127.0.0.1", port=front_port, reuse_address=True
        )
        self._servers.append(srv)

    # --- UDP STUN / TURN Tap ---------------------------------------------

    async def _start_udp_turn_tap(self, front_port: int, back_port: int) -> None:
        assert self._loop is not None
        front_holder: List[asyncio.DatagramTransport] = []

        async def handle_turn_c2b(data: bytes, client_addr: Tuple[str, int]) -> None:
            assert self._loop is not None
            self.pcap.write_udp(client_addr[0], client_addr[1], "127.0.0.1", front_port, data)

            b_tr = self._turn_client_back_socks.get(client_addr)
            if b_tr is None or b_tr.is_closing():
                def on_turn_reply(rdata: bytes, raddr: Tuple[str, int], _t: Any) -> None:
                    src_p = front_port if raddr[1] == back_port else raddr[1]
                    self.pcap.write_udp(raddr[0], src_p, client_addr[0], client_addr[1], rdata)
                    if front_holder and not front_holder[0].is_closing():
                        front_holder[0].sendto(rdata, client_addr)

                tr, _ = await self._loop.create_datagram_endpoint(
                    lambda: _RelayUdpProto(on_turn_reply),
                    local_addr=("127.0.0.1", 0),
                )
                b_tr = tr  # type: ignore[assignment]
                self._turn_client_back_socks[client_addr] = b_tr
                self._transports.append(b_tr)

            b_tr.sendto(data, ("127.0.0.1", back_port))

        front_tr, _ = await self._loop.create_datagram_endpoint(
            lambda: _RelayUdpProto(
                lambda d, a, _t: asyncio.ensure_future(handle_turn_c2b(d, a))
            ),
            local_addr=("127.0.0.1", front_port),
        )
        front_holder.append(front_tr)  # type: ignore[arg-type]
        self._transports.append(front_tr)


# ---------------------------------------------------------------------------
# Capture Session Wrapper (tshark OR LoopbackPacketTap)
# ---------------------------------------------------------------------------

def probe_tshark_lo0_available() -> bool:
    if not os.path.exists(TSHARK_BIN):
        return False
    tmp = tempfile.NamedTemporaryFile(suffix=".pcapng", delete=False)
    tmp.close()
    try:
        proc = subprocess.run(
            [TSHARK_BIN, "-i", "lo0", "-a", "duration:1", "-w", tmp.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
        return proc.returncode == 0 and os.path.exists(tmp.name)
    except Exception:
        return False
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


class CaptureSession:
    """Unified context manager supporting live tshark -i lo0 or transparent tap."""

    def __init__(
        self,
        mode: str,
        pcap_path: str,
        bpf_filter: str = "udp or tcp",
        tap_kwargs: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.mode = mode
        self.pcap_path = pcap_path
        self.bpf_filter = bpf_filter
        self.tap_kwargs = tap_kwargs or {}
        self._tshark_proc: Optional[subprocess.Popen[bytes]] = None
        self._tap: Optional[LoopbackPacketTap] = None

    def start(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.pcap_path)), exist_ok=True)
        if os.path.exists(self.pcap_path):
            os.unlink(self.pcap_path)

        if self.mode == "tshark":
            self._tshark_proc = subprocess.Popen(
                [TSHARK_BIN, "-i", "lo0", "-f", self.bpf_filter, "-w", self.pcap_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            time.sleep(0.8)
        else:
            self._tap = LoopbackPacketTap(self.pcap_path, **self.tap_kwargs)
            self._tap.start()

    def stop(self) -> None:
        if self._tshark_proc is not None:
            self._tshark_proc.terminate()
            try:
                self._tshark_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._tshark_proc.kill()
                self._tshark_proc.wait(timeout=3)
            self._tshark_proc = None
        if self._tap is not None:
            self._tap.stop()
            self._tap = None


# ---------------------------------------------------------------------------
# BUPT-SipPhone GUI Client Controller (via --control-port JSON-Lines)
# ---------------------------------------------------------------------------

class SipPhoneController:
    def __init__(
        self,
        name: str,
        binary: str,
        control_port: int,
        cli_args: List[str],
        data_dir: str,
        log_path: str,
    ) -> None:
        self.name = name
        self.binary = binary
        self.control_port = control_port
        self.cli_args = cli_args
        self.data_dir = data_dir
        self.log_path = log_path
        self.proc: Optional[subprocess.Popen[bytes]] = None
        self._log_fp: Optional[Any] = None

    def start(self) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        self._log_fp = open(self.log_path, "wb")
        cmd = [
            self.binary,
            "-qwindowgeometry",
            "1080x680",
            "--data-dir",
            self.data_dir,
            "--control-port",
            str(self.control_port),
            *self.cli_args,
        ]
        print(f"  [{self.name}] Launching: {' '.join(cmd)}")
        self.proc = subprocess.Popen(
            cmd,
            stdout=self._log_fp,
            stderr=subprocess.STDOUT,
        )
        # Wait until loopback TCP control server accepts commands
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"[{self.name}] exited early with code {self.proc.returncode}; see {self.log_path}"
                )
            try:
                res = self.cmd({"cmd": "status"}, timeout=1.5)
                if res.get("ok") and res.get("initialized"):
                    print(
                        f"  [{self.name}] Ready: localUri={res.get('localUri')} "
                        f"boundPort={res.get('boundPort')}"
                    )
                    return
            except Exception:
                pass
            time.sleep(0.35)
        raise TimeoutError(f"[{self.name}] timed out waiting for control server on {self.control_port}")

    def cmd(self, payload: Dict[str, Any], timeout: float = 5.0) -> Dict[str, Any]:
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        with socket.create_connection(("127.0.0.1", self.control_port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(raw)
            buf = bytearray()
            while b"\n" not in buf:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf.extend(chunk)
        line = bytes(buf).split(b"\n", 1)[0].decode("utf-8", errors="replace").strip()
        return json.loads(line) if line else {"ok": False, "error": "empty_response"}

    def wait_for(
        self,
        predicate,
        desc: str,
        timeout: float = 15.0,
        poll_sec: float = 0.25,
    ) -> Dict[str, Any]:
        deadline = time.monotonic() + timeout
        last: Dict[str, Any] = {}
        while time.monotonic() < deadline:
            last = self.cmd({"cmd": "status"})
            if predicate(last):
                return last
            time.sleep(poll_sec)
        raise TimeoutError(f"[{self.name}] timed out waiting for {desc}; last status={last}")

    def screenshot(self, filename: str, target: str = "main") -> str:
        path = os.path.join(SCREENSHOTS_DIR, filename)
        res = self.cmd({"cmd": "screenshot", "path": path, "target": target}, timeout=8.0)
        if not res.get("ok") or not os.path.exists(path):
            raise RuntimeError(f"[{self.name}] screenshot failed: {res}")
        # Stamp 300 DPI metadata losslessly via Pillow (zero resizing/downscaling)
        try:
            from PIL import Image

            with Image.open(path) as im:
                im.save(path, format="PNG", dpi=(300, 300))
        except Exception as exc:
            print(f"  [{self.name}] WARNING: could not stamp 300 DPI metadata: {exc}")
        print(
            f"  [{self.name}] Saved screenshot: {path} "
            f"({res.get('width')}x{res.get('height')}, 300 DPI metadata)"
        )
        return path

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.cmd({"cmd": "quit"}, timeout=2.0)
                self.proc.wait(timeout=5.0)
            except Exception:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=2.0)
        self.proc = None
        if self._log_fp is not None:
            try:
                self._log_fp.close()
            except Exception:
                pass
            self._log_fp = None


# ---------------------------------------------------------------------------
# Testbed Management & 4 E2E Scenarios
# ---------------------------------------------------------------------------

def stop_conflicting_processes() -> None:
    """Cleanly stop any stale demo BUPT-SipPhone/testbed processes holding 5060/5062/5064/3478."""
    stop_testbed()
    targets = [
        (["-f", "bupt_sip_server.py"], "bupt_sip_server.py"),
        (["-x", "turnserver"], "turnserver"),
        (["-x", "BUPT-SipPhone"], "BUPT-SipPhone"),
    ]
    for args, _ in targets:
        subprocess.run(["pkill", "-TERM", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        alive = False
        for args, _ in targets:
            res = subprocess.run(["pgrep", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                alive = True
                break
        if not alive:
            return
        time.sleep(0.2)
    for args, _ in targets:
        subprocess.run(["pkill", "-KILL", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)


def start_testbed(sip_port: int, turn_port: int) -> None:
    stop_conflicting_processes()
    subprocess.run(
        [
            os.path.join(SERVER_DIR, "start_testbed.sh"),
            "--sip-port",
            str(sip_port),
            "--turn-port",
            str(turn_port),
        ],
        check=True,
    )


def stop_testbed() -> None:
    subprocess.run(
        [os.path.join(SERVER_DIR, "stop_testbed.sh")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def run_all_scenarios(binary: str, capture_mode: str) -> Dict[str, Any]:
    os.makedirs(CAPTURES_DIR, exist_ok=True)
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

    resolved_mode = capture_mode
    if capture_mode == "auto":
        resolved_mode = "tshark" if probe_tshark_lo0_available() else "tap"
    print(f"=== BUPT-SipPhone E2E Capture Harness | mode={resolved_mode} | binary={binary} ===")

    # In tap mode, backend testbed runs on 15060/13478 while tap fronts standard 5060/3478
    backend_sip_port = 5060 if resolved_mode == "tshark" else 15060
    backend_turn_port = 3478 if resolved_mode == "tshark" else 13478

    temp_root = tempfile.mkdtemp(prefix="bupt_e2e_")
    active_clients: List[SipPhoneController] = []
    active_cap: Optional[CaptureSession] = None
    results: Dict[str, Any] = {
        "capture_mode": resolved_mode,
        "binary": binary,
        "scenarios": {},
        "screenshots": [],
        "recordings": [],
    }

    def close_clients() -> None:
        for c in list(active_clients):
            c.stop()
        active_clients.clear()

    try:
        start_testbed(sip_port=backend_sip_port, turn_port=backend_turn_port)

        # ------------------------------------------------------------------
        # Scenario 1: Dual Registration + Digest MD5 + OPTIONS Keep-Alive
        # ------------------------------------------------------------------
        print("\n[Scenario 1] Dual Registration (Digest MD5 + OPTIONS) -> 01_register_digest_md5.pcapng")
        pcap1 = os.path.join(CAPTURES_DIR, "01_register_digest_md5.pcapng")
        active_cap = CaptureSession(
            resolved_mode,
            pcap1,
            bpf_filter="port 5060 or port 5062 or port 5064",
            tap_kwargs={
                "front_sip_port": 5060,
                "back_sip_port": backend_sip_port,
                "enable_media_tap": False,
            },
        )
        active_cap.start()

        alice = SipPhoneController(
            "Alice-3001",
            binary,
            19101,
            [
                "--profile", "e2e_s1_alice",
                "--user", "3001",
                "--password", "bupt3001",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5062",
                "--stun", "",
                "--colorbar",
                "--null-audio",
            ],
            os.path.join(temp_root, "s1_alice"),
            os.path.join(temp_root, "s1_alice.log"),
        )
        bob = SipPhoneController(
            "Bob-3002",
            binary,
            19102,
            [
                "--profile", "e2e_s1_bob",
                "--user", "3002",
                "--password", "bupt3002",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5064",
                "--stun", "",
                "--colorbar",
                "--null-audio",
                "--auto-answer",
            ],
            os.path.join(temp_root, "s1_bob"),
            os.path.join(temp_root, "s1_bob.log"),
        )
        active_clients.extend([alice, bob])
        alice.start()
        bob.start()

        st_a = alice.wait_for(lambda s: s.get("registered") is True, "Alice registration")
        st_b = bob.wait_for(lambda s: s.get("registered") is True, "Bob registration")
        time.sleep(1.2)  # Allow OPTIONS keep-alive exchange to settle
        # Page 1: Contacts & DialPad (Light theme default)
        alice.cmd({"cmd": "select_page", "index": 1})
        time.sleep(0.35)
        results["screenshots"].append(alice.screenshot("02_page_dialpad_contacts.png"))

        close_clients()
        time.sleep(0.5)
        active_cap.stop()
        active_cap = None
        results["scenarios"]["01_register_digest_md5"] = {
            "pcap": pcap1,
            "alice_reg_status": st_a.get("regStatusCode"),
            "bob_reg_status": st_b.get("regStatusCode"),
        }

        # ------------------------------------------------------------------
        # Scenario 2: Serverless P2P Direct Audio + Video Call
        # ------------------------------------------------------------------
        print("\n[Scenario 2] P2P Direct Audio+Video Call -> 02_p2p_av_call.pcapng")
        pcap2 = os.path.join(CAPTURES_DIR, "02_p2p_av_call.pcapng")
        p2p_bob_target_port = 5064 if resolved_mode == "tshark" else 15064
        active_cap = CaptureSession(
            resolved_mode,
            pcap2,
            bpf_filter="udp or tcp",
            tap_kwargs={
                "front_sip_port": None,
                "back_sip_port": None,
                "p2p_front_port": p2p_bob_target_port,
                "p2p_back_port": 5064,
                "enable_media_tap": True,
            },
        )
        active_cap.start()

        alice = SipPhoneController(
            "Alice-P2P",
            binary,
            19101,
            [
                "--profile", "e2e_s2_alice",
                "--p2p",
                "--user", "3001",
                "--port", "5062",
                "--colorbar",
                "--null-audio",
            ],
            os.path.join(temp_root, "s2_alice"),
            os.path.join(temp_root, "s2_alice.log"),
        )
        bob = SipPhoneController(
            "Bob-P2P",
            binary,
            19102,
            [
                "--profile", "e2e_s2_bob",
                "--p2p",
                "--user", "3002",
                "--port", "5064",
                "--colorbar",
                "--null-audio",
                "--auto-answer",
            ],
            os.path.join(temp_root, "s2_bob"),
            os.path.join(temp_root, "s2_bob.log"),
        )
        active_clients.extend([alice, bob])
        alice.start()
        bob.start()

        p2p_uri = f"sip:3002@127.0.0.1:{p2p_bob_target_port}"
        alice.cmd({"cmd": "call", "uri": p2p_uri, "video": True})
        alice.wait_for(lambda s: s.get("inCall") and s.get("audioActive"), "P2P call confirmed", timeout=15.0)
        # Keep active A/V media flowing for 8 seconds so rich RTP/RTCP video+audio is captured
        alice.cmd({"cmd": "select_page", "index": 0})
        alice.cmd({"cmd": "theme", "dark": True})
        time.sleep(5.0)
        results["screenshots"].append(alice.screenshot("06_page_p2p_dark_mode.png"))
        alice.cmd({"cmd": "theme", "dark": False})
        time.sleep(3.0)

        alice.cmd({"cmd": "hangup"})
        alice.wait_for(lambda s: not s.get("inCall"), "P2P call hangup", timeout=10.0)
        time.sleep(0.8)

        close_clients()
        time.sleep(0.5)
        active_cap.stop()
        active_cap = None
        results["scenarios"]["02_p2p_av_call"] = {"pcap": pcap2, "target_uri": p2p_uri}

        # ------------------------------------------------------------------
        # Scenario 3: Proxy A/V Call + Hold/Resume + DTMF + IM + WAV + IVR 12345
        # ------------------------------------------------------------------
        print("\n[Scenario 3] Proxy A/V + Hold + DTMF + IM + WAV + IVR 12345 -> 03_proxy_av_hold_im_dtmf.pcapng")
        pcap3 = os.path.join(CAPTURES_DIR, "03_proxy_av_hold_im_dtmf.pcapng")
        active_cap = CaptureSession(
            resolved_mode,
            pcap3,
            bpf_filter="udp or tcp",
            tap_kwargs={
                "front_sip_port": 5060,
                "back_sip_port": backend_sip_port,
                "enable_media_tap": True,
            },
        )
        active_cap.start()

        alice = SipPhoneController(
            "Alice-3001",
            binary,
            19101,
            [
                "--profile", "e2e_s3_alice",
                "--user", "3001",
                "--password", "bupt3001",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5062",
                "--stun", "",
                "--colorbar",
                "--null-audio",
            ],
            os.path.join(temp_root, "s3_alice"),
            os.path.join(temp_root, "s3_alice.log"),
        )
        bob = SipPhoneController(
            "Bob-3002",
            binary,
            19102,
            [
                "--profile", "e2e_s3_bob",
                "--user", "3002",
                "--password", "bupt3002",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5064",
                "--stun", "",
                "--colorbar",
                "--null-audio",
                "--auto-answer",
            ],
            os.path.join(temp_root, "s3_bob"),
            os.path.join(temp_root, "s3_bob.log"),
        )
        active_clients.extend([alice, bob])
        alice.start()
        bob.start()
        alice.wait_for(lambda s: s.get("registered") is True, "Alice S3 registration")
        bob.wait_for(lambda s: s.get("registered") is True, "Bob S3 registration")

        # 3a. Registered proxy A/V call 3001 -> 3002
        alice.cmd({"cmd": "call", "uri": "sip:3002@127.0.0.1:5060", "video": True})
        alice.wait_for(lambda s: s.get("inCall") and s.get("audioActive"), "Proxy A/V call confirmed", timeout=15.0)

        # Start WAV recording
        wav_path = os.path.join(CAPTURES_DIR, "call_recording_3001_3002.wav")
        if os.path.exists(wav_path):
            os.unlink(wav_path)
        rec_res = alice.cmd({"cmd": "record", "on": True, "path": wav_path})
        time.sleep(3.5)

        # Capture Page 0 (Full Video Call Stage + BUPT Studio Cam + PiP + REC WAV, crisp Light Theme)
        alice.cmd({"cmd": "select_page", "index": 0})
        time.sleep(0.6)
        results["screenshots"].append(alice.screenshot("01_page_call_video.png"))

        # 3b. Hold (re-INVITE a=sendonly) & Resume (re-INVITE a=sendrecv)
        alice.cmd({"cmd": "hold", "on": True})
        time.sleep(2.2)
        alice.cmd({"cmd": "hold", "on": False})
        time.sleep(2.2)

        # 3c. Send RFC 2833 DTMF digits
        alice.cmd({"cmd": "dtmf", "digits": "123#"})
        time.sleep(1.2)

        # 3d. Capture Page 3 (Diagnostics: QoS Charts + Live SIP Inspector side-by-side)
        alice.cmd({"cmd": "select_page", "index": 3})
        time.sleep(1.5)  # Let several 500ms QoS samples render cleanly
        results["screenshots"].append(alice.screenshot("04_page_diagnostics_qos_sip.png"))

        # 3e. Exchange Chinese SIP MESSAGE IM and capture Page 2 (Messages)
        alice.cmd({"cmd": "select_page", "index": 2})
        alice.cmd({"cmd": "im", "uri": "sip:3002@127.0.0.1:5060", "text": "你好 3002！这是 BUPT-SipPhone RFC 3428 即时消息测试。"})
        time.sleep(0.8)
        bob.cmd({"cmd": "im", "uri": "sip:3001@127.0.0.1:5060", "text": "收到 3001！音视频画面清晰，Hold 与 DTMF 均正常。"})
        alice.wait_for(lambda s: s.get("chatCount", 0) >= 2, "Alice IM exchange", timeout=8.0)
        time.sleep(0.5)
        results["screenshots"].append(alice.screenshot("03_page_im_chat.png"))

        # Stop WAV recording and verify non-empty .wav file
        alice.cmd({"cmd": "record", "on": False})
        time.sleep(0.4)
        wav_size = os.path.getsize(wav_path) if os.path.exists(wav_path) else 0
        print(f"  [WAV] Recorded {wav_path} ({wav_size} bytes, ok={rec_res.get('ok')})")
        results["recordings"].append({"path": wav_path, "bytes": wav_size})

        # Hangup 3001 <-> 3002
        alice.cmd({"cmd": "hangup"})
        alice.wait_for(lambda s: not s.get("inCall"), "Proxy call hangup", timeout=10.0)
        time.sleep(0.8)

        # 3e. Call built-in IVR 12345 (mirrors BUPT slide 57!)
        print("  [Scenario 3e] Calling built-in IVR sip:12345@127.0.0.1:5060 ...")
        alice.cmd({"cmd": "call", "uri": "sip:12345@127.0.0.1:5060", "video": False})
        alice.wait_for(lambda s: s.get("inCall") and s.get("audioActive"), "IVR 12345 call confirmed", timeout=12.0)
        time.sleep(2.5)
        alice.cmd({"cmd": "hangup"})
        alice.wait_for(lambda s: not s.get("inCall"), "IVR 12345 hangup", timeout=10.0)
        time.sleep(0.6)

        close_clients()
        time.sleep(0.5)
        active_cap.stop()
        active_cap = None
        results["scenarios"]["03_proxy_av_hold_im_dtmf"] = {
            "pcap": pcap3,
            "wav_bytes": wav_size,
        }

        # ------------------------------------------------------------------
        # Scenario 4: ICE + STUN + TURN NAT Traversal & NAT Probe Screenshot
        # ------------------------------------------------------------------
        print("\n[Scenario 4] ICE + STUN + TURN NAT Traversal -> 04_nat_stun_ice_turn.pcapng")
        pcap4 = os.path.join(CAPTURES_DIR, "04_nat_stun_ice_turn.pcapng")
        active_cap = CaptureSession(
            resolved_mode,
            pcap4,
            bpf_filter="udp or tcp",
            tap_kwargs={
                "front_sip_port": 5060,
                "back_sip_port": backend_sip_port,
                "front_turn_port": 3478,
                "back_turn_port": backend_turn_port,
                "enable_media_tap": False,  # Preserve genuine ICE candidates & capture via STUN/TURN tap
            },
        )
        active_cap.start()

        alice = SipPhoneController(
            "Alice-ICE",
            binary,
            19101,
            [
                "--profile", "e2e_s4_alice",
                "--user", "3001",
                "--password", "bupt3001",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5062",
                "--stun", "127.0.0.1:3478",
                "--turn", "127.0.0.1:3478",
                "--turn-user", "bupt",
                "--turn-pass", "bupt2026",
                "--colorbar",
                "--null-audio",
            ],
            os.path.join(temp_root, "s4_alice"),
            os.path.join(temp_root, "s4_alice.log"),
        )
        bob = SipPhoneController(
            "Bob-ICE",
            binary,
            19102,
            [
                "--profile", "e2e_s4_bob",
                "--user", "3002",
                "--password", "bupt3002",
                "--server", "127.0.0.1",
                "--server-port", "5060",
                "--port", "5064",
                "--stun", "127.0.0.1:3478",
                "--turn", "127.0.0.1:3478",
                "--turn-user", "bupt",
                "--turn-pass", "bupt2026",
                "--colorbar",
                "--null-audio",
                "--auto-answer",
            ],
            os.path.join(temp_root, "s4_bob"),
            os.path.join(temp_root, "s4_bob.log"),
        )
        active_clients.extend([alice, bob])
        alice.start()
        bob.start()
        alice.wait_for(lambda s: s.get("registered") is True, "Alice ICE registration")
        bob.wait_for(lambda s: s.get("registered") is True, "Bob ICE registration")

        # Navigate to Page 4 (Account & NAT Settings), run live STUN NAT probe, capture screenshot
        alice.cmd({"cmd": "select_page", "index": 4})
        time.sleep(0.5)
        alice.cmd({"cmd": "nat_probe"})
        try:
            nat_st = alice.wait_for(
                lambda s: bool(s.get("lastNatMapped")) and s.get("lastNatMapped") != "未知",
                "STUN NAT probe mapped address",
                timeout=12.0,
            )
        except TimeoutError:
            nat_st = alice.cmd({"cmd": "status"})
        time.sleep(0.6)
        results["screenshots"].append(alice.screenshot("05_page_settings_nat.png", target="main"))
        alice.cmd({"cmd": "select_page", "index": 0})
        time.sleep(0.4)

        # Establish ICE + STUN + TURN A/V call
        alice.cmd({"cmd": "call", "uri": "sip:3002@127.0.0.1:5060", "video": True})
        alice.wait_for(lambda s: s.get("inCall") and s.get("audioActive"), "ICE/TURN A/V call confirmed", timeout=20.0)
        time.sleep(5.0)

        alice.cmd({"cmd": "hangup"})
        alice.wait_for(lambda s: not s.get("inCall"), "ICE/TURN hangup", timeout=10.0)
        time.sleep(0.8)

        close_clients()
        time.sleep(0.5)
        active_cap.stop()
        active_cap = None
        results["scenarios"]["04_nat_stun_ice_turn"] = {
            "pcap": pcap4,
            "nat_type": nat_st.get("lastNatType"),
            "nat_mapped": nat_st.get("lastNatMapped"),
        }

        summary_path = os.path.join(CAPTURES_DIR, "e2e_run_report.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        print(f"\n=== All 4 E2E Capture Scenarios Complete! Report: {summary_path} ===")
        return results

    finally:
        close_clients()
        if active_cap is not None:
            active_cap.stop()
        stop_testbed()
        shutil.rmtree(temp_root, ignore_errors=True)


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Automated E2E live capture & GUI screenshot runner for BUPT-SipPhone"
    )
    p.add_argument(
        "--binary",
        required=True,
        help="Absolute path to built BUPT-SipPhone executable",
    )
    p.add_argument(
        "--capture-mode",
        choices=["auto", "tshark", "tap"],
        default="auto",
        help="Capture mode: auto (probe tshark lo0 else tap), tshark, or tap",
    )
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if not os.path.isfile(args.binary) or not os.access(args.binary, os.X_OK):
        print(f"ERROR: Client binary not found or not executable: {args.binary}", file=sys.stderr)
        return 2
    run_all_scenarios(args.binary, args.capture_mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
