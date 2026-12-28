#!/usr/bin/env python3
"""
BUPT-SIP-Server: Pure Python 3 (stdlib asyncio) RFC 3261 SIP Registrar,
Stateful Proxy, IM Router, NAT-Aware (RFC 3581) Engine, and
Built-in IVR Echo/Tone UAS (Extension 12345).

Designed for the BUPT Computer Networks VoIP/SIP Audio & Video Project
and verified for full interoperability with PJSIP 2.18 (UDP & TCP).
"""

from __future__ import annotations

import argparse
import asyncio
from collections import deque
from dataclasses import dataclass, field
from email.utils import formatdate
import hashlib
import json
import logging
import math
import os
import random
import re
import ipaddress
import secrets
import signal
import socket
import struct
import subprocess
import sys
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Set, Tuple

SERVER_NAME = "BUPT-SIP-Server/1.0"
DEFAULT_REALM = "bupt-voip"
DEFAULT_SIP_PORT = 5060
DEFAULT_IVR_EXT = "12345"

DEFAULT_ACCOUNTS: Dict[str, str] = {
    "3001": "bupt3001",  # 本机双端 A
    "3002": "bupt3002",  # 本机双端 B
    "3003": "bupt3003",  # 手机端
    "3004": "bupt3004",  # 电脑端
    "3005": "bupt3005",  # 校内/预留分机
    "3006": "bupt3006",  # 其他设备
    "alice": "bupt1234",
    "bob": "bupt1234",
}

ALLOW_METHODS = (
    "INVITE, ACK, CANCEL, BYE, OPTIONS, REGISTER, "
    "MESSAGE, UPDATE, INFO, REFER"
)
IVR_METHODS = "INVITE, ACK, CANCEL, BYE, OPTIONS, UPDATE"

# RFC 3261 compact header names <-> canonical lowercase names
COMPACT_TO_FULL: Dict[str, str] = {
    "v": "via",
    "f": "from",
    "t": "to",
    "i": "call-id",
    "m": "contact",
    "c": "content-type",
    "l": "content-length",
    "k": "supported",
    "s": "subject",
    "e": "content-encoding",
    "o": "event",
    "u": "allow-events",
    "r": "refer-to",
    "b": "referred-by",
}

CANONICAL_CASE: Dict[str, str] = {
    "via": "Via",
    "from": "From",
    "to": "To",
    "call-id": "Call-ID",
    "cseq": "CSeq",
    "contact": "Contact",
    "max-forwards": "Max-Forwards",
    "content-type": "Content-Type",
    "content-length": "Content-Length",
    "route": "Route",
    "record-route": "Record-Route",
    "authorization": "Authorization",
    "www-authenticate": "WWW-Authenticate",
    "expires": "Expires",
    "user-agent": "User-Agent",
    "server": "Server",
    "allow": "Allow",
    "supported": "Supported",
    "accept": "Accept",
    "date": "Date",
    "event": "Event",
    "sip-etag": "SIP-ETag",
}

REASON_PHRASES: Dict[int, str] = {
    100: "Trying",
    180: "Ringing",
    183: "Session Progress",
    200: "OK",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    408: "Request Timeout",
    423: "Interval Too Brief",
    480: "Temporarily Unavailable",
    481: "Call/Transaction Does Not Exist",
    483: "Too Many Hops",
    486: "Busy Here",
    487: "Request Terminated",
    488: "Not Acceptable Here",
    500: "Server Internal Error",
    501: "Not Implemented",
    603: "Decline",
}


# ---------------------------------------------------------------------------
# Logging Setup
# ---------------------------------------------------------------------------

class JsonFormatter(logging.Formatter):
    """Structured JSON lines formatter for automated test harness inspection."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        event = getattr(record, "event", None)
        if event:
            payload["event"] = event
        extra_data = getattr(record, "data", None)
        if isinstance(extra_data, dict):
            payload.update(extra_data)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(
    level: str = "INFO",
    log_file: Optional[str] = None,
    json_logs: bool = False,
) -> logging.Logger:
    logger = logging.getLogger("bupt_sip_server")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    for existing_handler in list(logger.handlers):
        logger.removeHandler(existing_handler)
        try:
            existing_handler.close()
        except Exception:
            pass
    logger.propagate = False

    if json_logs:
        formatter: logging.Formatter = JsonFormatter()
    else:
        formatter = logging.Formatter(
            fmt="%(asctime)s.%(msecs)03d [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(formatter)
    logger.addHandler(sh)

    if log_file:
        parent = os.path.dirname(os.path.abspath(log_file))
        if parent:
            os.makedirs(parent, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(formatter)
        logger.addHandler(fh)

    return logger


# ---------------------------------------------------------------------------
# SIP Header / URI / Via / Digest Utilities
# ---------------------------------------------------------------------------

def canonical_header_name(name: str) -> str:
    low = name.strip().lower()
    return COMPACT_TO_FULL.get(low, low)


def display_header_name(name: str) -> str:
    canon = canonical_header_name(name)
    return CANONICAL_CASE.get(canon, name.strip())


def split_header_values(raw: str) -> List[str]:
    """Split comma-separated SIP header values outside <...> and \"...\"."""
    parts: List[str] = []
    buf: List[str] = []
    in_quotes = False
    in_angles = 0
    escaped = False
    for ch in raw:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_quotes:
            buf.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
            continue
        if not in_quotes:
            if ch == "<":
                in_angles += 1
            elif ch == ">" and in_angles > 0:
                in_angles -= 1
            elif ch == "," and in_angles == 0:
                item = "".join(buf).strip()
                if item:
                    parts.append(item)
                buf = []
                continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


@dataclass
class SipUri:
    scheme: str = "sip"
    user: Optional[str] = None
    host: str = ""
    port: Optional[int] = None
    params: Dict[str, Optional[str]] = field(default_factory=dict)
    raw: str = ""

    def to_string(self) -> str:
        if self.raw:
            return self.raw
        auth = f"{self.user}@" if self.user else ""
        host_part = f"[{self.host}]" if ":" in self.host and not self.host.startswith("[") else self.host
        port_part = f":{self.port}" if self.port is not None else ""
        param_str = ""
        for k, v in self.params.items():
            param_str += f";{k}={v}" if v is not None else f";{k}"
        return f"{self.scheme}:{auth}{host_part}{port_part}{param_str}"


def parse_sip_uri(raw_uri: str) -> SipUri:
    uri = raw_uri.strip()
    if uri.startswith("<") and uri.endswith(">"):
        uri = uri[1:-1].strip()

    # Strip headers (?...) if any
    base = uri.split("?", 1)[0]
    parts = base.split(";")
    core = parts[0].strip()
    params: Dict[str, Optional[str]] = {}
    for p in parts[1:]:
        p = p.strip()
        if not p:
            continue
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().lower()] = v.strip()
        else:
            params[p.lower()] = None

    scheme = "sip"
    rest = core
    if ":" in core:
        maybe_scheme, maybe_rest = core.split(":", 1)
        if maybe_scheme.lower() in ("sip", "sips", "tel"):
            scheme = maybe_scheme.lower()
            rest = maybe_rest

    user: Optional[str] = None
    hostport = rest
    if "@" in rest:
        user, hostport = rest.split("@", 1)
        # Strip optional :password from userinfo
        if ":" in user:
            user = user.split(":", 1)[0]

    host = hostport
    port: Optional[int] = None
    if hostport.startswith("["):
        end_bracket = hostport.find("]")
        if end_bracket != -1:
            host = hostport[1:end_bracket]
            after = hostport[end_bracket + 1 :]
            if after.startswith(":") and after[1:].isdigit():
                port = int(after[1:])
    elif ":" in hostport:
        h, p_str = hostport.rsplit(":", 1)
        host = h
        if p_str.isdigit():
            port = int(p_str)

    return SipUri(
        scheme=scheme,
        user=user,
        host=host,
        port=port,
        params=params,
        raw=uri,
    )


@dataclass
class NameAddr:
    display_name: str
    uri: str
    params: Dict[str, Optional[str]]
    is_star: bool = False


def parse_name_addr(value: str) -> NameAddr:
    text = value.strip()
    if text == "*":
        return NameAddr(display_name="", uri="*", params={}, is_star=True)

    display_name = ""
    uri = ""
    param_part = ""

    # Locate <...> outside quotes
    in_quotes = False
    lt_idx = -1
    gt_idx = -1
    for idx, ch in enumerate(text):
        if ch == '"':
            in_quotes = not in_quotes
        elif not in_quotes:
            if ch == "<" and lt_idx == -1:
                lt_idx = idx
            elif ch == ">" and lt_idx != -1:
                gt_idx = idx
                break

    if lt_idx != -1 and gt_idx != -1:
        display_name = text[:lt_idx].strip().strip('"')
        uri = text[lt_idx + 1 : gt_idx].strip()
        param_part = text[gt_idx + 1 :].strip()
    else:
        # No angle brackets: URI up to first header param ';'
        if ";" in text:
            uri, param_part = text.split(";", 1)
            uri = uri.strip()
            param_part = ";" + param_part
        else:
            uri = text

    params: Dict[str, Optional[str]] = {}
    if param_part:
        for seg in param_part.split(";"):
            seg = seg.strip()
            if not seg:
                continue
            if "=" in seg:
                k, v = seg.split("=", 1)
                params[k.strip().lower()] = v.strip().strip('"')
            else:
                params[seg.lower()] = None

    return NameAddr(display_name=display_name, uri=uri, params=params)


def add_tag_to_header(header_value: str, tag: str) -> str:
    parsed = parse_name_addr(header_value)
    if "tag" in parsed.params and parsed.params["tag"]:
        return header_value
    return f"{header_value.strip()};tag={tag}"


def get_header_tag(header_value: Optional[str]) -> Optional[str]:
    if not header_value:
        return None
    return parse_name_addr(header_value).params.get("tag")


@dataclass
class ViaHeader:
    protocol: str  # e.g. "SIP/2.0"
    transport: str  # e.g. "UDP", "TCP"
    host: str
    port: Optional[int]
    params: List[Tuple[str, Optional[str]]]

    def get_param(self, key: str) -> Optional[str]:
        low = key.lower()
        for k, v in self.params:
            if k.lower() == low:
                return v
        return None

    def has_param(self, key: str) -> bool:
        low = key.lower()
        return any(k.lower() == low for k, _ in self.params)

    def set_param(self, key: str, value: Optional[str]) -> None:
        low = key.lower()
        for idx, (k, _) in enumerate(self.params):
            if k.lower() == low:
                self.params[idx] = (k, value)
                return
        self.params.append((key, value))

    def to_string(self) -> str:
        host_part = f"[{self.host}]" if ":" in self.host and not self.host.startswith("[") else self.host
        sent_by = f"{host_part}:{self.port}" if self.port is not None else host_part
        out = f"{self.protocol}/{self.transport} {sent_by}"
        for k, v in self.params:
            out += f";{k}={v}" if v is not None else f";{k}"
        return out

    def response_target(self) -> Tuple[str, int, str]:
        """RFC 3261 + RFC 3581 symmetrical response routing target."""
        received = self.get_param("received")
        target_ip = received if received else self.host

        rport = self.get_param("rport")
        if rport and rport.isdigit():
            target_port = int(rport)
        elif self.port is not None:
            target_port = self.port
        else:
            target_port = 5060

        return target_ip, target_port, self.transport.upper()


def parse_via(value: str) -> ViaHeader:
    raw = value.strip()
    parts = raw.split(";")
    head = parts[0].strip()
    tokens = head.split(None, 1)
    proto_full = tokens[0] if tokens else "SIP/2.0/UDP"
    sent_by = tokens[1].strip() if len(tokens) > 1 else "127.0.0.1:5060"

    proto_pieces = proto_full.split("/")
    if len(proto_pieces) >= 3:
        protocol = f"{proto_pieces[0]}/{proto_pieces[1]}"
        transport = proto_pieces[2].upper()
    else:
        protocol = "SIP/2.0"
        transport = "UDP"

    host = sent_by
    port: Optional[int] = None
    if sent_by.startswith("["):
        end_b = sent_by.find("]")
        if end_b != -1:
            host = sent_by[1:end_b]
            rem = sent_by[end_b + 1 :]
            if rem.startswith(":") and rem[1:].isdigit():
                port = int(rem[1:])
    elif ":" in sent_by:
        h, p = sent_by.rsplit(":", 1)
        host = h.strip()
        if p.strip().isdigit():
            port = int(p.strip())

    params: List[Tuple[str, Optional[str]]] = []
    for seg in parts[1:]:
        seg = seg.strip()
        if not seg:
            continue
        if "=" in seg:
            k, v = seg.split("=", 1)
            params.append((k.strip(), v.strip()))
        else:
            params.append((seg, None))

    return ViaHeader(
        protocol=protocol,
        transport=transport,
        host=host,
        port=port,
        params=params,
    )


def inject_via_nat_params(via_value: str, src_ip: str, src_port: int) -> str:
    """
    RFC 3261 Section 18.2.1 & RFC 3581:
    Always stamp `received=<src_ip>` on topmost incoming Via, and fill
    `rport=<src_port>` whenever an `rport` parameter is present.
    """
    via = parse_via(via_value)
    via.set_param("received", src_ip)
    if via.has_param("rport"):
        via.set_param("rport", str(src_port))
    return via.to_string()


def parse_auth_header(value: str) -> Tuple[str, Dict[str, str]]:
    text = value.strip()
    if " " not in text:
        return text, {}
    scheme, rest = text.split(None, 1)
    params: Dict[str, str] = {}
    for m in re.finditer(r'([a-zA-Z0-9_-]+)\s*=\s*(?:"([^"]*)"|([^,\s]+))', rest):
        key = m.group(1).lower()
        val = m.group(2) if m.group(2) is not None else m.group(3)
        params[key] = val
    return scheme, params


def compute_digest_response(
    username: str,
    realm: str,
    password: str,
    method: str,
    uri: str,
    nonce: str,
    qop: Optional[str] = None,
    nc: Optional[str] = None,
    cnonce: Optional[str] = None,
) -> str:
    """Compute RFC 2617 / RFC 3261 Digest MD5 response (both classic & qop=auth)."""
    ha1 = hashlib.md5(f"{username}:{realm}:{password}".encode("utf-8")).hexdigest()
    ha2 = hashlib.md5(f"{method}:{uri}".encode("utf-8")).hexdigest()
    if qop:
        material = f"{ha1}:{nonce}:{nc or ''}:{cnonce or ''}:{qop}:{ha2}"
    else:
        material = f"{ha1}:{nonce}:{ha2}"
    return hashlib.md5(material.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# SIP Message Representation
# ---------------------------------------------------------------------------

@dataclass
class SipMessage:
    is_request: bool
    # Request start-line fields
    method: str = ""
    request_uri: str = ""
    # Response start-line fields
    status_code: int = 0
    reason_phrase: str = ""
    sip_version: str = "SIP/2.0"
    # Ordered list of (header_name, header_value)
    headers: List[Tuple[str, str]] = field(default_factory=list)
    body: bytes = b""

    def get_headers(self, name: str) -> List[str]:
        target = canonical_header_name(name)
        return [v for k, v in self.headers if canonical_header_name(k) == target]

    def get_header(self, name: str) -> Optional[str]:
        vals = self.get_headers(name)
        return vals[0] if vals else None

    def set_header(self, name: str, value: str) -> None:
        target = canonical_header_name(name)
        disp = display_header_name(name)
        replaced = False
        new_headers: List[Tuple[str, str]] = []
        for k, v in self.headers:
            if canonical_header_name(k) == target:
                if not replaced:
                    new_headers.append((disp, value))
                    replaced = True
            else:
                new_headers.append((k, v))
        if not replaced:
            new_headers.append((disp, value))
        self.headers = new_headers

    def add_header(self, name: str, value: str, prepend: bool = False) -> None:
        disp = display_header_name(name)
        if prepend:
            self.headers.insert(0, (disp, value))
        else:
            self.headers.append((disp, value))

    def remove_headers(self, name: str) -> None:
        target = canonical_header_name(name)
        self.headers = [
            (k, v) for k, v in self.headers if canonical_header_name(k) != target
        ]

    def get_vias(self) -> List[str]:
        vias: List[str] = []
        for v in self.get_headers("Via"):
            vias.extend(split_header_values(v))
        return vias

    def set_vias(self, vias: List[str]) -> None:
        """Replace all Via headers keeping them near the top of the message."""
        non_via = [
            (k, v) for k, v in self.headers if canonical_header_name(k) != "via"
        ]
        via_entries = [("Via", v) for v in vias]
        self.headers = via_entries + non_via

    def get_routes(self) -> List[str]:
        routes: List[str] = []
        for r in self.get_headers("Route"):
            routes.extend(split_header_values(r))
        return routes

    def set_routes(self, routes: List[str]) -> None:
        non_route = [
            (k, v) for k, v in self.headers if canonical_header_name(k) != "route"
        ]
        if not routes:
            self.headers = non_route
            return
        # Insert Route headers right after Via headers
        insert_idx = 0
        for idx, (k, _) in enumerate(non_route):
            if canonical_header_name(k) == "via":
                insert_idx = idx + 1
        route_entries = [("Route", r) for r in routes]
        self.headers = non_route[:insert_idx] + route_entries + non_route[insert_idx:]

    def get_contacts(self) -> List[str]:
        contacts: List[str] = []
        for c in self.get_headers("Contact"):
            contacts.extend(split_header_values(c))
        return contacts

    def get_cseq(self) -> Tuple[int, str]:
        raw = self.get_header("CSeq") or "1 INVITE"
        parts = raw.strip().split(None, 1)
        num = int(parts[0]) if parts and parts[0].isdigit() else 1
        meth = parts[1].strip().upper() if len(parts) > 1 else self.method
        return num, meth

    def call_id(self) -> str:
        return (self.get_header("Call-ID") or "").strip()

    def clone(self) -> "SipMessage":
        return SipMessage(
            is_request=self.is_request,
            method=self.method,
            request_uri=self.request_uri,
            status_code=self.status_code,
            reason_phrase=self.reason_phrase,
            sip_version=self.sip_version,
            headers=list(self.headers),
            body=bytes(self.body),
        )

    def serialize(self) -> bytes:
        if self.is_request:
            start_line = f"{self.method} {self.request_uri} {self.sip_version}"
        else:
            reason = self.reason_phrase or REASON_PHRASES.get(self.status_code, "OK")
            start_line = f"{self.sip_version} {self.status_code} {reason}"

        lines = [start_line]
        has_cl = False
        for k, v in self.headers:
            if canonical_header_name(k) == "content-length":
                if not has_cl:
                    lines.append(f"Content-Length: {len(self.body)}")
                    has_cl = True
                continue
            lines.append(f"{display_header_name(k)}: {v}")
        if not has_cl:
            lines.append(f"Content-Length: {len(self.body)}")

        head_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")
        return head_bytes + self.body

    @classmethod
    def parse(cls, data: bytes) -> Optional["SipMessage"]:
        if not data or not data.strip():
            return None

        sep_idx = data.find(b"\r\n\r\n")
        sep_len = 4
        if sep_idx == -1:
            sep_idx = data.find(b"\n\n")
            sep_len = 2

        if sep_idx != -1:
            head_raw = data[:sep_idx]
            body = data[sep_idx + sep_len :]
        else:
            head_raw = data
            body = b""

        try:
            head_text = head_raw.decode("utf-8", errors="replace")
        except Exception:
            return None

        raw_lines = re.split(r"\r\n|\n", head_text)
        # Skip leading blank lines (RFC 3261 Section 7.5 CRLF keepalives)
        while raw_lines and not raw_lines[0].strip():
            raw_lines.pop(0)
        if not raw_lines:
            return None

        start_line = raw_lines[0].strip()
        # Handle header line folding (leading space/tab appends to previous header)
        unfolded: List[str] = []
        for line in raw_lines[1:]:
            if not line:
                continue
            if line[0] in (" ", "\t") and unfolded:
                unfolded[-1] += " " + line.strip()
            else:
                unfolded.append(line)

        headers: List[Tuple[str, str]] = []
        content_length: Optional[int] = None
        for line in unfolded:
            if ":" not in line:
                continue
            name, val = line.split(":", 1)
            name = name.strip()
            val = val.strip()
            headers.append((name, val))
            if canonical_header_name(name) == "content-length":
                if content_length is not None or not re.fullmatch(r"[0-9]{1,7}", val):
                    return None
                content_length = int(val)
                if content_length > len(body):
                    return None

        if content_length is not None and len(body) > content_length:
            body = body[:content_length]

        if start_line.upper().startswith("SIP/"):
            parts = start_line.split(None, 2)
            if len(parts) < 2 or not parts[1].isdigit():
                return None
            return cls(
                is_request=False,
                sip_version=parts[0],
                status_code=int(parts[1]),
                reason_phrase=parts[2] if len(parts) > 2 else "",
                headers=headers,
                body=body,
            )

        parts = start_line.split(None, 2)
        if len(parts) < 3 or not parts[2].upper().startswith("SIP/"):
            return None
        return cls(
            is_request=True,
            method=parts[0].upper(),
            request_uri=parts[1],
            sip_version=parts[2],
            headers=headers,
            body=body,
        )


def build_response(
    req: SipMessage,
    status_code: int,
    reason_phrase: Optional[str] = None,
    to_tag: Optional[str] = None,
    extra_headers: Optional[List[Tuple[str, str]]] = None,
    body: bytes = b"",
    content_type: Optional[str] = None,
) -> SipMessage:
    """Create a standard RFC 3261 response mirroring Via/From/To/Call-ID/CSeq."""
    headers: List[Tuple[str, str]] = []
    for via in req.get_vias():
        headers.append(("Via", via))

    from_hdr = req.get_header("From")
    if from_hdr:
        headers.append(("From", from_hdr))

    to_hdr = req.get_header("To")
    if to_hdr:
        if to_tag and status_code != 100:
            to_hdr = add_tag_to_header(to_hdr, to_tag)
        headers.append(("To", to_hdr))

    cid = req.get_header("Call-ID")
    if cid:
        headers.append(("Call-ID", cid))

    cseq = req.get_header("CSeq")
    if cseq:
        headers.append(("CSeq", cseq))

    if extra_headers:
        headers.extend(extra_headers)

    headers.append(("Server", SERVER_NAME))
    if content_type and body:
        headers.append(("Content-Type", content_type))
    headers.append(("Content-Length", str(len(body))))

    return SipMessage(
        is_request=False,
        status_code=status_code,
        reason_phrase=reason_phrase or REASON_PHRASES.get(status_code, "OK"),
        headers=headers,
        body=body,
    )


# ---------------------------------------------------------------------------
# ITU-T G.711 Audio Codec & Built-in IVR RTP Media Engine (Extension 12345)
# ---------------------------------------------------------------------------

def linear16_to_ulaw(sample: int) -> int:
    """Encode signed 16-bit PCM sample to ITU-T G.711 u-law (PCMU)."""
    BIAS = 0x84
    CLIP = 32635
    sign = 0x80 if sample < 0 else 0x00
    if sample < 0:
        sample = -sample
    if sample > CLIP:
        sample = CLIP
    sample += BIAS
    exponent = 7
    exp_mask = 0x4000
    while exponent > 0 and not (sample & exp_mask):
        exponent -= 1
        exp_mask >>= 1
    mantissa = (sample >> (exponent + 3)) & 0x0F
    return (~(sign | (exponent << 4) | mantissa)) & 0xFF


def linear16_to_alaw(sample: int) -> int:
    """Encode signed 16-bit PCM sample to ITU-T G.711 A-law (PCMA)."""
    CLIP = 32635
    sign = 0x00 if sample >= 0 else 0x80
    if sample < 0:
        sample = -sample
    if sample > CLIP:
        sample = CLIP
    if sample >= 256:
        exponent = 7
        exp_mask = 0x4000
        while exponent > 1 and not (sample & exp_mask):
            exponent -= 1
            exp_mask >>= 1
        mantissa = (sample >> (exponent + 3)) & 0x0F
        alaw = (exponent << 4) | mantissa
    else:
        alaw = sample >> 4
    return (alaw | sign) ^ 0x55


def generate_welcome_tone_frames(payload_type: int = 0) -> List[bytes]:
    """
    Generate a pleasant 2-second looping sequence of 20ms (160-byte @ 8kHz)
    G.711 frames: crisp 440Hz -> 880Hz chime + gentle 440Hz/880Hz beacon.
    """
    encoder = linear16_to_ulaw if payload_type == 0 else linear16_to_alaw
    sample_rate = 8000
    # Pattern: (freq_hz, duration_ms, amplitude)
    segments: List[Tuple[float, int, float]] = [
        (440.0, 240, 0.35),
        (0.0, 40, 0.0),
        (554.37, 240, 0.35),
        (0.0, 40, 0.0),
        (659.25, 240, 0.35),
        (0.0, 40, 0.0),
        (880.0, 360, 0.40),
        (0.0, 200, 0.0),
        (440.0, 200, 0.25),
        (880.0, 200, 0.25),
        (0.0, 200, 0.0),
    ]
    pcm_samples: List[int] = []
    for freq, dur_ms, amp in segments:
        count = int(sample_rate * dur_ms / 1000)
        for i in range(count):
            if freq <= 0.0:
                pcm_samples.append(0)
            else:
                # Smooth fade in/out envelope to prevent clicks
                env = 1.0
                edge = min(40, count // 4)
                if edge > 0:
                    if i < edge:
                        env = i / edge
                    elif i > count - edge:
                        env = (count - i) / edge
                val = int(
                    32767.0 * amp * env * math.sin(2.0 * math.pi * freq * i / sample_rate)
                )
                pcm_samples.append(val)

    encoded = bytes(encoder(s) for s in pcm_samples)
    frames: List[bytes] = []
    for offset in range(0, len(encoded) - 159, 160):
        frames.append(encoded[offset : offset + 160])
    return frames or [bytes([0xFF] * 160)]


_PCMU_TONE_FRAMES = generate_welcome_tone_frames(0)
_PCMA_TONE_FRAMES = generate_welcome_tone_frames(8)


@dataclass
class SdpMediaSection:
    media_type: str  # audio, video, etc.
    port: int
    proto: str
    formats: List[str]
    connection_ip: Optional[str] = None
    direction: str = "sendrecv"
    rtpmap: Dict[str, str] = field(default_factory=dict)


@dataclass
class ParsedSdp:
    session_ip: Optional[str] = None
    session_direction: str = "sendrecv"
    media: List[SdpMediaSection] = field(default_factory=list)


def parse_sdp(sdp_bytes: bytes) -> ParsedSdp:
    text = sdp_bytes.decode("utf-8", errors="replace")
    parsed = ParsedSdp()
    current_media: Optional[SdpMediaSection] = None

    for raw_line in re.split(r"\r\n|\n", text):
        line = raw_line.strip()
        if not line or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key == "c":
            # c=IN IP4 127.0.0.1
            parts = val.split()
            if len(parts) >= 3:
                ip = parts[2].split("/", 1)[0]
                if current_media is None:
                    parsed.session_ip = ip
                else:
                    current_media.connection_ip = ip
        elif key == "m":
            parts = val.split()
            if len(parts) >= 4:
                m_type = parts[0].lower()
                m_port = int(parts[1]) if parts[1].isdigit() else 0
                m_proto = parts[2]
                m_formats = parts[3:]
                current_media = SdpMediaSection(
                    media_type=m_type,
                    port=m_port,
                    proto=m_proto,
                    formats=m_formats,
                    direction=parsed.session_direction,
                )
                parsed.media.append(current_media)
        elif key == "a":
            if val in ("sendrecv", "sendonly", "recvonly", "inactive"):
                if current_media is None:
                    parsed.session_direction = val
                else:
                    current_media.direction = val
            elif val.startswith("rtpmap:") and current_media is not None:
                rm = val[len("rtpmap:") :].strip()
                parts = rm.split(None, 1)
                if len(parts) == 2:
                    current_media.rtpmap[parts[0]] = parts[1].lower()

    return parsed


def build_ivr_sdp_answer(
    local_ip: str,
    local_rtp_port: int,
    offer: Optional[ParsedSdp],
    session_id: int,
    version: Optional[int] = None,
) -> Tuple[bytes, int, Optional[Tuple[str, int]], str]:
    """
    Build an RFC 3264 compliant SDP answer for IVR 12345.
    Returns (sdp_bytes, negotiated_audio_pt, remote_rtp_addr, answer_direction).
    """
    # This lab UAS requires an early IPv4 RTP/AVP offer. Never insert an
    # unoffered m-line, codec, or secure profile into an answer (RFC 3264 §6).
    if not offer or not offer.media:
        raise ValueError("IVR requires an SDP offer")
    lines = [
        "v=0",
        f"o=bupt-ivr {session_id} {version if version is not None else session_id} IN IP4 {local_ip}",
        "s=BUPT IVR Echo & Tone Service (12345)",
        f"c=IN IP4 {local_ip}",
        "t=0 0",
    ]
    accepted = None
    reverse = {"sendonly": "recvonly", "recvonly": "sendonly",
               "sendrecv": "sendrecv", "inactive": "inactive"}
    for m in offer.media:
        # Only static G.711 payloads are supported by the tone and echo loop.
        supported = {"0": "PCMU/8000", "8": "PCMA/8000"}
        codec = next(((pt, supported[pt]) for pt in m.formats if pt in supported and
                      m.rtpmap.get(pt, supported[pt].lower()) in
                      (supported[pt].lower(), supported[pt].lower() + "/1")), None)
        ip = m.connection_ip or offer.session_ip
        if (accepted is not None or m.media_type != "audio" or not codec or
                m.proto.upper() not in ("RTP/AVP", "RTP/AVPF") or
                not ip or not (0 < m.port <= 65535)):
            lines.append(f"m={m.media_type} 0 {m.proto} {m.formats[0]}")
            continue
        address = ipaddress.IPv4Address(ip)
        if address.is_multicast or int(address) == 0xffffffff:
            raise ValueError("IVR expects unicast RTP")
        pt, name = codec
        direction = "inactive" if address.is_unspecified else reverse[m.direction]
        target = None if address.is_unspecified else (ip, m.port)
        accepted = (int(pt), target, direction)
        event = next((p for p in m.formats if m.rtpmap.get(p) == "telephone-event/8000"
                      and p.isdigit() and 96 <= int(p) <= 127), None)
        formats = f"{pt} {event}" if event else pt
        lines.extend([f"m=audio {local_rtp_port} {m.proto} {formats}",
                      f"a=rtpmap:{pt} {name}"])
        if event:
            lines.extend([f"a=rtpmap:{event} telephone-event/8000", f"a=fmtp:{event} 0-15"])
        lines.extend(["a=ptime:20", f"a={direction}"])
    if accepted is None:
        raise ValueError("No compatible active G.711 audio stream")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8"), *accepted


class IvrRtpProtocol(asyncio.DatagramProtocol):
    """UDP RTP listener for an IVR 12345 session (symmetric RTP + echo queue)."""

    def __init__(self, session: "IvrSession") -> None:
        self.session = session
        self.transport: Optional[asyncio.DatagramTransport] = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        if len(data) < 12:
            return
        version = (data[0] >> 6) & 0x03
        if version != 2:
            return
        pt = data[1] & 0x7F
        csrc_count = data[0] & 0x0F
        header_len = 12 + 4 * csrc_count
        if len(data) <= header_len:
            return
        if self.session.direction not in ("recvonly", "sendrecv") or pt != self.session.payload_type:
            return
        if data[0] & 0x10:  # Extension length in 32-bit words, excluding the extension header
            if len(data) < header_len + 4:
                return
            header_len += 4 + 4 * struct.unpack_from("!H", data, header_len + 2)[0]
        padding = data[-1] if data[0] & 0x20 else 0
        if header_len + padding >= len(data) or (data[0] & 0x20 and not padding):
            return
        self.session.remote_rtp_addr = addr
        self.session.rx_packets += 1
        self.session.last_activity = time.monotonic()
        if self.session.direction == "sendrecv":
            # G.711 has one sample per byte. Repacketize variable ptime as 20 ms.
            self.session.samples.extend(data[header_len:len(data) - padding])
            while len(self.session.samples) >= 160:
                self.session.echo_queue.append(bytes(self.session.samples[:160]))
                del self.session.samples[:160]


@dataclass
class IvrSession:
    call_id: str
    local_tag: str
    remote_tag: str
    caller_sip_addr: Tuple[str, int, str]
    payload_type: int
    remote_rtp_addr: Optional[Tuple[str, int]]
    local_rtp_port: int
    rtp_transport: Optional[asyncio.DatagramTransport] = None
    rtp_task: Optional[asyncio.Task[Any]] = None
    # The welcome chime must not leave a full second of old speech in the
    # playout queue. Keep at most four 20 ms frames for burst absorption.
    echo_queue: Deque[bytes] = field(default_factory=lambda: deque(maxlen=4))
    samples: bytearray = field(default_factory=bytearray)
    direction: str = "sendrecv"
    last_invite_seq: int = 0
    sdp_version: int = 1
    answer_retry: Optional[asyncio.TimerHandle] = None
    confirmed: bool = False
    started_at: float = field(default_factory=time.monotonic)
    last_activity: float = field(default_factory=time.monotonic)
    tx_packets: int = 0
    rx_packets: int = 0
    ssrc: int = field(default_factory=lambda: random.randint(1, 0x7FFFFFFF))
    seq: int = field(default_factory=lambda: random.randint(1, 30000))
    timestamp: int = field(default_factory=lambda: random.randint(1, 0x0FFFFFFF))
    sdp_session_id: int = field(default_factory=lambda: random.randint(100000, 9999999))

    async def stop(self) -> None:
        if self.answer_retry:
            self.answer_retry.cancel()
        if self.rtp_task and not self.rtp_task.done():
            self.rtp_task.cancel()
            try:
                await self.rtp_task
            except asyncio.CancelledError:
                pass
        if self.rtp_transport is not None:
            self.rtp_transport.close()
            self.rtp_transport = None


# ---------------------------------------------------------------------------
# Server State Records
# ---------------------------------------------------------------------------

@dataclass
class RegistrationBinding:
    aor_user: str
    contact_uri: str
    source_ip: str
    source_port: int
    transport: str  # "UDP" or "TCP"
    expires_at: float
    expires_duration: int
    call_id: str = ""
    user_agent: str = ""
    last_options_sent: float = 0.0
    last_options_ok: float = 0.0
    cseq: int = 0

    def is_expired(self, now: Optional[float] = None) -> bool:
        return (now if now is not None else time.monotonic()) >= self.expires_at


@dataclass
class ProxyTransaction:
    server_branch: str
    caller_branch: str
    method: str
    call_id: str
    caller_addr: Tuple[str, int, str]
    callee_addr: Tuple[str, int, str]
    original_request: SipMessage
    forwarded_request: SipMessage
    created_at: float = field(default_factory=time.monotonic)
    final_status: Optional[int] = None
    cancelled: bool = False
    cancel_sent: Optional[float] = None
    provisional: bool = False
    retry: Optional[asyncio.TimerHandle] = None


@dataclass
class DialogState:
    call_id: str
    caller_user: str
    callee_user: str
    caller_addr: Tuple[str, int, str]
    callee_addr: Tuple[str, int, str]
    caller_contact: str
    callee_contact: str
    caller_tag: str = ""
    callee_tag: str = ""
    created_at: float = field(default_factory=time.monotonic)
    ended_at: Optional[float] = None


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = DEFAULT_SIP_PORT
    advertised_ip: Optional[str] = None
    enable_tcp: bool = True
    realm: str = DEFAULT_REALM
    accounts: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ACCOUNTS))
    options_interval: float = 30.0
    send_immediate_options: bool = True
    ivr_extension: str = DEFAULT_IVR_EXT
    ivr_ring_ms: int = 80
    nonce_ttl: float = 300.0
    log_level: str = "INFO"
    log_file: Optional[str] = None
    json_logs: bool = False


# ---------------------------------------------------------------------------
# Asyncio Transports (UDP & TCP)
# ---------------------------------------------------------------------------

class SipUdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, server: "BuptSipServer") -> None:
        self.server = server
        self.transport: Optional[asyncio.DatagramTransport] = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        # Silently ignore RFC 5626 / PJSIP CRLF NAT keepalive pings
        if not data or not data.strip():
            return
        self.server.on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        self.server.logger.warning("UDP transport error: %s", exc)


class SipTcpConnection(asyncio.Protocol):
    def __init__(self, server: "BuptSipServer") -> None:
        self.server = server
        self.transport: Optional[asyncio.Transport] = None
        self.peer: Tuple[str, int] = ("0.0.0.0", 0)
        self.buffer = bytearray()

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]
        peername = transport.get_extra_info("peername")
        if peername:
            self.peer = (str(peername[0]), int(peername[1]))
            self.server.tcp_connections[self.peer] = self
            self.server.logger.debug("TCP client connected: %s:%d", *self.peer)

    def data_received(self, data: bytes) -> None:
        self.buffer.extend(data)
        self._drain_messages()

    def _drain_messages(self) -> None:
        while True:
            # Strip leading CRLF keepalives
            while self.buffer.startswith(b"\r\n"):
                del self.buffer[:2]
            while self.buffer.startswith(b"\n"):
                del self.buffer[:1]
            if not self.buffer:
                return

            sep_idx = self.buffer.find(b"\r\n\r\n")
            sep_len = 4
            if sep_idx == -1:
                sep_idx = self.buffer.find(b"\n\n")
                sep_len = 2
            # SIP over TCP needs one unambiguous Content-Length, including
            # compact l:. Close on framing errors instead of desynchronizing.
            if sep_idx > 65536 or (sep_idx == -1 and len(self.buffer) > 65536):
                self.buffer.clear()
                if self.transport:
                    self.transport.close()
                return
            if sep_idx == -1:
                return
            head_bytes = bytes(self.buffer[:sep_idx])
            lengths = re.findall(rb"(?im)^(?:content-length|l)[ \t]*:([^\r\n]*)", head_bytes)
            if (len(lengths) != 1 or not re.fullmatch(rb"[0-9]{1,7}", lengths[0].strip())
                    or int(lengths[0]) > 1024 * 1024):
                self.buffer.clear()
                if self.transport:
                    self.transport.close()
                return
            content_len = int(lengths[0])
            total_len = sep_idx + sep_len + content_len
            if len(self.buffer) < total_len:
                return

            raw_msg = bytes(self.buffer[:total_len])
            del self.buffer[:total_len]
            self.server.on_tcp_message(raw_msg, self.peer)

    def connection_lost(self, exc: Optional[Exception]) -> None:
        if self.server.tcp_connections.get(self.peer) is self:
            del self.server.tcp_connections[self.peer]
            for user, binding in list(self.server.registrations.items()):
                if binding.transport == "TCP" and (binding.source_ip, binding.source_port) == self.peer:
                    self.server.registrations.pop(user, None)
        self.server.logger.debug("TCP client disconnected: %s:%d", *self.peer)


# ---------------------------------------------------------------------------
# Core BUPT SIP Server
# ---------------------------------------------------------------------------

_VIRTUAL_IFACE_PREFIXES = (
    "lo",
    "utun",
    "tun",
    "tap",
    "bridge",
    "awdl",
    "llw",
    "vmnet",
    "vmenet",
    "docker",
    "veth",
    "br-",
    "virbr",
    "wg",
    "tailscale",
)


def _is_usable_lan_ipv4(ip_str: str) -> bool:
    """Return True for non-loopback, non-link-local, non-fake-IPv4 addresses."""
    try:
        addr = ipaddress.IPv4Address(ip_str.strip())
    except ValueError:
        return False
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast or addr.is_link_local:
        return False
    # Skip RFC 2544 / Clash-Mihomo fake-IP TUN range (198.18.0.0/15)
    if addr in ipaddress.IPv4Network("198.18.0.0/15"):
        return False
    return True


def detect_lan_ip() -> str:
    """Best-effort detection of primary LAN IPv4 address without sending packets."""
    for probe in (("10.255.255.255", 1), ("192.168.0.1", 1)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(probe)
                ip = s.getsockname()[0]
                if _is_usable_lan_ipv4(ip):
                    return ip
        except OSError:
            pass

    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(["ifconfig"], text=True, errors="replace", timeout=3)
            active_candidates: List[Tuple[int, str]] = []
            iface = ""
            iface_ips: List[str] = []
            iface_active = False

            def flush() -> None:
                if not iface or any(iface.lower().startswith(p) for p in _VIRTUAL_IFACE_PREFIXES):
                    return
                for candidate in iface_ips:
                    if _is_usable_lan_ipv4(candidate):
                        priority = 0 if (iface_active and iface.startswith("en")) else (1 if iface_active else 2)
                        active_candidates.append((priority, candidate))

            for line in out.splitlines():
                if line and not line[0].isspace() and ":" in line:
                    flush()
                    iface = line.split(":", 1)[0].strip()
                    iface_ips = []
                    iface_active = False
                else:
                    s = line.strip()
                    if s.startswith("status:") and "active" in s:
                        iface_active = True
                    elif s.startswith("inet "):
                        parts = s.split()
                        if len(parts) >= 2:
                            iface_ips.append(parts[1])
            flush()
            if active_candidates:
                active_candidates.sort(key=lambda item: item[0])
                return active_candidates[0][1]
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        try:
            out = subprocess.check_output(
                ["ip", "-4", "-o", "addr", "show", "scope", "global"],
                text=True,
                errors="replace",
                timeout=3,
            )
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    iface = parts[1]
                    ip = parts[3].split("/", 1)[0]
                    if not any(iface.lower().startswith(p) for p in _VIRTUAL_IFACE_PREFIXES) and _is_usable_lan_ipv4(ip):
                        return ip
        except Exception:
            pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _is_usable_lan_ipv4(ip):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


class BuptSipServer:
    """
    Teaching registrar + stateful proxy + IM + Built-in IVR 12345.
    """

    def __init__(
        self,
        config: Optional[ServerConfig] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.config = config or ServerConfig()
        self.logger = logger or configure_logging(
            level=self.config.log_level,
            log_file=self.config.log_file,
            json_logs=self.config.json_logs,
        )

        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.udp_transport: Optional[asyncio.DatagramTransport] = None
        self.tcp_server: Optional[asyncio.AbstractServer] = None
        self.tcp_connections: Dict[Tuple[str, int], SipTcpConnection] = {}
        self.bound_port: int = self.config.port
        self._lan_ip: str = (detect_lan_ip() if self.config.host in ("", "0.0.0.0", "::")
                             else self.config.host)

        # Server state tables
        self.registrations: Dict[str, RegistrationBinding] = {}
        self.nonces: Dict[str, float] = {}
        self.proxy_txns: Dict[str, ProxyTransaction] = {}  # server_branch -> txn
        self.caller_branch_map: Dict[Tuple[str, str], str] = {}  # (call_id, caller_branch) -> server_branch
        self.local_uac_txns: Dict[str, Dict[str, Any]] = {}  # branch -> info (e.g. OPTIONS)
        self.dialogs: Dict[str, DialogState] = {}  # call_id -> DialogState
        self.ivr_sessions: Dict[str, IvrSession] = {}  # call_id -> IvrSession
        # call_id -> (answer_task, orig_invite, local_tag, src_addr)
        self.ivr_pending: Dict[
            str, Tuple[asyncio.Task[Any], SipMessage, str, Tuple[str, int, str]]
        ] = {}
        # Match retransmissions per incoming flow, branch, Call-ID and CSeq,
        # including the method (CANCEL shares the INVITE branch and number).
        self._responses: Dict[tuple, Tuple[float, SipMessage]] = {}
        # UAS timers G/H for rejected UDP INVITEs, independent of the
        # downstream client transaction and its hop-by-hop ACK.
        self._awaiting_ack: Dict[tuple, asyncio.TimerHandle] = {}
        self._options_cseq: int = 1
        self._bg_tasks: List[asyncio.Task[Any]] = []
        self._running: bool = False

        # Counters for diagnostics & tests
        self.stats: Dict[str, int] = {
            "rx_requests": 0,
            "rx_responses": 0,
            "tx_messages": 0,
            "registers_ok": 0,
            "invites_proxied": 0,
            "ivr_calls": 0,
            "messages_proxied": 0,
            "options_sent": 0,
        }

    # --- Lifecycle --------------------------------------------------------

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()

        udp_transport, _ = await self.loop.create_datagram_endpoint(
            lambda: SipUdpProtocol(self),
            local_addr=(self.config.host, self.config.port),
        )
        self.udp_transport = udp_transport  # type: ignore[assignment]
        sock = udp_transport.get_extra_info("socket")
        if sock is not None:
            self.bound_port = sock.getsockname()[1]

        if self.config.enable_tcp:
            try:
                self.tcp_server = await self.loop.create_server(
                    lambda: SipTcpConnection(self),
                    host=self.config.host,
                    port=self.bound_port,
                )
            except BaseException:
                udp_transport.close()
                self.udp_transport = None
                raise

        self._running = True
        self._bg_tasks.append(asyncio.create_task(self._maintenance_loop()))
        if self.config.options_interval > 0:
            self._bg_tasks.append(asyncio.create_task(self._options_keepalive_loop()))

        self.logger.info(
            "BUPT SIP Server started on %s:%d (UDP%s) | realm=%s | accounts=%s | IVR=%s",
            self.config.host,
            self.bound_port,
            "+TCP" if self.tcp_server else "",
            self.config.realm,
            ",".join(sorted(self.config.accounts.keys())),
            self.config.ivr_extension,
            extra={
                "event": "server_started",
                "data": {
                    "host": self.config.host,
                    "port": self.bound_port,
                    "tcp": bool(self.tcp_server),
                    "realm": self.config.realm,
                },
            },
        )

    async def stop(self) -> None:
        self._running = False
        for task in self._bg_tasks:
            task.cancel()
        for task in self._bg_tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._bg_tasks.clear()

        pending = [p[0] for p in self.ivr_pending.values()]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        self.ivr_pending.clear()
        for txn in self.proxy_txns.values():
            if txn.retry:
                txn.retry.cancel()
        for handle in self._awaiting_ack.values():
            handle.cancel()
        self._awaiting_ack.clear()
        for local in self.local_uac_txns.values():
            if local.get("retry"):
                local["retry"].cancel()
        for table in (self.proxy_txns, self.caller_branch_map, self._responses,
                      self.dialogs, self.local_uac_txns, self.registrations, self.nonces):
            table.clear()

        for session in list(self.ivr_sessions.values()):
            await session.stop()
        self.ivr_sessions.clear()

        if self.udp_transport is not None:
            self.udp_transport.close()
            self.udp_transport = None

        for conn in list(self.tcp_connections.values()):
            if conn.transport is not None:
                conn.transport.close()
        self.tcp_connections.clear()

        if self.tcp_server is not None:
            self.tcp_server.close()
            await self.tcp_server.wait_closed()
            self.tcp_server = None

        self.logger.info("BUPT SIP Server stopped.", extra={"event": "server_stopped"})
        for handler in list(self.logger.handlers):
            if isinstance(handler, logging.FileHandler):
                self.logger.removeHandler(handler)
                try:
                    handler.close()
                except Exception:
                    pass

    # --- Addressing Helpers -----------------------------------------------

    def advertised_ip_for(self, peer_ip: str) -> str:
        """Choose the cleanest routable server IP for a given peer."""
        if self.config.host in ("0.0.0.0", "", "::"):
            if peer_ip.startswith("127.") or peer_ip == "::1":
                return "127.0.0.1"
            return self.config.advertised_ip or self._lan_ip
        if self.config.advertised_ip:
            return self.config.advertised_ip
        return self.config.host

    def is_local_uri(self, uri_str: str) -> bool:
        uri = parse_sip_uri(uri_str)
        port = uri.port if uri.port is not None else 5060
        if port != self.bound_port:
            return False
        local_hosts = {
            "127.0.0.1",
            "localhost",
            "0.0.0.0",
            self.config.host,
            self._lan_ip,
        }
        if self.config.advertised_ip:
            local_hosts.add(self.config.advertised_ip)
        return uri.host.lower() in {h.lower() for h in local_hosts if h}

    def _new_branch(self, prefix: str = "bupt") -> str:
        return f"z9hG4bK-{prefix}-{secrets.token_hex(8)}"

    def _new_tag(self, prefix: str = "bupt") -> str:
        return f"{prefix}-{secrets.token_hex(6)}"

    # --- Low-Level Send / Receive -----------------------------------------

    def send_message(
        self,
        msg: SipMessage,
        dst_ip: str,
        dst_port: int,
        transport: str = "UDP",
    ) -> None:
        if not 0 < dst_port <= 65535:
            self.logger.warning("Invalid SIP destination port")
            return
        raw = msg.serialize()
        proto = transport.upper()
        self.stats["tx_messages"] += 1

        summary = (
            f"{msg.method} {msg.request_uri}"
            if msg.is_request
            else f"{msg.status_code} {msg.reason_phrase}"
        )
        self.logger.debug(
            "TX %s -> %s:%d | %s | Call-ID=%s",
            proto,
            dst_ip,
            dst_port,
            summary,
            msg.call_id(),
            extra={
                "event": "sip_tx",
                "data": {
                    "proto": proto,
                    "dst": f"{dst_ip}:{dst_port}",
                    "summary": summary,
                    "call_id": msg.call_id(),
                },
            },
        )

        if proto == "TCP":
            conn = self.tcp_connections.get((dst_ip, dst_port))
            if conn and conn.transport and not conn.transport.is_closing():
                conn.transport.write(raw)
                return
            # Open outbound TCP connection asynchronously if not already open
            if self.loop is not None:
                self.loop.create_task(self._send_tcp_ephemeral(raw, dst_ip, dst_port))
            return

        if self.udp_transport is not None and not self.udp_transport.is_closing():
            try:
                self.udp_transport.sendto(raw, (dst_ip, dst_port))
            except OSError as exc:
                self.logger.warning("UDP sendto %s:%d failed: %s", dst_ip, dst_port, exc)

    async def _send_tcp_ephemeral(self, raw: bytes, dst_ip: str, dst_port: int) -> None:
        if self.loop is None:
            return
        try:
            transport, protocol = await self.loop.create_connection(
                lambda: SipTcpConnection(self), host=dst_ip, port=dst_port
            )
            transport.write(raw)
            self.tcp_connections[(dst_ip, dst_port)] = protocol  # type: ignore[assignment]
        except OSError as exc:
            self.logger.warning("TCP connect %s:%d failed: %s", dst_ip, dst_port, exc)

    @staticmethod
    def _txn_key(msg: SipMessage, addr: Tuple[str, int, str]) -> tuple:
        vias = msg.get_vias()
        branch = parse_via(vias[0]).get_param("branch") if vias else ""
        return (addr, msg.call_id(), branch, *msg.get_cseq())

    def send_response_via_stack(
        self, resp: SipMessage, fallback_addr: Tuple[str, int, str]
    ) -> None:
        """Route a response to the topmost Via header's received:rport (RFC 3581)."""
        vias = resp.get_vias()
        if fallback_addr[2] == "UDP" and vias:
            key = self._txn_key(resp, fallback_addr)
            if key not in self._responses or self._responses[key][1] is not resp:
                self._responses[key] = (time.monotonic(), resp)
                if len(self._responses) > 4096:
                    first = next(iter(self._responses))
                    self._responses.pop(first)
                    timer = self._awaiting_ack.pop(first, None)
                    if timer:
                        timer.cancel()
                if key[-1] == "INVITE" and resp.status_code >= 300 and key not in self._awaiting_ack:
                    self._schedule_final_retry(key, resp, time.monotonic() + 32.0, 0.5)
            dst_ip, dst_port, dst_transport = parse_via(vias[0]).response_target()
        else:
            dst_ip, dst_port, dst_transport = fallback_addr
        self.send_message(resp, dst_ip, dst_port, dst_transport)

    def _schedule_final_retry(self, key: tuple, resp: SipMessage, until: float, delay: float) -> None:
        def resend() -> None:
            self._awaiting_ack.pop(key, None)
            if not self._running or time.monotonic() >= until or key not in self._responses:
                return
            self.send_message(resp, *parse_via(resp.get_vias()[0]).response_target())
            self._schedule_final_retry(key, resp, until, min(delay * 2, 4.0))

        if self.loop:
            self._awaiting_ack[key] = self.loop.call_later(min(delay, until - time.monotonic()), resend)

    def on_datagram(self, data: bytes, addr: Tuple[str, int]) -> None:
        msg = SipMessage.parse(data)
        if msg is None:
            return
        self._dispatch(msg, (addr[0], addr[1], "UDP"))

    def on_tcp_message(self, data: bytes, addr: Tuple[str, int]) -> None:
        msg = SipMessage.parse(data)
        if msg is None:
            return
        self._dispatch(msg, (addr[0], addr[1], "TCP"))

    def _dispatch(self, msg: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        src_ip, src_port, transport = src_addr
        if msg.is_request:
            self.stats["rx_requests"] += 1
            # RFC 3261 + RFC 3581: Stamp received & rport on topmost incoming Via
            vias = msg.get_vias()
            if vias:
                vias[0] = inject_via_nat_params(vias[0], src_ip, src_port)
                msg.set_vias(vias)

            self.logger.info(
                "RX %s %s:%d -> %s %s | Call-ID=%s",
                transport,
                src_ip,
                src_port,
                msg.method,
                msg.request_uri,
                msg.call_id(),
                extra={
                    "event": "sip_rx_req",
                    "data": {
                        "proto": transport,
                        "src": f"{src_ip}:{src_port}",
                        "method": msg.method,
                        "ruri": msg.request_uri,
                        "call_id": msg.call_id(),
                    },
                },
            )
            if (not vias or not msg.call_id() or not msg.get_header("From") or
                    not msg.get_header("To") or not msg.get_header("CSeq") or
                    msg.get_cseq()[1] != msg.method):
                if vias and msg.method != "ACK":
                    self.send_response_via_stack(build_response(msg, 400), src_addr)
                return
            if msg.method == "ACK" and transport == "UDP":
                invite_key = (*self._txn_key(msg, src_addr)[:-1], "INVITE")
                final = self._responses.get(invite_key)
                if final and final[1].status_code >= 300:
                    if get_header_tag(msg.get_header("To")) == get_header_tag(final[1].get_header("To")):
                        timer = self._awaiting_ack.pop(invite_key, None)
                        if timer:
                            timer.cancel()
                    return
            if msg.method != "ACK" and transport == "UDP":
                key = self._txn_key(msg, src_addr)
                cached = self._responses.get(key)
                if cached and time.monotonic() - cached[0] < 64.0:
                    self.send_response_via_stack(cached[1], src_addr)
                    return
                # No response yet for a forwarded non-INVITE. Absorb duplicates.
                branch = self.caller_branch_map.get((key[1], key[2]))
                txn = self.proxy_txns.get(branch or "")
                if txn and txn.method == msg.method and txn.caller_addr == src_addr:
                    return
            self._handle_request(msg, src_addr)
        else:
            self.stats["rx_responses"] += 1
            self.logger.info(
                "RX %s %s:%d -> %d %s | CSeq=%s | Call-ID=%s",
                transport,
                src_ip,
                src_port,
                msg.status_code,
                msg.reason_phrase,
                msg.get_header("CSeq") or "",
                msg.call_id(),
                extra={
                    "event": "sip_rx_resp",
                    "data": {
                        "proto": transport,
                        "src": f"{src_ip}:{src_port}",
                        "status": msg.status_code,
                        "cseq": msg.get_header("CSeq") or "",
                        "call_id": msg.call_id(),
                    },
                },
            )
            self._handle_response(msg, src_addr)

    # --- Request Router ---------------------------------------------------

    def _handle_request(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        method = req.method
        if method == "REGISTER":
            self._handle_register(req, src_addr)
        elif method == "OPTIONS":
            self._handle_options(req, src_addr)
        elif method == "INVITE":
            self._handle_invite(req, src_addr)
        elif method == "ACK":
            self._handle_ack(req, src_addr)
        elif method == "CANCEL":
            self._handle_cancel(req, src_addr)
        elif method in ("BYE", "UPDATE", "INFO", "REFER"):
            self._handle_in_dialog_request(req, src_addr)
        elif method == "MESSAGE":
            self._handle_message(req, src_addr)
        elif method in ("SUBSCRIBE", "NOTIFY", "PUBLISH"):
            # There is no subscription store, event state or NOTIFY engine.
            self._method_not_allowed(req, src_addr, ALLOW_METHODS)
        else:
            resp = build_response(
                req,
                501,
                to_tag=self._new_tag(),
                extra_headers=[("Allow", ALLOW_METHODS)],
            )
            self.send_response_via_stack(resp, src_addr)

    # --- REGISTER + Digest MD5 Auth ---------------------------------------

    def _issue_auth_challenge(
        self,
        req: SipMessage,
        src_addr: Tuple[str, int, str],
        stale: bool = False,
    ) -> None:
        nonce = secrets.token_hex(16)
        self.nonces[nonce] = time.monotonic()
        stale_part = ", stale=true" if stale else ""
        challenge = (
            f'Digest realm="{self.config.realm}", '
            f'nonce="{nonce}", algorithm=MD5{stale_part}'
        )
        resp = build_response(
            req,
            401,
            "Unauthorized",
            to_tag=self._new_tag(),
            extra_headers=[("WWW-Authenticate", challenge)],
        )
        self.send_response_via_stack(resp, src_addr)

    def _handle_register(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        to_hdr = req.get_header("To")
        if not to_hdr:
            self.send_response_via_stack(
                build_response(req, 400, "Missing To Header", to_tag=self._new_tag()),
                src_addr,
            )
            return

        to_uri = parse_sip_uri(parse_name_addr(to_hdr).uri)
        aor_user = (to_uri.user or "").strip().lower()
        if not aor_user:
            self.send_response_via_stack(
                build_response(req, 400, "Missing AOR User", to_tag=self._new_tag()),
                src_addr,
            )
            return

        # Step 1: Verify Digest MD5 Authorization
        auth_hdr = req.get_header("Authorization")
        if not auth_hdr:
            self._issue_auth_challenge(req, src_addr, stale=False)
            return

        scheme, params = parse_auth_header(auth_hdr)
        if scheme.lower() != "digest":
            self._issue_auth_challenge(req, src_addr, stale=False)
            return

        username = params.get("username", "")
        realm = params.get("realm", "")
        nonce = params.get("nonce", "")
        digest_uri = params.get("uri", "")
        client_response = params.get("response", "").lower()
        qop = params.get("qop")
        nc = params.get("nc")
        cnonce = params.get("cnonce")

        # Single-domain teaching registrar: no third-party registration.
        if (username.lower() != aor_user or digest_uri != req.request_uri or
                params.get("algorithm", "MD5").upper() != "MD5" or
                not re.fullmatch(r"[0-9a-f]{32}", client_response) or
                (qop is not None and (qop != "auth" or not cnonce or
                                      not re.fullmatch(r"[0-9a-fA-F]{8}", nc or "")))):
            self.send_response_via_stack(build_response(req, 403, to_tag=self._new_tag()), src_addr)
            return

        # Validate nonce freshness
        nonce_ts = self.nonces.get(nonce)
        if nonce_ts is None or (time.monotonic() - nonce_ts) > self.config.nonce_ttl:
            self._issue_auth_challenge(req, src_addr, stale=True)
            return

        # Look up account password (case-insensitive username fallback)
        password = self.config.accounts.get(username)
        if password is None:
            password = self.config.accounts.get(username.lower())
        if password is None or realm != self.config.realm:
            self.logger.warning(
                "REGISTER auth rejected: unknown user=%s or realm=%s", username, realm
            )
            self.send_response_via_stack(
                build_response(req, 403, "Forbidden", to_tag=self._new_tag()),
                src_addr,
            )
            return

        expected = compute_digest_response(
            username=username,
            realm=realm,
            password=password,
            method="REGISTER",
            uri=digest_uri,
            nonce=nonce,
            qop=qop,
            nc=nc,
            cnonce=cnonce,
        )
        if not secrets.compare_digest(expected.lower(), client_response):
            self.logger.warning("REGISTER Digest MD5 mismatch for user=%s", username)
            self.send_response_via_stack(
                build_response(req, 403, "Forbidden", to_tag=self._new_tag()),
                src_addr,
            )
            return

        # Step 2: Process Contact bindings & Expires
        src_ip, src_port, transport = src_addr
        hdr_expires_raw = req.get_header("Expires")
        if hdr_expires_raw is not None and not re.fullmatch(r"[0-9]{1,10}", hdr_expires_raw):
            self.send_response_via_stack(build_response(req, 400, to_tag=self._new_tag()), src_addr)
            return
        default_expires = (
            int(hdr_expires_raw.strip())
            if hdr_expires_raw and hdr_expires_raw.strip().isdigit()
            else 300
        )
        default_expires = max(0, min(default_expires, 3600))

        contacts = req.get_contacts()
        extra_headers: List[Tuple[str, str]] = [
            ("Date", formatdate(usegmt=True)),
        ]

        if not contacts:
            # Query current bindings (RFC 3261 Section 10.2.3)
            existing = self.registrations.get(aor_user)
            if existing and not existing.is_expired():
                rem = max(1, int(existing.expires_at - time.monotonic()))
                extra_headers.append(
                    ("Contact", f"<{existing.contact_uri}>;expires={rem}")
                )
            self.send_response_via_stack(
                build_response(
                    req, 200, "OK", to_tag=self._new_tag(), extra_headers=extra_headers
                ),
                src_addr,
            )
            return

        # One binding per extension. Reject ambiguous batches before modifying it.
        prior = self._lookup_registration(aor_user)
        if len(contacts) != 1 or ("*" in contacts and default_expires != 0):
            self.send_response_via_stack(build_response(req, 400, to_tag=self._new_tag()), src_addr)
            return
        if prior and prior.call_id == req.call_id() and prior.cseq >= req.get_cseq()[0]:
            self.send_response_via_stack(build_response(req, 500, to_tag=self._new_tag()), src_addr)
            return
        new_binding: Optional[RegistrationBinding] = None
        response_contacts: List[str] = []

        for raw_contact in contacts:
            na = parse_name_addr(raw_contact)
            if na.is_star:
                if default_expires == 0:
                    self.registrations.pop(aor_user, None)
                    self.logger.info("Unregistered all contacts for %s", aor_user)
                continue

            c_exp_str = na.params.get("expires")
            if (not na.uri.lower().startswith("sip:") or not parse_sip_uri(na.uri).host or
                    (c_exp_str is not None and not re.fullmatch(r"[0-9]{1,10}", c_exp_str))):
                self.send_response_via_stack(build_response(req, 400, to_tag=self._new_tag()), src_addr)
                return
            if c_exp_str is not None and c_exp_str.isdigit():
                c_expires = max(0, min(int(c_exp_str), 3600))
            else:
                c_expires = default_expires

            if c_expires == 0:
                existing = self.registrations.get(aor_user)
                if existing and existing.contact_uri == na.uri:
                    self.registrations.pop(aor_user, None)
                    self.logger.info(
                        "Unregistered %s (contact=%s)", aor_user, na.uri
                    )
                elif existing:
                    rem = max(1, int(existing.expires_at - time.monotonic()))
                    response_contacts.append(f"<{existing.contact_uri}>;expires={rem}")
            else:
                binding = RegistrationBinding(
                    aor_user=aor_user,
                    contact_uri=na.uri,
                    source_ip=src_ip,
                    source_port=src_port,
                    transport=transport,
                    expires_at=time.monotonic() + c_expires,
                    expires_duration=c_expires,
                    call_id=req.call_id(),
                    user_agent=req.get_header("User-Agent") or "",
                    cseq=req.get_cseq()[0],
                )
                self.registrations[aor_user] = binding
                new_binding = binding
                response_contacts.append(f"<{na.uri}>;expires={c_expires}")

        for rc in response_contacts:
            extra_headers.append(("Contact", rc))
        if new_binding is not None:
            extra_headers.append(("Expires", str(new_binding.expires_duration)))
            self.stats["registers_ok"] += 1
            self.logger.info(
                "Registered user=%s contact=%s real_addr=%s:%d (%s) expires=%ds",
                aor_user,
                new_binding.contact_uri,
                src_ip,
                src_port,
                transport,
                new_binding.expires_duration,
                extra={
                    "event": "registered",
                    "data": {
                        "user": aor_user,
                        "contact": new_binding.contact_uri,
                        "addr": f"{src_ip}:{src_port}",
                        "transport": transport,
                        "expires": new_binding.expires_duration,
                    },
                },
            )
        elif not response_contacts:
            extra_headers.append(("Expires", "0"))

        resp = build_response(
            req, 200, "OK", to_tag=self._new_tag(), extra_headers=extra_headers
        )
        self.send_response_via_stack(resp, src_addr)

        # Immediately send OPTIONS keep-alive ping (matches BUPT slide 80 Freeiris2!)
        if new_binding is not None and self.config.send_immediate_options:
            self.send_options_ping(new_binding)

    # --- OPTIONS Keep-Alive & Incoming OPTIONS ----------------------------

    def send_options_ping(self, binding: RegistrationBinding) -> None:
        adv_ip = self.advertised_ip_for(binding.source_ip)
        branch = self._new_branch("opt")
        call_id = f"opt-{secrets.token_hex(8)}@{adv_ip}"
        cseq_num = self._options_cseq
        self._options_cseq += 1

        msg = SipMessage(
            is_request=True,
            method="OPTIONS",
            request_uri=binding.contact_uri,
            headers=[
                (
                    "Via",
                    f"SIP/2.0/{binding.transport} {adv_ip}:{self.bound_port};branch={branch};rport",
                ),
                ("Max-Forwards", "70"),
                (
                    "From",
                    f'"BUPT-SIP-Server" <sip:bupt-server@{adv_ip}:{self.bound_port}>;tag={self._new_tag("opt")}',
                ),
                ("To", f"<sip:{binding.aor_user}@{adv_ip}>"),
                ("Contact", f"<sip:bupt-server@{adv_ip}:{self.bound_port}>"),
                ("Call-ID", call_id),
                ("CSeq", f"{cseq_num} OPTIONS"),
                ("User-Agent", SERVER_NAME),
                ("Accept", "application/sdp"),
                ("Content-Length", "0"),
            ],
        )
        binding.last_options_sent = time.monotonic()
        self.local_uac_txns[branch] = {
            "kind": "options",
            "user": binding.aor_user,
            "binding": binding,
            "flow": (binding.source_ip, binding.source_port, binding.transport),
            "identity": (call_id, msg.get_cseq()),
            "sent_at": binding.last_options_sent,
        }
        self.stats["options_sent"] += 1
        self.send_message(
            msg, binding.source_ip, binding.source_port, binding.transport
        )

    def _handle_options(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        ruri = parse_sip_uri(req.request_uri)
        target_user = (ruri.user or "").strip().lower()
        # Server self-check or IVR OPTIONS -> answer locally
        if not target_user or target_user == "bupt-server" or target_user == self.config.ivr_extension.lower():
            resp = build_response(
                req,
                200,
                "OK",
                to_tag=self._new_tag(),
                extra_headers=[
                    ("Allow", IVR_METHODS if target_user == self.config.ivr_extension.lower() else ALLOW_METHODS),
                    ("Accept", "application/sdp"),
                ],
            )
            self.send_response_via_stack(resp, src_addr)
            return

        if not self._check_and_decrement_max_forwards(req, src_addr):
            return
        # Proxy OPTIONS only to a registered target.
        binding = self._lookup_registration(target_user)
        if binding is None:
            resp = build_response(
                req,
                404,
                "Not Found",
                to_tag=self._new_tag(),
            )
            self.send_response_via_stack(resp, src_addr)
            return

        self._proxy_request_to_target(
            req,
            src_addr,
            target_uri=binding.contact_uri,
            target_addr=(binding.source_ip, binding.source_port, binding.transport),
            add_record_route=False,
        )

    # --- INVITE & Built-in IVR (12345) ------------------------------------

    def _lookup_registration(self, user: str) -> Optional[RegistrationBinding]:
        binding = self.registrations.get(user.strip().lower())
        if binding is None:
            return None
        if binding.is_expired():
            self.registrations.pop(user.strip().lower(), None)
            return None
        return binding

    def _handle_invite(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        cid = req.call_id()
        to_tag = get_header_tag(req.get_header("To"))

        if cid in self.ivr_pending:
            self.send_response_via_stack(build_response(req, 491, "Request Pending"), src_addr)
            return
        # 1. Check if this is an in-dialog re-INVITE to an active IVR session
        if cid in self.ivr_sessions:
            self._handle_ivr_reinvite(req, src_addr, self.ivr_sessions[cid])
            return

        ruri = parse_sip_uri(req.request_uri)
        target_user = (ruri.user or "").strip().lower()

        # 2. Initial INVITE to built-in IVR 12345
        if not to_tag and target_user == self.config.ivr_extension.lower():
            self._start_ivr_call(req, src_addr)
            return

        # 3. Check Max-Forwards
        if not self._check_and_decrement_max_forwards(req, src_addr):
            return

        # 4. Absorb INVITE retransmission for an existing proxy transaction
        vias = req.get_vias()
        caller_branch = parse_via(vias[0]).get_param("branch") if vias else ""
        if caller_branch and (cid, caller_branch) in self.caller_branch_map:
            self.send_response_via_stack(build_response(req, 100, "Trying"), src_addr)
            return

        # 5. In-dialog re-INVITE (Hold / Resume / Video upgrade)
        if to_tag:
            self._strip_local_routes(req)
            target_uri, target_addr = self._resolve_in_dialog_target(req, src_addr)
            if target_addr is None:
                self.send_response_via_stack(
                    build_response(req, 481, to_tag=to_tag),
                    src_addr,
                )
                return

            # Send 100 Trying upstream before forwarding re-INVITE
            self.send_response_via_stack(build_response(req, 100, "Trying"), src_addr)
            self._proxy_request_to_target(
                req,
                src_addr,
                target_uri=target_uri,
                target_addr=target_addr,
                add_record_route=False,
            )
            return

        # 6. Initial INVITE to another registered user
        self._strip_local_routes(req)
        binding = self._lookup_registration(target_user)
        if binding is None:
            self.logger.info("INVITE target user '%s' not registered -> 404", target_user)
            self.send_response_via_stack(
                build_response(req, 404, "Not Found", to_tag=self._new_tag()),
                src_addr,
            )
            return

        # Send 100 Trying to caller immediately
        self.send_response_via_stack(build_response(req, 100, "Trying"), src_addr)

        # Record dialog state for reliable in-dialog routing
        from_hdr = req.get_header("From") or ""
        from_na = parse_name_addr(from_hdr)
        caller_user = (parse_sip_uri(from_na.uri).user or "").strip().lower()
        caller_contacts = req.get_contacts()
        caller_contact = (
            parse_name_addr(caller_contacts[0]).uri if caller_contacts else from_na.uri
        )
        caller_tag = from_na.params.get("tag") or ""

        callee_addr = (binding.source_ip, binding.source_port, binding.transport)
        self.dialogs[cid] = DialogState(
            call_id=cid,
            caller_user=caller_user,
            callee_user=target_user,
            caller_addr=src_addr,
            callee_addr=callee_addr,
            caller_contact=caller_contact,
            callee_contact=binding.contact_uri,
            caller_tag=caller_tag,
        )

        self.stats["invites_proxied"] += 1
        self._proxy_request_to_target(
            req,
            src_addr,
            target_uri=binding.contact_uri,
            target_addr=callee_addr,
            add_record_route=True,
        )

    # --- Built-in IVR (12345) UAS Implementation --------------------------

    def _ivr_contact(self, address: str, transport: str) -> str:
        suffix = ";transport=tcp" if transport.upper() == "TCP" else ""
        return f"<sip:{self.config.ivr_extension}@{address}:{self.bound_port}{suffix}>"

    def _start_ivr_call(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        cid = req.call_id()
        # Handle INVITE retransmission for existing IVR call
        if cid in self.ivr_sessions:
            return

        adv_ip = self.advertised_ip_for(src_addr[0])
        try:
            offer = parse_sdp(req.body)
            build_ivr_sdp_answer(adv_ip, 1, offer, 1)
        except ValueError:
            self.send_response_via_stack(build_response(req, 488, to_tag=self._new_tag("ivr")), src_addr)
            return
        self.stats["ivr_calls"] += 1
        local_tag = self._new_tag("ivr")
        remote_tag = get_header_tag(req.get_header("From")) or ""

        # 1. 100 Trying
        self.send_response_via_stack(build_response(req, 100, "Trying"), src_addr)

        # 2. 180 Ringing
        ringing = build_response(
            req,
            180,
            "Ringing",
            to_tag=local_tag,
            extra_headers=[
                ("Contact", self._ivr_contact(adv_ip, src_addr[2])),
            ],
        )
        self.send_response_via_stack(ringing, src_addr)

        if self.loop is not None:
            task = self.loop.create_task(
                self._complete_ivr_answer(req, src_addr, local_tag, remote_tag, adv_ip, offer)
            )
            self.ivr_pending[cid] = (task, req, local_tag, src_addr)

    async def _complete_ivr_answer(
        self,
        req: SipMessage,
        src_addr: Tuple[str, int, str],
        local_tag: str,
        remote_tag: str,
        adv_ip: str,
        offer: ParsedSdp,
    ) -> None:
        cid = req.call_id()
        session = None
        try:
            if self.config.ivr_ring_ms > 0:
                await asyncio.sleep(self.config.ivr_ring_ms / 1000.0)

            assert self.loop is not None
            bind_ip = "127.0.0.1" if adv_ip.startswith("127.") else "0.0.0.0"

            session = IvrSession(
                call_id=cid,
                local_tag=local_tag,
                remote_tag=remote_tag,
                caller_sip_addr=src_addr,
                payload_type=0,
                remote_rtp_addr=None,
                local_rtp_port=0,
            )

            rtp_proto = IvrRtpProtocol(session)
            rtp_transport, _ = await self.loop.create_datagram_endpoint(
                lambda: rtp_proto,
                local_addr=(bind_ip, 0),
            )
            sock = rtp_transport.get_extra_info("socket")
            local_rtp_port = sock.getsockname()[1]
            session.rtp_transport = rtp_transport  # type: ignore[assignment]
            session.local_rtp_port = local_rtp_port

            sdp_bytes, audio_pt, remote_rtp_addr, answer_dir = build_ivr_sdp_answer(
                local_ip=adv_ip,
                local_rtp_port=local_rtp_port,
                offer=offer,
                session_id=session.sdp_session_id, version=session.sdp_version,
            )
            session.payload_type = audio_pt
            session.remote_rtp_addr = remote_rtp_addr
            session.direction = answer_dir
            session.last_invite_seq = req.get_cseq()[0]

            self.ivr_sessions[cid] = session
            session.rtp_task = self.loop.create_task(self._ivr_rtp_loop(session))

            ok_resp = build_response(
                req,
                200,
                "OK",
                to_tag=local_tag,
                extra_headers=[
                    (
                        "Contact",
                        self._ivr_contact(adv_ip, src_addr[2]),
                    ),
                    ("Allow", IVR_METHODS),
                ],
                body=sdp_bytes,
                content_type="application/sdp",
            )
            self._send_ivr_answer(session, ok_resp)
            self.logger.info(
                "IVR %s answered Call-ID=%s | local_rtp=%s:%d | remote_rtp=%s | PT=%d",
                self.config.ivr_extension,
                cid,
                adv_ip,
                local_rtp_port,
                remote_rtp_addr,
                audio_pt,
                extra={
                    "event": "ivr_answered",
                    "data": {
                        "call_id": cid,
                        "local_rtp_port": local_rtp_port,
                        "remote_rtp": f"{remote_rtp_addr[0]}:{remote_rtp_addr[1]}"
                        if remote_rtp_addr
                        else None,
                        "payload_type": audio_pt,
                    },
                },
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.ivr_sessions.pop(cid, None)
            if session:
                await session.stop()
            self.logger.exception("IVR answer failed for Call-ID=%s: %s", cid, exc)
            self.send_response_via_stack(
                build_response(req, 500, "IVR Internal Error", to_tag=local_tag),
                src_addr,
            )
        finally:
            pending = self.ivr_pending.get(cid)
            if pending and pending[0] is asyncio.current_task():
                self.ivr_pending.pop(cid, None)

    def _send_ivr_answer(self, session: IvrSession, answer: SipMessage) -> None:
        # RFC 3261 §13.3.1.4: 2xx is retransmitted by the UAS until its ACK.
        if session.answer_retry:
            session.answer_retry.cancel()
        session.confirmed = False
        deadline = time.monotonic() + 32.0

        def transmit(delay: float) -> None:
            if (not self._running or not self.loop or session.confirmed or
                    self.ivr_sessions.get(session.call_id) is not session):
                return
            if time.monotonic() >= deadline:
                self.ivr_sessions.pop(session.call_id, None)
                self.loop.create_task(session.stop())
                return
            self.send_response_via_stack(answer, session.caller_sip_addr)
            session.answer_retry = self.loop.call_later(delay, transmit, min(4.0, delay * 2))

        transmit(0.5)

    @staticmethod
    def _ivr_dialog_matches(req: SipMessage, session: IvrSession) -> bool:
        return (get_header_tag(req.get_header("To")) == session.local_tag and
                (get_header_tag(req.get_header("From")) or "") == session.remote_tag)

    def _handle_ivr_reinvite(
        self,
        req: SipMessage,
        src_addr: Tuple[str, int, str],
        session: IvrSession,
    ) -> None:
        adv_ip = self.advertised_ip_for(src_addr[0])
        if not self._ivr_dialog_matches(req, session):
            self.send_response_via_stack(build_response(req, 481), src_addr)
            return
        if req.get_cseq()[0] <= session.last_invite_seq:
            self.send_response_via_stack(build_response(req, 500), src_addr)
            return
        try:
            sdp_bytes, audio_pt, remote_rtp_addr, answer_dir = build_ivr_sdp_answer(
                local_ip=adv_ip, local_rtp_port=session.local_rtp_port,
                offer=parse_sdp(req.body), session_id=session.sdp_session_id,
                version=session.sdp_version + 1,
            )
        except ValueError:
            self.send_response_via_stack(build_response(req, 488), src_addr)
            return
        session.sdp_version += 1
        session.last_invite_seq = req.get_cseq()[0]
        session.caller_sip_addr = src_addr
        session.payload_type = audio_pt
        session.remote_rtp_addr = remote_rtp_addr
        session.direction = answer_dir
        session.echo_queue.clear()
        session.samples.clear()
        session.last_activity = time.monotonic()

        ok_resp = build_response(
            req,
            200,
            "OK",
            to_tag=session.local_tag,
            extra_headers=[
                (
                    "Contact",
                    self._ivr_contact(adv_ip, src_addr[2]),
                ),
            ],
            body=sdp_bytes,
            content_type="application/sdp",
        )
        self._send_ivr_answer(session, ok_resp)

    async def _ivr_rtp_loop(self, session: IvrSession) -> None:
        """
        Stream RFC 3550 20ms G.711 RTP packets to the caller.
        Plays the welcome 440Hz/880Hz chime first, then echoes incoming caller
        audio when present or continues the gentle 440Hz/880Hz test tone.
        """
        frame_idx = 0
        welcome_frames = 80  # First 1.6s always plays crisp welcome chime
        next_tick = time.monotonic()

        try:
            while self._running and session.call_id in self.ivr_sessions:
                if (
                    session.direction in ("sendrecv", "sendonly")
                    and session.remote_rtp_addr is not None
                    and session.rtp_transport is not None
                    and not session.rtp_transport.is_closing()
                ):
                    if frame_idx >= welcome_frames and session.echo_queue:
                        payload = session.echo_queue.popleft()
                    else:
                        tone_frames = _PCMU_TONE_FRAMES if session.payload_type == 0 else _PCMA_TONE_FRAMES
                        payload = tone_frames[frame_idx % len(tone_frames)]

                    marker = 0x80 if session.tx_packets == 0 else 0x00
                    rtp_header = struct.pack(
                        "!BBHII",
                        0x80,  # V=2, P=0, X=0, CC=0
                        marker | (session.payload_type & 0x7F),
                        session.seq & 0xFFFF,
                        session.timestamp & 0xFFFFFFFF,
                        session.ssrc & 0xFFFFFFFF,
                    )
                    try:
                        session.rtp_transport.sendto(
                            rtp_header + payload, session.remote_rtp_addr
                        )
                    except OSError:
                        pass

                    session.seq = (session.seq + 1) & 0xFFFF
                    session.timestamp = (session.timestamp + 160) & 0xFFFFFFFF
                    session.tx_packets += 1
                    frame_idx += 1

                next_tick += 0.020
                delay = next_tick - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                else:
                    next_tick = time.monotonic()
                    await asyncio.sleep(0.005)
        except asyncio.CancelledError:
            raise

    # --- ACK, CANCEL, BYE, UPDATE, INFO, REFER, MESSAGE, PRESENCE ---------

    def _handle_ack(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        cid = req.call_id()

        # 1. ACK for IVR 12345
        if cid in self.ivr_sessions:
            session = self.ivr_sessions[cid]
            if not self._ivr_dialog_matches(req, session) or req.get_cseq()[0] != session.last_invite_seq:
                return
            session.confirmed = True
            if session.answer_retry:
                session.answer_retry.cancel()
                session.answer_retry = None
            session.last_activity = time.monotonic()
            self.logger.debug("IVR %s received ACK for Call-ID=%s", self.config.ivr_extension, cid)
            return

        # 2. Check if this ACK is a hop-by-hop ACK for a non-2xx final response
        vias = req.get_vias()
        if vias:
            caller_branch = parse_via(vias[0]).get_param("branch") or ""
            srv_branch = self.caller_branch_map.get((cid, caller_branch))
            if srv_branch:
                txn = self.proxy_txns.get(srv_branch)
                if txn and txn.final_status is not None and txn.final_status >= 300:
                    self.logger.debug(
                        "Consumed hop-by-hop ACK for %d on Call-ID=%s",
                        txn.final_status,
                        cid,
                    )
                    return

        # Local final errors (e.g. 404, 488) also consume their non-2xx ACK.
        if cid not in self.dialogs:
            return
        # 3. End-to-end ACK for 2xx follows the established dialog.
        if not self._check_and_decrement_max_forwards(req, src_addr, send_error=False):
            return
        self._strip_local_routes(req)
        target_uri, target_addr = self._resolve_in_dialog_target(req, src_addr)
        if target_addr is None:
            self.logger.warning("Could not resolve ACK target for Call-ID=%s", cid)
            return

        fwd = req.clone()
        fwd.request_uri = target_uri
        adv_ip = self.advertised_ip_for(target_addr[0])
        server_via = (
            f"SIP/2.0/{target_addr[2]} {adv_ip}:{self.bound_port};"
            f"branch={self._new_branch('ack')};rport"
        )
        fwd.set_vias([server_via] + fwd.get_vias())
        self.send_message(fwd, target_addr[0], target_addr[1], target_addr[2])

    def _handle_cancel(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        cid = req.call_id()

        # 1. CANCEL pending IVR call before 200 OK (RFC 3261 Section 9.2)
        pending_ivr = self.ivr_pending.get(cid)
        if pending_ivr is not None:
            task, orig_inv, local_tag, inv_src_addr = pending_ivr
            if self._txn_key(req, src_addr)[:-1] != self._txn_key(orig_inv, inv_src_addr)[:-1]:
                self.send_response_via_stack(build_response(req, 481, to_tag=self._new_tag()), src_addr)
                return
            self.ivr_pending.pop(cid, None)
            task.cancel()
            self.send_response_via_stack(
                build_response(req, 200, "OK", to_tag=local_tag),
                src_addr,
            )
            self.send_response_via_stack(
                build_response(orig_inv, 487, "Request Terminated", to_tag=local_tag),
                inv_src_addr,
            )
            return

        # 2. Look up matching proxied INVITE transaction by (Call-ID, caller_branch)
        vias = req.get_vias()
        caller_branch = parse_via(vias[0]).get_param("branch") if vias else ""
        srv_branch = self.caller_branch_map.get((cid, caller_branch or ""))
        txn = self.proxy_txns.get(srv_branch) if srv_branch else None

        if (txn is None or txn.method != "INVITE" or txn.caller_addr != src_addr or
                txn.original_request.get_cseq()[0] != req.get_cseq()[0]):
            self.send_response_via_stack(
                build_response(req, 481, to_tag=self._new_tag()),
                src_addr,
            )
            return

        # RFC 3261 Section 16.10: Immediately answer CANCEL with 200 OK hop-by-hop
        self.send_response_via_stack(
            build_response(req, 200, "OK", to_tag=self._new_tag()),
            src_addr,
        )

        if txn.final_status is not None:
            return

        txn.cancelled = True
        # RFC 3261 §9.1. Our 100 Trying does not mean the next hop has
        # received the INVITE. Queue CANCEL until a downstream 1xx arrives.
        if txn.provisional:
            self._send_cancel(txn)

    def _send_cancel(self, txn: ProxyTransaction) -> None:
        if txn.cancel_sent is not None or txn.final_status is not None:
            return
        txn.cancel_sent = time.monotonic()
        # Construct hop-by-hop CANCEL with SAME branch and Request-URI as forwarded INVITE
        cseq_num, _ = txn.original_request.get_cseq()
        fwd_inv = txn.forwarded_request
        cancel_headers: List[Tuple[str, str]] = []
        fwd_vias = fwd_inv.get_vias()
        if fwd_vias:
            cancel_headers.append(("Via", fwd_vias[0]))
        cancel_headers.append(("Max-Forwards", "70"))
        for hdr_name in ("From", "To", "Call-ID"):
            val = fwd_inv.get_header(hdr_name)
            if val:
                cancel_headers.append((hdr_name, val))
        cancel_headers.append(("CSeq", f"{cseq_num} CANCEL"))
        cancel_headers.append(("Content-Length", "0"))

        cancel_msg = SipMessage(
            is_request=True,
            method="CANCEL",
            request_uri=fwd_inv.request_uri,
            headers=cancel_headers,
        )
        # Track CANCEL branch locally so 200 OK to CANCEL is consumed hop-by-hop
        key = f"CANCEL:{txn.server_branch}"
        info = {"kind": "cancel", "sent_at": txn.cancel_sent,
                "flow": txn.callee_addr, "identity": (txn.call_id, cancel_msg.get_cseq())}
        self.local_uac_txns[key] = info

        def transmit(delay: float) -> None:
            if (not self._running or not self.loop or self.local_uac_txns.get(key) is not info or
                    txn.final_status is not None or time.monotonic() - info["sent_at"] >= 32.0):
                self.local_uac_txns.pop(key, None)
                return
            self.send_message(cancel_msg, *txn.callee_addr)
            if txn.callee_addr[2] == "UDP":
                info["retry"] = self.loop.call_later(delay, transmit, min(delay * 2, 4.0))

        transmit(0.5)

    def _handle_in_dialog_request(
        self, req: SipMessage, src_addr: Tuple[str, int, str]
    ) -> None:
        cid = req.call_id()

        # 1. Built-in IVR 12345 dialog handling (BYE / INFO / UPDATE)
        if cid in self.ivr_sessions:
            session = self.ivr_sessions[cid]
            if not self._ivr_dialog_matches(req, session):
                self.send_response_via_stack(build_response(req, 481), src_addr)
                return
            if req.method == "BYE":
                self.ivr_sessions.pop(cid, None)
                if self.loop is not None:
                    self.loop.create_task(session.stop())
                self.send_response_via_stack(
                    build_response(req, 200, "OK", to_tag=session.local_tag),
                    src_addr,
                )
                self.logger.info(
                    "IVR %s BYE completed Call-ID=%s (tx_rtp=%d, rx_rtp=%d)",
                    self.config.ivr_extension,
                    cid,
                    session.tx_packets,
                    session.rx_packets,
                    extra={
                        "event": "ivr_bye",
                        "data": {
                            "call_id": cid,
                            "tx_rtp": session.tx_packets,
                            "rx_rtp": session.rx_packets,
                        },
                    },
                )
                return

            if req.method == "UPDATE" and req.body:
                self.send_response_via_stack(build_response(req, 488), src_addr)
                return
            if req.method != "UPDATE":
                self._method_not_allowed(req, src_addr, IVR_METHODS)
                return
            # UPDATE without an SDP offer
            session.last_activity = time.monotonic()
            self.send_response_via_stack(
                build_response(req, 200, "OK", to_tag=session.local_tag),
                src_addr,
            )
            return

        # 2. Proxy in-dialog request (BYE, UPDATE, INFO, REFER)
        if not self._check_and_decrement_max_forwards(req, src_addr):
            return

        self._strip_local_routes(req)
        target_uri, target_addr = self._resolve_in_dialog_target(req, src_addr)
        if target_addr is None:
            status = 481 if req.method == "BYE" else 404
            self.send_response_via_stack(
                build_response(req, status, to_tag=self._new_tag()),
                src_addr,
            )
            return

        self._proxy_request_to_target(
            req,
            src_addr,
            target_uri=target_uri,
            target_addr=target_addr,
            add_record_route=False,
        )

    def _handle_message(self, req: SipMessage, src_addr: Tuple[str, int, str]) -> None:
        """RFC 3428 SIP Instant Messaging router."""
        if not self._check_and_decrement_max_forwards(req, src_addr):
            return

        self._strip_local_routes(req)
        ruri = parse_sip_uri(req.request_uri)
        target_user = (ruri.user or "").strip().lower()
        if not target_user:
            to_hdr = req.get_header("To")
            if to_hdr:
                target_user = (
                    parse_sip_uri(parse_name_addr(to_hdr).uri).user or ""
                ).strip().lower()

        # The echo endpoint has no text inbox. A 200 would incorrectly make
        # a sending client report successful MESSAGE delivery.
        if target_user == self.config.ivr_extension.lower():
            self._method_not_allowed(req, src_addr, IVR_METHODS)
            return

        binding = self._lookup_registration(target_user)
        if binding is None:
            # Try dialog fallback if MESSAGE is sent in-dialog
            target_uri, target_addr = self._resolve_in_dialog_target(req, src_addr)
            if target_addr is None:
                self.send_response_via_stack(
                    build_response(req, 404, "Not Found", to_tag=self._new_tag()),
                    src_addr,
                )
                return
        else:
            target_uri = binding.contact_uri
            target_addr = (binding.source_ip, binding.source_port, binding.transport)

        self.stats["messages_proxied"] += 1
        self._proxy_request_to_target(
            req,
            src_addr,
            target_uri=target_uri,
            target_addr=target_addr,
            add_record_route=False,
        )

    def _method_not_allowed(self, req: SipMessage, src_addr: Tuple[str, int, str], allowed: str) -> None:
        self.send_response_via_stack(
            build_response(req, 405, to_tag=get_header_tag(req.get_header("To")) or self._new_tag(),
                           extra_headers=[("Allow", allowed)]), src_addr,
        )

    # --- Stateful Proxy Forwarding & Response Routing ---------------------

    def _check_and_decrement_max_forwards(
        self,
        req: SipMessage,
        src_addr: Tuple[str, int, str],
        send_error: bool = True,
    ) -> bool:
        values = req.get_headers("Max-Forwards")
        if not values:
            req.set_header("Max-Forwards", "70")
            return True
        raw = values[0].strip()
        if len(values) != 1 or not re.fullmatch(r"[0-9]{1,3}", raw) or int(raw) > 255:
            status = 400
        elif int(raw) == 0:
            status = 483
        else:
            req.set_header("Max-Forwards", str(int(raw) - 1))
            return True
        if send_error:
            self.send_response_via_stack(build_response(req, status, to_tag=self._new_tag()), src_addr)
        return False

    def _strip_local_routes(self, req: SipMessage) -> None:
        routes = req.get_routes()
        changed = False
        while routes:
            na = parse_name_addr(routes[0])
            if self.is_local_uri(na.uri):
                routes.pop(0)
                changed = True
            else:
                break
        if changed:
            req.set_routes(routes)

    def _resolve_in_dialog_target(
        self, req: SipMessage, src_addr: Tuple[str, int, str]
    ) -> Tuple[str, Optional[Tuple[str, int, str]]]:
        """One registrar domain and one call leg per endpoint. No external relay."""
        dlg = self.dialogs.get(req.call_id())
        if dlg is None or dlg.ended_at is not None or req.get_routes():
            return req.request_uri, None
        from_tag = get_header_tag(req.get_header("From")) or ""
        to_tag = get_header_tag(req.get_header("To")) or ""
        if (from_tag, to_tag) == (dlg.caller_tag, dlg.callee_tag):
            contact, target = dlg.callee_contact, dlg.callee_addr
        elif (from_tag, to_tag) == (dlg.callee_tag, dlg.caller_tag):
            contact, target = dlg.caller_contact, dlg.caller_addr
        else:
            return req.request_uri, None
        return (contact if self.is_local_uri(req.request_uri) else req.request_uri), target

    def _proxy_request_to_target(
        self,
        req: SipMessage,
        src_addr: Tuple[str, int, str],
        target_uri: str,
        target_addr: Tuple[str, int, str],
        add_record_route: bool = True,
    ) -> ProxyTransaction:
        fwd = req.clone()
        fwd.request_uri = target_uri

        callee_ip, callee_port, callee_proto = target_addr
        caller_ip, _, caller_proto = src_addr
        adv_ip_callee = self.advertised_ip_for(callee_ip)

        vias = fwd.get_vias()
        caller_branch = parse_via(vias[0]).get_param("branch") if vias else ""
        server_branch = self._new_branch("pxy")
        server_via = (
            f"SIP/2.0/{callee_proto} {adv_ip_callee}:{self.bound_port};"
            f"branch={server_branch};rport"
        )
        fwd.set_vias([server_via] + vias)

        if add_record_route:
            rr_entries: List[str] = []
            adv_ip_caller = self.advertised_ip_for(caller_ip)
            if callee_proto != caller_proto or adv_ip_callee != adv_ip_caller:
                # RFC 5658 double Record-Route when bridging UDP <-> TCP or cross-interface (LAN <-> loopback)
                tp_out = f";transport={callee_proto.lower()}" if callee_proto != "UDP" else ""
                tp_in = f";transport={caller_proto.lower()}" if caller_proto != "UDP" else ""
                rr_entries.append(f"<sip:{adv_ip_callee}:{self.bound_port};lr{tp_out}>")
                rr_entries.append(f"<sip:{adv_ip_caller}:{self.bound_port};lr{tp_in}>")
            else:
                tp = f";transport={callee_proto.lower()}" if callee_proto != "UDP" else ""
                rr_entries.append(f"<sip:{adv_ip_callee}:{self.bound_port};lr{tp}>")

            # Insert Record-Route right after Via headers
            existing = fwd.headers
            via_end = 0
            for idx, (k, _) in enumerate(existing):
                if canonical_header_name(k) == "via":
                    via_end = idx + 1
            rr_tuples = [("Record-Route", r) for r in rr_entries]
            fwd.headers = existing[:via_end] + rr_tuples + existing[via_end:]

        txn = ProxyTransaction(
            server_branch=server_branch,
            caller_branch=caller_branch or "",
            method=req.method,
            call_id=req.call_id(),
            caller_addr=src_addr,
            callee_addr=target_addr,
            original_request=req,
            forwarded_request=fwd,
        )
        self.proxy_txns[server_branch] = txn
        if caller_branch:
            self.caller_branch_map[(req.call_id(), caller_branch)] = server_branch

        self.send_message(fwd, callee_ip, callee_port, callee_proto)
        if self.loop:
            txn.retry = self.loop.call_later(0.5, self._advance_proxy, txn, 0.5)
        return txn

    def _advance_proxy(self, txn: ProxyTransaction, interval: float) -> None:
        """Single-target client transaction. No UDP INVITE retransmission after 1xx."""
        if not self._running or not self.loop or txn.final_status is not None:
            return
        invite = txn.method == "INVITE"
        waiting = invite and txn.provisional
        limit = 180.0 if waiting and txn.cancel_sent is None else 32.0
        elapsed = time.monotonic() - (txn.cancel_sent or txn.created_at)
        if elapsed >= limit:
            txn.final_status = 408
            self.send_response_via_stack(
                build_response(txn.original_request, 408, to_tag=self._new_tag()), txn.caller_addr)
            if invite and not get_header_tag(txn.original_request.get_header("To")):
                self.dialogs.pop(txn.call_id, None)
            return
        if txn.callee_addr[2] == "UDP" and not waiting and txn.cancel_sent is None:
            self.send_message(txn.forwarded_request, *txn.callee_addr)
        delay = min(4.0, interval * 2) if not invite else interval * 2
        if waiting or txn.callee_addr[2] == "TCP":
            delay = 4.0
        txn.retry = self.loop.call_later(min(limit - elapsed, delay), self._advance_proxy, txn, delay)

    def _send_hop_by_hop_ack(
        self, txn: ProxyTransaction, resp: SipMessage
    ) -> None:
        """RFC 3261 Section 17.1.1.3: Proxy sends ACK for downstream non-2xx INVITE responses."""
        fwd_inv = txn.forwarded_request
        cseq_num, _ = fwd_inv.get_cseq()
        ack_headers: List[Tuple[str, str]] = []
        fwd_vias = fwd_inv.get_vias()
        if fwd_vias:
            ack_headers.append(("Via", fwd_vias[0]))
        ack_headers.append(("Max-Forwards", "70"))
        from_hdr = fwd_inv.get_header("From")
        if from_hdr:
            ack_headers.append(("From", from_hdr))
        to_hdr = resp.get_header("To") or fwd_inv.get_header("To")
        if to_hdr:
            ack_headers.append(("To", to_hdr))
        cid = fwd_inv.get_header("Call-ID")
        if cid:
            ack_headers.append(("Call-ID", cid))
        ack_headers.append(("CSeq", f"{cseq_num} ACK"))
        ack_headers.append(("Content-Length", "0"))

        ack_msg = SipMessage(
            is_request=True,
            method="ACK",
            request_uri=fwd_inv.request_uri,
            headers=ack_headers,
        )
        self.send_message(ack_msg, *txn.callee_addr)

    def _handle_response(
        self, resp: SipMessage, src_addr: Tuple[str, int, str]
    ) -> None:
        vias = resp.get_vias()
        if not vias:
            self.logger.warning("Dropping response without Via header.")
            return

        top_via = parse_via(vias[0])
        branch = top_via.get_param("branch") or ""
        _, cseq_method = resp.get_cseq()

        # 1. Response to our own UAC OPTIONS keep-alive
        key = f"CANCEL:{branch}" if cseq_method == "CANCEL" else branch
        local_txn = self.local_uac_txns.get(key)
        if local_txn is not None:
            if (local_txn["flow"] != src_addr or resp.status_code < 200 or
                    local_txn["identity"] != (resp.call_id(), resp.get_cseq())):
                return
            if local_txn.get("retry"):
                local_txn["retry"].cancel()
            if local_txn.get("kind") == "options":
                user = local_txn.get("user", "")
                rtt_ms = (time.monotonic() - local_txn["sent_at"]) * 1000.0
                binding = self.registrations.get(user)
                if (binding is local_txn.get("binding") and binding and
                        200 <= resp.status_code < 300 and cseq_method == "OPTIONS"):
                    binding.last_options_ok = time.monotonic()
                self.logger.debug(
                    "OPTIONS keep-alive %d from %s (%.1f ms)",
                    resp.status_code,
                    user,
                    rtt_ms,
                )
            self.local_uac_txns.pop(key, None)
            return

        # 3. Proxied response -> strip our topmost Via
        txn = self.proxy_txns.get(branch)

        if (txn is None or txn.call_id != resp.call_id() or src_addr != txn.callee_addr or
                txn.forwarded_request.get_cseq() != resp.get_cseq()):
            return
        if txn.final_status is not None:
            # Re-ACK repeated failures locally. Upstream UDP final responses
            # have their own retransmission schedule. Repeated 2xx INVITE
            # responses still need the end-to-end ACK from the caller.
            if cseq_method == "INVITE" and resp.status_code >= 300:
                self._send_hop_by_hop_ack(txn, resp)
            if not (cseq_method == "INVITE" and 200 <= resp.status_code < 300 and txn.final_status < 300):
                return
        if resp.status_code < 200:
            txn.provisional = True
            if txn.cancelled:
                self._send_cancel(txn)
        elif txn.retry:
            txn.retry.cancel()
            txn.retry = None

        # RFC 3261 Section 16.7: Stateful proxy consumes downstream 100 Trying
        if resp.status_code == 100:
            return

        # Update dialog state with callee Contact & To-tag on 18x / 200 to INVITE
        cid = resp.call_id()
        if (cseq_method == "INVITE" and resp.status_code >= 300 and
                not get_header_tag(txn.original_request.get_header("To"))):
            self.dialogs.pop(cid, None)
        if cseq_method == "BYE" and resp.status_code >= 200 and cid in self.dialogs:
            self.dialogs[cid].ended_at = time.monotonic()
        if cseq_method == "INVITE" and resp.status_code < 300 and cid in self.dialogs:
            dlg = self.dialogs[cid]
            to_tag = get_header_tag(resp.get_header("To"))
            if to_tag and not dlg.callee_tag:
                dlg.callee_tag = to_tag
            contacts = resp.get_contacts()
            if contacts:
                contact_uri = parse_name_addr(contacts[0]).uri
                # Update whichever side sent this response
                if (src_addr[0], src_addr[1]) == (
                    dlg.callee_addr[0],
                    dlg.callee_addr[1],
                ):
                    dlg.callee_contact = contact_uri
                elif (src_addr[0], src_addr[1]) == (
                    dlg.caller_addr[0],
                    dlg.caller_addr[1],
                ):
                    dlg.caller_contact = contact_uri

        # Non-2xx final response to INVITE -> generate hop-by-hop ACK downstream
        if txn is not None and resp.status_code >= 200:
            txn.final_status = resp.status_code
            if cseq_method == "INVITE" and resp.status_code >= 300:
                self._send_hop_by_hop_ack(txn, resp)

        remaining_vias = vias[1:]
        if not remaining_vias:
            self.logger.debug(
                "Response %d %s has no remaining Via after stripping server Via.",
                resp.status_code,
                resp.reason_phrase,
            )
            return

        fwd_resp = resp.clone()
        fwd_resp.set_vias(remaining_vias)

        # Ensure Record-Route is present on 200 OK to INVITE even if a minimal UAS omitted it
        if (
            cseq_method == "INVITE"
            and 200 <= resp.status_code < 300
            and not fwd_resp.get_headers("Record-Route")
            and txn is not None
        ):
            rr_list = txn.forwarded_request.get_headers("Record-Route")
            for rr in rr_list:
                fwd_resp.add_header("Record-Route", rr)

        # Preserve TCP response flow; UDP uses the received/rport of our request.
        fwd_resp.set_vias(txn.original_request.get_vias())
        self.send_response_via_stack(fwd_resp, txn.caller_addr)

    # --- Background Maintenance & Keep-Alive Loops ------------------------

    async def _options_keepalive_loop(self) -> None:
        try:
            while self._running:
                await asyncio.sleep(self.config.options_interval)
                now = time.monotonic()
                for user, binding in list(self.registrations.items()):
                    if binding.is_expired(now):
                        self.registrations.pop(user, None)
                        continue
                    self.send_options_ping(binding)
        except asyncio.CancelledError:
            raise

    async def _maintenance_loop(self) -> None:
        try:
            while self._running:
                await asyncio.sleep(10.0)
                now = time.monotonic()

                for key, (sent_at, _) in list(self._responses.items()):
                    if now - sent_at > 64.0:
                        self._responses.pop(key, None)
                for user, binding in list(self.registrations.items()):
                    if binding.is_expired(now):
                        self.registrations.pop(user, None)

                # Expire old nonces
                for nonce, ts in list(self.nonces.items()):
                    if now - ts > self.config.nonce_ttl * 2:
                        self.nonces.pop(nonce, None)

                # Expire old proxy transactions
                for branch, txn in list(self.proxy_txns.items()):
                    if txn.final_status is not None and now - txn.created_at > 64.0:
                        self.proxy_txns.pop(branch, None)
                        self.caller_branch_map.pop(
                            (txn.call_id, txn.caller_branch), None
                        )

                # Expire local UAC txns
                for key, info in list(self.local_uac_txns.items()):
                    if now - info.get("sent_at", now) > 64.0:
                        self.local_uac_txns.pop(key, None)

                # Expire ended dialogs
                for cid, dlg in list(self.dialogs.items()):
                    if dlg.ended_at is not None and now - dlg.ended_at > 30.0:
                        self.dialogs.pop(cid, None)

                # Expire stale IVR sessions (>10 min)
                for cid, sess in list(self.ivr_sessions.items()):
                    if now - sess.last_activity > 600.0:
                        self.ivr_sessions.pop(cid, None)
                        await sess.stop()
        except asyncio.CancelledError:
            raise


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def load_accounts(
    accounts_file: Optional[str],
    cli_accounts: Optional[List[str]],
) -> Dict[str, str]:
    accounts = dict(DEFAULT_ACCOUNTS)
    if accounts_file:
        with open(accounts_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for k, v in raw.items():
                accounts[str(k)] = str(v)
    if cli_accounts:
        for entry in cli_accounts:
            if ":" in entry:
                u, p = entry.split(":", 1)
                accounts[u.strip()] = p
    return accounts


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="BUPT Computer Networks RFC 3261 SIP Server + Built-in IVR (12345)"
    )
    p.add_argument("--host", default="127.0.0.1", help="Bind IP address (default: 127.0.0.1)")
    p.add_argument(
        "--port",
        "--sip-port",
        dest="port",
        type=int,
        default=DEFAULT_SIP_PORT,
        help="SIP UDP/TCP port (default: 5060)",
    )
    p.add_argument(
        "--advertised-ip",
        default=None,
        help="Public/LAN IP written into Via/Record-Route/IVR SDP (auto if omitted)",
    )
    p.add_argument(
        "--no-tcp",
        action="store_true",
        help="Disable optional TCP SIP listener (UDP only)",
    )
    p.add_argument(
        "--realm",
        default=DEFAULT_REALM,
        help=f"Digest authentication realm (default: {DEFAULT_REALM})",
    )
    p.add_argument(
        "--accounts-file",
        default=None,
        help='Optional JSON file mapping {"user": "password", ...}',
    )
    p.add_argument(
        "--account",
        action="append",
        default=[],
        help="Additional/override account in USER:PASS format (repeatable)",
    )
    p.add_argument(
        "--options-interval",
        type=float,
        default=30.0,
        help="Periodic OPTIONS keep-alive interval in seconds (0 disables; default: 30)",
    )
    p.add_argument(
        "--ivr-ext",
        default=DEFAULT_IVR_EXT,
        help=f"Built-in IVR test extension (default: {DEFAULT_IVR_EXT})",
    )
    p.add_argument(
        "--ivr-ring-ms",
        type=int,
        default=80,
        help="Delay in ms between 180 Ringing and 200 OK for IVR (default: 80)",
    )
    p.add_argument(
        "--log-file",
        default=None,
        help="Optional log file path (logs always go to stdout as well)",
    )
    p.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Log verbosity (default: INFO)",
    )
    p.add_argument(
        "--json-logs",
        action="store_true",
        help="Emit structured JSON lines logs",
    )
    return p


async def run_server_cli(args: argparse.Namespace) -> None:
    accounts = load_accounts(args.accounts_file, args.account)
    cfg = ServerConfig(
        host=args.host,
        port=args.port,
        advertised_ip=args.advertised_ip,
        enable_tcp=not args.no_tcp,
        realm=args.realm,
        accounts=accounts,
        options_interval=args.options_interval,
        ivr_extension=args.ivr_ext,
        ivr_ring_ms=args.ivr_ring_ms,
        log_level=args.log_level,
        log_file=args.log_file,
        json_logs=args.json_logs,
    )
    server = BuptSipServer(cfg)
    await server.start()

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    try:
        await stop_event.wait()
    finally:
        await server.stop()


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        asyncio.run(run_server_cli(args))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
