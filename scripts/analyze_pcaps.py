#!/usr/bin/env python3
"""Verify raw dumpcap captures against both endpoints and write an auditable JSON index.

Run python3 scripts/analyze_pcaps.py [--captures path] [--output path]
Add --loopback-only for the nine isolated loopback scenarios without network labs.
The input directory must include the unedited run manifest and its WAV files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from lab_packets import analyze, check, dissect
from run_e2e_capture import SCENARIOS, tone_levels

ROOT = Path(__file__).resolve().parents[1]
NETWORK = {"lan": ("10_lan_direct",), "dual_nat": ("11_nat_inside", "12_nat_outside"),
           "interruption": ("13_loss_sender", "14_loss_receiver")}
RECORDINGS = {"recording": "call_recording_3001_3002.wav", "muted_at_receiver": "muted_3001.wav",
              "exit_while_recording": "exit_recording.wav"}


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(file, expected):
    actual = hashlib.sha256(file.read_bytes()).hexdigest()
    check(expected == actual, f"SHA-256 mismatch for {file.name}")
    return actual


def verify_wav(folder, events):
    result = {}
    for key, filename in RECORDINGS.items():
        matches = [e for e in events if e["event"] == key]
        check(len(matches) == 1, f"No unique WAV result for {key}")
        path = folder / filename
        checksum = digest(path, matches[0]["sha256"])
        observed = tone_levels(path)
        check(observed == matches[0]["amplitudes"], f"WAV tone analysis changed for {filename}")
        result[key] = dict(filename=filename, sha256=checksum, **observed)
    for key in ("recording", "exit_while_recording"):
        check(min(result[key][f] for f in ("440", "660")) > 150, f"Missing tone in {key}")
    mute = result["muted_at_receiver"]
    check(mute["660"] > 150 and mute["440"] < max(45, result["recording"]["440"] * .12), "Mute evidence invalid")
    return result


def match_stats(a, events):
    """Cross-check the sending endpoint's actual identifiers for every sampled media direction."""
    matches = set()
    media = [r for r in events if r["event"] == "media"]
    for e in media:
        for which in ("audio", "video"):
            if not e[which+"Codec"] or not e[which+"Tx"]:
                continue
            pt = e["tx"+which.title()+"PT"]
            ssrc = e[which+"SSRC"]
            codec = e[which+"Codec"].split("/")[0].lower()
            candidates = [s for s in a["streams"] if s["kind"] == which and s["callId"] == e["callId"]
                          and s["ssrc"] == ssrc and s["codecs"].get(pt, "").split("/")[0].lower() == codec]
            check(candidates, f"No RTP matching {e['user']} {which} {codec} PT {pt} SSRC {ssrc} {e['callId']}")
            for s in candidates:
                check(s.get("user", e["user"]) == e["user"], "Inconsistent sender across samples")
                s["user"] = e["user"]
                matches.add((e["user"], which, e["callId"], ssrc, pt))
    check(matches, "Missing client telemetry")
    for s in a["streams"]:
        check(s["sdpSsrcMatch"] is not False, f"SDP SSRC differs at #{s['first']}")
        if s["sdpSsrcMatch"] is not None:
            check(s.get("user"), f"No client sample for SSRC {s['ssrc']}")
    return len(matches)


def verify_registration(sip):
    reg = [r for r in sip if r["method"] == "REGISTER"]
    authenticated = [r for r in reg if r["authorization"] and not r["status"]]
    transactions = []
    for request in authenticated:
        challenges = [r for r in reg if r["status"] == 401 and r["challenge"] and
                      r["callId"] == request["callId"] and r["cseq"] < request["cseq"] and
                      r["frame"] < request["frame"] and r["branch"] != request["branch"]]
        ok = [r for r in reg if r["status"] == 200 and r.get("requestFrame") == request["frame"]]
        if challenges and ok:
            challenge = challenges[-1]
            transactions.append(dict(initial=challenge["requestFrame"], challenge=challenge["frame"],
                                     retry=request["frame"], ok=ok[0]["frame"], expires=request["expires"]))
    check(any(r["expires"] == "0" for r in transactions) and
          any(int(r["expires"]) > 0 for r in transactions), "Missing authenticated registration or removal")
    return transactions


def verify_dialogs(sip):
    invites = [r for r in sip if r["method"] == "INVITE" and r["status"] == 200 and not r.get("repeatOf")]
    check(invites, "Missing successful INVITE")
    dialogs = []
    for response in invites:
        same = [r for r in sip if r["callId"] == response["callId"] and r["frame"] > response["frame"]]
        ack = [r for r in same if r["method"] == "ACK" and r["cseq"] == response["cseq"] and
               r["fromTag"] == response["fromTag"] and r["toTag"] == response["toTag"]
               and r["src"] == response["dst"] and r["dst"] == response["src"]]
        bye = [r for r in same if r["method"] == "BYE" and r["status"] == 200 and
               {r["fromTag"], r["toTag"]} == {response["fromTag"], response["toTag"]}
               and {r["src"], r["dst"]} == {response["src"], response["dst"]}]
        check(ack and bye, f"Missing ACK or confirmed BYE for INVITE answer #{response['frame']}")
        dialogs.append(dict(invite=response["requestFrame"], ok=response["frame"], ack=ack[0]["frame"],
                            bye=bye[0]["requestFrame"], byeOk=bye[0]["frame"]))
    return dialogs


def verify_ice(a, events, relay):
    counts = a["stunCounts"]
    check(counts.get("Allocate.success") and counts.get("CreatePermission.success"), "TURN allocation incomplete")
    nominated = [e for e in events if e["event"] == "nominated"]
    check({e["user"] for e in nominated} == {"3001", "3002"}, "Missing nominated pairs")
    for e in nominated:
        for kind in ("audio", "video"):
            # Match selected component 1 to real packet endpoints, including
            # the relay-to-relay leg at the TURN host.
            label = e[kind]
            pairs = re.findall(r"(\w+)\s+(\d+(?:\.\d+){3}:\d+)", label)
            check(len(pairs) == 2 and all((t == "relay") == relay for t, _ in pairs),
                  f"Unexpected selected pair {label}")
            check(any(s.get("user") == e["user"] and s["kind"] == kind and
                      (s["src"], s["dst"]) == (pairs[0][1], pairs[1][1]) for s in a["streams"]),
                  f"Selected path missing from raw traffic: {label}")
    if relay:
        check(counts.get("ChannelBind.success") and a["channelData"], "Missing ChannelBind or ChannelData")
    a["selected"] = nominated


def verify_scenario(key, name, a, events):
    sip, streams = a["sip"], a["streams"]
    check(sip, "No SIP messages")
    check(not a["unmatched"], f"Unexplained RTP headers {a['unmatched'][:3]}")
    check(all("requestFrame" in r for r in sip if r["status"]), "Response has no matching same-hop request")
    check(all(r["transport"] == ("TCP" if key == "tcp" else "UDP") for r in sip), "Unexpected SIP transport")
    if key in ("direct", "lan", "interruption"):
        check(not any(r["method"] == "REGISTER" for r in sip), "Direct mode unexpectedly registered")
    else:
        a["registration"] = verify_registration(sip)
    if key == "register":
        check(not streams and len(a["registration"]) >= 4, "Missing re-registration sequence")
        return
    a["dialogs"] = verify_dialogs(sip)
    if key in ("direct", "proxy", "tcp", "lan", "dual_nat"):
        check(any(r["method"] == "MESSAGE" and r["status"] == 200 for r in sip), "Missing MESSAGE result")
    if name == "11_nat_inside":
        check(a["channelData"] and not streams, "Expected TURN-encapsulated media on private interface")
        return
    a["matchedSources"] = match_stats(a, events)
    for m in (["audio"] if key in ("ivr", "tcp", "lifecycle") else ["audio", "video"]):
        check(len({s["src"] for s in streams if s["kind"] == m and s["packets"] >= 4}) >= 2,
              f"No bidirectional {m}")
    check(a["rtcpDatagrams"], "Missing RTCP")
    if key in ("ice", "relay", "dual_nat"):
        verify_ice(a, events, key != "ice")
    if key in ("ice", "relay"):
        updates = [r for r in sip if r["method"] == "UPDATE" and not r["status"]]
        logged = [e["requests"] for e in events if e["event"] == "ice_updates"]
        # Each accepted request passes over the client-proxy and proxy-peer
        # links. Distinguish ICE convergence from repeated new transactions.
        check(len(logged) == 1 and 1 <= logged[0] <= 6 and len(updates) == 2 * logged[0],
              "Unexpected number of ICE updates on proxy legs")
        check(all(any(r["status"] == 200 and r.get("requestFrame") == u["frame"] for r in sip)
                  for u in updates), "Unconfirmed ICE UPDATE")
    if key == "tcp":
        ivr_ids = [e["callId"] for e in events if e["event"] == "tcp_ivr"]
        check(len(ivr_ids) == 1 and any(r["method"] == "INVITE" and r["status"] == 200 and
              r["callId"] == ivr_ids[0] and ";transport=tcp" in r.get("contact", "").lower()
              for r in sip), "Missing IVR TCP Contact")
    if key == "proxy":
        digits = [ev for s in streams for ev in s["events"]]
        check("".join(e["digit"] for e in digits) == "58#" and all(e["endPackets"] for e in digits),
              "Missing completed telephone events")
        check(any(r["status"] == 200 and r["method"] == "INVITE" and
                  r["sdp"][0]["direction"] == "recvonly" for r in sip) and len(a["dialogs"]) >= 6,
              "Missing hold/restore negotiation on the two SIP hops")
        check(len({r["callId"] for r in sip if r["method"] == "MESSAGE" and r["status"] == 200}) == 2,
              "Both IM transactions must complete")
    if key == "direct":
        names = {name.split("/")[0].lower() for s in streams for name in s["codecs"].values()}
        check({"opus", "vp8"} <= names, "Opus or VP8 missing")
    if key == "ivr":
        check(not any(s["kind"] == "video" for s in streams) and
              any(m["kind"] == "video" and not m["port"] for r in sip if r["status"] == 200 for m in r.get("sdp", ())),
              "IVR video refusal not shown")
        check(a["echo"]["matched"] >= 5, "No repeated G.711 echo correlation after the chime")
    if key == "lifecycle":
        for code in (487, 486, 603):
            failure = next(r for r in sip if r["status"] == code and r["method"] == "INVITE")
            check(any(r["method"] == "ACK" and r["callId"] == failure["callId"] and
                      r["cseq"] == failure["cseq"] and r["branch"] == failure["branch"] for r in sip),
                  f"Missing transaction ACK for {code}")
            if code == 487:
                check(any(r["method"] == "CANCEL" and r["status"] == 200 and r["callId"] == failure["callId"]
                          and r["cseq"] == failure["cseq"] for r in sip), "Missing CANCEL acceptance")
    if key == "upgrade":
        answers = [r for r in sip if r["method"] == "INVITE" and r["status"] == 200]
        check(len(answers[0]["sdp"]) == 1 and any(m["kind"] == "video" and m["direction"] == "recvonly"
              for r in answers for m in r["sdp"]), "Missing voice-to-video receive-only phase")


def link_nat(cases):
    inner, outer = (cases[k]["sip"] for k in NETWORK["dual_nat"])
    inside = next(m for m in inner if m["method"] == "REGISTER" and not m["status"])
    outside = next(m for m in outer if m["callId"] == inside["callId"] and m["cseq"] == inside["cseq"]
                   and m["branch"] == inside["branch"] and not m["status"])
    answer = next(m for m in outer if m.get("requestFrame") == outside["frame"] and m["status"] == 401)
    retry = next(m for m in outer if m["callId"] == outside["callId"] and m["authorization"])
    check(inside["src"] != outside["src"] and inside["sentBy"] == outside["sentBy"] and
          outside["src"] == answer["received"] + ":" + answer["rport"] and
          outside["src"] in retry["contact"], "NAT mapping not confirmed across both captures")
    check(any(m["src"].startswith("198.51.100.2:") and m.get("authorization") and m["src"] in m["contact"]
              for m in outer), "Second translated REGISTER absent")
    return dict(inside=inside["frame"], outside=outside["frame"], challenge=answer["frame"], retry=retry["frame"],
                before=inside["src"], after=outside["src"], callId=inside["callId"], cseq=inside["cseq"])


def compare_links(cases, observations, events):
    sender, receiver = NETWORK["interruption"]
    scenario = next(e for e in events if e["event"] == "one_way_interruption")
    check(scenario["indicatorShown"] and scenario["decodedAfter"] >= 4, "No recovery observed")
    streams = []
    for s in cases[sender]["streams"]:
        # The sender-side file is on host 3002. Reverse the two points
        # for 3001 -> 3002 and verify that this direction stayed usable.
        side1, side2 = (sender, receiver) if s["user"] == "3002" else (receiver, sender)
        key = (s["callId"], s["kind"], s["ssrc"], s["src"], s["dst"])
        tx = {h: info for (k, h), info in observations[side1].items() if k == key}
        rx = {h: info for (k, h), info in observations[side2].items() if k == key}
        check(tx and rx and rx.keys() <= tx.keys(), "RTP bytes missing or changed at source")
        missing = sorted(tx[h] for h in tx.keys() - rx.keys())
        row = dict(user=s["user"], kind=s["kind"], ssrc=s["ssrc"], sent=len(tx),
                   received=len(rx), unmatched=len(missing))
        if s["user"] == "3002":
            check(missing, "No induced interruption in the forward direction")
            start, end = missing[0], missing[-1]
            before = max((tx[h][0], rx[h][0]) for h in rx if tx[h][0] < start[0])
            after = min((tx[h][0], rx[h][0]) for h in rx if tx[h][0] > end[0])
            row.update(firstAbsent=dict(senderFrame=start[0], sequence=start[1], timestamp=start[2]),
                       lastAbsent=dict(senderFrame=end[0], sequence=end[1], timestamp=end[2]),
                       before=dict(sender=before[0], receiver=before[1]),
                       after=dict(sender=after[0], receiver=after[1]))
        else:
            check(len(rx) > .95 * len(tx), "Unexpected reverse direction outage")
        streams.append(row)
    return dict(application=scenario, streams=streams)


def summarize(directory, binary, loopback_only=False):
    manifest = load_json(directory / "e2e_run_report.json")
    check(manifest["capture"] == "dumpcap", "No interface capture recorded")
    logs = [(manifest, directory, {k: (v,) for k, v in SCENARIOS.items()})]
    if not loopback_only:
        network = load_json(directory / "network/network_report.json")
        for key in ("binarySha256", "commit", "runId", "system", "capture"):
            check(manifest[key] == network[key], f"Mixed runs: {key} differs")
        logs.append((network, directory/"network", NETWORK))
    cases, observations = {}, {}
    result = dict(schema=2, commit=manifest["commit"], runId=manifest["runId"],
                  binarySha256=manifest["binarySha256"], system=manifest["system"],
                  tshark=subprocess.check_output([binary, "--version"], text=True).splitlines()[0],
                  captures=cases)
    for log, folder, expected in logs:
        for key, names in expected.items():
            entry = log["scenarios"][key]
            check(entry["passed"] is True, f"Scenario failed: {key}")
            capture_events = [e for e in entry["events"] if e["event"] == "capture"]
            check(len(capture_events) == len(names), f"Unexpected capture count for {key}")
            for name in names:
                path = folder / (name + ".pcapng")
                event = next(e for e in capture_events if e["filename"] == path.name)
                checksum = digest(path, event.get("sha256", entry.get("captureSha256")))
                meta, packets = dissect(binary, path)
                check(set(meta["interfaces"]) == {event["interface"]}, f"Interface mismatch {name}")
                samples = observations.setdefault(name, {}) if key == "interruption" else None
                a = analyze(packets, samples)
                a.update(meta, scenario=key, filename=path.relative_to(directory).as_posix(),
                         sha256=checksum, captureFilter=event["filter"])
                try:
                    verify_scenario(key, name, a, entry["events"])
                except (ValueError, StopIteration, KeyError) as exc:
                    raise ValueError(f"{name}: {exc!r}") from exc
                a["rtpPackets"] = sum(s["packets"] for s in a["streams"])
                a["gaps"] = sum(s["internalGaps"] for s in a["streams"])
                print(f"{name:<29} frames {a['frames']:>5}  SIP {len(a['sip']):>3}  "
                      f"RTP {a['rtpPackets']:>5}  RTCP {a['rtcpDatagrams']:>3}  "
                      f"ChannelData {a['channelData']:>5}  internal gaps {a['gaps']:>3}")
                cases[name] = a
    events = [evt for scenario in manifest["scenarios"].values() for evt in scenario["events"]]
    result["recordings"] = verify_wav(directory, events)
    if not loopback_only:
        result["natCorrelation"] = link_nat(cases)
        result["linkComparison"] = compare_links(cases, observations, network["scenarios"]["interruption"]["events"])
    # The two NAT interfaces observe overlapping traffic. Never report a
    # single aggregate packet/loss count as unique end-to-end messages.
    return result


def find_tshark():
    fallback = Path("/Applications/Wireshark.app/Contents/MacOS/tshark") if sys.platform == "darwin" else (
        Path(os.getenv("ProgramFiles", "C:/Program Files")) / "Wireshark/tshark.exe")
    return shutil.which("tshark") or (str(fallback) if fallback.is_file() else "tshark")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--captures", type=Path, default=ROOT / "captures")
    cli.add_argument("--output", type=Path, help="Defaults to analysis_summary.json in the capture directory")
    cli.add_argument("--tshark", default=find_tshark())
    cli.add_argument("--loopback-only", action="store_true")
    args = cli.parse_args()
    out = args.output or args.captures / "analysis_summary.json"
    try:
        check(out.suffix == ".json" and out.name not in ("e2e_run_report.json", "network_report.json"),
              "Choose a separate JSON output file")
        result = summarize(args.captures.resolve(), args.tshark, args.loopback_only)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=out.parent, delete=False) as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        Path(handle.name).replace(out)
        print(f"Verified {len(result['captures'])} files and {len(result['recordings'])} recordings. Wrote {out}")
        return 0
    except (OSError, ValueError, IndexError, TypeError, KeyError, StopIteration, subprocess.SubprocessError) as error:
        print(f"Capture verification failed. No new index written. {error!r}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
