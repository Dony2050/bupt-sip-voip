#!/usr/bin/env python3
"""Offline verification of the standalone desktop pair and its cross-device recordings."""
from run_e2e_capture import tone_levels
from verify_delivery import (BASIC, ROOT, SCENARIOS, check, check_macos, check_recordings,
                             check_run, check_windows, file_hash, load)


def check_interop(folder, builds, video):
    log = load(folder / "interop.json")
    check(log["passed"] and log["macExitCode"] == 0, f"Incomplete run in {folder}")
    for key, build in builds.items():
        state = log["start"][key]
        check(log["commit"] == build["commit"] and all(log[k][key] == build[k]
              for k in ("binarySha256", "zipSha256")), f"Different {key} release")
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
        call_id = call["first"]["mac"]["callId"]
        for side in builds:
            first, last = call["first"][side], call["last"][side]
            for sample in (first, last):
                check(call_id and sample["callId"] == call_id and sample["confirmed"]
                      and sample["localUri"] == log["start"][side]["localUri"]
                      and not sample["registered"] and sample["audioActive"]
                      and sample["videoActive"] == video, f"Call mismatch on {side}")
            counters = ["audioTx", "audioRx"]
            if video:
                counters.extend(["videoTx", "videoRx", "remoteFrames"])
                check(min(last["remoteWidth"], last["remoteHeight"]) > 0, "Missing remote image")
            check(all(last[k] > first[k] > 0 for k in counters), f"No media progress on {side}")
        path = folder / f'{call["caller"]}-to-{call["callee"]}.wav'
        levels = tone_levels(path)
        check(file_hash(path) == call["wavSha256"] and levels == call["tones"]
              and min(levels["440"], levels["660"]) > 150, f"Bad recording {path}")
    for name, digest in log["screenshots"].items():
        check(file_hash(folder / (name + ".png")) == digest, f"Screenshot mismatch for {name}")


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
    for mode in ("video", "voice"):
        check_interop(ROOT / "docs/p2p-interop" / mode, {"mac": mac, "win": win}, mode == "video")
    print(f'{mac["commit"]}  macOS / Windows 发行包、平台回归、P2P 双向音视频、消息和录音校验通过')


if __name__ == "__main__":
    main()
