#!/usr/bin/env python3
"""Optional long-running loopback call through coturn. No hardware, campus service or packet capture."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import time

from run_e2e_capture import Client, Lab, connect, hangup, require, sha256

USERS = ("3001", "3002")
COUNTERS = ("audioTx", "audioRx", "videoTx", "videoRx", "remoteFrames")
STATE = ("registered", "confirmed", "iceActive", "audioActive", "videoActive", "videoSending")


class LongCallLab(Lab):
    def start(self, name, command, **kwargs):
        if name == "server":
            command = list(command)
            command[command.index("--options-interval") + 1] = "30"
            command += ["--log-level", "DEBUG"]
        if name == "coturn":
            command = [*command, "--verbose"]
        return super().start(name, command, **kwargs)


def sample(clients, started):
    row = {"ms": round(1000 * (time.monotonic() - started))}
    for client in clients:
        s = client.status()
        row[client.user] = {k: s[k] for k in (*STATE, *COUNTERS, "noIncomingMedia", "callId",
                                              "audioLost", "videoLost", "iceAudio", "iceVideo")}
    return row


def check_series(rows, duration):
    require(len(rows) >= 2 and rows[-1]["ms"] >= duration * 1000, "Short call")
    cid = rows[0]["3001"]["callId"]
    require(cid, "No dialog identifier")
    for i, row in enumerate(rows):
        before = rows[i-1] if i else None
        require((0 < row["ms"] - before["ms"] <= 15000) if i else row["ms"] < 2000, "Missing samples")
        for medium in ("iceAudio", "iceVideo"):
            ends = [re.findall(r"relay (\S+:\d+)", row[u][medium]) for u in USERS]
            require(len(ends[0]) == 2 and ends[0] == ends[1][::-1], f"Mismatched {medium} nomination")
        for user in USERS:
            entry = row[user]
            label = f"{user} at {row['ms']} ms"
            require(entry["callId"] == cid, f"Dialog changed: {label}")
            require(all(entry[k] is True for k in STATE) and entry["noIncomingMedia"] is False,
                    f"Inactive media or account: {label}")
            for key in COUNTERS:
                require(entry[key] > (before[user][key] if i else 0), f"Counter {key} stopped: {label}")


def registration_stats(server, seconds):
    leases = {}
    replies = {}
    for user in USERS:
        leases[user] = [int(x) for x in re.findall(r"Registered user=" + user + r" .*? expires=(\d+)s", server)]
        replies[user] = len(re.findall(r"OPTIONS keep-alive 2\d\d from " + user + r" ", server))
        require(len(leases[user]) >= 1 + seconds // 300 and set(leases[user]) == {300},
                f"{user} did not renew its binding")
        require(replies[user] >= seconds // 30, f"{user} missed periodic OPTIONS")
    return leases, replies


def run(args):
    require(args.seconds >= 330, "Allow at least one 300 second registration interval plus margin")
    require(args.binary.is_file(), "Missing executable")
    folder = args.output_dir
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(startedUtc=datetime.now(timezone.utc).isoformat(), binarySha256=sha256(args.binary),
                  durationTargetSeconds=args.seconds, capture="none", events=[], samples=[], passed=False)
    with tempfile.TemporaryDirectory(prefix="bupt-long-") as tmp:
        lab = LongCallLab(args, folder, Path(tmp), report)
        ok = False
        try:
            lab.start_server()
            lab.start_turn()
            clients = [Client(lab, user, "relay") for user in USERS]
            connect(*clients)
            started = time.monotonic()
            with (folder / "samples.jsonl").open("x", encoding="utf-8") as f:
                while True:
                    row = sample(clients, started)
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    f.flush()
                    report["samples"].append(row)
                    if len(report["samples"]) % 6 == 1 or row["ms"] >= args.seconds * 1000:
                        print(f"{row['ms']/1000:.1f}s decoded " +
                              " / ".join(str(row[u]["remoteFrames"]) for u in USERS) +
                              f", UPDATE {lab.update_count()}", flush=True)
                    if row["ms"] >= args.seconds * 1000:
                        break
                    time.sleep(5)
            hangup(*clients)
            for c in reversed(clients):
                c.exit()
            check_series(report["samples"], args.seconds)
            server = (lab.tmp / "server.log").read_text(encoding="utf-8", errors="replace")
            report["updates"] = lab.update_count()
            require(report["updates"] == 1, "Unexpected UPDATE count")
            report["registrationSeconds"], report["keepAlive2xx"] = registration_stats(server, args.seconds)
            require(report["binarySha256"] == sha256(args.binary), "Binary changed during run")
            ok = True
        finally:
            try:
                ok = lab.cleanup(ok)
                report["passed"] = ok
            finally:
                # These local logs may contain machine paths. Never copy user profiles.
                for file in ("server.log", "coturn.log"):
                    if (lab.tmp / file).is_file():
                        (folder / file).write_bytes((lab.tmp / file).read_bytes())
                report["finishedUtc"] = datetime.now(timezone.utc).isoformat()
                (folder / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
        require(ok, "Check shutdown logs")
        print("PASS", report["registrationSeconds"], report["keepAlive2xx"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=lambda p: Path(p).resolve(), required=True)
    cli.add_argument("--output-dir", type=lambda p: Path(p).resolve(), required=True)
    cli.add_argument("--seconds", type=int, default=630)
    cli.set_defaults(sip_port=0, stun_port=0, qt_platform="offscreen", isolated_path=True, screenshots=False)
    run(cli.parse_args())
