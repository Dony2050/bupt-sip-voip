"""Cross-check the course report against its capture batch and original GUI logs.

The Markdown is authoritative for wording. Measurements in the numbered tables
are projections of the independent inputs, never constants copied from the prose.
"""
from __future__ import annotations

from collections import Counter
import json
import re
from xml.etree import ElementTree as ET


def need(condition, what):
    if not condition:
        raise ValueError(f"Report mismatch: {what}")


def markdown_tables(markdown):
    tables = {}
    for number, block in re.findall(r"^\*\*表 (\d+-\d+)[^\n]*\n\n((?:\|[^\n]*\n)+)", markdown, re.M):
        need(number not in tables, f"duplicate table {number}")
        tables[number] = [[c.strip() for c in row.strip("|").split("|")]
                          for i, row in enumerate(block.splitlines()) if i != 1]
    need(len(tables) == 17, "expected 17 numbered tables")
    return tables


def compare_word(markdown, tables, doc, relationships):
    def text(element):
        return "".join(node.text or "" for node in element.findall(".//{*}t"))

    # The first table holds the cover. Code samples use single-cell tables.
    blocks = [t for t in doc.findall(".//{*}tbl")[1:] if len(t.findall("{*}tr")) > 1]
    need(len(blocks) == len(tables), "Word table count")
    for block, (number, expected) in zip(blocks, tables.items()):
        actual = [[text(c) for c in row.findall("{*}tc")] for row in block.findall("{*}tr")]
        need(actual == expected, f"Word table {number} differs from Markdown")
    wanted = re.findall(r"^\[\d+\][^\n]*?(https?://\S+)", markdown, re.M)
    targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(relationships)
               if r.get("TargetMode") == "External" and r.get("Type", "").endswith("/hyperlink")}
    refs = [targets.get(value) for link in doc.findall(".//{*}hyperlink")
            for name, value in link.attrib.items() if name.endswith("}id")]
    need(len(wanted) == 15 and refs == wanted, "Word reference links")


def negotiations(case):
    frames = {p["frame"]: p for p in case["sip"]}
    for dialog in sorted(case["dialogs"], key=lambda d: d["invite"]):
        invite = frames[dialog["invite"]]
        # One row per offer on the initiator's leg, not twice per proxy hop.
        if invite["dst"].endswith(":5060"):
            yield invite, frames[dialog["ok"]], frames[dialog["ack"]]


def directions(packet, kind):
    return next((line["direction"] for line in packet["sdp"] if line["kind"] == kind), "无视频行")


def compare_measurements(root, tables, data, timeline):
    def compare(number, derived, start=0, stop=None):
        actual = [tuple(row[start:stop]) for row in tables[number][1:]]
        expected = [tuple(str(c) for c in row) for row in derived]
        ordered = number in ("4-2", "5-4")
        match = actual == expected if ordered else Counter(actual) == Counter(expected)
        need(match, f"table {number} vs. observations")

    def port(addr):
        return addr.rsplit(":", 1)[1]

    labels = {"audio": "音频", "video": "视频"}
    files = {int(key[:2]): key for key in data["captures"]}
    cases = {n: data["captures"][k] for n, k in files.items()}

    rows = []
    for a, b, ack in negotiations(cases[3]):
        direction = " → ".join(directions(p, "audio") for p in (a, b))
        need(direction == " → ".join(directions(p, "video") for p in (a, b)), "table 4-2 directions")
        rows.append((f"{a['frame']} / {b['frame']} / {ack['frame']}", a["cseq"], direction,
                     a["sdp"][0]["version"]))
    compare("4-2", rows, 1)

    streams = cases[3]["streams"]
    compare("5-1", [(s["user"] + " " + labels[s["kind"]], port(s["src"]) + " → " + port(s["dst"]),
                     f"{s['ssrc']:08X}", s["first"], s["packets"], f"{s['finalJitterMs']:.4f} ms")
                    for s in streams])
    events = []
    for stream, track in zip(streams, timeline["files"][files[3]]["tracks"]):
        for e in stream["events"]:
            seq = [row[2] for row in track if row[4] == e["pt"] and row[3] == e["timestamp"]]
            need(len(seq) == e["packets"], "telephone event length")
            events.append((e["digit"], "0123456789*#ABCD".index(e["digit"]), f"{e['first']}–{e['last']}",
                           f"{seq[0]}–{seq[-1]}", e["timestamp"], f"{e['packets']} / {e['endPackets']}"))
    compare("5-2", events)
    recordings = {"recording": "03，双方通话", "muted_at_receiver": "03，3001 静音",
                  "exit_while_recording": "07，录音中退出"}
    compare("5-3", [(recordings[key], r["frames"], f"{r['frames']/r['rate']:.2f} s",
                     f"{r['440']:.2f}", f"{r['660']:.2f}") for key, r in data["recordings"].items()])
    compare("5-4", [(f"{a['frame']} / {b['frame']}", a["cseq"], directions(a, "video"), directions(b, "video"))
                    for a, b, _ in negotiations(cases[9])], 1)

    paths = []
    for n in (4, 5, 12):
        case = cases[n]
        chosen = {p["user"]: p for p in case["selected"]}["3001"]
        pairs = [re.findall(r"(\w+) [\d.]+:(\d+)", chosen[k]) for k in ("audio", "video")]
        pair_types = [[kind for kind, _ in pair] for pair in pairs]
        need(len(pair_types[0]) == 2 and pair_types[0] == pair_types[1], "ICE audio/video pair types")
        endpoints = [" ↔ ".join(p for _, p in pair) for pair in pairs]
        paths.append((f"{n:02}", case["stunCounts"]["Allocate.success"], *endpoints,
                      case["channelData"], " ↔ ".join(pair_types[0])))
    compare("6-2", paths)
    others = {"3001": "3002", "3002": "3001"}
    compare("6-3", [(s["user"] + " → " + others[s["user"]], labels[s["kind"]], f"{s['ssrc']:08X}",
                     s["sent"], s["received"], s["unmatched"]) for s in data["linkComparison"]["streams"]])

    platforms = {"release-windows": "Windows x64 便携版", "release-macos": "macOS arm64 便携版",
                 "captures": "Ubuntu 24.04 构建"}
    measurements = []
    for folder, platform in platforms.items():
        log = json.loads((root / folder / "e2e_run_report.json").read_text(encoding="utf-8"))
        samples = []
        for scenario in ("direct", "proxy"):
            events = log["scenarios"][scenario]["events"]
            frames = [next((e["remoteFrames"] for e in events if e["event"] == "media" and e["user"] == user), None)
                      for user in ("3001", "3002")]
            samples.append(f"{frames[0]} / {frames[1]}")
        measurements.append((platform, *samples))
    compare("7-1", measurements, stop=3)
