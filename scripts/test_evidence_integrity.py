#!/usr/bin/env python3
"""Failure-path tests using disposable copies of the real lab files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from analyze_pcaps import find_tshark
from build_evidence import ROOT, load_verified
import media_timeline


class EvidenceIntegrity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "实验 副本"
        shutil.copytree(ROOT / "captures", self.data, ignore=shutil.ignore_patterns("legacy-tap"))
        self.index = self.data / "analysis_summary.json"
        self.original = self.index.read_bytes()
        self.manifest = self.data / "e2e_run_report.json"
        self.first = self.data / "01_register_digest_md5.pcapng"

    def change(self, path, keys, value):
        document = sub = json.loads(path.read_text(encoding="utf-8"))
        for k in keys[:-1]:
            sub = sub[k]
        sub[keys[-1]] = value
        path.write_text(json.dumps(document), encoding="utf-8")

    def rejected_command(self, script, message, *extra):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / script),
                                 "--captures", str(self.data), *extra], capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message.encode(), result.stderr)
        self.assertEqual(self.index.read_bytes(), self.original)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def rejected(self, offline, analyzer):
        # The viewer validates provenance without starting a dissector. Test
        # its precise reason even when TShark is absent from the desktop.
        with self.assertRaisesRegex((OSError, ValueError), offline):
            load_verified(self.data)
        output = self.data / "未生成"
        self.rejected_command("build_evidence.py", offline, "--output-dir", str(output))
        self.assertFalse(output.exists())
        if shutil.which(find_tshark()):
            self.rejected_command("analyze_pcaps.py", analyzer)

    def test_missing_tshark_preserves_index(self):
        self.rejected_command("analyze_pcaps.py", "FileNotFoundError",
                              "--tshark", str(self.data / "not-installed" / "tshark"))

    def test_missing_capture(self):
        self.first.unlink()
        self.rejected("01_register_digest_md5.pcapng", "FileNotFoundError")

    def test_truncated_capture(self):
        self.first.write_bytes(self.first.read_bytes()[:200])
        self.rejected("SHA-256 mismatch", "SHA-256 mismatch")

    def test_failed_scenario(self):
        self.change(self.manifest, ["scenarios", "register", "passed"], False)
        self.rejected("Unverified scenario: register", "Scenario failed")

    def test_mixed_runs(self):
        self.change(self.data/"network/network_report.json", ["runId"], "different")
        self.rejected("Different experiment", "Mixed runs")

    def test_manifest_hash(self):
        self.change(self.manifest, ["scenarios", "register", "captureSha256"], "0" * 64)
        self.rejected("Capture record mismatch", "SHA-256 mismatch")

    def test_missing_metadata(self):
        self.change(self.manifest, ["scenarios", "register", "events"], [])
        self.rejected("Unverified scenario: register", "Unexpected capture count")

    def test_mismatched_audio(self):
        (self.data/"muted_3001.wav").write_bytes((self.data/"call_recording_3001_3002.wav").read_bytes())
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            load_verified(self.data)

    def test_incomplete_index(self):
        self.change(self.index, ["captures"], {})
        with self.assertRaisesRegex(ValueError, "14-file"):
            load_verified(self.data)

    def timeline(self):
        data = load_verified(self.data)
        series = media_timeline.read_or_build(data, self.data, ROOT / "docs")
        case = next(c for c in series["files"].values() if c["tracks"])
        return data, series, case

    def test_unrelated_timeline(self):
        data, series, case = self.timeline()
        case["sha256"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "wrong capture"):
            media_timeline.validate(data, series)

    def test_missing_timeline_packet(self):
        data, series, case = self.timeline()
        case["tracks"][0].pop()
        with self.assertRaisesRegex(ValueError, "packet count"):
            media_timeline.validate(data, series)

    def test_timeline_out_of_order(self):
        data, series, case = self.timeline()
        track = case["tracks"][0]
        track[2], track[3] = track[3], track[2]
        with self.assertRaisesRegex(ValueError, "check capture order"):
            media_timeline.validate(data, series)

    def test_timeline_duplicate_sequence(self):
        data, series, case = self.timeline()
        track = case["tracks"][0]
        track[2][2] = track[1][2]
        with self.assertRaisesRegex(ValueError, "sequence statistics"):
            media_timeline.validate(data, series)

    def test_valid_evidence(self):
        self.assertEqual(len(load_verified(self.data)["captures"]), 14)


if __name__ == "__main__":
    print("Checking the offline viewer and " + ("TShark analyzer" if shutil.which(find_tshark())
          else "missing-tool handling (no TShark available for additional analyzer checks)"))
    unittest.main()
