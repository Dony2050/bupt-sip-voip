"""Decode the project's IPv4 SIP labs from unmodified TShark transport payloads.

The extractor never persists passwords, challenges, digests, ICE secrets, IM
bodies or raw media. It handles only unencrypted, early-offer RTP/AVP calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
import hashlib
import re
import struct
import subprocess
from typing import Optional


def check(ok, explanation):
    if not ok:
        raise ValueError(explanation)


@dataclass
class Packet:
    frame: int
    us: int
    src: str
    dst: str
    data: bytes
    transport: str = "UDP"
    stream: str = ""
    seq: int = 0


def dissect(binary, path):
    fields = ("frame.number frame.time_relative frame.len frame.cap_len frame.interface_name "
              "frame.encap_type ip.src ip.dst udp.srcport udp.dstport udp.payload "
              "tcp.srcport tcp.dstport tcp.stream tcp.seq_raw tcp.payload dns.id").split()
    cmd = [binary, "-n", "-r", str(path), "-o", "ip.defragment:TRUE", "-T", "fields", "-E", "occurrence=f"]
    for name in fields:
        cmd.extend(("-e", name))
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    check(result.returncode == 0, f"{path}: TShark failed: {result.stderr.strip()}")
    interfaces, packets = Counter(), []
    wire_bytes = 0
    dns_frames = []
    tcp = defaultdict(list)
    for line in result.stdout.splitlines():
        (n, relative, length, captured, interface, encap, src, dst, usrc, udst, udp_hex,
         tsrc, tdst, stream, seq, tcp_hex, dns_id) = line.split("\t")
        check(captured == length, f"{path.name} #{n}: truncated frame")
        check(interface and encap in ("1", "25", "210", "15") and "bupt-tap" not in interface,
              f"{path.name} #{n}: unsupported or unverified interface {interface}, encap {encap}")
        interfaces[interface] += 1
        wire_bytes += int(length)
        us = round(Decimal(relative) * 1_000_000)
        # A DNS transaction ID can have RTP's two high bits (10). Retain
        # frame accounting but require both the DNS dissector and DNS port
        # before excluding it from the media/signalling demultiplexer.
        if dns_id and "53" in (usrc, udst):
            dns_frames.append(int(n))
        elif usrc and udp_hex:
            packets.append(Packet(int(n), us, f"{src}:{usrc}", f"{dst}:{udst}", bytes.fromhex(udp_hex)))
        elif tsrc and tcp_hex:
            item = Packet(int(n), us, f"{src}:{tsrc}", f"{dst}:{tdst}", bytes.fromhex(tcp_hex),
                          "TCP", stream, int(seq))
            tcp[stream, item.src, item.dst].append(item)
    check(interfaces, f"{path.name}: no frames")
    for segments in tcp.values():
        packets.extend(reassemble(segments))
    packets.sort(key=lambda p: p.frame)
    return dict(frames=sum(interfaces.values()), frameBytes=wire_bytes, interfaces=dict(interfaces), dnsFrames=dns_frames), packets


def signed_delta(current, previous, bits):
    half = 1 << (bits - 1)
    return ((current - previous + half) % (2 * half)) - half


def reassemble(segments):
    """Reassemble one TCP direction, retain the frame completing each SIP PDU."""
    first = segments[0].seq
    offsets = sorted(((signed_delta(p.seq, first, 32), p) for p in segments), key=lambda kv: kv[0])
    buf = bytearray()
    pos = offsets[0][0]
    last = segments[0]
    for start, packet in offsets:
        check(start <= pos, f"TCP stream {packet.stream}: missing bytes before #{packet.frame}")
        if packet.frame > last.frame:
            last = packet
        add = packet.data[pos - start:]
        buf.extend(add)
        pos += len(add)
        while buf:
            if buf.startswith(b"\r\n"):
                del buf[:2]
                continue
            end = buf.find(b"\r\n\r\n")
            if end < 0:
                break
            length = re.search(rb"(?im)^(?:Content-Length|l):[ \t]*(\d+)[ \t]*\r?$", buf[:end])
            check(length is not None, f"Missing SIP Content-Length in TCP stream {packet.stream}")
            total = end + 4 + int(length[1])
            if len(buf) < total:
                break
            yield Packet(last.frame, last.us, packet.src, packet.dst, bytes(buf[:total]), "TCP", packet.stream)
            del buf[:total]
    check(not buf, f"TCP stream {segments[0].stream}: incomplete SIP message")


STATIC = {0: "PCMU/8000", 3: "GSM/8000", 8: "PCMA/8000", 9: "G722/8000"}


def parse_sdp(body):
    session_ip, direction, version, origin = "", "sendrecv", "", ""
    sections = []
    for line in body.splitlines():
        if line.startswith("o="):
            origin, _, version = line[2:].split()[:3]
        if line.startswith("m="):
            kind, port, profile, *pts = line[2:].split()
            check(kind in ("audio", "video") and profile == "RTP/AVP", f"Unsupported m-line {line}")
            sections.append(dict(kind=kind, port=int(port), address=session_ip, direction=direction, version=version, origin=origin,
                                 pt=[int(x) for x in pts], rtpmap={}, ssrc=[], candidates=[]))
        if line.startswith("c=IN IP4 "):
            if sections:
                sections[-1]["address"] = line.split()[2]
            else:
                session_ip = line.split()[2]
        if line in ("a=sendonly", "a=recvonly", "a=inactive", "a=sendrecv"):
            if sections:
                sections[-1]["direction"] = line[2:]
            else:
                direction = line[2:]
        if not sections:
            continue
        media = sections[-1]
        if line.startswith("a=rtpmap:"):
            pt, value = line[9:].split()[:2]
            media["rtpmap"][int(pt)] = value
        elif line.startswith("a=ssrc:"):
            ssrc = int(line[7:].split()[0])
            if ssrc not in media["ssrc"]:
                media["ssrc"].append(ssrc)
        elif line.startswith("a=candidate:"):
            data = line.split()
            if len(data) >= 8 and data[2].upper() == "UDP" and data[6] == "typ":
                media["candidates"].append(dict(component=int(data[1]), endpoint=f"{data[4]}:{data[5]}", type=data[7]))
    for m in sections:
        for pt in m["pt"]:
            if pt in STATIC and m["kind"] == "audio":
                m["rtpmap"].setdefault(pt, STATIC[pt])
    return sections


def sip_message(p):
    if not re.match(rb"^(?:SIP/2\.0 [0-9]{3}|[A-Z]+ \S+ SIP/2\.0\r\n)", p.data):
        return None
    head, sep, body = p.data.partition(b"\r\n\r\n")
    lines = re.sub(r"\r\n[ \t]+", " ", head.decode("utf-8", "replace")).split("\r\n")
    headers = {}
    for line in lines[1:]:
        key, _, value = line.partition(":")
        headers.setdefault(key.lower().strip(), value.strip())
    def hdr(key, short=""):
        return headers.get(key, headers.get(short, ""))
    def param(value, key):
        match = re.search(r"(?:^|;)\s*" + key + r"(?:=([^;,\s>]+))?(?=[;,\s>]|$)", value, re.I)
        return (match[1] or "present") if match else ""

    check(sep and len(body) == int(hdr("content-length", "l") or len(body)), f"Bad SIP length at #{p.frame}")
    via = hdr("via", "v").split(",")[0]
    cseq, method = hdr("cseq").split()
    status = int(lines[0].split()[1]) if lines[0].startswith("SIP/2.0") else 0
    check(status or method == lines[0].split()[0], f"Bad SIP CSeq at #{p.frame}")
    contact = hdr("contact", "m")
    uri = re.search(r"sip:[^<>\s,]+", contact, re.I)
    record = dict(frame=p.frame, us=p.us, transport=p.transport, src=p.src, dst=p.dst, method=method,
                  status=status, callId=hdr("call-id", "i"), cseq=int(cseq), branch=param(via, "branch"),
                  fromTag=param(hdr("from", "f"), "tag"), toTag=param(hdr("to", "t"), "tag"))
    check(record["callId"] and record["branch"], f"Missing transaction identifiers at #{p.frame}")
    if method == "INVITE" and uri:
        record["contact"] = uri[0]
    if method == "REGISTER":
        record.update(sentBy=via.split()[1].split(";")[0], rport=param(via, "rport"), received=param(via, "received"),
                      contact=uri[0] if uri else "", expires=param(contact, "expires") or hdr("expires"),
                      authorization=bool(hdr("authorization")), challenge=bool(hdr("www-authenticate")))
    if hdr("content-type", "c").lower().split(";")[0].strip() == "application/sdp" and body:
        record["sdp"] = parse_sdp(body.decode("utf-8", "replace"))
    return record


def correlate(records):
    """Pair the first request and each response on exactly the same SIP hop."""
    requests = {}
    seen = {}
    for r in records:
        common = (r["transport"], r["callId"], r["cseq"], r["method"], r["branch"])
        if not r["status"]:
            key = common + (r["src"], r["dst"])
            if key in requests:
                r["repeatOf"] = requests[key]["frame"]
            else:
                requests[key] = r
            continue
        key = common + (r["dst"], r["src"])
        if key not in requests:
            continue
        request = requests[key]
        r["requestFrame"] = request["frame"]
        r["elapsedMs"] = round((r["us"] - request["us"]) / 1000, 3)
        response_key = key + (r["status"], r["toTag"])
        if response_key in seen:
            r["repeatOf"] = seen[response_key]
        else:
            seen[response_key] = r["frame"]


def endpoints(media):
    if not media["port"]:
        return set()
    result = {f'{media["address"]}:{media["port"]}'}
    result.update(c["endpoint"] for c in media["candidates"] if c["component"] == 1)
    return result


@dataclass
class Binding:
    call: str
    kind: str
    offer: int
    answer: int
    mapping: dict
    advertised: list


def negotiated(records):
    """Match legs, support SDP updates and direction-dependent dynamic PTs."""
    requests, table = {}, defaultdict(list)
    for msg in records:
        if "sdp" not in msg or msg["method"] not in ("INVITE", "UPDATE"):
            continue
        if not msg["status"]:
            requests[msg["frame"]] = msg
            continue
        if msg["status"] != 200 or msg.get("requestFrame") not in requests:
            continue
        offer = requests[msg["requestFrame"]]
        check(len(offer["sdp"]) == len(msg["sdp"]), f"SDP m-line count changed at #{msg['frame']}")
        for a, b in zip(offer["sdp"], msg["sdp"]):
            check(a["kind"] == b["kind"], f"SDP media order changed at #{msg['frame']}")
            if not b["port"]:
                continue
            check(a["port"], f"Answer started rejected media at #{msg['frame']}")
            for sender, receiver in ((a, b), (b, a)):
                codecs = {sender["rtpmap"][pt].lower() for pt in sender["pt"] if pt in sender["rtpmap"]}
                mapping = {pt: receiver["rtpmap"][pt] for pt in receiver["pt"]
                           if pt in receiver["rtpmap"] and receiver["rtpmap"][pt].lower() in codecs}
                check(mapping, f"No common mapped PT at SDP answer #{msg['frame']}")
                binding = Binding(msg["callId"], a["kind"], offer["frame"], msg["frame"], mapping, sender["ssrc"])
                for src in endpoints(sender):
                    for dst in endpoints(receiver):
                        table[src, dst].append(binding)
    return table


STUN_METHODS = {1: "Binding", 3: "Allocate", 4: "Refresh", 6: "Send", 7: "Data",
                8: "CreatePermission", 9: "ChannelBind"}


def stun_message(p):
    d = p.data
    if len(d) < 20 or d[0] > 3 or int.from_bytes(d[2:4], "big") != len(d) - 20:
        return None
    typ, length, cookie = struct.unpack_from("!HHI", d)
    method = (typ & 15) | ((typ & 0xe0) >> 1) | ((typ & 0x3e00) >> 2)
    if method not in STUN_METHODS or length % 4:
        return None
    kind = ("request", "indication", "success", "error")[((typ >> 7) & 2) | ((typ >> 4) & 1)]
    # RFC 3489 test messages from PJSUA's separate NAT-type discovery have
    # a 16-byte transaction id and no RFC 5389 magic cookie.
    legacy = cookie != 0x2112a442
    if legacy and method != 1:
        return None
    row = dict(frame=p.frame, src=p.src, dst=p.dst, method=STUN_METHODS[method], kind=kind, legacy=legacy,
               transaction=d[4 if legacy else 8:20].hex())
    i = 20
    while i + 4 <= len(d):
        t, n = struct.unpack_from("!HH", d, i)
        i += 4
        check(i + n <= len(d), f"Bad STUN attribute at #{p.frame}")
        if t in (1, 0x20, 0x16, 0x12) and n == 8 and d[i + 1] == 1:
            port, addr = struct.unpack_from("!HI", d, i + 2)
            if t != 1:
                port ^= 0x2112
                addr ^= 0x2112a442
            ip = ".".join(str(x) for x in addr.to_bytes(4, "big"))
            row[{1: "mapped", 0x20: "xorMapped", 0x16: "relayed", 0x12: "peer"}[t]] = f"{ip}:{port}"
        elif t == 0x25:
            row["useCandidate"] = True
        elif t == 9 and n >= 4:
            row["code"] = (d[i + 2] & 7) * 100 + d[i + 3]
        elif t == 0x0c and n >= 2:
            row["channel"] = int.from_bytes(d[i:i+2], "big")
        i += (n + 3) & ~3
    return row


def rtcp_blocks(p):
    """Parse compound RTCP including the first and subsequent SR/RR blocks."""
    d = p.data
    i = 0
    while i < len(d):
        check(i + 4 <= len(d) and d[i] >> 6 == 2, f"Bad RTCP packet at #{p.frame}")
        first, typ, words = struct.unpack_from("!BBH", d, i)
        end = i + 4 * (words + 1)
        check(end <= len(d), f"Truncated RTCP at #{p.frame}")
        count = first & 31
        block = dict(frame=p.frame, src=p.src, dst=p.dst, type=typ)
        if typ in (200, 201):
            report_at = i + (28 if typ == 200 else 8)
            check(report_at + 24 * count <= end, f"Bad SR/RR length at #{p.frame}")
            block["ssrc"] = struct.unpack_from("!I", d, i + 4)[0]
            block["reports"] = []
            if typ == 200:
                block["rtpTime"], block["packets"], block["octets"] = struct.unpack_from("!III", d, i+16)
            for j in range(count):
                off = report_at + j * 24
                source, loss, extended, jitter, lsr, dlsr = struct.unpack_from("!IIIIII", d, off)
                block["reports"].append(dict(ssrc=source, fraction256=loss >> 24,
                                             cumulativeLost=int.from_bytes(d[off+5:off+8], "big", signed=True),
                                             extendedSeq=extended, jitterTicks=jitter, lsr=lsr, dlsr=dlsr))
        yield block
        i = end


def rtp_header(d):
    check(len(d) >= 12 and d[0] >> 6 == 2, "Short RTP or wrong version")
    first, fmt, seq, timestamp, ssrc = struct.unpack_from("!BBHII", d)
    i = 12 + 4 * (first & 15)
    if first & 0x10:
        check(len(d) >= i + 4, "Truncated RTP extension")
        i += 4 + 4 * int.from_bytes(d[i+2:i+4], "big")
    padding = d[-1] if first & 0x20 else 0
    check(i + padding <= len(d) and not (first & 0x20 and not padding), "Invalid RTP padding or header")
    return fmt & 127, bool(fmt & 128), seq, timestamp, ssrc, d[i:len(d)-padding]


@dataclass
class Stream:
    src: str
    dst: str
    call: str
    kind: str
    ssrc: int
    first: int = 0
    last: int = 0
    start: int = 0
    end: int = 0
    previous: Optional[tuple] = None
    jitter: float = 0
    seen: dict = field(default_factory=dict)
    high: Optional[int] = None
    duplicates: int = 0
    reordered: int = 0
    payload_bytes: int = 0
    markers: int = 0
    codec: dict = field(default_factory=dict)
    counts: Counter = field(default_factory=Counter)
    events: dict = field(default_factory=dict)
    samples: list = field(default_factory=list)
    negotiations: set = field(default_factory=set)
    first_packet: dict = field(default_factory=dict)
    last_packet: dict = field(default_factory=dict)
    sdp_ssrc_match: Optional[bool] = None

    def add(self, p, header, binding):
        pt, mark, seq, timestamp, _, raw = header
        codec = binding.mapping[pt]
        if not self.first:
            self.first = p.frame
            self.start = p.us
            self.first_packet = dict(frame=p.frame, pt=pt, seq=seq, timestamp=timestamp, marker=mark, payload=len(raw))
        self.last, self.end = p.frame, p.us
        self.last_packet = dict(frame=p.frame, pt=pt, seq=seq, timestamp=timestamp)
        self.negotiations.add((binding.offer, binding.answer))
        if binding.advertised:
            self.sdp_ssrc_match = (self.sdp_ssrc_match is not False) and self.ssrc in binding.advertised
        check(pt not in self.codec or self.codec[pt].lower() == codec.lower(), f"PT remapped in SSRC at #{p.frame}")
        self.codec[pt] = codec
        self.counts[pt] += 1
        self.payload_bytes += len(raw)
        self.markers += int(mark)
        extended = seq if self.high is None else self.high + signed_delta(seq, self.high, 16)
        duplicate = extended in self.seen
        if duplicate:
            self.duplicates += 1
            return
        if self.high is not None and extended < self.high:
            self.reordered += 1
        self.high = extended if self.high is None else max(self.high, extended)
        self.seen[extended] = p.frame
        if codec.lower().startswith("telephone-event/"):
            if len(raw) >= 4:
                key = (timestamp, raw[0])
                digit = "0123456789*#ABCD"[raw[0]] if raw[0] < 16 else str(raw[0])
                event = self.events.setdefault(key, dict(digit=digit, first=p.frame, pt=pt, timestamp=timestamp,
                                                         endPackets=0, packets=0))
                event.update(last=p.frame, duration=int.from_bytes(raw[2:4], "big"))
                event["packets"] += 1
                event["endPackets"] += (raw[1] >> 7)
            # A constant DTMF event timestamp is not an audio timing sample.
            self.previous = None
            return
        rate = int(codec.split("/")[1])
        if self.previous and self.previous[0] == rate:
            arrival = (p.us - self.previous[1]) * rate / 1_000_000
            delta = signed_delta(timestamp, self.previous[2], 32)
            # RFC 3550 section 6.4.1, in arrival order and RTP clock ticks.
            self.jitter += (abs(arrival - delta) - self.jitter) / 16
            self.samples.append((p.frame, p.us - self.start, 1000 * self.jitter / rate))
        elif self.previous:
            self.jitter = 0
        self.previous = rate, p.us, timestamp

    def summary(self):
        unique = len(self.seen)
        span = max(self.seen) - min(self.seen) + 1
        ordered = sorted(self.seen)
        gaps = [dict(after=self.seen[a], before=self.seen[b], count=b-a-1,
                     fromSeq=(a + 1) % 65536, toSeq=(b - 1) % 65536)
                for a, b in zip(ordered, ordered[1:]) if b > a + 1]
        peak = max(self.samples, key=lambda x: x[2], default=None)
        return dict(callId=self.call, src=self.src, dst=self.dst, ssrc=self.ssrc, kind=self.kind,
                    first=self.first, last=self.last, firstPacket=self.first_packet, lastPacket=self.last_packet,
                    durationMs=round((self.end-self.start) / 1000, 3), packets=sum(self.counts.values()),
                    unique=unique, sequenceSpan=span, internalGaps=span-unique, gapIntervals=gaps,
                    duplicates=self.duplicates, reordered=self.reordered, payloadBytes=self.payload_bytes,
                    markerPackets=self.markers, byPt=dict(self.counts), codecs=self.codec,
                    events=list(self.events.values()), sdpSsrcMatch=self.sdp_ssrc_match,
                    offersAnswers=sorted(self.negotiations), jitterSamples=len(self.samples),
                    finalJitterMs=round(self.samples[-1][2], 4) if self.samples else None,
                    peakJitterMs=round(peak[2], 4) if peak else None, peakFrame=peak[0] if peak else None)


def analyze(packets, fingerprints=None):
    sip, stun, rtcp, rtp, channel = [], [], [], [], []
    other = 0
    for p in packets:
        message = sip_message(p)
        if message:
            sip.append(message)
            continue
        if p.transport != "UDP" or len(p.data) < 4:
            other += 1
            continue
        d = p.data
        if d[0] >> 6 == 2:
            if 192 <= d[1] <= 223:
                rtcp.extend(rtcp_blocks(p))
            else:
                rtp.append(p)
        elif d[0] >> 6 == 1 and 0 <= len(d) - 4 - int.from_bytes(d[2:4], "big") <= 3:
            channel.append(p)
        else:
            row = stun_message(p)
            if row:
                stun.append(row)
            else:
                other += 1
    correlate(sip)
    table = negotiated(sip)
    streams, unmatched = {}, []
    echo = dict(matched=0)
    # Only compare caller -> IVR bytes to later IVR -> caller bytes. Identical
    # test-tone frames repeat periodically, so this is not a latency estimator.
    ivr = {ep for msg in sip if msg["status"] == 200 and msg["method"] == "INVITE"
           for m in msg.get("sdp", ()) if m["kind"] == "audio" and m["origin"] == "bupt-ivr"
           for ep in endpoints(m)}
    recent = {}
    for p in rtp:
        header = rtp_header(p.data)
        pt, _, _, _, ssrc, raw = header
        choices = table.get((p.src, p.dst), [])
        # Early RTP can arrive between the two 200 responses of a proxy.
        # Use the latest approved offer, with its eventual answer.
        binding = next((b for b in reversed(choices) if b.offer < p.frame and pt in b.mapping
                        and (not b.advertised or ssrc in b.advertised)), None)
        if not binding:
            unmatched.append(dict(frame=p.frame, src=p.src, dst=p.dst, pt=pt, ssrc=ssrc))
            continue
        key = binding.call, binding.kind, ssrc, p.src, p.dst
        if key not in streams:
            streams[key] = Stream(p.src, p.dst, binding.call, binding.kind, ssrc)
        streams[key].add(p, header, binding)
        if fingerprints is not None:
            # IP TTL/checksum change during forwarding. Match the complete
            # RTP datagram, not mutable link or IP headers and not time alone.
            digest = hashlib.sha256(p.data).digest()
            fingerprints[key, digest] = (p.frame, header[2], header[3])
        if pt in (0, 8) and raw and len(set(raw)) > 8:
            prior = recent.get((p.dst, p.src, pt, raw))
            if p.src in ivr and prior and 0 <= p.us - prior.us <= 150000:
                if not echo["matched"]:
                    echo.update(inbound=prior.frame, returned=p.frame, payloadBytes=len(raw), pt=pt)
                echo["matched"] += 1
                del recent[p.dst, p.src, pt, raw]
            if p.dst in ivr:
                recent[p.src, p.dst, pt, raw] = p
    controls = Counter(f"{'classic-' if s['legacy'] else ''}{s['method']}.{s['kind']}" for s in stun)
    return dict(sip=sip, streams=[v.summary() for v in streams.values()], unmatched=unmatched,
                rtcp=rtcp, rtcpDatagrams=len({r['frame'] for r in rtcp}),
                stun=stun, stunCounts=dict(controls), channelData=len(channel),
                firstChannel=channel[0].frame if channel else None, otherDatagrams=other, echo=echo)
