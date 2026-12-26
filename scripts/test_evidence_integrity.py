#!/usr/bin/env python3
"""Failure-path tests using disposable copies of the real lab files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from build_evidence import ROOT, load_verified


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

    def rejected(self, message):
        with self.assertRaises((OSError, ValueError)):
            load_verified(self.data)
        result = subprocess.run([sys.executable, str(ROOT / "scripts/analyze_pcaps.py"),
                                 "--captures", str(self.data)], capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn(message.encode(), result.stderr)
        self.assertEqual(self.index.read_bytes(), self.original)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def test_missing_capture(self):
        self.first.unlink()
        self.rejected("FileNotFoundError")

    def test_truncated_capture(self):
        self.first.write_bytes(self.first.read_bytes()[:200])
        self.rejected("SHA-256 mismatch")

    def test_failed_scenario(self):
        self.change(self.manifest, ["scenarios", "register", "passed"], False)
        self.rejected("Scenario failed")

    def test_mixed_runs(self):
        self.change(self.data/"network/network_report.json", ["runId"], "different")
        self.rejected("Mixed runs")

    def test_manifest_hash(self):
        self.change(self.manifest, ["scenarios", "register", "captureSha256"], "0" * 64)
        self.rejected("SHA-256 mismatch")

    def test_missing_metadata(self):
        self.change(self.manifest, ["scenarios", "register", "events"], [])
        self.rejected("Unexpected capture count")

    def test_mismatched_audio(self):
        (self.data/"muted_3001.wav").write_bytes((self.data/"call_recording_3001_3002.wav").read_bytes())
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            load_verified(self.data)

    def test_incomplete_index(self):
        self.change(self.index, ["captures"], {})
        with self.assertRaisesRegex(ValueError, "14-file"):
            load_verified(self.data)

    def test_valid_evidence(self):
        self.assertEqual(len(load_verified(self.data)["captures"]), 14)


if __name__ == "__main__":
    unittest.main()
