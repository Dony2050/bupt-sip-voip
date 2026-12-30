"""Cross-check the course report against its capture batch and original GUI logs.

The Markdown is authoritative for wording. Measurements in the numbered tables
are projections of the independent inputs, never constants copied from the prose.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET


SUPPLEMENT = Path("docs/抓包与媒体测量附表.md")


def need(condition, what):
    if not condition:
        raise ValueError(f"Report mismatch: {what}")


def markdown_tables(markdown):
    tables = {}
    for number, block in re.findall(r"^\*\*表 (\d+-\d+)[^\n]*\n\n((?:\|[^\n]*\n)+)", markdown, re.M):
        need(number not in tables, f"duplicate table {number}")
        tables[number] = [[c.strip() for c in row.strip("|").split("|")]
                          for i, row in enumerate(block.splitlines()) if i != 1]
    captions = re.findall(r"^\*\*表 (\d+-\d+)", markdown, re.M)
    need(tables and list(tables) == captions, "missing, duplicate or malformed numbered table")
    return tables


def contributions(tables):
    found = [r for r in tables.values() if r[0][0] == "工作环节"]
    need(len(found) == 1, "expected one team contribution table")
    return found[0]


def compare_word(markdown, tables, doc, relationships):
    def text(element):
        return "".join(node.text or "" for node in element.findall(".//{*}t"))

    # A changed paragraph or SDP snippet can leave a stale Word edition even
    # when all numbered tables still agree. Exclude the separately laid-out
    # cover, captions, Markdown syntax and references (checked below).
    body = "".join(text(doc).split())
    for i, line in enumerate(markdown.splitlines(), 1):
        if i <= 6 or not line or line.startswith(("# ", "## ", "|", "*", "!", "[", "```")):
            continue
        need("".join(line.replace("`", "").split()) in body, f"Word text at Markdown line {i}")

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
    need(len(wanted) == len(set(wanted)) == 11 and refs == wanted, "Word reference links")


def negotiations(case):
    frames = {p["frame"]: p for p in case["sip"]}
    for dialog in sorted(case["dialogs"], key=lambda d: d["invite"]):
        invite = frames[dialog["invite"]]
        # One row per offer on the initiator's leg, not twice per proxy hop.
        if invite["dst"].endswith(":5060"):
            yield invite, frames[dialog["ok"]], frames[dialog["ack"]]


def directions(packet, kind):
    return next((line["direction"] for line in packet["sdp"] if line["kind"] == kind), "无视频行")


def registration_rows(case):
    """Columns 1–3 of table 4-1, in order, including both binding lifetimes."""
    messages = case["sip"]
    need(len(messages) == 20, "table 4-1 registration sequence")
    pairs = []
    for request, response in zip(messages[::2], messages[1::2]):
        need(not request["status"] and response["status"] in (200, 401) and
             all(request[k] == response[k] for k in ("callId", "branch", "cseq", "method")),
             "table 4-1 request/response mismatch")
        pairs.append((request, response))
    rows = []
    for index, count in ((0, 1), (1, 1), (2, 1), (3, 2), (5, 2), (7, 1), (8, 2)):
        group = pairs[index:index + count]
        first, last = group[0][0], group[-1][1]
        if count == 2:
            need([a["method"] for a, b in group] == ["REGISTER", "REGISTER"] and
                 [b["status"] for a, b in group] == [401, 200] and
                 [a["authorization"] for a, b in group] == [False, True] and
                 first["expires"] == last["expires"] == ("300" if index == 5 else "0"),
                 "table 4-1 binding challenge")
        span = ("、" if count == 1 else "–").join(str(m["frame"]) for m in (first, last))
        method = f"{first['method']} → {last['status']}" if count == 1 else "两次 REGISTER"
        rows.append((span, method, "、".join(str(q["cseq"]) for q, a in group)))
    return rows


def nat_rows(data, outside):
    """Reported frame references and address columns in table 6-1."""
    corr = data["natCorrelation"]
    frames = {p["frame"]: p for p in outside["sip"]}
    retry, challenge = frames[corr["retry"]], frames[corr["challenge"]]

    def accepted(request):
        responses = [p["frame"] for p in frames.values() if p["status"] == 200 and
                     all(p[k] == request[k] for k in ("method", "cseq", "callId", "branch"))]
        need(responses, "table 6-1 acceptance missing")
        return responses[0]

    second = [p for p in frames.values() if not p["status"] and p["method"] == "REGISTER"
              and p.get("contact", "").startswith("sip:3002@") and p.get("expires") == "300"]
    need(len(second) >= 2 and not second[0]["authorization"] and second[1]["authorization"],
         "table 6-1 second binding")
    return [
        (f"11 #{corr['inside']}", corr["before"]),
        (f"12 #{corr['outside']}", corr["after"]),
        (f"12 #{challenge['frame']}", challenge["src"]),
        (f"12 #{retry['frame']}、#{accepted(retry)}", "重发源为 " + retry["src"]),
        (f"12 #{second[0]['frame']}–{accepted(second[1])}", "3002 的外侧端口为 " + second[0]["src"].rsplit(":", 1)[1]),
    ]


def compare_upgrade(markdown, data, timeline):
    """Validate both descriptions of the negotiation and the measured pause."""
    match = re.search(r"^## (?:样本 09 的视频启停|5\.1　区分视频停发和网络丢包)\s+"
                      r"(.*?)(?=^## |^我们在路由器上)", markdown, re.M | re.S)
    need(match is not None, "missing sample 09")
    section = match.group(1)
    key = next(k for k in data["captures"] if k.startswith("09_"))
    case = data["captures"][key]
    calls = list(negotiations(case))
    need(len(calls) >= 7, "sample 09 missing negotiations")
    voice, upgrade, send = calls[:3]
    accepted = next(s for s in upgrade[1]["sdp"] if s["kind"] == "video")
    need(accepted["direction"] == "recvonly" and
         re.findall(r"视频端口为 (\d+)", section) == [str(accepted["port"])], "sample 09 video port")
    track_no = next(i for i, s in enumerate(case["streams"]) if s["kind"] == "video" and s["user"] == "3002")
    rows = timeline["files"][key]["tracks"][track_no]
    a, b = max(zip(rows, rows[1:]), key=lambda pair: pair[1][1] - pair[0][1])
    cited = [int(x) for x in re.findall(r"#(\d+)", section)]
    expected = [p["frame"] for p in (voice[1], upgrade[0], upgrade[1], send[0], send[1],
                                     calls[4][0], calls[6][1])]
    need(cited == expected + [a[0], b[0]], "sample 09 referenced frames")
    need((b[2] - a[2]) % 65536 == 1 and f"{(b[1] - a[1])/1000:.3f} ms" in section,
         "sample 09 pause interval")


def measurement_columns(root, data, timeline):
    """Return the measured columns for each table, leaving interpretation to its authors."""
    result = {}

    def add(number, derived, start=0, stop=None):
        result[number] = (slice(start, stop), [tuple(str(c) for c in row) for row in derived])

    def port(addr):
        return addr.rsplit(":", 1)[1]

    labels = {"audio": "音频", "video": "视频"}
    files = {int(key[:2]): key for key in data["captures"]}
    cases = {n: data["captures"][k] for n, k in files.items()}

    add("4-1", registration_rows(cases[1]), stop=3)
    add("6-1", nat_rows(data, cases[12]), stop=2)
    rows = []
    for a, b, ack in negotiations(cases[3]):
        direction = " → ".join(directions(p, "audio") for p in (a, b))
        need(direction == " → ".join(directions(p, "video") for p in (a, b)), "table 4-2 directions")
        rows.append((f"{a['frame']} / {b['frame']} / {ack['frame']}", a["cseq"], direction,
                     a["sdp"][0]["version"]))
    add("4-2", rows, 1)

    streams = cases[3]["streams"]
    add("5-1", [(s["user"] + " " + labels[s["kind"]], port(s["src"]) + " → " + port(s["dst"]),
                     f"{s['ssrc']:08X}", s["first"], s["packets"], f"{s['finalJitterMs']:.4f} ms")
                    for s in streams])
    events = []
    for stream, track in zip(streams, timeline["files"][files[3]]["tracks"]):
        for e in stream["events"]:
            seq = [row[2] for row in track if row[4] == e["pt"] and row[3] == e["timestamp"]]
            need(len(seq) == e["packets"], "telephone event length")
            events.append((e["digit"], "0123456789*#ABCD".index(e["digit"]), f"{e['first']}–{e['last']}",
                           f"{seq[0]}–{seq[-1]}", e["timestamp"], f"{e['packets']} / {e['endPackets']}"))
    add("5-2", events)
    recordings = {"recording": "03，双方通话", "muted_at_receiver": "03，3001 静音",
                  "exit_while_recording": "07，录音中退出"}
    add("5-3", [(recordings[key], r["frames"], f"{r['frames']/r['rate']:.2f} s",
                     f"{r['440']:.2f}", f"{r['660']:.2f}") for key, r in data["recordings"].items()])
    add("5-4", [(f"{a['frame']} / {b['frame']}", a["cseq"], directions(a, "video"), directions(b, "video"))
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
    add("6-2", paths)
    others = {"3001": "3002", "3002": "3001"}
    add("6-3", [(s["user"] + " → " + others[s["user"]], labels[s["kind"]], f"{s['ssrc']:08X}",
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
    add("7-1", measurements, stop=3)
    return result


def compare_measurements(root, tables, data, timeline):
    measured = measurement_columns(root, data, timeline)
    need(tables.keys() == measured.keys(), "supplement table index")
    for number, (columns, expected) in measured.items():
        actual = [tuple(row[columns]) for row in tables[number][1:]]
        ordered = number in ("4-1", "4-2", "5-4", "6-1")
        match = actual == expected if ordered else Counter(actual) == Counter(expected)
        need(match, f"table {number} vs. observations")

def compare_field_report(root, md, tables, data, timeline):
    """Match the short report to the Mac call history, SIP events, P2P run and captures."""
    need(list(tables) == ["1-1", "2-1", "2-2", "3-1", "4-1", "4-2", "5-1"], "report table index")
    compare_upgrade(md, data, timeline)
    field = json.loads((root / "docs/双机通话实验.json").read_text(encoding="utf-8"))
    events = field["kamailio"]

    def video(end, mode, from_a):
        calls = [c for c in field["clientHistory"] if c["end"] == end]
        need(len(calls) == 1, f"missing or repeated Mac call at {end}")
        c = calls[0]
        need(c["mode"] == mode and c["fromA"] == from_a and c["video"] and c["status"] == 200
             and c["seconds"] > 0, f"Mac call at {end}")
        return c

    campus = [video("17:13:53", "campus", False), video("17:30:57", "campus", True)]
    need(tables["2-2"][1:] == [["A → B" if c["fromA"] else "B → A", c["direction"] + "视频",
                                c["end"], str(c["seconds"]) + " 秒", "正常挂断（200）"] for c in campus],
         "table 2-2 vs. Mac history")
    durations = []
    for start, end, from_a in (("17:25:01", "17:25:25", False), ("17:25:52", "17:26:13", True)):
        durations.append(str(video(end, "vps", from_a)["seconds"]) + " 秒")
        src, dst, tx, rx = ("3001", "3004", "tcp", "udp") if from_a else ("3004", "3001", "udp", "tcp")
        messages = [e[9:] for e in events if start <= e[:8] <= end]
        expected = [f"forward INVITE {src} to {dst} via {tx}", f"reply INVITE 180 via {rx}",
                    f"reply INVITE 200 via {rx}", f"forward BYE {dst} to {src} via {rx}",
                    f"reply BYE 200 via {tx}"]
        need(start in md and list(dict.fromkeys(m for m in messages if m in expected)) == expected,
             f"VPS call at {start}")
    need("和 ".join(durations) in md, "VPS durations")
    for label, user in (("A", "3001"), ("B", "3004")):
        seconds = [int(e[3:5])*60 + int(e[6:8]) for e in events
                   if "17:15:16" <= e[:8] <= "17:18:32" and e[9:].startswith(f"registered {user} via ")]
        need(len(seconds) > 1, f"missing {label} renewals")
        maximum = max(b - a for a, b in zip(seconds, seconds[1:]))
        need(f"{label} 成功注册 {len(seconds)} 次，最大间隔 {maximum} 秒" in md, "VPS renewals")

    p2p = json.loads((root / "docs/p2p-interop/desktop.json").read_text(encoding="utf-8"))
    voice, video_call = p2p["calls"]
    need(p2p["passed"] and not voice["video"] and voice["caller"] == "mac" and
         video_call["video"] and video_call["caller"] == "win", "P2P call direction")
    for call in (voice, video_call):
        mac, win = (call["last"][k] for k in ("mac", "win"))
        need(mac["callId"] == win["callId"] and all(p["confirmed"] and not p["registered"] and
             p["localUri"] in md and min(p["audioRx"], p["audioTx"]) > 0 for p in (mac, win)),
             "P2P addresses or media")
    frames = [video_call["last"][k]["remoteFrames"] for k in ("mac", "win")]
    need(min(frames) > 0 and f"{frames[0]} 帧和 {frames[1]} 帧" in md, "P2P decoded frames")

    measured = measurement_columns(root, data, timeline)
    paths = [(r[0].split("（")[0], *r[1:-1], r[-1].rsplit(" ", 1)[0]) for r in tables["4-1"][1:]]
    need(paths == measured["6-2"][1], "table 4-1 vs. ICE candidates")
    streams = [r[:3] + r[4:] for r in measured["5-1"][1]]
    need(Counter(map(tuple, tables["4-2"][1:])) == Counter(streams), "table 4-2 vs. RTP streams")
