#!/usr/bin/env python3
"""Offline verification of the standalone desktop pair and its cross-device recordings."""
from collections import Counter

from run_e2e_capture import tone_levels
from verify_delivery import (BASIC, ROOT, SCENARIOS, WIN_ZIP, check, check_macos, check_recordings,
                             check_run, check_windows, file_hash, load, sha)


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


def check_local_dual(path, build, system, qt):
    log = load(path)
    check(log["passed"] and log["system"] == system and log["qtPlatform"] == qt and
          all(log[k] == build[k] for k in ("commit", "binarySha256")), f"Different local build in {path}")
    check(0 < log["port"] <= 65535 and 0 < log["fallbackPort"] <= 65535 and log["fallbackPort"] != 5060,
          f"Missing port conflict test in {path}")
    calls = log["calls"]
    check([(c["caller"], c["video"]) for c in calls] == [("3001", False), ("3002", True), ("3001", False)],
          f"Incomplete local calls in {path}")
    ids = set()
    for call in calls:
        samples = call["samples"]
        fields = ["audioTx", "audioRx"] + (["videoTx", "videoRx", "remoteFrames"] if call["video"] else [])
        check(len(samples) == 2 and samples[0]["callId"] and samples[0]["callId"] == samples[1]["callId"]
              and all(s[k] > 0 for s in samples for k in fields), f"Missing local media in {path}")
        ids.add(samples[0]["callId"])
    check(len(ids) == len(calls), f"Repeated dialog in {path}")
    return log


def check_current_p2p(path, mac, win):
    log = load(path)
    check(log["passed"] and log["commit"] == mac["commit"] == win["commit"]
          and log["binarySha256"] == {"mac": mac["binarySha256"], "win": win["binarySha256"]},
          "P2P: different desktop pair")
    for side in ("mac", "win"):
        start = log["start"][side]
        check(start["activeScene"] == "p2p" and not start["registered"]
              and not start["localServerPort"] and not start["companionPid"], f"Unexpected local pair on {side}")
    ring = log["winRing"]
    check(log["macResponse"] == 180 and ring["incomingCallId"] == ring["currentCallId"] >= 0
          and ring["packetCount"] > log["start"]["win"]["packetCount"], "Missing Windows incoming call")
    check([(c["caller"], c["video"]) for c in log["calls"]] == [("mac", False), ("win", True)]
          and len({c["first"]["mac"]["callId"] for c in log["calls"]}) == 2, "Missing return call")
    for call in log["calls"]:
        check_media(call, log["start"], call["video"])


def check_single_exe(build, vm):
    package = ROOT / WIN_ZIP
    launcher = package.with_name("BUPT-SipPhone.exe")
    check(file_hash(launcher) == vm["singleExeSha256"] == build["singleExeSha256"]
          and package.read_bytes() in launcher.read_bytes(), "Standalone EXE does not contain the tested ZIP")
    source = (ROOT / "scripts/WindowsSingle.cs").read_bytes().replace(b"\r\n", b"\n")
    check(sha(source) == build["launcherSourceSha256"], "Windows launcher source mismatch")
    check(vm["singleFileOnly"] and vm["extractedOnFirstRun"] and vm["reusedCache"],
          "Missing single-file launch or repeat launch in Windows VM")


def check_capture_records(mac, win, vm):
    report = load(ROOT / "docs/抓包实测.json")
    check(report["verified"] and report["commit"] == mac["commit"] == win["commit"] and
          report["binarySha256"] == {"mac": mac["binarySha256"], "win": win["binarySha256"]},
          "Capture records belong to a different build")
    local = report["macLocal"]
    check(local["passed"] and local["binarySha256"] == mac["binarySha256"] and
          {"REGISTER", "INVITE", "180 INVITE", "200 INVITE", "ACK", "BYE", "200 BYE"} <= set(local["verified"]),
          "Incomplete Mac loopback capture")
    panel = vm["capture"]
    check(panel["wire"] and not panel["active"] and panel["frames"] == report["windowsLocal"]["frames"] and
          len(panel["messages"]) == report["windowsLocal"]["verifiedMessages"], "Windows loopback mismatch")
    modes = vm["transitions"]
    direct = [i for i, m in enumerate(modes) if m["scene"] == "p2p"]
    check(len(direct) == vm["verifiedPortReleaseCycles"] >= 3 and
          all(modes[i]["port"] == 5062 and not modes[i]["localServerPort"] and not modes[i]["companionPid"]
              and i + 1 < len(modes) and modes[i + 1]["scene"] == "local" and modes[i + 1]["registered"]
              for i in direct), "Missing Windows P2P port reuse after opening the local helper")
    for side in ("windowsLocal", "macDirect", "windowsDirect"):
        trace = report[side]
        rows = trace["messages"]
        numbers = [m["frame"] for m in rows]
        check(trace["interface"] and rows and len(rows) == trace["verifiedMessages"] and
              numbers == sorted(set(numbers)) and 0 < numbers[0] <= numbers[-1] <= trace["frames"] and
              any(m["method"] == "INVITE" and m["sdp"] for m in rows), f"Incomplete SIP capture on {side}")

    def events(side):
        return Counter((m["method"], m["sequence"], m["sdp"]) for m in report[side]["messages"])

    check(report["matchedBothSides"] and events("macDirect") == events("windowsDirect"),
          "Different messages in the two P2P traces")


def check_lan_registration(mac, win):
    record = load(ROOT / "docs/局域网注册实测.json")
    check(record["passed"] and record["commit"] == mac["commit"] == win["commit"] and
          record["binarySha256"] == {"mac": mac["binarySha256"], "win": win["binarySha256"]},
          "LAN registration evidence belongs to a different build")
    form = record["draft"]
    check(form["user"] == "3004" and not form["server"] and form["port"] == 5060 and
          not form["tcp"] and not form["localAddress"] and not form["localPort"] and record["selfBlocked"],
          "Incorrect 3004 defaults or own address accepted")
    pending = record["pending"]
    check(pending["registrationPending"] and not pending["registerEnabled"] and
          record["duplicateClicks"] >= 3 and record["transactionsOnUnansweredPort"] == 1 and
          record["datagramsOnUnansweredPort"] >= 2, "Repeated clicks started a second REGISTER")
    retry = record["macTimeoutRegression"]
    check(retry["binarySha256"] == mac["binarySha256"] and retry["timeout"] == 408 and
          retry["duplicateClicks"] >= 3 and retry["uniqueTransactions"] == 1 and
          retry["corrected"] == retry["unregister"] == retry["register"] == 200, "Missing timeout recovery")
    check(record["macResponse"] == 180 and [(c["caller"], c["video"]) for c in record["calls"]] ==
          [("mac", False), ("win", True)], "Missing LAN ringing or return call")
    for side, user in (("mac", "3001"), ("win", "3004")):
        start = record["start"][side]
        check(start["activeScene"] in ("lan", "campus_lan") and start["registered"] and start["regStatusCode"] == 200 and
              start["localUri"].startswith(f"sip:{user}@") and record["registrationCount"][user] >= 1,
              f"LAN registration failed on {side}")
        events = Counter(m["method"] for m in record["wire"][side]["messages"])
        check(all(events[key] >= 2 for key in ("INVITE", "180 INVITE", "200 INVITE", "ACK", "BYE", "200 BYE")),
              f"Incomplete LAN SIP exchange on {side}")
        for call in record["calls"]:
            fields = ["audioTx", "audioRx"] + (["videoTx", "videoRx", "remoteFrames"] if call["video"] else [])
            check(all(call["last"][side][key] > call["first"][side][key] > 0 for key in fields),
                  f"Missing LAN media on {side}")


def main():
    release = load(ROOT / "docs/桌面发行校验.json")
    mac, win = release["macos"], release["windows"]
    check_macos(ROOT, mac)
    check_windows(ROOT, win, True)
    check(mac.get("helperSha256") and "helpers/BUPT-LocalSIP.exe" in win["files"], "Missing local SIP helper")
    for platform, build, system, qt, cases in (
        ("macos", mac, "Darwin", "offscreen", SCENARIOS),
        ("windows", win, "Windows", "windows", BASIC),
    ):
        folder = ROOT / f"release-{platform}/verification"
        log = check_run(folder / "e2e_run_report.json", build, system, qt, cases)
        check_recordings(folder, log)
        check_local_dual(folder / "local_dual.json", build, system, qt)
        if platform == "windows":
            check(str(log["runId"]) == win["runId"], "Different Windows CI run")
            vm = check_local_dual(folder / "local_dual_vm.json", win, system, qt)
            check_single_exe(win, vm)
            check(vm["firstPid"] == vm["reselectedPid"] > 0 and vm["reopenedPid"] != vm["firstPid"],
                  "Windows VM companion was duplicated or not replaced")
    folder = ROOT / "release-macos/verification"
    check_local_dual(folder / "local_dual_cocoa.json", mac, "Darwin", "cocoa")
    launch = load(folder / "mac_open.json")
    check(launch["passed"] and all(launch[k] == mac[k] for k in ("commit", "binarySha256"))
          and not any(launch["start"].values()) and launch["p2p"]["activeScene"] == "p2p"
          and not launch["p2p"]["companionPid"] and not launch["p2p"]["localServerPort"]
          and all(s["registered"] for s in launch["pair"])
          and launch["ivr"]["confirmed"] and min(launch["ivr"][k] for k in ("audioRx", "audioTx")) > 0,
          "Incomplete macOS LaunchServices test")
    check_run(folder / "cocoa_direct.json", mac, "Darwin", "cocoa", ["direct"])
    ice = load(folder / "ice_repeated.json")
    check(all(ice[k] == mac[k] for k in ("commit", "binarySha256"))
          and len(ice["runs"]) == len({r["callId"] for r in ice["runs"]}) == 10, "Invalid ICE batch")
    for run in ice["runs"]:
        check(run["ice_updates"] == 1 and set(run["samples"]) == {"3001", "3002"}
              and all(min(s["audioRx"], s["videoRx"], s["remoteFrames"]) > 0
                      for s in run["samples"].values()), "Missing ICE media")
    interop = ROOT / "docs/p2p-interop"
    check_current_p2p(interop / "desktop.json", mac, win)
    check_lan_registration(mac, win)
    check_capture_records(mac, win, vm)
    print("局域网 3004 注册、超时恢复、双向通话及 SIP 抓包校验通过")
    print(f'{mac["commit"]}  发行包、平台回归、本地双端与 Mac / Windows 双向直连校验通过')
    # The original voice, video, firewall and recording trials predate the new startup flow.
    builds = load(interop / "builds.json")
    check(set(builds) == {"mac", "win"}, "Missing archived release identity")
    for mode in ("video", "voice"):
        check_interop(interop / mode, builds, mode == "video")
    check_mac_first(interop / "mac-first", builds)
    print(f'{builds["mac"]["commit"]}  历史 P2P 双向音视频、消息、录音及 14 次 Mac 主叫记录校验通过')


if __name__ == "__main__":
    main()
