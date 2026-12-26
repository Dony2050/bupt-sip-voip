"""Index observed RTP header fields without copying voice, pictures or message bodies.

This is a view of the streams already matched to SDP by lab_packets. It never
uses a timestamp or a packet's size to assign the codec or the participant.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json

from analyze_pcaps import find_tshark
from lab_packets import check, dissect, rtp_header, signed_delta

FILE = "媒体时间轴.json"
FIELDS = ["frame", "arrivalUs", "sequence", "timestamp", "pt", "marker", "payloadBytes"]


def extract(case, packets):
    keys = defaultdict(list)
    tracks = [[] for _ in case["streams"]]
    for i, s in enumerate(case["streams"]):
        keys[s["src"], s["dst"], s["ssrc"]].append(i)
    for p in packets:
        raw = p.data
        if (p.transport != "UDP" or len(raw) < 12 or raw[0] >> 6 != 2 or 192 <= raw[1] <= 223):
            continue
        pt, marker, seq, ts, ssrc, payload = rtp_header(raw)
        candidates = [i for i in keys.get((p.src, p.dst, ssrc), ())
                      if case["streams"][i]["first"] <= p.frame <= case["streams"][i]["last"]
                      and str(pt) in case["streams"][i]["byPt"]]
        check(len(candidates) == 1, f"Timeline: ambiguous or unknown stream in frame {p.frame}")
        tracks[candidates[0]].append([p.frame, p.us, seq, ts, pt, int(marker), len(payload)])
    return {"sha256": case["sha256"], "tracks": tracks}


def validate_track(s, rows):
    check(len(rows) == s["packets"] > 0, "Timeline: wrong packet count")
    seen = {}
    high = None
    reordered = 0
    for row in rows:
        check(len(row) == len(FIELDS) and all(type(v) is int and v >= 0 for v in row)
              and row[2] < 65536 and row[3] < 2**32 and row[4] < 128 and row[5] <= 1,
              "Timeline: invalid RTP header")
        seq = row[2]
        ext = seq if high is None else high + signed_delta(seq, high, 16)
        if ext not in seen:
            seen[ext] = row[0]
            if high is not None and ext < high:
                reordered += 1
            high = ext if high is None else max(high, ext)
    for a, b in zip(rows, rows[1:]):
        check(a[0] < b[0] and a[1] <= b[1], "Timeline: check capture order and clock")
    ordered = sorted(seen)
    gaps = [dict(after=seen[x], before=seen[y], count=y-x-1, fromSeq=(x+1)%65536, toSeq=(y-1)%65536)
            for x, y in zip(ordered, ordered[1:]) if y-x > 1]
    check(s["gapIntervals"] == gaps and s["duplicates"] == len(rows) - len(seen)
          and s["reordered"] == reordered, "Timeline: sequence statistics differ")
    check(s["byPt"] == dict(Counter(str(r[4]) for r in rows))
          and sum(r[6] for r in rows) == s["payloadBytes"]
          and sum(r[5] for r in rows) == s["markerPackets"], "Timeline: PT or byte counts differ")
    check(rows[-1][1] - rows[0][1] == round(1000 * s["durationMs"]),
          "Timeline: stream duration differs")
    for r, edge in ((rows[0], s["firstPacket"]), (rows[-1], s["lastPacket"])):
        check([r[0], *r[2:5]] == [edge[k] for k in ("frame", "seq", "timestamp", "pt")],
              "Timeline: boundary packet differs")


def validate(data, timeline):
    check(timeline["fields"] == FIELDS and list(timeline["files"]) == list(data["captures"]),
          "Timeline: different file list or schema")
    for key, case in data["captures"].items():
        item = timeline["files"][key]
        tracks = item["tracks"]
        check(item["sha256"] == case["sha256"] and len(tracks) == len(case["streams"]),
              f"Timeline: wrong capture or stream count for {key}")
        for stream, rows in zip(case["streams"], tracks):
            validate_track(stream, rows)
        frames = {row[0] for rows in tracks for row in rows}
        check(len(frames) == case["rtpPackets"] and all(1 <= f <= case["frames"] for f in frames),
              f"Timeline: inconsistent frame index for {key}")


def read_or_build(data, folder, output, rebuild=False):
    path = output / FILE
    if not rebuild and path.exists():
        result = json.loads(path.read_text(encoding="utf-8"))
    else:
        binary = find_tshark()
        files = {}
        for key, case in data["captures"].items():
            packets = dissect(binary, folder / case["filename"])[1] if case["streams"] else ()
            files[key] = extract(case, packets)
        result = {"fields": FIELDS, "files": files}
    validate(data, result)
    return result
