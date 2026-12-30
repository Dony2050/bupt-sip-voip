#!/usr/bin/env python3
"""Exercise rejected deliveries with copies of the recorded runs; no running softphone required."""
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import report_facts
from package_submission import allowed
from verify_delivery import (BASIC, DECK, REPORT, ROOT, STAMPS, WIN_ZIP, WINDOWS_DIR,
                             check_archived_evidence, check_contributions, check_run, check_stamps,
                             check_windows_files, check_long_call, contribution_part, load, notes_path,
                             parse_args, slide_order, verify)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.stamps = load(ROOT / STAMPS)
        self.win = self.stamps["windows"]
        self.log = load(ROOT / "release-windows/e2e_run_report.json")

    def verify_case(self):
        path = self.temp / "双端 验证.json"
        path.write_text(json.dumps(self.log), encoding="utf-8")
        check_run(path, self.win, "Windows", "windows", BASIC)

    def test_unrelated_binary(self):
        self.log["binarySha256"] = self.stamps["macos"]["binarySha256"]
        with self.assertRaisesRegex(ValueError, "different binary"):
            self.verify_case()

    def test_missing_scenario(self):
        del self.log["scenarios"]["upgrade"]
        with self.assertRaisesRegex(ValueError, "Missing or extra"):
            self.verify_case()

    def test_exit_while_attached(self):
        event = next(e for e in self.log["scenarios"]["register"]["events"] if e["event"] == "control_shutdown")
        for field, bad in (("exitCode", -11), ("activeConnections", 0), ("pendingLine", False)):
            with self.subTest(field=field):
                original = event[field]
                event[field] = bad
                with self.assertRaisesRegex(ValueError, "Attached control"):
                    self.verify_case()
                event[field] = original

    def test_green_flag_without_decoded_frames(self):
        for e in self.log["scenarios"]["proxy"]["events"]:
            if e["event"] == "media" and e["user"] == "3002":
                e["remoteFrames"] = 0
        with self.assertRaisesRegex(ValueError, "media sample"):
            self.verify_case()

    def test_mixed_calls(self):
        scenarios = self.log["scenarios"]
        other = next(e["callId"] for e in scenarios["tcp"]["events"] if e["event"] == "media")
        for e in scenarios["direct"]["events"]:
            if e["event"] == "media" and e["user"] == "3001":
                e["callId"] = other
        with self.assertRaisesRegex(ValueError, "media sample"):
            self.verify_case()

    def test_return_call_missing_receiver(self):
        case = self.log["scenarios"]["direct"]
        case["events"] = [e for e in case["events"]
                          if not (e["event"] == "media" and e["user"] == "3001" and not e["videoCodec"])]
        with self.assertRaisesRegex(ValueError, "media sample"):
            self.verify_case()

    def test_upgrade_without_voice(self):
        case = self.log["scenarios"]["upgrade"]
        case["events"] = [e for e in case["events"] if e["event"] != "media" or e["videoCodec"]]
        with self.assertRaisesRegex(ValueError, "before upgrade"):
            self.verify_case()

    def test_clock_has_no_microphone(self):
        for e in self.log["scenarios"]["lifecycle"]["events"]:
            if e["event"] == "ready" and e["user"] == "3003":
                e["inputControl"] = True
        with self.assertRaisesRegex(ValueError, "Audio route"):
            self.verify_case()

    def test_wav_changed_after_refused_recording(self):
        for e in self.log["scenarios"]["proxy"]["events"]:
            if e["event"] == "recording_guards":
                e["original"] = "incorrect"
        with self.assertRaisesRegex(ValueError, "WAV protection"):
            self.verify_case()

    def test_missing_digits(self):
        for sample in self.log["scenarios"]["proxy"]["events"]:
            if sample["event"] == "dtmf_received":
                sample["digits"] = "58"
        with self.assertRaisesRegex(ValueError, "telephone"):
            self.verify_case()

    def test_ivr_requires_samples_after_resume(self):
        events = self.log["scenarios"]["ivr"]["events"]
        last = [e for e in events if e["event"] == "media"][-1]
        events.remove(last)
        with self.assertRaisesRegex(ValueError, "PCMA samples"):
            self.verify_case()

    def test_tcp_ivr_mixed_call(self):
        for sample in self.log["scenarios"]["tcp"]["events"]:
            if sample["event"] == "tcp_ivr":
                sample["callId"] = "different"
        with self.assertRaisesRegex(ValueError, "TCP IVR"):
            self.verify_case()

    def test_both_sides_of_hold(self):
        case = self.log["scenarios"]["upgrade"]
        case["events"] = [event for event in case["events"] if event.get("holder") != "3001"]
        with self.assertRaisesRegex(ValueError, "consent"):
            self.verify_case()

    def test_muted_audio_is_not_video_pause(self):
        for sample in self.log["scenarios"]["proxy"]["events"]:
            if sample["event"] == "pause_video_preserve_audio":
                sample["rxAudioDelta"] = 0
        with self.assertRaisesRegex(ValueError, "interrupted"):
            self.verify_case()

    def test_only_one_relay(self):
        log = load(ROOT / "release-macos/e2e_run_report.json")
        for e in log["scenarios"]["relay"]["events"]:
            if e["event"] == "nominated" and e["user"] == "3001":
                e["audio"] = e["audio"].replace("relay ", "host ", 1)
        path = self.temp / "relay.json"
        path.write_text(json.dumps(log), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "relay to relay"):
            check_run(path, self.stamps["macos"], "Darwin", "offscreen", log["scenarios"].keys())

    def test_reject_wrong_report_values(self):
        data = load(ROOT / "captures/analysis_summary.json")
        timeline = load(ROOT / "docs/媒体时间轴.json")
        original = (ROOT / report_facts.SUPPLEMENT).read_text(encoding="utf-8")
        tables = report_facts.markdown_tables(original)
        report_facts.compare_measurements(ROOT, tables, data, timeline)
        for number, column in (("4-1", 2), ("4-2", 2), ("5-1", 4), ("5-2", 3), ("5-3", 3), ("5-4", 4),
                               ("6-1", 1), ("6-2", 3), ("6-3", 5), ("7-1", 2)):
            with self.subTest(table=number):
                changed = report_facts.markdown_tables(original)
                changed[number][1][column] += "0"
                with self.assertRaisesRegex(ValueError, "table " + number):
                    report_facts.compare_measurements(ROOT, changed, data, timeline)

    def test_video_paragraph_must_match_capture_even_when_table_is_correct(self):
        data = load(ROOT / "captures/analysis_summary.json")
        timeline = load(ROOT / "docs/媒体时间轴.json")
        md = (ROOT / report_facts.SUPPLEMENT).read_text(encoding="utf-8")
        report_facts.compare_upgrade(md, data, timeline)
        before, after = md.split("## 样本 09 的视频启停", 1)
        for field in ("#", "视频端口为 "):
            wrong = before + "## 样本 09 的视频启停" + after.replace(field, field + "99", 1)
            with self.assertRaisesRegex(ValueError, "sample 09"):
                report_facts.compare_upgrade(wrong, data, timeline)

    def test_field_report_must_match_observations(self):
        data = load(ROOT / "captures/analysis_summary.json")
        timeline = load(ROOT / "docs/媒体时间轴.json")
        md = (ROOT / (REPORT + ".md")).read_text(encoding="utf-8")
        report_facts.compare_field_report(ROOT, md, report_facts.markdown_tables(md), data, timeline)
        for actual, incorrect, error in (("17:13:53", "17:13:54", "table 2-2"),
                                         ("19 秒和 17 秒", "19 秒和 37 秒", "VPS durations"),
                                         ("最大间隔 32 秒", "最大间隔 33 秒", "VPS renewals"),
                                         ("52 帧和 88 帧", "52 帧和 89 帧", "P2P decoded"),
                                         ("#1586", "#1587", "sample 09"),
                                         ("21295 ↔ 22495", "21295 ↔ 22496", "table 4-1"),
                                         ("67F959AC", "67F959AD", "table 4-2")):
            with self.subTest(value=actual), self.assertRaisesRegex(ValueError, error):
                wrong = md.replace(actual, incorrect, 1)
                report_facts.compare_field_report(ROOT, wrong, report_facts.markdown_tables(wrong), data, timeline)

    def test_register_and_nat_report_require_the_right_transactions(self):
        data = load(ROOT / "captures/analysis_summary.json")
        first = next(iter(data["captures"].values()))
        first["sip"][1]["branch"] = "different-transaction"
        with self.assertRaisesRegex(ValueError, "4-1"):
            report_facts.registration_rows(first)
        outside = next(v for k, v in data["captures"].items() if k.startswith("12_"))
        outside["sip"] = [p for p in outside["sip"]
                          if not (p["method"] == "REGISTER" and p["status"] == 200)]
        with self.assertRaisesRegex(ValueError, "6-1"):
            report_facts.nat_rows(data, outside)

    def test_word_must_agree_with_markdown_and_references(self):
        md = (ROOT / (REPORT + ".md")).read_text(encoding="utf-8")
        with ZipFile(ROOT / (REPORT + ".docx")) as z:
            word = ET.fromstring(z.read("word/document.xml"))
            refs = z.read("word/_rels/document.xml.rels")
        tables = report_facts.markdown_tables(md)
        report_facts.compare_word(md, tables, word, refs)
        with self.assertRaisesRegex(ValueError, "Word text"):
            report_facts.compare_word(md.replace("视频端口为 ", "视频端口为 99", 1), tables, word, refs)
        with self.assertRaisesRegex(ValueError, "reference links"):
            report_facts.compare_word(md.replace("https://", "http://", 1), tables, word, refs)
        tables["1-1"][1][0] += "?"
        with self.assertRaisesRegex(ValueError, "Word table 1-1"):
            report_facts.compare_word(md, tables, word, refs)

    def test_long_call_requires_continuous_decode_and_same_dialog(self):
        base = ROOT / "release-macos/long-call"
        sip, turn = [(base / name).read_text(encoding="utf-8") for name in ("server.txt", "coturn.txt")]
        for key in ("remoteFrames", "callId", "iceVideo", "noIncomingMedia"):
            with self.subTest(field=key):
                trial = load(base / "result.json")
                a, b = trial["samples"][3:5]
                b["3001"][key] = {"remoteFrames": a["3001"]["remoteFrames"], "callId": "different",
                                  "iceVideo": b["3001"]["iceAudio"], "noIncomingMedia": True}[key]
                with self.assertRaises((RuntimeError, ValueError)):
                    check_long_call(trial, sip, turn, self.stamps["macos"])

    def test_long_call_requires_registration_and_relay_logs(self):
        base = ROOT / "release-macos/long-call"
        sip, turn = [(base / name).read_text(encoding="utf-8") for name in ("server.txt", "coturn.txt")]
        report = load(base / "result.json")
        check_long_call(report, sip, turn, self.stamps["macos"])
        for field in ("Registered user=3001", "OPTIONS keep-alive", " -> UPDATE sip:", "Local relay addr:",
                      "allocation refreshed,", "lifetime=0", "CHANNEL_BIND processed, success"):
            with self.subTest(field=field):
                with self.assertRaises((RuntimeError, ValueError)):
                    check_long_call(report, sip.replace(field, ""), turn.replace(field, ""), self.stamps["macos"])

    def test_long_call_rejects_repeated_registration_lines(self):
        base = ROOT / "release-macos/long-call"
        sip, turn = [(base / name).read_text(encoding="utf-8") for name in ("server.txt", "coturn.txt")]
        report = load(base / "result.json")
        attempts = [line for line in sip.splitlines() if "Registered user=3001 " in line]
        with self.assertRaisesRegex(ValueError, "binding renewal"):
            check_long_call(report, sip.replace(attempts[1], attempts[0]), turn, self.stamps["macos"])

    def test_changed_source(self):
        path = "client/src/core/SipEngine.cpp"
        target = self.temp / path
        target.parent.mkdir(parents=True)
        target.write_bytes((ROOT / path).read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Changed since"):
            check_stamps(self.temp.resolve(), {"files": {path: self.stamps["files"][path]}})

    def test_report_recheck_and_frozen_delivery_are_separate(self):
        self.assertEqual(parse_args([]).scope, "current")
        self.assertEqual(parse_args(["--recheck"]), parse_args(["--current", "--recheck"]))
        self.assertEqual(parse_args(["--snapshot"]).scope, "snapshot")
        self.assertEqual(parse_args(["--binaries", "--recheck"]).scope, "binaries")

    def test_current_export_still_checks_original_experiment(self):
        check_archived_evidence(ROOT, self.stamps)
        self.stamps["files"]["release-windows/e2e_run_report.json"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Changed since"):
            check_archived_evidence(ROOT, self.stamps)
        with self.assertRaisesRegex(ValueError, "frozen manifest"):
            verify(current=True, require_zip=True)

    def test_contributions_match_report_readme_and_linked_notes(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        md = (ROOT / (REPORT + ".md")).read_text(encoding="utf-8")
        table = report_facts.contributions(report_facts.markdown_tables(md))
        with ZipFile(ROOT / (DECK + ".pptx")) as z:
            part = contribution_part(z, slide_order(z))
            slide = ET.fromstring(z.read(f"ppt/slides/slide{part}.xml"))
            notes = "".join(ET.fromstring(z.read(notes_path(z, part))).itertext())
        check_contributions(readme, table, slide, notes)
        with self.assertRaisesRegex(ValueError, "README"):
            check_contributions(readme.replace(table[1][1], "other"), table, slide, notes)
        with self.assertRaisesRegex(ValueError, "speaker notes"):
            check_contributions(readme, table, slide, "")
        table[2][1], table[2][2] = table[2][2], table[2][1]
        with self.assertRaisesRegex(ValueError, "slides"):
            check_contributions(readme, table, slide, notes)

    def test_private_data_excluded(self):
        for rel in ("demo/profiles/3002.json", "captures/legacy-tap/01.pcapng",
                    "course_materials/讲义.pptx", "../src", "/other", "demo\\profiles\\3001.json"):
            with self.subTest(rel=rel):
                self.assertFalse(allowed("BUPT-SipPhone/" + rel))
        self.assertTrue(allowed("BUPT-SipPhone/demo/start_3002.command"))

    def test_missing_platform_plugin(self):
        files = list(self.win["files"])
        files.remove("platforms/qwindows.dll")
        with self.assertRaisesRegex(ValueError, "inventory"):
            check_windows_files(files, self.fail, self.win)

    def test_changed_windows_executable(self):
        executable = "BUPT-SipPhone.exe"
        folder = ROOT / WIN_ZIP.parent / WINDOWS_DIR
        if (folder / executable).is_file():
            blob = (folder / executable).read_bytes()
        elif (ROOT / WIN_ZIP).is_file():
            with ZipFile(ROOT / WIN_ZIP) as z:
                blob = z.read(WINDOWS_DIR + "/" + executable)
        else:
            self.skipTest("Binary copy is only included in the full course package")
        files = [executable] + [f for f in self.win["files"] if f != executable]
        with self.assertRaisesRegex(ValueError, "Wrong Windows package member"):
            check_windows_files(files, lambda _: blob[:-1], self.win)


if __name__ == "__main__":
    unittest.main()
