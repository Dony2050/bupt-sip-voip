"""Exercise the LAN form, duplicate REGISTER handling and 3004 recovery in a private profile."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from test_local_dual import HOST, choose_port, command, require, sha256, wait_for


def exercise(binary, directory):
    ports = set()
    control, sip = choose_port(ports), choose_port(ports)
    server = Path(__file__).resolve().parents[1] / "server/sip_server/bupt_sip_server.py"
    report = {"binarySha256": sha256(binary)}
    log = directory / "client.log"
    with socket.socket(type=socket.SOCK_DGRAM) as silent, log.open("wb") as output:
        silent.bind((HOST, 0))
        silent.settimeout(0.2)
        app = subprocess.Popen([str(binary), "--control-port", str(control), "--data-dir", str(directory),
                                "--null-audio", "--colorbar"], stdout=output, stderr=subprocess.STDOUT,
                               env=dict(os.environ, QT_QPA_PLATFORM="windows" if os.name == "nt" else "offscreen",
                                        BUPT_LAN_TEST="1", SDL_VIDEODRIVER="dummy"))
        registrar = None
        try:
            wait_for(control, lambda s: s["ok"], "startup", 60)
            command(control, "activate_scene", scene="lan")
            draft = command(control, "lan_form", apply=True)
            require(draft["server"] == "" and draft["user"] == "3004" and draft["port"] == 5060 and
                    draft["localPort"] == 0 and not draft["localAddress"] and not draft["tcp"], "Wrong LAN defaults")
            require(not command(control)["initialized"], "Empty address was applied")
            host = command(control, "lan_form", role="host")
            require(host["user"] == "3001" and host["port"] == 5060, "Wrong host defaults")
            for address in (HOST, host["server"], "0.0.0.0"):
                command(control, "lan_form", role="join", server=address, apply=True)
                require(not command(control)["initialized"], "Join form accepted a local server")
            command(control, "lan_form", server="192.0.2.10")
            require(command(control, "lan_form", role="join")["server"] == "192.0.2.10", "Lost remote server")
            report["lanForm"] = "3004, UDP, 5060, auto bind, blank and self rejected, remote preserved"

            def register_at(port):
                command(control, "apply_preset", preset="local", user="3004", localIp=HOST, serverPort=port)

            def busy():
                state = command(control)
                require(state["registrationPending"] and not state["registerEnabled"] and
                        "注册中" in state["registrationLabel"], "Pending state missing")
                for _ in range(3):
                    command(control, "register")
                require("EBUSY" not in command(control)["lastError"], "Duplicate registration leaked to UI")

            # Let the SIP transaction really expire. Repeated UDP sends with the
            # same Call-ID and CSeq are protocol retransmissions, not new requests.
            register_at(silent.getsockname()[1])
            busy()
            wait_for(control, lambda s: "等待服务器" in s["registrationLabel"], "delayed response hint", 10)
            final = wait_for(control, lambda s: not s["registrationPending"], "transaction timeout", 45)
            require(final["regStatusCode"] == 408 and final["registerEnabled"] and
                    "未响应" in final["lastError"], "Timeout did not restore retry: " + str(final["lastError"]))
            transactions = set()
            while True:
                try:
                    packet = silent.recv(8192)
                except socket.timeout:
                    break
                if packet.startswith(b"REGISTER "):
                    transactions.add(tuple(line for line in packet.splitlines()
                                           if line.lower().startswith((b"call-id:", b"cseq:"))))
            require(len(transactions) == 1, "Unexpected REGISTER transactions")
            report.update(duplicateClicks=3, uniqueTransactions=len(transactions), timeout=final["regStatusCode"])

            registrar = subprocess.Popen([sys.executable, "-u", str(server), "--host", HOST, "--port", str(sip),
                                          "--advertised-ip", HOST, "--options-interval", "0"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            time.sleep(0.6)
            require(registrar.poll() is None, "Isolated registrar failed to start")
            command(control, "register")
            busy()
            register_at(sip)  # Correct the endpoint before the old request completes.
            for action in ("corrected", "unregister", "register"):
                if action != "corrected":
                    command(control, action)
                state = wait_for(control, lambda s: s["registered"] == (action != "unregister") and
                                 not s["registrationPending"] and s["regStatusCode"] == 200, action)
                require(state["registerEnabled"], "Retry stuck after " + action)
                report[action] = state["regStatusCode"]
            require("3004@" in state["registrationLabel"], "Incorrect account after recovery")
            require(b"PJSIP_EBUSY" not in log.read_bytes(), "Stack was asked to start a duplicate transaction")
            return report
        finally:
            try:
                command(control, "quit")
                app.wait(15)
            except (OSError, subprocess.TimeoutExpired):
                app.kill()
                app.wait()
            finally:
                if registrar:
                    registrar.terminate()
                    registrar.wait(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bupt-lan-") as temp:
        print(json.dumps(exercise(args.binary.resolve(), Path(temp)), indent=2))
