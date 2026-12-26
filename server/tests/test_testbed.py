#!/usr/bin/env python3
"""Run the POSIX launcher in a temporary directory on OS-chosen ports."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from lab_services import service_ready


@unittest.skipUnless(os.name == "posix", "POSIX launcher")
class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "owned.json"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as port:
            port.bind(("127.0.0.1", 0))
            self.port = port.getsockname()[1]

    def run_action(self, action, *options, success=True):
        proc = subprocess.run([str(HERE / (action + "_testbed.sh")), "--sip-port", str(self.port), *options],
                              capture_output=True, timeout=22, env={**os.environ, "BUPT_RUN_DIR": str(self.root)})
        self.assertEqual(proc.returncode == 0, success, proc.stderr.decode(errors="replace"))

    def test_same_config_is_idempotent_and_stop_frees_port(self):
        self.addCleanup(self.run_action, "stop")
        self.run_action("start", "--no-turn")
        before = self.state.read_bytes()
        self.run_action("start", "--no-turn")
        self.assertEqual(self.state.read_bytes(), before)
        self.run_action("start", "--no-turn", "--no-tcp", success=False)
        self.assertTrue(service_ready("sip", "127.0.0.1", self.port))
        self.run_action("stop")
        self.assertEqual(json.loads(self.state.read_text()), {})
        self.assertFalse(service_ready("sip", "127.0.0.1", self.port))

    def test_refuse_reused_pid(self):
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.state.write_text(json.dumps({"sip": {"pid": other.pid, "identity": "different"}}))
            self.run_action("stop", success=False)
            self.assertIsNone(other.poll())
        finally:
            other.terminate()
            other.wait(timeout=4)

    def test_rollback_on_occupied_turn_port(self):
        self.addCleanup(self.run_action, "stop")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
            other.bind(("127.0.0.1", 0))
            self.run_action("start", "--turn-port", str(other.getsockname()[1]), success=False)
            self.assertEqual(json.loads(self.state.read_text()), {})
            self.assertFalse(service_ready("sip", "127.0.0.1", self.port))
            self.assertGreater(other.getsockname()[1], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
