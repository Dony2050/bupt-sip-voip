"""Exercise lease expiry, recovery and an early TCP disconnect on loopback."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

from test_local_dual import HOST, choose_port, command, require, wait_for


def ok_response(lines, address, ttl):
    headers = {k.lower(): v.strip() for k, v in
               (line.split(":", 1) for line in lines[1:] if ":" in line)}
    via = headers["via"].replace(";rport", f";rport={address[1]}")
    response = ["SIP/2.0 200 OK", "Via: " + via, "From: " + headers["from"],
                "To: " + headers["to"] + ";tag=test", "Call-ID: " + headers["call-id"],
                "CSeq: " + headers["cseq"], f'Contact: {headers["contact"]};expires={ttl}',
                f"Expires: {ttl}", "Content-Length: 0", "", ""]
    return "\r\n".join(response).encode()


@contextmanager
def client(binary, folder, server, tcp=False):
    control = choose_port(set())
    args = [binary, "--data-dir", folder, "--server", HOST, "--server-port", str(server.getsockname()[1]),
            "--local-ip", HOST, "--user", "3004", "--password", "bupt3004", "--control-port", str(control),
            "--null-audio", "--colorbar"]
    if tcp:
        args.append("--tcp")
    proc = subprocess.Popen(args, env=dict(os.environ, QT_QPA_PLATFORM="windows" if os.name == "nt" else "offscreen"),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        yield control
    finally:
        if proc.poll() is None:
            try:
                command(control, "quit")
                proc.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()


def exercise(binary, folder):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind((HOST, 0))
        server.settimeout(14)

        def receive():
            while True:
                packet, address = server.recvfrom(16384)
                if packet.startswith(b"REGISTER "):
                    return packet.decode().split("\r\n"), address

        with client(binary, folder, server) as control:
            lines, addr = receive()
            start = time.monotonic()
            server.sendto(ok_response(lines, addr, 9), addr)
            first = wait_for(control, lambda s: s["registered"], "first REGISTER", 5)
            require(0 < first["registrationSecondsLeft"] <= 9, "server expiry ignored")
            print("accepted", first["registrationLabel"], flush=True)
            refresh, peer = receive()
            require(peer == addr, "refresh changed socket")
            state = wait_for(control, lambda s: s["registrationPending"], "automatic refresh", 3)
            print("refresh", state["registrationLabel"], flush=True)
            require(state["registered"] and not state["registerEnabled"], "refresh overwrote a valid lease")
            expired = wait_for(control, lambda s: s["registrationExpired"] and "过期" in s["registrationLabel"],
                               "visible expiry while renewal is pending", 9)
            elapsed = time.monotonic() - start
            require(not expired["registered"] and expired["registrationSecondsLeft"] == 0 and
                    "已注册" not in expired["registrationLabel"] and 8.5 <= elapsed <= 10.6, "invalid expiry")
            print("expired", round(elapsed, 2), expired["registrationLabel"], flush=True)
            server.sendto(ok_response(refresh, peer, 40), peer)
            restored = wait_for(control, lambda s: s["registered"] and not s["registrationPending"], "renewal", 5)
            require(not restored["registrationExpired"] and "已注册" in restored["registrationLabel"],
                    "recovery left a stale warning")
            print("recovered", restored["registrationLabel"], flush=True)


def exercise_tcp_loss(binary, folder):
    with socket.socket() as server:
        server.bind((HOST, 0))
        server.listen()
        server.settimeout(14)
        with client(binary, folder, server, tcp=True) as control:
            conn, addr = server.accept()
            with conn:
                conn.settimeout(6)
                request = b""
                while b"\r\n\r\n" not in request:
                    data = conn.recv(8192)
                    require(data and len(request) < 32768, "Missing TCP REGISTER")
                    request += data
                require(request.startswith(b"REGISTER "), "Unexpected TCP request")
                conn.sendall(ok_response(request.decode().split("\r\n"), addr, 180))
                online = wait_for(control, lambda s: s["registered"], "TCP registration", 5)
                require(online["registrationSecondsLeft"] > 150, "Short TCP lease")
            state = wait_for(control, lambda s: not s["registered"] and "已注册" not in s["registrationLabel"],
                             "TCP loss invalidates previous lease", 3)
            require(state["registrationSecondsLeft"] == 0, "TCP disconnect left stale expiry")
            print("disconnected", state["registrationLabel"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sip-lease-") as tmp:
        exercise(args.binary.resolve(), tmp)
    with tempfile.TemporaryDirectory(prefix="sip-tcp-") as tmp:
        exercise_tcp_loss(args.binary.resolve(), tmp)
    print("PASS", flush=True)
