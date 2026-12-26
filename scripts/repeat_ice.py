#!/usr/bin/env python3
"""Reproduce independent ICE calls with new processes, ports and profiles per trial."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from run_e2e_capture import require, sha256


def summarize(reports):
    fields = ("commit", "binarySha256", "system", "platform", "qtPlatform", "input")
    result = {key: reports[0][key] for key in fields}
    result["description"] = ("每轮独立启动两个客户端及测试服务。保留最后一次采样的媒体计数、候选类型"
                             "和请求计数，省略本机地址与端口。")
    runs = result["runs"] = []
    seen = set()
    for report in reports:
        require(all(report[k] == result[k] for k in fields), "Build or platform changed during the experiment")
        case = report["scenarios"]["ice"]
        require(case["passed"] and report["capture"] == "none", "Expected a completed no-capture ICE trial")
        events = case["events"]
        media = {e["user"]: e for e in events if e["event"] == "media"}
        require(set(media) == {"3001", "3002"}, "Missing a participant")
        cid = media["3001"]["callId"]
        require(cid and cid not in seen and cid == media["3002"]["callId"], "Reused or unrelated dialogs")
        seen.add(cid)
        updates = [e["requests"] for e in events if e["event"] == "ice_updates"]
        require(len(updates) == 1, "Missing ICE UPDATE count")
        trial = dict(startedUtc=report["startedUtc"], finishedUtc=report["finishedUtc"],
                     callId=cid, ice_updates=updates[0], samples={})
        for user, event in media.items():
            sample = {k: event[k] for k in ("audioRx", "videoRx", "remoteFrames", "audioSSRC", "videoSSRC")}
            require(event["iceActive"] and min(sample[k] for k in ("audioRx", "videoRx", "remoteFrames")) > 0,
                    "Missing ICE reception or decoded video")
            for key in ("iceAudio", "iceVideo"):
                match = re.fullmatch(r"ICE (controlling|controlled) · (host|srflx|prflx|relay) \S+ ↔ "
                                     r"(host|srflx|prflx|relay) \S+", event[key])
                require(match is not None, "Cannot identify the selected ICE candidate types")
                role, local, remote = match.groups()
                sample[key] = f"ICE {role} · {local} ↔ {remote}"
            trial["samples"][user] = sample
        runs.append(trial)
    return result


def main(args):
    binary = args.binary.resolve(strict=True)
    digest = sha256(binary)
    output = args.output_dir.resolve()
    require(args.rounds >= 1, "At least one trial is required")
    output.mkdir(parents=True, exist_ok=False)
    reports = []
    for i in range(1, args.rounds + 1):
        dest = output / f"trial-{i:02}"
        # The raw per-run logs below can contain local interface addresses.
        # Only the summary intentionally omits addresses and ports.
        with (output / f"trial-{i:02}.log").open("xb") as log:
            subprocess.run([sys.executable, str(Path(__file__).with_name("run_e2e_capture.py")),
                            "--binary", str(binary), "--output-dir", str(dest), "--qt-platform", "offscreen",
                            "--no-capture", "--isolated-path", "--scenarios", "ice"],
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        report = json.loads((dest / "e2e_run_report.json").read_text(encoding="utf-8"))
        require(report["binarySha256"] == digest, "Executable changed during the test")
        reports.append(report)
        latest = summarize([report])["runs"][0]
        print(f"{i}/{args.rounds}  UPDATE {latest['ice_updates']}  "
              f"decoded {latest['samples']['3001']['remoteFrames']}/{latest['samples']['3002']['remoteFrames']}",
              flush=True)
    summary = summarize(reports)
    (output / "ice_repeated.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    require(all(r["ice_updates"] == 1 for r in summary["runs"]),
            "Observed an unexpected UPDATE count. Inspect the per-trial files and preserve the evidence.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--output-dir", type=Path, required=True)
    cli.add_argument("--rounds", type=int, default=10)
    main(cli.parse_args())
