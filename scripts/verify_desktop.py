#!/usr/bin/env python3
"""Offline verification of the standalone desktop pair and its cross-device recordings."""
from collections import Counter

from run_e2e_capture import tone_levels
from verify_delivery import (BASIC, ROOT, SCENARIOS, check, check_macos, check_recordings,
                             check_run, check_windows, file_hash, load)


def check_build(log, key, build):
    check(log["commit"] == build["commit"] and all(log[k][key] == build[k]
          for k in ("binarySha256", "zipSha256")), f"Different {key} release")


def check_media(call, start, video):
    call_id = call["first"]["mac"]["callId"]
    for side in ("mac", "win"):
        first, last = call["first"][side], call["last"][side]
        for sample in (first, last):
            check(call_id and sample["callId"] == call_id and sample["confirmed"]
                  and sample["localUri"] == start[side]["localUri"]
                  and not sample["registered"] and sample["audioActive"]
                  and sample["videoActive"] == video, f"Call mismatch on {side}")
        counters = ["audioTx", "audioRx"]
        if video:
            counters.extend(["videoTx", "videoRx", "remoteFrames"])
            check(min(last["remoteWidth"], last["remoteHeight"]) > 0, "Missing remote image")
        check(all(last[k] > first[k] > 0 for k in counters), f"No media progress on {side}")


def check_audio(path, call):
    levels = tone_levels(path)
    check(file_hash(path) == call["wavSha256"] and levels == call["tones"]
          and min(levels["440"], levels["660"]) > 150, f"Bad recording {path}")


def check_interop(folder, builds, video):
    log = load(folder / "interop.json")
    check(log["passed"] and log["macExitCode"] == 0, f"Incomplete run in {folder}")
    for key, build in builds.items():
        state = log["start"][key]
        check_build(log, key, build)
        check(state["p2pMode"] and not state["registered"] and state["activeScene"] == "p2p"
              and state["localUri"].endswith(f':{state["boundPort"]}'), f"Invalid P2P startup on {key}")
        if video:  # The later voice trial reused the Windows profile.
            check(not state["dialTarget"] and not state["activeChatPeer"], f"Prefilled peer on {key}")
            check(log["messages"][key] == {"delivered": 1, "received": 1, "failed": 0},
                  f"Missing message receipt on {key}")
    calls = log["calls"]
    check(len(calls) == 2 and {(c["caller"], c["callee"]) for c in calls} == {("mac", "win"), ("win", "mac")},
          "Both directions required")
    check(len({c["first"]["mac"]["callId"] for c in calls}) == 2, "Expected two independent calls")
    for call in calls:
        target = log["start"][call["callee"]]["localUri"]
        check(call["passed"] and call["requestUri"] == target, f"Wrong target for {target}")
        check_media(call, log["start"], video)
        path = folder / f'{call["caller"]}-to-{call["callee"]}.wav'
        check_audio(path, call)
    for name, digest in log["screenshots"].items():
        check(file_hash(folder / (name + ".png")) == digest, f"Screenshot mismatch for {name}")


def check_mac_first(folder, builds):
    log = load(folder / "interop.json")
    for key, build in builds.items():
        check_build(log, key, build)

    block, allow = log["blockedRule"], log["existingRule"]
    check(block["profile"] == log["windowsNetwork"] and block["action"] == "Block"
          and allow["protocol"] == "UDP" and allow["action"] == "Allow"
          and all(r["enabled"] == "True" and r["direction"] == "Inbound" for r in (block, allow)),
          "Missing Windows firewall comparison")
    blocked = set()
    for trial in log["reproductions"]:
        # A packet drop and a blocked connection can refer to the same transmission.
        ids = Counter(e["EventId"] for e in trial["events"])
        check(trial["protocol"] == "UDP" and trial["filterOrigin"] == block["rule"]
              and trial["signalCounts"] == {"mac": [0, 5], "win": [0, 0]}
              and len({e["RecordId"] for e in trial["events"]}) == 10
              and ids == {5152: 5, 5157: 5} and trial["incomingCallId"] < 0
              and trial["macLastCode"] == 0, "Inconsistent Windows drop evidence")
        blocked.add((trial["source"], trial["destination"]))

    calls = log["calls"]
    check(len(calls) == len({c["first"]["mac"]["callId"] for c in calls}) == 14
          and Counter(c["type"] for c in calls) == {"voice": 7, "video": 7}, "Incomplete Mac-first trials")
    audited, processes, recorded = set(), set(), set()
    for index, call in enumerate(calls, 1):
        start, ring = call["start"], call["ring"]
        check(call["test"] == index and call["caller"] == "mac" and call["protocol"] == "UDP"
              and call["macExit"] == 0 and call["observed180Ms"] > 0
              and start["mac"]["packetCount"] == 0 and ring["mac"]["lastCallCode"] == 180
              and ring["win"]["currentCallId"] == ring["win"]["incomingCallId"] >= 0
              and ring["win"]["packetCount"] > start["win"]["packetCount"], "Missing incoming call or SIP 180")
        for side in builds:
            port = start[side]["boundPort"]
            check(start[side]["p2pMode"] and not start[side]["registered"]
                  and port > 0 and start[side]["localUri"].endswith(f":{port}")
                  and call[f"requested{side.title()}Port"] in (0, port)
                  and start[side]["currentCallId"] < 0 and call["end"][side]["currentCallId"] < 0,
                  f"Not an independent P2P call on {side}")
        if call["guestPid"] not in processes:
            check(start["win"]["packetCount"] == 0, "Windows already exchanged SIP on startup")
            processes.add(call["guestPid"])
        if "wfpDrops" in call:
            check(call["wfpDrops"] == 0, "Windows still dropping traffic")
            audited.add((start["mac"]["localUri"], start["win"]["localUri"]))
        mode = call["type"]
        check_media(call, start, mode == "video")
        if "wavSha256" in call:
            check_audio(folder / f"{mode}.wav", call)
            recorded.add(mode)
            for phase in (["ring", "connected"] if mode == "video" else ["ring"]):
                name = f"{mode}-{phase}-win.png"
                check(file_hash(folder / name) == call["screenshots"][name], f"Screenshot mismatch for {name}")
    check(len(processes) == 4 and recorded == {"voice", "video"} and len(blocked) == 2 and audited == blocked,
          "Missing Windows restarts, recordings or same-address retests")


def main():
    release = load(ROOT / "docs/桌面发行校验.json")
    mac, win = release["macos"], release["windows"]
    check_macos(ROOT, mac)
    check_windows(ROOT, win, True)
    for platform, build, system, qt, cases in (
        ("macos", mac, "Darwin", "offscreen", SCENARIOS),
        ("windows", win, "Windows", "windows", BASIC),
    ):
        folder = ROOT / f"release-{platform}/verification"
        log = check_run(folder / "e2e_run_report.json", build, system, qt, cases)
        check_recordings(folder, log)
    folder = ROOT / "release-macos/verification"
    check_run(folder / "cocoa_direct.json", mac, "Darwin", "cocoa", ["direct"])
    ice = load(folder / "ice_repeated.json")
    check(all(ice[k] == mac[k] for k in ("commit", "binarySha256"))
          and len(ice["runs"]) == len({r["callId"] for r in ice["runs"]}) == 10, "Invalid ICE batch")
    for run in ice["runs"]:
        check(run["ice_updates"] == 1 and set(run["samples"]) == {"3001", "3002"}
              and all(min(s["audioRx"], s["videoRx"], s["remoteFrames"]) > 0
                      for s in run["samples"].values()), "Missing ICE media")
    interop = ROOT / "docs/p2p-interop"
    builds = {"mac": mac, "win": win}
    for mode in ("video", "voice"):
        check_interop(interop / mode, builds, mode == "video")
    check_mac_first(interop / "mac-first", builds)
    print(f'{mac["commit"]}  发行包、平台回归、P2P 双向音视频、消息、录音及 Mac 主叫复测记录校验通过')


if __name__ == "__main__":
    main()
