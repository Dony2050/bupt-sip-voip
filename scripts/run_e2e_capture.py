#!/usr/bin/env python3
"""Exercise real Qt/PJSUA clients. Only dumpcap may write a packet capture.

Use a dedicated, isolated loopback interface for live capture. The program
creates a new output directory and owns only processes it starts itself.
No microphone, physical camera, campus account or external service is used.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from lab_services import service_ready, turn_command  # noqa: E402

HOST = "127.0.0.1"
SCENARIOS = {
    "register": "01_register_digest_md5",
    "direct": "02_p2p_av_call",
    "proxy": "03_proxy_av_hold_im_dtmf",
    "ice": "04_nat_stun_ice_turn",
    "relay": "05_forced_turn",
    "ivr": "06_ivr_audio",
    "lifecycle": "07_busy_reject_retry",
    "tcp": "08_tcp_voice",
    "upgrade": "09_voice_to_video",
}
BASIC = ("register", "direct", "proxy", "ivr", "lifecycle", "tcp", "upgrade")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(path):
    with path.open("rb") as src:
        return hashlib.sha256(src.read()).hexdigest()


def choose_port(reserved):
    for _ in range(100):
        with socket.socket() as tcp, socket.socket(type=socket.SOCK_DGRAM) as udp:
            tcp.bind((HOST, 0))
            port = tcp.getsockname()[1]
            if port in reserved:
                continue
            try:
                udp.bind((HOST, port))
            except OSError:
                continue
            reserved.add(port)
            return port
    raise RuntimeError("No unused loopback port available")


def generate_wav(path, hz):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        samples = [round(5400 * math.sin(i * 2 * math.pi * hz / 16000)) for i in range(16000)]
        out.writeframes(struct.pack("<16000h", *samples))


def tone_levels(path, seconds=0.6):
    """Estimate individual sinusoid amplitudes in the centre of the recorded WAV."""
    with wave.open(str(path), "rb") as f:
        require(f.getsampwidth() == 2 and f.getnchannels() == 1, "Expected mono PCM16 recording")
        rate = f.getframerate()
        n = round(seconds * rate)
        require(f.getnframes() >= n, f"Short recording {path.name}: {f.getnframes()} samples")
        f.setpos((f.getnframes() - n) // 2)
        samples = struct.unpack(f"<{n}h", f.readframes(n))
        result = {"rate": rate, "frames": f.getnframes()}
        for hz in (440, 660):
            omega = 2 * math.pi * hz / rate
            # Evaluate each 100 ms block separately so packet concealment and
            # jitter-buffer adjustments cannot cancel different block phases.
            size = rate // 10
            amps = []
            for k in range(0, n - size + 1, size):
                block = samples[k:k + size]
                x = sum(v * math.cos(omega * i) for i, v in enumerate(block))
                y = sum(v * math.sin(omega * i) for i, v in enumerate(block))
                amps.append(2 * math.hypot(x, y) / size)
            result[str(hz)] = round(sum(amps) / len(amps), 2)
        return result


def wait_until(description, query, predicate, timeout=15):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            last = query()
            if predicate(last):
                return last
        except (ConnectionError, socket.timeout) as exc:
            last = str(exc)
        time.sleep(0.12)
    raise TimeoutError(f"{description}, last observation: {last}")


class Client:
    def __init__(self, lab, user, mode, *, tcp=False, ip=HOST, codecs=(), tone=True):
        self.lab = lab
        self.user = user
        self.ctrl = choose_port(lab.ports)
        self.mode = mode
        self.home = lab.tmp / user
        lab.make_home(self.home)
        args = [str(lab.binary), "--profile", user, "--data-dir", str(self.home),
                "--control-port", str(self.ctrl), "--local-ip", ip, "--port", "0",
                "--user", user, "--null-audio", "--studio-cam" if user == "3001" else "--colorbar"]
        if tone:
            generate_wav(self.home / "tone.wav", 440 if user == "3001" else 660)
            args += ["--audio-file", str(self.home / "tone.wav")]
        if mode == "direct":
            args += ["--p2p"]
        else:
            args += ["--server", lab.server_ip, "--server-port", str(lab.sip), "--password", "bupt" + user]
        if codecs:
            args += ["--audio-codec", codecs[0], "--video-codec", codecs[1]]
        if tcp:
            args += ["--tcp"]
        if mode in ("ice", "relay"):
            args += ["--stun", f"{lab.server_ip}:{lab.stun}", "--turn", f"{lab.server_ip}:{lab.stun}",
                     "--turn-user", "bupt", "--turn-pass", "bupt2026"]
            if mode == "relay":
                args += ["--force-relay"]
        env = os.environ.copy()
        # Measure the packaged clip, never a developer's personal file.
        env.pop("BUPT_STUDIO_VIDEO", None)
        env["QT_QPA_PLATFORM"] = lab.args.qt_platform
        env.setdefault("SDL_VIDEODRIVER", "dummy")
        if lab.args.isolated_path:
            env.pop("QT_PLUGIN_PATH", None)
            env.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
            env.pop("QML2_IMPORT_PATH", None)
            env.pop("DYLD_LIBRARY_PATH", None)
            env.pop("DYLD_FRAMEWORK_PATH", None)
            if os.name == "nt":
                windir = os.environ["SYSTEMROOT"]  # os.environ.copy() is a plain, case-sensitive dict
                env["PATH"] = f"{windir}\\System32;{windir}"
            else:
                env["PATH"] = "/usr/bin:/bin"
        self.proc = lab.start(user, args, env=env)
        lab.clients.append(self)
        first = self.wait("startup", lambda s: s["initialized"] and s["localFrames"] >= 2, 36)
        self.uri = first["localUri"]
        require(f"@{ip}:" in self.uri and first["boundPort"] > 0, f"Bad local URI {self.uri}")
        require(self.uri.endswith(";transport=tcp") == tcp, f"Wrong transport {self.uri}")
        if mode != "direct":
            self.wait("Digest REGISTER", lambda s: s["registered"] and s["regStatusCode"] == 200, 25)
        else:
            require(first["p2pMode"] and not first["registered"], "Direct endpoint registered")
            require(not first["dialTarget"], "P2P startup preselected a destination")
        require(first["audioRoute"] == ("wav" if tone else "clock") and
                first["inputControl"] == tone and not first["playbackControl"],
                f"Incorrect input or playback controls for {user}")
        lab.note("ready", user=user, endpoint=self.uri, source=first["source"],
                 audioRoute=first["audioRoute"], inputControl=first["inputControl"],
                 playbackControl=first["playbackControl"])

    def command(self, cmd, expect=True, **args):
        require(self.proc.poll() is None, f"{self.user} exited {self.proc.returncode} before {cmd}")
        request = {"cmd": cmd, **args}
        with self.lab.control(self.user, self.ctrl) as sock:
            sock.sendall((json.dumps(request, ensure_ascii=False) + "\n").encode())
            with sock.makefile("rb") as reader:
                line = reader.readline(65536)
            if not line:
                raise ConnectionError("control socket closed")
            response = json.loads(line)
        require(response.get("ok") == expect, f"{self.user} {cmd} returned {response}")
        return response

    def status(self):
        return self.command("status")

    def wait(self, title, predicate, timeout=15):
        return wait_until(f"{self.user} {title}", self.status, predicate, timeout)

    def screenshot(self, page, name):
        if self.lab.args.screenshots:
            self.command("select_page", index=page)
            time.sleep(0.45)
            self.command("screenshot", path=str(self.lab.output / f"{name}.png"))

    def exit(self):
        # Leave the local controller attached until the window, listening
        # server and accepted sockets have all been destroyed. Closing our
        # side first would hide a shutdown race on slower event loops.
        with self.lab.control(self.user, self.ctrl) as sock, sock.makefile("rb") as reader:
            sock.sendall(b'{"cmd":"quit"}\n')
            response = json.loads(reader.readline(65536))
            require(response.get("ok") and response.get("cmd") == "quit", "Quit was not acknowledged")
            code = self.proc.wait(timeout=16)
        require(code == 0, f"{self.user} exited with status {code} after quit")
        self.lab.clients.remove(self)


class Lab:
    server_ip = HOST

    def make_home(self, directory):
        directory.mkdir()

    def control(self, user, port):
        return socket.create_connection((HOST, port), timeout=8)

    def __init__(self, args, output, tmp, report):
        self.args, self.binary, self.output = args, args.binary, output
        self.tmp, self.report = tmp, report
        self.clients, self.children = [], []
        self.ports = set()
        self.sip = args.sip_port or choose_port(self.ports)
        self.ports.add(self.sip)
        self.stun = args.stun_port or choose_port(self.ports)
        self.ports.add(self.stun)

    def note(self, action, **values):
        row = {"event": action, **values}
        self.report["events"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    def start(self, name, command, **kwargs):
        log = self.tmp / (name + ".log")
        with log.open("wb") as fp:
            proc = subprocess.Popen(command, cwd=self.tmp, stdout=fp, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, **kwargs)
        self.children.append((name, proc, log))
        return proc

    def start_server(self):
        server = self.start("server", [sys.executable, "-u", str(ROOT / "server/sip_server/bupt_sip_server.py"),
                                       "--host", self.server_ip, "--port", str(self.sip), "--advertised-ip", self.server_ip,
                                       "--options-interval", "0"])
        wait_until("local test server", lambda: (self.tmp / "server.log").read_text(errors="replace"),
                   lambda s: "Server started" in s or server.poll() is not None, 8)
        require(server.poll() is None, "SIP server did not start")
        self.note("server", sipPort=self.sip)

    def turn_ready(self):
        return service_ready("turn", self.server_ip, self.stun)

    def update_count(self):
        return (self.tmp / "server.log").read_text(errors="replace").count(" -> UPDATE ")

    def start_turn(self):
        proc = self.start("coturn", turn_command(self.server_ip, self.stun, self.tmp, 45100))
        wait_until("STUN Binding", lambda: self.turn_ready() or proc.poll() is not None, bool, 8)
        require(proc.poll() is None, "coturn did not start")
        self.note("stun", port=self.stun)

    @contextmanager
    def capture(self, name):
        if self.args.no_capture:
            yield
            return
        binary = shutil.which("dumpcap")
        require(binary, "dumpcap missing; use --no-capture for functional checks only")
        path = self.output / f"{SCENARIOS[name]}.pcapng"
        # A dummy address in the dedicated CI namespace supplies an ICE
        # host candidate. Traffic to that local address is also routed via lo.
        # Require *both* ends to belong to the lab. Otherwise a resolver
        # query from 127.0.0.1 to 127.0.0.53 can leak the runner hostname.
        capture_filter = ("udp and (src host 127.0.0.1 or src host 192.0.2.1) "
                          "and (dst host 127.0.0.1 or dst host 192.0.2.1)")
        cmd = [binary, "-i", self.args.interface, "-f", capture_filter,
               "-s", "0", "-q", "-a", "duration:150", "-w", str(path)]
        # Only the owned loopback namespace is used for evidence. The TCP
        # scenario includes its SIP port, never the automation/control traffic.
        if name == "tcp":
            cmd[4] = f"(udp or tcp port {self.sip}) and src host 127.0.0.1 and dst host 127.0.0.1"
        proc = self.start("dumpcap", cmd)
        wait_until("dumpcap startup", lambda: path.exists() or proc.poll() is not None, bool, 6)
        time.sleep(0.35)
        require(proc.poll() is None, "No permission to capture; no synthetic fallback")
        self.note("capture", interface=self.args.interface, filter=cmd[4], filename=path.name)
        try:
            yield
        finally:
            require(proc.poll() is None, "dumpcap terminated before scenario ended")
            proc.send_signal(signal.SIGINT)
            require(proc.wait(timeout=8) == 0, "dumpcap did not close cleanly")
            require(path.stat().st_size > 256, "Empty capture")
            self.report["captureSha256"] = sha256(path)

    def cleanup(self, success):
        for c in list(reversed(self.clients)):
            try:
                c.exit()
            except Exception as exc:
                if success:
                    print(f"Unexpected client shutdown: {exc}", file=sys.stderr)
                    success = False
        for name, proc, log in reversed(self.children):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            if not success and log.exists():
                text = log.read_text(errors="replace")
                print(f"--- {name} log ---\n" + (text[:300] + "...\n" if len(text) > 2000 else "") + text[-2000:], file=sys.stderr)
        return success


def media(client, video=True, timeout=22):
    def active(s):
        return (s["confirmed"] and s["audioActive"] and min(s["audioTx"], s["audioRx"]) >= 8 and
                (not video or (s["videoActive"] and s["videoSending"] and min(s["videoTx"], s["videoRx"]) >= 4
                               and s["remoteFrames"] >= 4 and s["remoteWidth"] > 0 and s["remoteHeight"] > 0)))
    one = client.wait("active two-way media", active, timeout)
    last = client.wait("media continues", lambda s: active(s) and s["audioTx"] > one["audioTx"] and
                       s["audioRx"] > one["audioRx"] and (not video or
                       (s["remoteFrames"] > one["remoteFrames"] and s["videoRx"] > one["videoRx"] and
                        s["videoTx"] > one["videoTx"])), 12)
    keys = ("callId", "txAudioPT", "txVideoPT", "audioSSRC", "videoSSRC", "audioCodec", "audioTx", "audioRx", "videoCodec", "videoTx", "videoRx", "remoteFrames",
            "remoteWidth", "remoteHeight", "iceAudio", "iceVideo", "iceActive")
    client.lab.note("media", user=client.user, **{k: last[k] for k in keys})
    return last


def connect(a, b, video=True, answer_video=None):
    a.command("call", uri=b.uri if a.mode == "direct" else b.user, video=video)
    b.wait("incoming", lambda s: s["incomingCallId"] >= 0)
    b.command("answer", video=video if answer_video is None else answer_video)
    for client in (a, b):
        media(client, video and answer_video is not False)


def idle(*clients):
    for client in clients:
        client.wait("idle", lambda s: s["currentCallId"] < 0 and not s["inCall"] and not s["recording"])


def hangup(a, b=None):
    a.command("hangup")
    idle(a, b) if b else idle(a)
    a.lab.note("disconnected")


def direct(lab):
    a = Client(lab, "3001", "direct", ip=lab.args.direct_ip, codecs=("opus", "vp8"))
    b = Client(lab, "3002", "direct", ip=lab.args.direct_ip, codecs=("opus", "vp8"))
    a.command("call", uri="3002", expect=False)
    connect(a, b)
    for peer in a, b:
        state = peer.status()
        require(state["audioCodec"].lower().startswith("opus/") and state["videoCodec"].lower() == "vp8",
                f"Codec preference not negotiated on {peer.user}: {state}")
    lab.note("preferred_codecs", audio="opus", video="VP8")
    a.command("theme", dark=True)
    a.screenshot(0, "06_page_p2p_dark_mode")
    hangup(b, a)
    back = b.status()["lastHistoryPeer"]
    require(back == a.uri and a.status()["lastHistoryPeer"] == b.uri,
            f"Call history lost a direct Contact: {back}, expected {a.uri}")
    b.command("im", uri=back, text="从直连通话记录回复")
    a.wait("direct MESSAGE matched to peer", lambda s: s["received"] == 1 and s["visibleChatCount"] == 1)
    b.wait("direct MESSAGE accepted", lambda s: s["delivered"] == 1)
    b.command("call", uri=back, video=False)
    a.wait("redial from history", lambda s: s["incomingCallId"] >= 0)
    a.command("answer", video=False)
    for client in (a, b):
        media(client, video=False)
    lab.note("direct_message_and_redial", contact=back)
    hangup(b, a)


def register(lab):
    a = Client(lab, "3001", "proxy")
    a.command("unregister")
    a.wait("Expires=0", lambda s: not s["registered"] and s["regStatusCode"] == 200)
    a.command("register")
    a.wait("re-register", lambda s: s["registered"] and s["regStatusCode"] == 200)
    lab.note("unregister_and_register")
    # One controller has a partial line while another asks for status.
    # Then complete the first request and send a second on the same stream.
    with lab.control(a.user, a.ctrl) as sock, sock.makefile("rb") as reader:
        sock.sendall(b'{"cmd":"sta')
        require(a.status()["registered"], "Partial line stalled a separate controller")
        sock.sendall(b'tus"}\n{"cmd":"status"}\n')
        for _ in range(2):
            data = json.loads(reader.readline(65536))
            require(data["ok"] and data["registered"] and data["localUri"] == a.uri, "Mixed control replies")
        sock.sendall(b'{"cmd":"sta')
        a.exit()
        lab.note("control_shutdown", activeConnections=2, pendingLine=True, exitCode=a.proc.returncode)


def record(client, path):
    client.command("record", on=True, path=str(path))
    client.wait("recorder active", lambda s: s["recording"] and s["recordChecked"])
    duplicate = path.with_name("duplicate.wav")
    client.command("record", on=True, path=str(duplicate), expect=False)
    state = client.status()
    require(state["recording"] and state["recordChecked"] and not duplicate.exists(),
            "A duplicate start stopped or replaced the active recording")
    time.sleep(2.3)
    client.command("record", on=False)
    wait_until("WAV closed", lambda: path.exists() and path.stat().st_size > 16044, bool)
    time.sleep(0.2)
    return tone_levels(path)


def proxy(lab):
    a = Client(lab, "3001", "proxy")
    b = Client(lab, "3002", "proxy")
    connect(a, b)
    a.command("im", uri="3002", text="3002，能看到测试画面吗？")
    b.wait("incoming MESSAGE", lambda s: s["received"] == 1 and s["visibleChatCount"] == 1)
    b.command("im", uri="3001", text="已收到，接下来测试保持和按键。")
    for c in (a, b):
        c.wait("MESSAGE 2xx and reply", lambda s: s["delivered"] == s["received"] == 1 and s["visibleChatCount"] == 2)
    lab.note("bidirectional_message", receivedEach=1, acceptedEach=1)
    a.command("dtmf", digits="58#")
    pressed = b.wait("DTMF at peer", lambda s: s["dtmf"] == "58#")
    lab.note("dtmf_received", digits=pressed["dtmf"], method=pressed["dtmfMethod"])
    long_path = lab.output / ("测试" * 35) / ("录音" * 12 + ".wav")
    b.command("record", on=True, path=str(long_path), expect=False)
    rejected = b.status()
    require("路径过长" in rejected["lastError"] and not rejected["recording"] and not rejected["recordChecked"],
            "Long UTF-8 filename not rejected cleanly")
    wav = lab.output / "call_recording_3001_3002.wav"
    two = record(b, wav)
    lab.note("recording", amplitudes=two, sha256=sha256(wav))
    require(min(two["440"], two["660"]) > 150, f"Missing audio in both-source recording: {two}")
    before = sha256(wav)
    b.command("record", on=True, path=str(wav), expect=False)
    require(not b.status()["recording"] and sha256(wav) == before, "Existing WAV was overwritten")
    lab.note("recording_guards", original=before, longPathBytes=len(str(long_path).encode("utf-8")))
    a.command("mute", on=True)
    time.sleep(0.6)
    muted = record(b, lab.output / "muted_3001.wav")
    lab.note("muted_at_receiver", mutedUser="3001", amplitudes=muted, sha256=sha256(lab.output / "muted_3001.wav"))
    require(muted["440"] < max(45, two["440"] * 0.12) and muted["660"] > 150, "Mute did not isolate 3001")
    a.command("mute", on=False)
    a.command("record", on=True, path=str(a.home / "before-hold.wav"))
    a.command("hold", on=True)
    a.wait("local hold", lambda s: s["localHold"] and not s["remoteHold"])
    b.wait("remote hold", lambda s: s["remoteHold"] and not s["localHold"])
    lab.note("hold", local="3001", remote="3002")
    require(a.status()["recordEnabled"], "Cannot stop recording while held")
    a.command("record", on=False)
    a.command("record", on=True, path=str(a.home / "during-hold.wav"), expect=False)
    held = a.status()
    require(not held["recordEnabled"] and not held["recordChecked"] and not held["recording"],
            "Recording controls during hold differ from the actual recorder")
    lab.note("recording_stopped_during_hold")
    time.sleep(0.7)
    a.command("hold", on=False)
    for c in (a, b):
        c.wait("resume", lambda s: not s["onHold"] and s["recordEnabled"])
        media(c)
    lab.note("resume")
    a.command("video", on=False)
    a.wait("sender paused", lambda s: not s["videoSending"] and not s["preview"])
    time.sleep(1.1)
    first = b.status()
    time.sleep(1.3)
    second = b.status()
    require(second["videoRx"] - first["videoRx"] <= 2 and second["audioRx"] > first["audioRx"],
            f"Video pause did not preserve audio: {first} -> {second}")
    a.command("video", on=True)
    media(a)
    media(b)
    lab.note("pause_video_preserve_audio", rxAudioDelta=second["audioRx"] - first["audioRx"],
             rxVideoDelta=second["videoRx"] - first["videoRx"])
    a.command("source", mode="colorbar")
    a.wait("source changed", lambda s: "彩条" in s["source"])
    media(b)
    a.command("source", mode="studio")
    a.wait("source restored", lambda s: "Studio" in s["source"])
    lab.note("change_video_source")
    media(b)
    b.screenshot(0, "01_page_call_video")
    if lab.args.screenshots:
        b.command("audio_drawer", on=True)
        b.screenshot(0, "10_page_audio")
        b.command("audio_drawer", on=False)
    a.screenshot(1, "02_page_dialpad_contacts")
    a.screenshot(2, "03_page_im_chat")
    focus = a.command("inspect", view="call")
    require(5 <= focus["visible"] < focus["retained"], "Call-ID filter did not isolate the dialog")
    lab.note("focused_dialog", visible=focus["visible"], retained=focus["retained"])
    a.screenshot(3, "04_page_diagnostics_qos_sip")
    hangup(a, b)


def ice(lab, mode):
    a = Client(lab, "3001", mode)
    b = Client(lab, "3002", mode)
    a.command("nat_probe", server="")
    a.wait("empty STUN rejected", lambda s: not s["natOk"] and s["lastNatType"] == "探测失败")
    a.command("nat_probe")
    binding = a.wait("STUN binding", lambda s: s["natOk"] and s["lastNatMapped"].startswith("127.0.0.1:"))
    lab.note("binding", mapped=binding["lastNatMapped"], detail=binding["natDetail"])
    if mode == "ice":
        a.screenshot(4, "05_page_settings_nat")
    connect(a, b)
    for client in (a, b):
        status = client.wait("ICE selected RTP component on both media",
                             lambda s: s["iceActive"] and all("↔" in s[k] for k in ("iceAudio", "iceVideo")), 20)
        if mode == "relay":
            require(all(status[k].lower().count("relay") == 2 for k in ("iceAudio", "iceVideo")),
                    f"Forced relay not selected: {status}")
        lab.note("nominated", user=client.user, audio=status["iceAudio"], video=status["iceVideo"])
    time.sleep(4.2)
    media(a)
    media(b)
    if mode == "relay":
        a.command("inspect", view="call")
        a.command("inspect", view="media")
        a.screenshot(3, "07_page_turn")
    hangup(a, b)
    # A repeated 200 / fresh UPDATE cycle can otherwise leave the media
    # healthy for a few seconds while the GUI falls behind indefinitely.
    updates = lab.update_count()
    lab.note("ice_updates", requests=updates)
    require(1 <= updates <= 6, f"ICE generated {updates} UPDATE requests in a short stable call")


def ivr(lab):
    a = Client(lab, "3001", "proxy", codecs=("pcma", "h264"))
    a.command("call", uri="12345", video=True)
    first = media(a, video=False)
    require(not first["videoCodec"] and first["audioCodec"].startswith("PCMA"), "IVR PCMA not negotiated")
    a.command("hold", on=True)
    a.wait("IVR hold", lambda s: s["localHold"])
    time.sleep(0.5)
    a.command("hold", on=False)
    a.wait("IVR resume", lambda s: not s["onHold"] and s["audioActive"])
    media(a, video=False)
    # Keep sending audio well past the IVR chime. The capture analyzer
    # compares the returned G.711 payloads with the caller's earlier bytes.
    time.sleep(2.4)
    media(a, video=False)
    hangup(a)


def lifecycle(lab):
    a = Client(lab, "3001", "proxy")
    b = Client(lab, "3002", "proxy")
    c = Client(lab, "3003", "proxy", tone=False)
    c.command("mute", on=True, expect=False)
    require(not c.status()["micMuted"], "Empty sound clock accepted a microphone operation")
    c.screenshot(0, "11_page_clock")
    # Early cancellation must clear ringing UI and leave no active session.
    a.command("call", uri="3002", video=False)
    b.wait("ring", lambda s: s["incomingCallId"] >= 0)
    a.command("record", on=True, expect=False)
    a.command("hold", on=True, expect=False)
    hangup(a, b)
    a.command("call", uri="3002", video=True)
    b.wait("ring again", lambda s: s["incomingCallId"] >= 0)
    b.command("reject")
    idle(a, b)
    require(a.status()["lastCallCode"] >= 400, "Rejected call falsely answered")
    lab.note("cancel_reject_redial", rejected=a.status()["lastCallCode"])
    connect(a, b, video=True, answer_video=False)
    for client in (a, b):
        require(not client.status()["videoSending"], "Audio answer still transmitting video")
    a.command("call", uri="3003", expect=False)
    a.command("apply_preset", preset="p2p", expect=False)
    c.command("call", uri="3002", video=True)
    c.wait("busy", lambda s: not s["inCall"] and s["lastCallCode"] == 486)
    for client in (a, b):
        media(client, video=False)
    lab.note("third_caller_busy", code=486)
    # The visible conversation must not change when an unrelated peer messages.
    a.command("select_chat", uri="3002")
    c.command("im", uri="3001", text="一条来自 3003 的测试消息")
    a.wait("isolated chat", lambda s: s["received"] and s["visibleChatCount"] == 0 and s["activeChatPeer"].startswith("3002@"))
    a.command("im", uri="3002", text="仅发给 3002")
    a.wait("correct chat", lambda s: s["delivered"] == 1 and s["visibleChatCount"] == 1)
    hangup(b, a)
    old = a.status()
    # Browsing the right-hand guide must not switch accounts or change the dial target.
    for scene in ("lan", "p2p", "bupt", "local"):
        a.command("select_guide", scene=scene)
        viewed = a.status()
        require(viewed["guideScene"] == scene and all(viewed[k] == old[k] for k in
                ("activeScene", "owner", "localUri", "registered", "dialTarget")), "Guide changed the active account")
    # The registrar already owns this UDP port. Reinitialization must fail
    # cleanly, keep the same account and bring its preview/registration back.
    a.command("apply_preset", preset="local", user="3003", localIp=HOST,
              port=lab.sip, serverPort=lab.sip, expect=False)
    a.wait("restore from bind failure", lambda s: s["initialized"] and s["registered"] and
           s["owner"] == old["owner"] and s["preview"] and s["historyCount"] == old["historyCount"])
    lab.note("rollback_after_bind_conflict")
    a.command("apply_preset", preset="p2p", localIp=HOST, user="another", port=0, enableVideo=False)
    a.wait("new account isolated", lambda s: s["owner"] == "p2p:another" and not s["registered"] and
           not s["dialTarget"] and not s["activeChatPeer"] and s["guideScene"] == "p2p" and
           s["chatCount"] == s["historyCount"] == s["unreadPeers"] == 0 and not s["preview"])
    a.command("apply_preset", preset="local", serverPort=lab.sip, user="3001", port=0, enableVideo=True)
    a.wait("restore profile", lambda s: s["registered"] and s["preview"] and s["owner"] == old["owner"] and
           s["historyCount"] == old["historyCount"] and s["chatCount"] == old["chatCount"])
    lab.note("owner_switch_restore", chats=old["chatCount"], calls=old["historyCount"])
    connect(b, a, video=False)
    exit_wav = lab.output / "exit_recording.wav"
    a.command("record", on=True, path=str(exit_wav))
    time.sleep(1.5)
    a.exit()
    idle(b)
    profile = json.loads((a.home / "3001.json").read_text(encoding="utf-8"))
    require(profile["callHistory"][0]["status"] == "本机退出", "Exit lost the active call history")
    levels = tone_levels(exit_wav)
    require(min(levels["440"], levels["660"]) > 150, f"Incomplete exit recording {levels}")
    lab.note("exit_while_recording", amplitudes=levels, sha256=sha256(exit_wav))


def tcp(lab):
    a = Client(lab, "3001", "proxy", tcp=True, codecs=("pcmu", "h264"))
    b = Client(lab, "3002", "proxy", tcp=True, codecs=("pcmu", "h264"))
    connect(a, b, video=False)
    require(all(c.status()["audioCodec"].startswith("PCMU") for c in (a, b)), "PCMU not negotiated")
    a.command("im", uri="3002", text="TCP 中文分帧测试")
    b.wait("TCP MESSAGE", lambda s: s["received"] == 1)
    a.wait("TCP MESSAGE confirmation", lambda s: s["delivered"] == 1)
    lab.note("tcp_message")
    hangup(b, a)
    # A TCP Contact on IVR responses must keep the ACK and BYE on TCP.
    a.command("call", uri="12345", video=False)
    sample = media(a, video=False)
    require(sample["audioCodec"].startswith("PCMU"), "TCP IVR codec mismatch")
    lab.note("tcp_ivr", callId=sample["callId"])
    hangup(a)


def upgrade(lab):
    a = Client(lab, "3001", "proxy")
    b = Client(lab, "3002", "proxy")
    connect(a, b, video=False)
    require(not a.status()["videoSending"], "Voice-only call sending video")
    a.command("video", on=True)
    b.wait("receive-only upgrade", lambda s: s["videoActive"] and not s["videoSending"] and s["remoteFrames"] >= 3)
    require(a.status()["videoRx"] == 0, "Peer camera started without consent")
    lab.note("video_receive_only_before_consent")
    b.command("video", on=True)
    media(a)
    media(b)
    lab.note("upgrade_to_video")
    b.command("video", on=False)
    b.wait("video stopped", lambda s: not s["videoSending"] and not s["preview"])
    for holder, peer in [(b, a), (a, b)]:
        holder.command("hold", on=True)
        peer.wait("peer sees hold", lambda s: s["remoteHold"])
        holder.wait("held locally", lambda s: s["localHold"])
        time.sleep(0.4)
        holder.command("hold", on=False)
        for client in (a, b):
            client.wait("audio resumed", lambda s: s["audioActive"] and not s["onHold"])
        time.sleep(1.2)
        first = a.status()
        time.sleep(1.1)
        last = a.status()
        require(not b.status()["videoSending"] and not b.status()["preview"] and
                last["videoRx"] - first["videoRx"] <= 2 and last["audioRx"] > first["audioRx"],
                f"{holder.user} hold/resume reopened 3002 video or broke audio: {last}")
        lab.note("camera_stays_off_after_hold", holder=holder.user)
    b.command("video", on=True)
    media(a)
    media(b)
    hangup(b, a)


def source_revision():
    if os.getenv("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        return ""
    files = ["client", "server", "scripts/run_e2e_capture.py", "scripts/run_network_lab.py"]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    changes = subprocess.check_output(["git", "status", "--porcelain", "--", *files], cwd=ROOT)
    return revision + (" (modified inputs)" if changes else "")


def execute(args):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    require(args.binary.is_file(), f"Missing compiled client {args.binary}")
    require(args.no_capture or args.direct_ip == HOST, "Use --no-capture for non-loopback functional tests")
    scenarios = args.scenarios.split(",")
    require(len(scenarios) == len(set(scenarios)) and all(s in SCENARIOS for s in scenarios), "Invalid scenario list")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    report = {"startedUtc": datetime.now(timezone.utc).isoformat(), "system": platform.system(),
              "platform": platform.machine(), "qtPlatform": args.qt_platform,
              "binarySha256": sha256(args.binary), "commit": source_revision(),
              "runId": os.environ.get("GITHUB_RUN_ID", ""), "capture": "none" if args.no_capture else "dumpcap",
              "input": "PCM16 mono 16000 Hz, 3001=440 Hz, 3002=660 Hz, 3003=null audio only. Studio Cam and color bars.",
              "scenarios": {}}
    try:
        for name in scenarios:
            print(f"=== {name} ===", flush=True)
            entry = report["scenarios"][name] = {"events": [], "passed": False}
            with tempfile.TemporaryDirectory(prefix="bupt-") as folder:
                lab = Lab(args, args.output_dir, Path(folder), entry)
                ok = False
                try:
                    if name != "direct":
                        lab.start_server()
                    if name in ("ice", "relay"):
                        lab.start_turn()
                    with lab.capture(name):
                        if name in ("ice", "relay"):
                            ice(lab, name)
                        else:
                            {"direct": direct, "proxy": proxy, "register": register, "ivr": ivr,
                             "lifecycle": lifecycle, "tcp": tcp, "upgrade": upgrade}[name](lab)
                        for client in list(reversed(lab.clients)):
                            client.exit()
                    ok = True
                finally:
                    ok = lab.cleanup(ok)
                require(ok, f"{name} failed")
                entry["passed"] = True
                print(f"PASS {name}", flush=True)
    finally:
        report["finishedUtc"] = datetime.now(timezone.utc).isoformat()
        (args.output_dir / "e2e_run_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=lambda s: Path(s).resolve(), default=ROOT / "client/build/BUPT-SipPhone")
    cli.add_argument("--output-dir", type=lambda s: Path(s).resolve(), required=True, help="New directory, must not exist")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--interface", help="Dedicated loopback capture interface in an isolated test environment")
    group.add_argument("--no-capture", action="store_true", help="Run functional checks only, no PCAP written")
    cli.add_argument("--scenarios", default=",".join(SCENARIOS), help="Comma separated: " + ",".join(SCENARIOS))
    cli.add_argument("--screenshots", action="store_true")
    cli.add_argument("--isolated-path", action="store_true")
    cli.add_argument("--qt-platform", default="windows" if os.name == "nt" else "offscreen")
    cli.add_argument("--direct-ip", default=HOST, help="Assigned local IPv4 address for the direct test")
    cli.add_argument("--sip-port", type=int, default=0)
    cli.add_argument("--stun-port", type=int, default=0)
    execute(cli.parse_args())
