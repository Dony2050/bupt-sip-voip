#!/usr/bin/env python3
"""Exercise a freshly started Linux host-network Compose lab using real clients."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from run_e2e_capture import HOST, Lab, ROOT, ice, require, service_ready, tcp, wait_until


class ComposeLab(Lab):
    def compose(self, *arguments):
        return subprocess.check_output(
            ["docker", "compose", "-f", str(ROOT / "server/docker-compose.yml"),
             "-p", self.args.project, *arguments], text=True, timeout=18,
        )

    def check_services(self):
        running = set(self.compose("ps", "--status", "running", "--services").split())
        require(running == {"bupt-sip-server", "bupt-coturn"}, f"Unexpected running services: {running}")
        wait_until("Compose OPTIONS", lambda: service_ready("sip", HOST, self.sip), bool)
        wait_until("Compose Binding", self.turn_ready, bool)

    def update_count(self):
        return self.compose("logs", "--no-color", "bupt-sip-server").count(" -> UPDATE ")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True, help="Fresh Compose project on dedicated 5060/3478")
    cli.add_argument("--binary", type=lambda p: Path(p).resolve(), required=True)
    cli.set_defaults(qt_platform="offscreen", isolated_path=False, screenshots=False,
                     sip_port=5060, stun_port=3478)
    args = cli.parse_args()
    for case in ("tcp", "relay"):
        with tempfile.TemporaryDirectory(prefix="bupt-compose-") as tmp:
            lab = ComposeLab(args, Path(tmp), Path(tmp), {"events": []})
            success = False
            try:
                lab.check_services()
                if case == "tcp":
                    tcp(lab)
                else:
                    ice(lab, "relay")
                success = True
            finally:
                success = lab.cleanup(success)
            require(success, f"Compose {case} shutdown failed")
            print(f"PASS compose {case}")


if __name__ == "__main__":
    main()
