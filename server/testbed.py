#!/usr/bin/env python3
"""POSIX testbed manager. Every process belongs to one explicit state directory."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time

from lab_services import service_ready, turn_command

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "sip_server"))
from bupt_sip_server import detect_lan_ip
LOCAL = "127.0.0.1"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def identity(pid: int) -> str:
    # PID alone can refer to an unrelated process after a restart. Include
    # process start time, full command line, and the owning uid.
    if not isinstance(pid, int) or pid <= 1:
        raise ValueError("PID 无效")
    ps = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "uid=,lstart=,command="],
                        env={**os.environ, "LC_ALL": "C"}, stdout=subprocess.PIPE)
    result = ps.stdout.strip()
    if not result or result.split()[0] != str(os.getuid()).encode():
        return ""
    return digest(result)


def check_available(host, port, tcp=False):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as sock:
        if tcp:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            if tcp:
                sock.listen()
        except OSError as exc:
            transport = "TCP" if tcp else "UDP"
            raise RuntimeError(f"{host}:{port}/{transport} 不可用，请检查地址与端口。{exc}") from exc


class Manager:
    def __init__(self, directory: Path, logs: Path):
        self.directory = directory
        self.logs = logs
        self.state = directory / "owned.json"
        self.records = json.loads(self.state.read_text()) if self.state.exists() else {}
        self.started = {}
        for name, entry in list(self.records.items()):
            current = identity(entry["pid"])
            if not current:
                del self.records[name]
            elif current != entry["identity"]:
                raise RuntimeError(f"{name} 进程身份已变化，未向 PID {entry['pid']} 发送信号。请核对 {self.state}")
        self.save()

    def save(self):
        tmp = self.state.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.records, indent=2) + "\n")
        tmp.replace(self.state)

    def start(self, name, argv, endpoint=None, tcp=False, sip_log=None):
        spec = digest(json.dumps(argv).encode())
        log = self.logs / (name + ".log")
        if name in self.records:
            if self.records[name]["spec"] != spec:
                raise RuntimeError(f"{name} 正以不同参数运行。请先停止本目录的实例")
            if endpoint and not service_ready(name, *endpoint):
                raise RuntimeError(f"{name} 已启动但健康检查未通过，请检查 {log}")
            print(f"{name} 正在运行，PID {self.records[name]['pid']}")
            return
        if endpoint:
            check_available(*endpoint)
            if tcp:
                check_available(*endpoint, tcp=True)
        offset = sip_log.stat().st_size if sip_log else 0
        with log.open("ab") as output:
            process = subprocess.Popen(argv, cwd=self.directory, stdout=output, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL, start_new_session=True)
        self.started[name] = process
        deadline = time.monotonic() + (40 if sip_log else 10)
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            if endpoint and service_ready(name, *endpoint):
                break
            if sip_log:
                with sip_log.open("rb") as source:
                    source.seek(offset)
                    if f"Registered user={name} ".encode() in source.read():
                        break
            time.sleep(0.1)
        else:
            raise RuntimeError(f"{name} 未在期限内通过健康检查或注册。请查看 {log}")
        fingerprint = identity(process.pid)
        if process.poll() is not None or not fingerprint:
            raise RuntimeError(f"{name} 启动失败。请查看 {log}")
        self.records[name] = dict(pid=process.pid, identity=fingerprint, spec=spec)
        self.save()
        print(f"{name} 已通过检查，PID {process.pid}，日志 {log}")

    def stop(self, only_started=False):
        names = list(self.started if only_started else self.records)
        for name in sorted(names, key=lambda n: n in ("sip", "turn")):
            if name in self.started:
                process = self.started[name]
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=16)
            else:
                entry = self.records[name]
                pid = entry["pid"]
                if identity(pid) == entry["identity"]:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    deadline = time.monotonic() + 16
                    while identity(pid) == entry["identity"]:
                        if time.monotonic() >= deadline:
                            raise RuntimeError(f"{name} 未能正常退出，已保留进程记录")
                        time.sleep(0.12)
            self.records.pop(name, None)
            self.save()
            print(f"已停止本目录的 {name}")


def start(manager, args, demo):
    detected_lan = (args.lan_ip or detect_lan_ip()) if (demo and args.lan) else LOCAL
    if demo and args.lan:
        sip_ip = "0.0.0.0"
        turn_ip = detected_lan
        if not args.advertised_ip and detected_lan != LOCAL:
            args.advertised_ip = detected_lan
    else:
        sip_ip = args.sip_host or args.lan_ip or LOCAL
        turn_ip = args.lan_ip or LOCAL
    sip = [sys.executable, "-u", str(HERE / "sip_server/bupt_sip_server.py"),
           "--host", sip_ip, "--port", str(args.sip_port)]
    if args.advertised_ip:
        sip.extend(["--advertised-ip", args.advertised_ip])
    if args.accounts_file:
        sip.extend(["--accounts-file", str(args.accounts_file.resolve())])
    if args.no_tcp:
        sip.append("--no-tcp")
    for key in ("options_interval", "ivr_ext", "ivr_ring_ms", "realm", "log_level"):
        value = getattr(args, key)
        if value is not None:
            sip.extend(["--" + key.replace("_", "-"), str(value)])
    manager.start("sip", sip, (sip_ip, args.sip_port), tcp=not args.no_tcp)
    print(f"SIP {sip_ip}:{args.sip_port}" + (f" (局域网地址 {detected_lan}:{args.sip_port})" if demo and args.lan else ""))
    if demo and not shutil.which("turnserver") and not args.ice:
        print("未安装 coturn，单机演示仅启用 SIP。可安装 coturn 后用 --ice 测试")
        args.no_turn = True
    if not args.no_turn:
        cmd = turn_command(turn_ip, args.turn_port, manager.directory, 49152)
        manager.start("turn", cmd, (turn_ip, args.turn_port))
        print(f"STUN/TURN {turn_ip}:{args.turn_port}")
    if not demo:
        return
    app = ROOT / "release-macos/BUPT-SipPhone.app/Contents/MacOS/BUPT-SipPhone"
    default = app if app.is_file() else ROOT / "client/build/BUPT-SipPhone"
    binary = Path(os.getenv("BUPT_CLIENT_BIN", default)).resolve()
    if not binary.is_file():
        raise RuntimeError("请先解压 macOS 便携包或编译源码")
    users = ["3001", "3002"] if args.user == "both" else [args.user]
    for user in users:
        cmd = [str(binary), "--data-dir", str(manager.directory / "profiles"),
               "--profile", user, "--local-demo", "--user", user, "--local-ip", LOCAL,
               "--server-port", str(args.sip_port), "--password", "bupt" + user, "--port", "0"]
        if user == "3002":
            cmd += ["--studio-cam", "--null-audio"]
        elif args.virtual:
            cmd += ["--colorbar", "--null-audio"]
        if args.ice:
            cmd += ["--stun", f"{turn_ip}:{args.turn_port}", "--turn", f"{turn_ip}:{args.turn_port}",
                    "--turn-user", "bupt", "--turn-pass", "bupt2026"]
        manager.start(user, cmd, sip_log=manager.logs / "sip.log")
    if args.lan:
        if detected_lan != LOCAL:
            print(f"课堂多场景演示已就绪（当前局域网 IP: {detected_lan}，统一端口 SIP {args.sip_port} / TURN {args.turn_port}）：")
            print(f"  1) 本机双端：3001 / 3002 直接互拨，或拨 12345 试音")
            print(f"  2) 跨设备接入：窗口右上角选「局域网 ({detected_lan})」，对端连 {detected_lan}:{args.sip_port}")
            print(f"     · 手机端 3003/bupt3003 · 队友 3004/bupt3004 · 校内预留 3005/bupt3005 · 其他 3006/bupt3006")
            print(f"  3) P2P 直连：窗口右上角选「P2P 直连」（检测到 Parallels Windows 11 时自动切换 Mac ↔ Win 并拉起 Windows 端 3004）")
            print(f"  4) 北邮校内：窗口右上角选「北邮校内」（默认占位分机 3005，现场按课程分配填写）")
            print("结束演示请双击或运行 demo/stop_demo.command")
        else:
            print("课堂演示已就绪（未检测到局域网网卡，当前仅限本机回环）。结束时运行 demo/stop_demo.command")
    else:
        print("本地演示已就绪。拨 12345 试音或呼叫另一个分机。结束时运行 demo/stop_demo.command")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("start", "stop", "demo", "stop-demo"))
    p.add_argument("--user", choices=("3001", "3002", "3003", "3004", "3005", "3006", "both"), default="both")
    p.add_argument("--no-turn", action="store_true")
    p.add_argument("--no-tcp", action="store_true")
    p.add_argument("--ice", action="store_true", help="单机演示启用 ICE 与 TURN 候选")
    p.add_argument("--lan", action="store_true", help="课堂多场景演示：SIP 监听 0.0.0.0:5060，支持页面右上角一键切本机双端/局域网跨设备/P2P")
    p.add_argument("--virtual", action="store_true", help="单机演示 3001 也使用测试源，无需设备权限")
    p.add_argument("--sip-port", type=int)
    p.add_argument("--turn-port", type=int)
    p.add_argument("--accounts-file", type=Path)
    p.add_argument("--log-dir", type=Path)
    p.add_argument("--realm")
    p.add_argument("--options-interval", type=float)
    p.add_argument("--ivr-ext")
    p.add_argument("--ivr-ring-ms", type=int)
    p.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    for flag in ("--sip-host", "--lan-ip", "--advertised-ip"):
        p.add_argument(flag, type=lambda value: str(ipaddress.IPv4Address(value)))
    args = p.parse_args()
    demo = args.action.endswith("demo")
    if demo and not args.lan and (args.sip_host or args.lan_ip or args.accounts_file or args.advertised_ip):
        p.error("单机演示使用独立的本地回环环境。局域网请用 start_testbed.sh 或 demo --lan")
    if demo and args.lan and (args.sip_host or args.accounts_file):
        p.error("课堂演示自动绑定 0.0.0.0 并探测局域网地址，如需指定网卡请用 --lan-ip")
    if args.ice and args.no_turn:
        p.error("--ice 与 --no-turn 不能同时使用")
    if args.sip_port is None:
        args.sip_port = 5060
    if args.turn_port is None:
        args.turn_port = 3478
    if not all(1 <= x <= 65535 for x in (args.sip_port, args.turn_port)):
        p.error("端口必须为 1–65535")
    directory = Path(os.getenv("BUPT_DEMO_DIR", Path.home() / ".bupt_sipphone/demo") if demo else
                     os.getenv("BUPT_RUN_DIR", HERE / "run/managed")).expanduser().resolve()
    logs = (args.log_dir or directory / "logs").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    with (directory / "manager.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        manager = Manager(directory, logs)
        if args.action.startswith("stop"):
            manager.stop()
        else:
            try:
                start(manager, args, demo)
            except BaseException:
                manager.stop(only_started=True)
                raise


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
