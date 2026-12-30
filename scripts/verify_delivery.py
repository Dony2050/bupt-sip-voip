#!/usr/bin/env python3
"""Check current course materials or an explicitly requested frozen delivery. Python 3.9+."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from io import BytesIO
import json
from pathlib import Path
import plistlib
import posixpath
import re
import struct
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

import media_timeline
import report_facts
from verify_long_call import USERS, check_series, registration_stats
from analyze_pcaps import verify_wav
from build_evidence import ROOT, load_verified, render
from run_e2e_capture import BASIC, SCENARIOS

WINDOWS_DIR = "BUPT-SipPhone-win64"
WIN_ZIP = Path("release-windows") / (WINDOWS_DIR + ".zip")
MAC_ZIP = Path("release-macos/BUPT-SipPhone-macos-arm64.zip")
STAMPS = "docs/交付校验.json"
DESKTOP = "docs/桌面发行校验.json"
DECK = "presentation/BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报"
REPORT = "report/实验报告_基于PJSIP的音视频SIP通信系统设计与实现"


def check(ok, error):
    if not ok:
        raise ValueError(error)


def load(file):
    return json.loads(file.read_text(encoding="utf-8"))


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_fingerprints(root, files):
    for name, expected in files.items():
        p = root / name
        check(root in p.resolve().parents and not p.is_symlink(), f"Invalid tracked path: {name}")
        content = p.read_bytes()
        # The original Git blobs contain LF. Git for Windows may check text out as CRLF.
        if sha(content) != expected:
            check(b"\0" not in content and sha(content.replace(b"\r\n", b"\n")) == expected,
                  f"Changed since the recorded build or document export: {name}")

def check_stamps(root, stamps):
    check_fingerprints(root, stamps["files"])
    check((root / "client/src/core/SipEngine.cpp").is_file() and
          "client/src/core/SipEngine.cpp" in stamps["files"] and DECK + ".pptx" in stamps["files"],
          "Missing application or document fingerprints")


def check_archived_evidence(root, stamps):
    # These files still describe the original experiment. The code, user
    # guides and Office documents now belong to a later Git revision.
    paths = ("captures/", "docs/媒体时间轴.json", "docs/ice-baseline/", "docs/control-exit/",
             "docs/windows-path/", "release-macos/long-call/", "release-macos/cocoa_direct.json",
             "release-macos/ice_repeated.json", "release-macos/e2e_run_report.json",
             "release-windows/e2e_run_report.json")
    files = {name: digest for name, digest in stamps["files"].items() if name.startswith(paths)}
    check(all(any(name.startswith(p) for name in files) for p in paths), "Missing experiment fingerprints")
    check_fingerprints(root, files)


def check_scenario(name, events):
    """Verify what the UI actually observed, even in a report marked passed."""
    def samples(event):
        return [e for e in events if e["event"] == event]

    def one(event):
        rows = samples(event)
        check(len(rows) == 1, f"{name}: missing or duplicated {event}")
        return rows[0]

    expected = {"3001"} if name in ("register", "ivr") else {"3001", "3002"}
    if name == "lifecycle":
        expected.add("3003")
    ready = samples("ready")
    check(len(ready) == len(expected) and {e["user"] for e in ready} == expected, "Missing ready endpoint")
    for e in ready:
        tone = e["user"] != "3003"
        check(e["audioRoute"] == ("wav" if tone else "clock") and
              e["inputControl"] is tone and e["playbackControl"] is False, "Audio route and controls differ")
    if name == "register":
        one("unregister_and_register")
        shutdown = one("control_shutdown")
        check(shutdown["activeConnections"] == 2 and shutdown["pendingLine"] is True
              and shutdown["exitCode"] == 0, "Attached control connection on exit was not verified")
    elif name == "direct":
        codec = one("preferred_codecs")
        check(codec["audio"] == "opus" and codec["video"] == "VP8", "Unexpected direct codec")
        check(one("direct_message_and_redial")["contact"].startswith("sip:3001@"), "Bad return route")
    elif name == "proxy":
        for event in ("recording", "muted_at_receiver", "hold", "resume", "change_video_source"):
            one(event)
        one("recording_stopped_during_hold")
        guard = one("recording_guards")
        check(guard["original"] == one("recording")["sha256"] and guard["longPathBytes"] >= 260,
              "Missing evidence of WAV protection")
        msg = one("bidirectional_message")
        check(msg["acceptedEach"] == msg["receivedEach"] == 1, "Missing MESSAGE confirmation")
        check(one("dtmf_received")["digits"] == "58#", "Wrong telephone events")
        pause = one("pause_video_preserve_audio")
        check(pause["rxAudioDelta"] > 0 and 0 <= pause["rxVideoDelta"] <= 2, "Video pause interrupted audio")
        scope = one("focused_dialog")
        check(5 <= scope["visible"] < scope["retained"], "Call-ID filter did not narrow the log")
    elif name in ("ice", "relay"):
        one("binding")
        check(one("ice_updates")["requests"] == 1, "Unexpected number of automatic ICE updates")
        pairs = samples("nominated")
        check(len(pairs) == 2 and {e["user"] for e in pairs} == {"3001", "3002"}, "Missing selected ICE pair")
        if name == "relay":
            check(all(e[k].count("relay ") == 2 for e in pairs for k in ("audio", "video")),
                  "Selected media path is not relay to relay")
    elif name == "ivr":
        audio = samples("media")
        check(len(audio) >= 3 and all(e["audioCodec"].startswith("PCMA") for e in audio),
              "Missing PCMA samples across IVR hold and resume")
    elif name == "lifecycle":
        for event in ("cancel_reject_redial", "rollback_after_bind_conflict", "owner_switch_restore", "exit_while_recording"):
            one(event)
        check(one("third_caller_busy")["code"] == 486, "Wrong busy response")
    elif name == "tcp":
        one("tcp_message")
        ivr = one("tcp_ivr")["callId"]
        check(any(e["callId"] == ivr and min(e["audioRx"], e["audioTx"]) > 0 for e in samples("media")),
              "TCP IVR has no audio")
    elif name == "upgrade":
        one("video_receive_only_before_consent")
        one("upgrade_to_video")
        check({e["holder"] for e in samples("camera_stays_off_after_hold")} == {"3001", "3002"},
              "Missing video consent check across hold")


def check_media(name, events, qt):
    # Keep each dialog separate. One successful pair cannot stand in for
    # an unobserved return call, an audio-only answer or a failed upgrade.
    calls = {}
    label = f"{qt}/{name}: media sample"
    for e in events:
        if e["event"] != "media":
            continue
        check(e["callId"] and e["audioCodec"] and min(e["audioRx"], e["audioTx"]) >= 9,
              f"{label} is missing the call or audio")
        video = bool(e["videoCodec"])
        if video:
            check(min(e["videoRx"], e["videoTx"], e["remoteFrames"]) >= 5
                  and min(e["remoteWidth"], e["remoteHeight"]) > 0, f"{label} lacks decoded video")
        else:
            check(e["videoRx"] == e["videoTx"] == e["remoteFrames"] == 0, f"{label} outside negotiation")
        calls.setdefault(e["callId"], []).append((e["user"], video))
    expected = 2 if name in ("direct", "lifecycle", "tcp") else 1
    check(len(calls) == expected, f"{label} from missing or unrelated calls")
    for i, (cid, entries) in enumerate(calls.items()):
        ivr = name == "ivr" or (name == "tcp" and i == 1)
        if name == "tcp" and ivr:
            check(any(e["event"] == "tcp_ivr" and e["callId"] == cid for e in events),
                  "TCP IVR has no separate call")
        users = {"3001"} if ivr else {"3001", "3002"}
        if name == "upgrade":
            check({u for u, v in entries[:2] if not v} == users, f"{label} before upgrade missing")
            entries = entries[2:]
        video = name in ("proxy", "ice", "relay", "upgrade") or (name == "direct" and i == 0)
        check(set(entries) == {(u, video) for u in users}, f"{label} missing for the same call")
        if name in ("ice", "relay"):
            for user in users:
                check(any(e["event"] == "media" and e["user"] == user and e["iceActive"]
                          and e["iceAudio"] and e["iceVideo"] for e in events),
                      f"{label} missing active ICE")


def check_run(path, build, system, qt, scenarios, capture="none"):
    log = load(path)
    for key in ("commit", "binarySha256"):
        check(log[key] == build[key], f"{path.name}: different {key}")
    return check_observations(log, path, system, qt, scenarios, capture)


def check_observations(log, path, system, qt, scenarios, capture="none"):
    """Validate live observations separately from the identity of an archived build."""
    check(log["qtPlatform"] == qt and log["system"] == system and log["capture"] == capture,
          f"Incorrect platform for {path}")
    check(set(log["scenarios"]) == set(scenarios), f"Missing or extra scenarios for {path}")
    for name, case in log["scenarios"].items():
        events = case["events"]
        check(case["passed"] is True and events, f"Missing successful {qt}/{name}")
        check_scenario(name, events)
        if name == "register":
            continue
        check_media(name, events, qt)
    return log


def check_recordings(folder, log):
    verify_wav(folder, [event for case in log["scenarios"].values() for event in case["events"]])


def check_windows_regression(root):
    folder = root / "docs/windows-path"
    default = load(folder / "english-path.json")
    before = load(folder / "before.json")
    after = load(folder / "after.json")
    for sample in (default, after):
        check(set(sample["scenarios"]) == set(BASIC) and all(e["passed"] for e in sample["scenarios"].values()),
              "Missing successful Windows comparison")
    check(before["scenarios"]["register"]["passed"] is False, "Original failure replaced")
    old, new = [(folder / name).read_text(encoding="utf-8") for name in ("before.txt", "after.txt")]
    check("PJ_ENOTFOUND" in old and "Verified embedded UTF-8" in new and
          all("Runner ACP: 1252" in s and "计网 现场验证" in s and "双端 输入" in s for s in (old, new)) and
          all("Z PASS " + name in new for name in BASIC), "Windows path comparison changed")


def check_macos_runs(root, build):
    log = check_run(root / "release-macos/e2e_run_report.json", build, "Darwin", "offscreen", SCENARIOS)
    check_recordings(root / "release-macos/recordings", log)
    check_run(root / "release-macos/cocoa_direct.json", build, "Darwin", "cocoa", ["direct"])
    stress = load(root / "release-macos/ice_repeated.json")
    runs = stress["runs"]
    check(all(stress[k] == build[k] for k in ("commit", "binarySha256")), "Wrong ICE build")
    check(len(runs) == len({r["callId"] for r in runs}) == 10, "Expected 10 independent ICE calls")
    for run in runs:
        check(run["ice_updates"] == 1 and set(run["samples"]) == {"3001", "3002"}, "Bad ICE trial")
        for sample in run["samples"].values():
            check(min(sample["audioRx"], sample["videoRx"], sample["remoteFrames"]) > 0,
                  "ICE trial missing decoded media")
    evidence = root / "docs/ice-baseline"
    for old in load(evidence / "summary.json")["runs"]:
        text = (evidence / old["serverLogExcerpt"]).read_text(encoding="utf-8")
        seq = re.findall(r"CSeq=(\d+) UPDATE\b", text)
        check(sha(text.encode()) == old["sha256"] and old["scenarioPassed"] is False and
              text.count(" -> UPDATE sip:") == old["requests"] and len(seq) == old["responses"] and
              len(set(seq)) == old["uniqueResponseCSeq"], "Changed pre-fix ICE measurements")


def check_long_call(trial, sip, turn, build):
    """Reconcile the separate endurance test. These inputs are not a capture."""
    check(trial["passed"] is True and trial["capture"] == "none" and
          trial["binarySha256"] == build["binarySha256"], "Wrong long-call build or outcome")
    seconds = trial["durationTargetSeconds"]
    check(seconds >= 630, "Trial did not span the original TURN lifetime")
    rows = trial["samples"]
    check_series(rows, seconds)
    leases, replies = registration_stats(sip, seconds)
    check(leases == trial["registrationSeconds"] and replies == trial["keepAlive2xx"],
          "Registration or keep-alive totals differ from the long-call log")
    for user in USERS:
        times = [datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S.%f") for line in sip.splitlines()
                 if "Registered user=" + user + " " in line]
        intervals = [(b-a).total_seconds() for a, b in zip(times, times[1:])]
        check(0 < min(intervals) and max(intervals) < 300 and sum(intervals) > 300,
              f"Missing binding renewal before expiry for {user}")
    # Count once per received request. The debug log also has the TX leg.
    cid = rows[0]["3001"]["callId"]
    dialog = [line for line in sip.splitlines() if " RX UDP " in line and line.endswith("Call-ID=" + cid)]
    for method in ("INVITE", "ACK", "BYE"):
        check(any(" -> " + method + " sip:" in line for line in dialog), "Missing long-call " + method)
    check(sum(" -> UPDATE sip:" in line for line in dialog) == trial["updates"] == 1 and
          any(" 200 OK | CSeq=" in line and " UPDATE | " in line for line in dialog), "Unexpected long-call UPDATE")
    relays = set(re.findall(r"Local relay addr: (\S+:\d+)", turn))
    # Each audio/video RTP and RTCP component at both ends obtained an
    # allocation. A final lifetime of zero releases one and is not a renewal.
    def sessions(event):
        return re.findall(event + r".*? \(session (\d+)\)", turn)

    allocations = set(sessions(r"allocation new, .*?lifetime=600"))
    renewed = set(sessions(r"allocation refreshed, .*?lifetime=600"))
    released = set(sessions(r"allocation refreshed, .*?lifetime=0"))
    bindings = sessions("CHANNEL_BIND processed, success")
    check(len(allocations) == len(relays) == 8 and renewed == released == allocations and
          all(bindings.count(k) >= 2 for k in allocations), "Missing coturn renewal, release or channel binding")
    for sample in rows:
        for name in ("iceAudio", "iceVideo"):
            pair = set(re.findall(r"relay (\S+:\d+)", sample["3001"][name]))
            check(len(pair) == 2 and pair <= relays, "Nominated relay address missing from coturn log")


def check_windows_files(items, read, build):
    expected = build["files"]
    check(len(items) == len(set(items)) and set(items) == set(expected),
          f"Unexpected Windows package inventory: {sorted(set(items) ^ set(expected))}")
    for file in items:
        blob = read(file)
        check(sha(blob) == expected[file], f"Wrong Windows package member: {file}")
        if file.lower().endswith((".exe", ".dll")):
            offset, = struct.unpack_from("<I", blob, 60)
            check(blob[:2] == b"MZ" and blob[offset:offset + 6] == b"PE\0\0\x64\x86",
                  f"Expected an AMD64 PE file: {file}")
    check(read("SOURCE_COMMIT.txt").decode("ascii").strip() == build["commit"] and
          expected["BUPT-SipPhone.exe"] == build["binarySha256"], "Wrong EXE for this test run")


def check_windows(root, build, need_zip):
    path = root / WIN_ZIP
    folder = path.parent / WINDOWS_DIR
    if need_zip or path.is_file():
        check(file_hash(path) == build["zipSha256"], "Windows ZIP fingerprint mismatch")
        with ZipFile(path) as z:
            prefix = WINDOWS_DIR + "/"
            check(all(n.startswith(prefix) for n in z.namelist()), "Incorrect Windows ZIP root")
            check_windows_files([n[len(prefix):] for n in z.namelist()], lambda n: z.read(prefix+n), build)
    if folder.is_dir():
        files = [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file() and f.name != ".DS_Store"]
        check_windows_files(files, lambda n: (folder / n).read_bytes(), build)
    else:
        check(path.is_file(), f"Missing {folder} or {path}")


def check_macos(root, build):
    path = root / MAC_ZIP
    check(file_hash(path) == build["zipSha256"], "Mac ZIP fingerprint mismatch")
    binaries = load(root / "release-macos/mach-o.json")
    # The original course snapshot has no helper. Standalone dual-window
    # releases pin the additional Mach-O file in their own build manifest.
    helper = "Helpers/BUPT-LocalSIP"
    if "helperSha256" in build:
        check(binaries[helper]["sha256"] == build["helperSha256"], "Wrong local SIP helper")
    check(len(binaries) == 10 + int("helperSha256" in build) and
          binaries["MacOS/BUPT-SipPhone"]["sha256"] == build["binarySha256"],
          "Wrong Mac executable for this test run")
    prefix = "BUPT-SipPhone.app/Contents/"
    with ZipFile(path) as z:
        check(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), "Invalid Mac archive")
        check(z.read(prefix+"Resources/SOURCE_COMMIT.txt").decode().strip() == build["commit"], "Mac source mismatch")
        plist = plistlib.loads(z.read(prefix+"Info.plist"))
        check(plist["CFBundleExecutable"] == "BUPT-SipPhone" and plist["LSMinimumSystemVersion"] == "13.0",
              "Check the program name and deployment target")
        for name, spec in binaries.items():
            blob = z.read(prefix + name)
            check(sha(blob) == spec["sha256"] and spec["arch"] == "arm64" and
                  blob[:8] == bytes.fromhex("cffaedfe0c000001"), f"Mac binary mismatch: {name}")
            if name.startswith("Frameworks/"):
                framework = "/".join(name.split("/")[:2])
                link = z.getinfo(prefix + framework + "/Versions/Current")
                check((link.external_attr >> 16) & 0o170000 == 0o120000 and z.read(link) == b"A",
                      f"Missing framework link: {framework}")


def slide_order(archive):
    """PowerPoint slide part numbers survive deletion and reordering."""
    presentation = ET.fromstring(archive.read("ppt/presentation.xml"))
    relationships = ET.fromstring(archive.read("ppt/_rels/presentation.xml.rels"))
    parts = {r.get("Id"): posixpath.normpath(posixpath.join("ppt", r.get("Target"))).lstrip("/")
             for r in relationships if r.get("Type", "").endswith("/slide")}
    rel_id = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    ordered = [parts[item.get(rel_id)] for item in presentation.findall("{*}sldIdLst/{*}sldId")]
    files = {p for p in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", p)}
    check(len(ordered) == len(files) and set(ordered) == files, "Missing or duplicate slide relationship")
    return [int(Path(p).stem[5:]) for p in ordered]


def contribution_part(archive, ordered):
    candidates = []
    for i in ordered:
        xml = ET.fromstring(archive.read(f"ppt/slides/slide{i}.xml"))
        if any(t.text == "工作环节" for t in xml.findall(".//{*}tbl//{*}t")):
            candidates.append(i)
    check(len(candidates) == 1, "Expected one team table in presentation")
    return candidates[0]


def notes_path(archive, number):
    # Inserted slides retain their own notes IDs, independent of slide order.
    rels = ET.fromstring(archive.read(f"ppt/slides/_rels/slide{number}.xml.rels"))
    targets = [r.get("Target") for r in rels if r.get("Type", "").endswith("/notesSlide")]
    check(len(targets) == 1, f"Expected one notes relationship on slide {number}")
    path = posixpath.normpath(posixpath.join("ppt/slides", targets[0])).lstrip("/")
    check(re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", path), f"Invalid notes path on slide {number}")
    return path


def check_contributions(readme, table, slide, notes):
    rows = [["".join(part.text or "" for part in cell.findall(".//{*}t")).strip()
             for cell in row.findall("{*}tc")] for row in slide.findall(".//{*}tbl/{*}tr")]
    check(rows == table, "Contribution table differs between slides and report")
    lines = [[cell.strip() for cell in line.strip("|").split("|")]
             for line in readme.splitlines() if line.startswith("|")]
    check(all(row in lines for row in table), "Contribution table differs between README and report")
    for cell in table[0][1:]:
        check(cell.split("（")[0] in notes, "Missing contributor in speaker notes")


def check_pdf(path, pages):
    # Check this snapshot's PDF object format and Office package contents. Do
    # not substitute counts for rendering or claim support for arbitrary PDFs.
    raw = path.read_bytes()
    check(raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF") and
          len(re.findall(rb"/Type\s*/Page\b", raw)) == pages, f"Unexpected PDF structure: {path}")


def check_report(root, data, timeline):
    md = (root / (REPORT + ".md")).read_text(encoding="utf-8")
    numbered = report_facts.markdown_tables(md)
    measurements = (root / report_facts.SUPPLEMENT).read_text(encoding="utf-8")
    report_facts.compare_measurements(root, report_facts.markdown_tables(measurements), data, timeline)
    report_facts.compare_upgrade(measurements, data, timeline)
    report_facts.compare_field_report(root, md, numbered, data, timeline)
    pictures = re.findall(r"!\[.*?\]\((.+?\.png)\)", md)
    with ZipFile(root / (REPORT + ".docx")) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
        # The references fit on the last page. The second report build
        # caches its actual page number in the Word table of contents.
        paragraphs = ("".join(t.text or "" for t in p.findall(".//{*}t")) for p in doc.findall(".//{*}p"))
        pages = [int(m[1]) for text in paragraphs if (m := re.fullmatch(r"参考文献\s*(\d+)", text))]
        check(len(pages) == 1 and pages[0] > 1, "Missing final page in the report contents")
        check_pdf(root / (REPORT + ".pdf"), pages[0])
        media = {sha(z.read(p)) for p in z.namelist() if p.startswith("word/media/")}
        check(len(pictures) == len(media) == 8 and media == {file_hash(root/"report"/p) for p in pictures},
              "Document illustrations differ from their source files")
        headings = re.findall(r"^#{1,3} (.+)$", md, re.M)[1:]
        anchors = {"Lab_" + sha(s.replace("`", "").encode())[:16] for s in headings}
        bookmarks = doc.findall(".//{*}bookmarkStart")
        names = {v for e in bookmarks for k, v in e.attrib.items() if k.endswith("}name")}
        check(len(bookmarks) == len(headings) and names == anchors, "Check report bookmarks")
        report_facts.compare_word(md, numbered, doc, z.read("word/_rels/document.xml.rels"))
    return numbered


def check_documents(root, data, timeline):
    figures = {file_hash(p): p for p in (root / "docs").rglob("*.png")}
    numbered = check_report(root, data, timeline)
    with ZipFile(root / (DECK + ".pptx")) as z:
        ordered = slide_order(z)
        count = len(ordered)
        check(count in (20, 24), "Unexpected presentation length")
        check_pdf(root / (DECK + ".pdf"), count)
        team = contribution_part(z, ordered)
        expected_images, expected_tables = (13, 7) if count == 20 else (11, 11)
        media = {sha(z.read(p)) for p in z.namelist() if p.startswith("ppt/media/")}
        check(len(media) == expected_images and media <= figures.keys(), "Unknown slide screenshot")
        tables = 0
        notes_files = set()
        for position, i in enumerate(ordered, 1):
            slide = ET.fromstring(z.read(f"ppt/slides/slide{i}.xml"))
            path = notes_path(z, i)
            check(path not in notes_files, f"Reused speaker notes on slide {i}")
            notes_files.add(path)
            notes = ET.fromstring(z.read(path))
            tables += len(slide.findall(".//{*}tbl"))
            text = [p.text or "" for p in notes.findall(".//{*}t")]
            check("Notes" in text and "Sources" in text and len(notes.findall(".//{*}buChar")) >= 2,
                  f"Missing speaker notes or references on slide {i}")
            if i == team:
                check_contributions((root / "README.md").read_text(encoding="utf-8"), report_facts.contributions(numbered),
                                    slide, "".join(text))
            if count == 24 and position == 11:
                check(len(slide.findall(".//{*}cxnSp")) == 7, "Lost native topology connectors")
            if count == 20 and position == 10:
                # This edition uses the exported architecture drawing for the topology.
                links = ET.fromstring(z.read(f"ppt/slides/_rels/slide{i}.xml.rels"))
                targets = {r.get("Id"): posixpath.normpath(posixpath.join("ppt/slides", r.get("Target"))).lstrip("/")
                           for r in links if r.get("Type", "").endswith("/image")}
                images = [targets[v] for blip in slide.findall(".//{*}blip")
                          for k, v in blip.attrib.items() if k.endswith("}embed")]
                check(len(images) == 1 and sha(z.read(images[0])) ==
                      file_hash(root / "docs/diagrams/01_system_architecture.png"), "Wrong topology drawing")
        check(tables == expected_tables, "Lost editable tables")
        books = [p for p in z.namelist() if p.endswith(".xlsx")]
        check(len(books) == 1, "Missing chart workbook")
        with ZipFile(BytesIO(z.read(books[0]))) as workbook:
            sheet = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
            cells = {c.get("r"): c.findtext("{*}v") for c in sheet.findall(".//{*}c")}
            check("captures/analysis_summary.json" in cells.get("A5", ""), "Missing chart source")
            for row, key in ((2, "recording"), (3, "muted_at_receiver")):
                for col, hz in (("B", "440"), ("D", "660")):
                    check(float(cells[f"{col}{row}"]) == data["recordings"][key][hz],
                          "WAV value differs from the slide chart workbook")


def verify(root=ROOT, *, binaries=False, require_zip=False, recheck=False, candidate=None, current=False):
    root = root.resolve()
    stamps = load(root / STAMPS) if candidate is None else candidate
    if current:
        check(not (candidate or require_zip or binaries), "Use the frozen manifest for a full course package")
        check_archived_evidence(root, stamps)
        release = load(root / DESKTOP)
    else:
        check_stamps(root, stamps)
        release = stamps
    data = load_verified(root / "captures", recheck)
    check(all(data[k] == stamps["linux"][k] for k in ("runId", "commit", "binarySha256")),
          "Wrong capture batch")
    check_run(root / "captures/e2e_run_report.json", stamps["linux"], "Linux", "offscreen", SCENARIOS, "dumpcap")
    timeline = media_timeline.read_or_build(data, root / "captures", root / "docs", recheck)
    for name, text in render(data, timeline).items():
        check(text == (root / "docs" / name).read_text(encoding="utf-8"), f"Regenerate {name}")
    print("PASS  14 份原始接口抓包、3 段 Linux WAV、逐包时间轴和离线复核页" + ("，含 TShark 复算" if recheck else ""))
    for platform in ("macos", "windows"):
        check(stamps[platform]["commit"] == data["commit"], f"Wrong application version for {platform}")
        label = "README_macOS使用说明.txt" if platform == "macos" else "BUILD_VERIFICATION.txt"
        info = (root / ("release-"+platform) / label).read_text(encoding="utf-8")
        for key in ("commit", "binarySha256", "zipSha256"):
            check(release[platform][key] in info, f"Wrong {key} in {label}")
        if current:
            system, qt, cases = (("Darwin", "offscreen", SCENARIOS) if platform == "macos"
                                 else ("Windows", "windows", BASIC))
            folder = root / ("release-" + platform) / "verification"
            log = check_run(folder / "e2e_run_report.json", release[platform], system, qt, cases)
            check_recordings(folder, log)
            if platform == "windows":
                check(str(log["runId"]) == release[platform]["runId"], "Windows desktop run mismatch")
    win = check_run(root / "release-windows/e2e_run_report.json", stamps["windows"], "Windows", "windows", BASIC)
    check(str(win["runId"]) == stamps["windows"]["runId"], "Windows build run mismatch")
    check_recordings(root / "release-windows/recordings", win)
    check_windows_regression(root)
    check_macos_runs(root, stamps["macos"])
    folder = root / "release-macos/long-call"
    check_long_call(load(folder / "result.json"), (folder / "server.txt").read_text(encoding="utf-8"),
                    (folder / "coturn.txt").read_text(encoding="utf-8"), stamps["macos"])
    print("PASS  两个桌面包的 6 段 WAV、音频控件与 Windows 中文路径对照")
    check_documents(root, data, timeline)
    print("PASS  双端记录、ICE 重复试验与持续通话、报告表格、课件图表及分工")
    if binaries or require_zip:
        check_windows(root, stamps["windows"], require_zip)
        check_macos(root, stamps["macos"])
        print("PASS  Windows x64 文件与程序架构，Mac arm64 ZIP、框架链接及 10 个 Mach-O 对象")
    elif current:
        print("PASS  现有文稿、原实验记录与独立桌面版记录。未检查发行包文件。")
    else:
        print("本次仅核查源码与实验材料。完整交付包请另加 --binaries。")


def parse_args(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--current", dest="scope", action="store_const", const="current", default="current",
                      help="Check current documents, original experiments and desktop records (default)")
    mode.add_argument("--report-only", dest="scope", action="store_const", const="report",
                      help="Verify the lab report and its evidence independently of the presentation")
    mode.add_argument("--snapshot", dest="scope", action="store_const", const="snapshot",
                      help="Require the exact frozen course source and document fingerprints")
    mode.add_argument("--binaries", dest="scope", action="store_const", const="binaries",
                      help="Require the frozen snapshot and both matching desktop distributions")
    cli.add_argument("--recheck", action="store_true", help="Re-dissect every file with TShark")
    return cli.parse_args(argv)


if __name__ == "__main__":
    options = parse_args()
    try:
        if options.scope == "report":
            check_archived_evidence(ROOT, load(ROOT / STAMPS))
            data = load_verified(ROOT / "captures", options.recheck)
            timeline = media_timeline.read_or_build(data, ROOT / "captures", ROOT / "docs", options.recheck)
            check_report(ROOT, data, timeline)
            print("PASS  实验报告、双机记录、P2P 呼叫、抓包与媒体测量附表")
        else:
            verify(binaries=options.scope == "binaries", recheck=options.recheck, current=options.scope == "current")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, BadZipFile, ET.ParseError, struct.error) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        sys.exit(1)
