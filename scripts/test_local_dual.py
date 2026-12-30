#!/usr/bin/env python3
"""Exercise the packaged client's actual header path in a private profile."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import tempfile
import time

from run_e2e_capture import HOST, choose_port, require, sha256, source_revision


def command(control_port, cmd="status", **kwargs):
    with socket.create_connection((HOST, control_port), timeout=12) as sock:
        sock.sendall((json.dumps(dict(cmd=cmd, **kwargs)) + "\n").encode())
        with sock.makefile("rb") as fp:
            data = json.loads(fp.readline(65536))
    require(data.get("ok"), f"{cmd}: {data}")
    return data


def wait_for(port, condition, reason, timeout=30):
    end = time.monotonic() + timeout
    state = {}
    while time.monotonic() < end:
        try:
            state = command(port)
            if condition(state):
                return state
        except (ConnectionError, OSError):
            pass
        time.sleep(0.12)
    raise RuntimeError(f"Timeout waiting for {reason}: {state}")


def released(port):
    with socket.socket(type=socket.SOCK_DGRAM) as udp:
        udp.bind((HOST, port))
    with socket.socket() as tcp:
        tcp.settimeout(0.3)
        require(tcp.connect_ex((HOST, port)) != 0, f"Listener still running on {port}")


def exercise(args, tmp):
    ports = set()
    a, b = choose_port(ports), choose_port(ports)
    env = dict(os.environ, QT_QPA_PLATFORM=args.platform)
    # The portable application shouldn't be able to pick a system Python.
    if args.binary.parent.name == "MacOS" or (args.binary.parent / "helpers").is_dir():
        for name in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "DYLD_LIBRARY_PATH",
                     "DYLD_FRAMEWORK_PATH", "BUPT_STUDIO_VIDEO"):
            env.pop(name, None)
        if os.name == "nt":
            # Windows normalizes keys to uppercase before copying to a plain dict.
            root = os.environ["SYSTEMROOT"]
            env["PATH"] = os.pathsep.join((os.path.join(root, "System32"), root))
        else:
            env["PATH"] = "/usr/bin:/bin"
    argv = [str(args.binary), "--data-dir", str(tmp), "--control-port", str(a), "--colorbar", "--null-audio"]
    report = dict(commit=source_revision(), binarySha256=sha256(args.binary), system=platform.system(),
                  qtPlatform=args.platform, startedUtc=datetime.now(timezone.utc).isoformat(), calls=[])

    def capture(port, name):
        if args.screenshots:
            command(port, "screenshot", path=str(args.screenshots / (name + ".png")))

    def select(scene="local"):
        if scene == "p2p" and args.p2p_ip:
            # Isolate a demo that's already listening on the default interface.
            # Local launches still run through the header; only P2P uses an explicit binding.
            report["p2pAddress"] = args.p2p_ip
            command(a, "apply_preset", preset="p2p", user="3001", localIp=args.p2p_ip, port=5062)
            return
        command(a, "activate_scene", scene=scene, peerControlPort=b)

    def pair():
        select()
        first = wait_for(a, lambda s: s["registered"] and s["companionPid"] > 0,
                         "primary registration", 150 if os.name == "nt" else 55)
        second = wait_for(b, lambda s: s["registered"], "companion registration")
        port = first["localServerPort"]
        require(port and first["dialTarget"] == f"sip:3002@{HOST}:{port}" and
                second["dialTarget"] == f"sip:3001@{HOST}:{port}", "Mismatched dial targets")
        require(not second["companionPid"] and not second["localServerPort"], "Recursive companion")
        print("PAIR", first["dialTarget"], second["dialTarget"], flush=True)
        return first

    def call(caller, callee, video, upgrade=False):
        command(caller, "call", uri=command(caller)["dialTarget"], video=video)
        wait_for(callee, lambda s: s["incomingCallId"] >= 0, "incoming call")
        require(not command(caller)["presetEnabled"], "Mode selector active during call")
        if not video:
            capture(callee, "incoming")
        command(callee, "answer", video=video)
        def connected(s):
            return s["confirmed"] and s["audioActive"] and min(s["audioTx"], s["audioRx"]) > 0 and (
                not video or min(s["remoteFrames"], s["videoTx"], s["videoRx"]) > 0)
        states = [wait_for(n, connected, "media") for n in (a,b)]
        require(states[0]["callId"] and states[0]["callId"] == states[1]["callId"], "Call-ID mismatch")
        fields = ["callId","audioTx","audioRx","remoteFrames","videoTx","videoRx"]
        report["calls"].append(dict(caller="3001" if caller == a else "3002", video=video,
                                    samples=[{k:s[k] for k in fields} for s in states]))
        if upgrade:
            def enable_twice(port):
                command(port, "video", on=True)
                command(port, "video", on=True)

            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(enable_twice, (caller, callee)))
            for n, initial in zip((a, b), states):
                final = wait_for(n, lambda s: s["confirmed"] and not s["videoUpgradePending"] and
                                 min(s["remoteFrames"], s["videoTx"], s["videoRx"]) > 2 and
                                 s["audioRx"] > initial["audioRx"], "simultaneous video upgrade")
                require(final["callId"] == initial["callId"], "Video upgrade replaced the voice call")
            print("PASS: simultaneous video upgrade with repeated requests", flush=True)
        command(callee, "hangup")
        for n in (a,b):
            wait_for(n, lambda s: s["currentCallId"] < 0 and s["presetEnabled"], "hangup")
        print("CALL", report["calls"][-1]["caller"], "video" if video else "voice", flush=True)

    for cycle in range(2):
        log = tmp / "client.log"
        with log.open("ab") as output:
            proc = subprocess.Popen(argv, cwd=tmp, env=env, stdout=output, stderr=output)
        try:
            boot = wait_for(a, lambda s: s["presetEnabled"], "main window")
            require(not any(boot[k] for k in ("localServerPort","companionPid","registered","activeScene","initialized")),
                    "Local service started before user selection")
            if not cycle:
                capture(a, "choose")
                for mode in ("lan", "p2p", "local"):
                    command(a, "select_guide", scene=mode)
                    state = command(a)
                    require(not state["companionPid"] and not state["localServerPort"], "Preview triggered a launch")
            first = pair()
            port = first["localServerPort"]
            if not cycle:
                report["port"] = port
                capture(a, "local")
                select()
                require(command(a)["companionPid"] == first["companionPid"] and
                        command(a)["localServerPort"] == port, "Duplicate window or server")
                call(a, b, False)
                command(b, "quit")
                wait_for(a, lambda s: not s["companionPid"], "closing companion")
                again = pair()
                require(again["localServerPort"] == port and again["companionPid"] != first["companionPid"],
                        "Companion was not replaced on the same service")
                call(b, a, True)
                # The second P2P activation used to fail on Windows because
                # the local helper inherited the first UDP socket.
                report["p2pPorts"] = []
                for _ in range(2):
                    select("p2p")
                    direct = wait_for(a, lambda s: s["activeScene"] == "p2p" and not s["localServerPort"] and
                                      not s["companionPid"], "P2P without local services")
                    if args.p2p_ip:
                        require(direct["localUri"] == f"sip:3001@{args.p2p_ip}:5062", "Wrong P2P binding")
                    released(port)
                    released(b)
                    report["p2pPorts"].append(direct["boundPort"])
                    port = pair()["localServerPort"]
                require(report["p2pPorts"][0] > 0 and len(set(report["p2pPorts"])) == 1,
                        "P2P could not reclaim its listening port")
            else:
                require(port != 5060, "Occupied SIP port was reused")
                report["fallbackPort"] = port
                call(a, b, False, upgrade=True)
            command(a, "quit")
            require(proc.wait(timeout=18) == 0, "Main window exit")
            released(port)
            released(b)
        except Exception:
            print(log.read_text(errors="replace")[-1000:])
            raise
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)
        if not cycle:
            # Exercise the busy-port path without interfering with an existing listener.
            try:
                args.blocker.bind((HOST,5060))
            except OSError:
                pass
    report["passed"] = True
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--platform", default="offscreen")
    cli.add_argument("--report", type=Path, required=True)
    cli.add_argument("--screenshots", type=Path)
    cli.add_argument("--p2p-ip", help="Use this local IPv4 for P2P when another app owns the default interface")
    args = cli.parse_args()
    args.binary = args.binary.resolve()
    if args.screenshots:
        args.screenshots = args.screenshots.resolve()
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="local dual ") as directory, socket.socket(type=socket.SOCK_DGRAM) as blocker:
        args.blocker = blocker
        result = exercise(args, Path(directory))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("PASS: single window, preview, registration, repeat, reopen, bidirectional calls, P2P switch, restart, busy port, cleanup")
