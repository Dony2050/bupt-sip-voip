"""Run a private 3001/3002 call and compare the capture panel with TShark.

Requires capture access to the host loopback adapter. Uses temporary profiles,
null audio and test video. Raw test frames stay in the temporary directory.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from test_local_dual import choose_port, command, require, sha256, wait_for


def exercise(binary, platform, tshark, temp):
    ports = set()
    a, b = choose_port(ports), choose_port(ports)
    env = dict(os.environ, BUPT_CAPTURE_TEST="1", QT_QPA_PLATFORM=platform)
    proc = subprocess.Popen([str(binary), "--control-port", str(a), "--data-dir", str(temp),
                             "--null-audio", "--colorbar"], env=env, stdout=subprocess.DEVNULL)
    result = {"startedUtc": datetime.now(timezone.utc).isoformat(), "binarySha256": sha256(binary)}

    def capture(action, **options):
        return command(a, "capture", action=action, **options)

    try:
        wait_for(a, lambda s: s["ok"], "startup", 60)
        command(a, "activate_scene", scene="local", peerControlPort=b)
        primary = wait_for(a, lambda s: s["registered"], "3001 registration")
        wait_for(b, lambda s: s["registered"], "3002 registration")
        state = capture("start")
        require(state["wire"], "Network capture unavailable: " + state["notice"])
        command(a, "register")
        wait_for(a, lambda s: s["registered"], "registration refresh")
        command(a, "call", uri=primary["dialTarget"], video=True)
        wait_for(b, lambda s: s["incomingCallId"] >= 0, "ring")
        command(b, "answer", video=True)
        wait_for(a, lambda s: s["confirmed"] and s["remoteFrames"] > 0, "video")
        live = capture("status")
        require(live["active"] and any(" INVITE /" in m for m in live["messages"]), "Missing live INVITE")
        command(b, "hangup")
        wait_for(a, lambda s: s["currentCallId"] < 0, "disconnect")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if any(" 200 OK /" in m and m.endswith(" BYE") for m in capture("status")["messages"]):
                break
            time.sleep(0.1)
        stopped = capture("stop")
        require(stopped["wire"] and not stopped["active"], "Capture did not stop")
        filename = capture("save")["file"]
        args = [tshark, "-r", filename, "-d", f"udp.port=={primary['boundPort']},sip", "-Y", "sip",
                "-T", "fields", "-e", "frame.number", "-e", "sip.Method", "-e", "sip.Status-Code",
                "-e", "sip.CSeq.seq", "-e", "sip.CSeq.method"]
        verified = []
        decoded = subprocess.check_output(args, text=True).splitlines()
        require(len(decoded) == len(stopped["messages"]), "Unexpected SIP message count")
        for i, (msg, line) in enumerate(zip(stopped["messages"], decoded)):
            number, method, code, seq, original = line.split("\t")
            require(msg.startswith(f"{number} {method or code} ") and msg.endswith(f" / {seq} {original}"),
                    f"Panel and pcapng differ at frame {number}")
            lesson = capture("select", row=i)["lesson"].splitlines()
            require(len(lesson) == 3 and len(lesson[1]) < 60 and len(lesson[2]) < 80, "Expected a short caption")
            verified.append((method or code) + " " + original if code else method)
        required = ["REGISTER", "200 REGISTER", "INVITE", "180 INVITE", "200 INVITE", "ACK", "BYE", "200 BYE"]
        events = iter(verified)
        require(all(item in events for item in required), "Incomplete registration/call sequence")
        result.update(passed=True, frames=stopped["frames"], verified=verified)
        return result
    finally:
        if proc.poll() is None:
            try:
                command(a, "quit")
                proc.wait(timeout=25)
            except (OSError, subprocess.TimeoutExpired):
                proc.terminate()
                proc.wait(timeout=15)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--platform", default="windows" if os.name == "nt" else "offscreen")
    cli.add_argument("--tshark", default=shutil.which("tshark"))
    args = cli.parse_args()
    if not args.tshark:
        cli.error("Provide --tshark or add Wireshark's tshark to PATH")
    with tempfile.TemporaryDirectory(prefix="SIP capture ") as directory:
        print(json.dumps(exercise(args.binary.resolve(strict=True), args.platform, args.tshark, Path(directory)), indent=2))
