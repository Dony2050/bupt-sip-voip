"""Local teaching services shared by the interactive demo and isolated tests."""
from __future__ import annotations

import ipaddress
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess


def turn_command(ip: str, port: int, directory: Path, relay_min: int = 49152) -> list[str]:
    binary = shutil.which("turnserver")
    if not binary:
        raise RuntimeError("未找到 coturn。仅测试 SIP 时使用 --no-turn")
    address = ipaddress.IPv4Address(ip)
    if address.is_unspecified or address.is_multicast:
        raise ValueError("请用具体的本机 IPv4 地址启动 TURN")
    help_text = subprocess.run([binary, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors="replace", timeout=6).stdout
    # coturn versions differ in how they disable these optional listeners.
    options = [flag for flag in ("--no-cli", "--no-dtls") if flag in help_text]
    if address.is_loopback:
        options.append("--allow-loopback-peers")
    return [binary, "-n", *options, f"--listening-ip={ip}", f"--relay-ip={ip}",
            f"--listening-port={port}", f"--min-port={relay_min}", f"--max-port={relay_min + 149}",
            "--no-tls", "--no-tcp", "--no-tcp-relay", "--no-multicast-peers",
            "--fingerprint", "--lt-cred-mech", "--realm=bupt-voip.local", "--user=bupt:bupt2026",
            "--relay-threads=1", "--log-file=stdout", "--simple-log",
            "--pidfile=" + str(directory / "turn.pid"), "--userdb=" + str(directory / "turn.db")]


def service_ready(kind: str, host: str, port: int) -> bool:
    """Transaction-bound OPTIONS / STUN Binding. Connected UDP checks the source."""
    host = "127.0.0.1" if host == "0.0.0.0" else host
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.35)
            sock.connect((host, port))
            ip, local_port = sock.getsockname()
            nonce = secrets.token_bytes(12)
            if kind == "turn":
                sock.send(struct.pack("!HHI", 1, 0, 0x2112A442) + nonce)
                data = sock.recv(4096)
                return (len(data) >= 32 and data[:8] == struct.pack("!HHI", 0x101, len(data) - 20, 0x2112A442)
                        and data[8:20] == nonce)
            call_id = "lab-" + nonce.hex()
            msg = (f"OPTIONS sip:{host}:{port} SIP/2.0\r\n"
                   f"Via: SIP/2.0/UDP {ip}:{local_port};rport;branch=z9hG4bK-{call_id}\r\n"
                   f"From: <sip:health@{ip}>;tag=probe\r\nTo: <sip:{host}:{port}>\r\n"
                   f"Max-Forwards: 1\r\nCall-ID: {call_id}\r\nCSeq: 1 OPTIONS\r\nContent-Length: 0\r\n\r\n")
            sock.send(msg.encode("ascii"))
            data = sock.recv(8192)
            return (data.startswith(b"SIP/2.0 200 ") and b"Call-ID: " + call_id.encode() + b"\r\n" in data
                    and b"CSeq: 1 OPTIONS\r\n" in data)
    except OSError:
        return False
