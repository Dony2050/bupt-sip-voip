#!/usr/bin/env python3
"""Linux integration lab for an isolated Ethernet pair and two separate NATs.

Only the topology manager needs namespace privileges. Each SIP service, Qt
client and capture process runs as the unprivileged invoking user. Every
veth, forwarding rule and route is confined to the new network namespaces.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import pwd
import secrets
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_e2e_capture import Client, Lab, connect, hangup, media, require, sha256, wait_until

HUB = "203.0.113.1"


def run(*command):
    subprocess.run(command, check=True, timeout=15)


class Topology:
    def __init__(self):
        self.names = {}
        self.prefix = "bupt-" + secrets.token_hex(5) + "-"

    def add(self, name):
        ns = self.prefix + name
        run("ip", "netns", "add", ns)
        self.names[name] = ns
        self.ip(name, "link", "set", "lo", "up")

    def ip(self, name, *cmd):
        run("ip", "-n", self.names[name], *cmd)

    def link(self, left, right, left_port, right_port, left_ip, right_ip):
        self.ip(left, "link", "add", left_port, "type", "veth",
                "peer", "name", right_port, "netns", self.names[right])
        for name, dev, address in [(left, left_port, left_ip), (right, right_port, right_ip)]:
            self.ip(name, "addr", "add", address + "/24", "dev", dev)
            self.ip(name, "link", "set", dev, "up")

    def configure(self, nat):
        for user in ("3001", "3002"):
            self.add(user)
        if not nat:
            self.link("3001", "3002", "lan-a", "lan-b", "192.168.77.1", "192.168.77.2")
            return
        self.add("hub")
        self.ip("hub", "addr", "add", HUB + "/32", "dev", "lo")
        for n, wan in [(1, "192.0.2"), (2, "198.51.100")]:
            client, gw, internal = "300" + str(n), "gw" + str(n), f"10.30.{n}"
            self.add(gw)
            self.link(client, gw, "eth0", "inside", internal + ".2", internal + ".1")
            self.link(gw, "hub", "outside", "edge" + str(n), wan + ".2", wan + ".1")
            self.ip(client, "route", "add", "default", "via", internal + ".1")
            self.ip(gw, "route", "add", HUB + "/32", "via", wan + ".1")
            with self.enter(gw):
                run("sysctl", "-q", "-w", "net.ipv4.ip_forward=1")
                run("iptables", "-t", "nat", "-A", "POSTROUTING", "-s", internal + ".0/24",
                    "-o", "outside", "-j", "SNAT", "--to-source", wan + ".2")
        # The hub has no default route to the Internet or either private LAN.
        # No interface in this lab reaches the host network.

    @contextlib.contextmanager
    def enter(self, name):
        with open("/proc/self/ns/net", "rb") as original, open("/var/run/netns/" + self.names[name], "rb") as target:
            os.setns(target.fileno())
            try:
                yield
            finally:
                os.setns(original.fileno())

    def close(self):
        for ns in reversed(list(self.names.values())):
            run("ip", "netns", "del", ns)


class RoutedLab(Lab):
    server_ip = HUB

    def __init__(self, args, topology, tmp, report):
        super().__init__(args, args.output_dir, tmp, report)
        self.topology = topology
        self.user = pwd.getpwuid(int(os.environ["SUDO_UID"]))
        self.own(tmp)

    def own(self, path):
        os.chown(path, self.user.pw_uid, self.user.pw_gid)

    def make_home(self, directory):
        directory.mkdir()
        self.own(directory)

    def start(self, name, command, *, namespace=None, env=None):
        namespace = namespace or (name if name in ("3001", "3002") else "hub")
        with self.topology.enter(namespace):
            run_env = dict(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LANG="C.UTF-8",
                           HOME=str(self.tmp), USER=self.user.pw_name, PYTHONDONTWRITEBYTECODE="1",
                           QT_QPA_PLATFORM="offscreen", SDL_VIDEODRIVER="dummy")
            return super().start(name, command, env=run_env, user=self.user.pw_uid, group=self.user.pw_gid,
                                 extra_groups=[], umask=0o022)

    def control(self, user, port):
        with self.topology.enter(user):
            return super().control(user, port)

    def turn_ready(self):
        with self.topology.enter("hub"):
            return super().turn_ready()

    @contextlib.contextmanager
    def capture_leg(self, namespace, device, name, expression):
        path = self.output / (name + ".pcapng")
        proc = self.start(name, [str(self.args.dumpcap), "-i", device, "-f", expression,
                                "-s", "0", "-q", "-a", "duration:120", "-w", str(path)],
                          namespace=namespace)
        wait_until("capture ready", lambda: path.is_file() or proc.poll() is not None, bool, 7)
        time.sleep(0.25)
        require(proc.poll() is None, f"Cannot capture on {namespace}/{device}")
        try:
            yield
        finally:
            require(proc.poll() is None, "Premature end of capture")
            proc.send_signal(signal.SIGINT)
            require(proc.wait(timeout=8) == 0 and path.stat().st_size > 256, "No completed capture")
            self.note("capture", interface=device, namespace=namespace, filename=path.name,
                      filter=expression, sha256=sha256(path))


def lan(lab):
    with lab.capture_leg("3001", "lan-a", "10_lan_direct", "udp and host 192.168.77.2"):
        a = Client(lab, "3001", "direct", ip="192.168.77.1")
        b = Client(lab, "3002", "direct", ip="192.168.77.2")
        connect(a, b)
        hangup(a, b)
        for caller, receiver in [(a, b), (b, a)]:
            back = caller.status()["lastHistoryPeer"]
            require(back == receiver.uri, "Direct call lost the return port")
            caller.command("im", uri=back, text="隔离网段双向消息")
            receiver.wait("cross-interface MESSAGE", lambda s: s["received"] == 1)
            caller.wait("cross-interface response", lambda s: s["delivered"] == 1)
        lab.note("bidirectional_message")
        b.exit()
        a.exit()


def separated_nat(lab):
    lab.start_server()
    lab.start_turn()
    capture_filter = "udp and host " + HUB
    with lab.capture_leg("3001", "eth0", "11_nat_inside", capture_filter), \
            lab.capture_leg("hub", "any", "12_nat_outside", capture_filter):
        a = Client(lab, "3001", "relay", ip="10.30.1.2")
        b = Client(lab, "3002", "relay", ip="10.30.2.2")
        for c, gateway in [(a, "192.0.2.2"), (b, "198.51.100.2")]:
            c.command("nat_probe")
            result = c.wait("reflexive Binding address", lambda s: s["natOk"] and
                            s["lastNatMapped"].startswith(gateway + ":"))
            lab.note("binding", user=c.user, mapped=result["lastNatMapped"], detail=result["natDetail"])
        connect(a, b)
        for c in (a, b):
            state = c.wait("nominated relays", lambda s: s["iceActive"] and
                           all(s[k].lower().count("relay") == 2 for k in ("iceAudio", "iceVideo")))
            lab.note("nominated", user=c.user, audio=state["iceAudio"], video=state["iceVideo"])
        a.command("im", uri="3002", text="两个独立 NAT 网关")
        b.wait("proxy MESSAGE across NAT", lambda s: s["received"] == 1)
        a.wait("proxy MESSAGE 2xx", lambda s: s["delivered"] == 1)
        time.sleep(4)
        media(a)
        media(b)
        hangup(b, a)
        b.exit()
        a.exit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--dumpcap", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    require(sys.platform == "linux" and hasattr(os, "setns") and os.getuid() == 0 and
            int(os.getenv("SUDO_UID", "0")) > 0, "Use the isolated Ubuntu 24.04 runner and sudo from a non-root user")
    args.binary, args.dumpcap, args.output_dir = args.binary.resolve(), args.dumpcap.resolve(), args.output_dir.resolve()
    args.sip_port, args.stun_port = 5060, 3478
    args.qt_platform, args.isolated_path, args.screenshots = "offscreen", True, False
    args.output_dir.mkdir(exist_ok=False)
    uid = int(os.environ["SUDO_UID"])
    os.chown(args.output_dir, uid, pwd.getpwuid(uid).pw_gid)
    report = dict(startedUtc=datetime.now(timezone.utc).isoformat(), system="Linux", qtPlatform="offscreen",
                  commit=args.commit, runId=args.run_id, binarySha256=sha256(args.binary),
                  capture="dumpcap", scenarios={})
    try:
        for name, scenario in [("lan", lan), ("dual_nat", separated_nat)]:
            entry = report["scenarios"][name] = dict(events=[], passed=False)
            net = Topology()
            try:
                net.configure(name == "dual_nat")
                with tempfile.TemporaryDirectory(prefix="bupt-ns-") as tmp:
                    lab = RoutedLab(args, net, Path(tmp), entry)
                    ok = False
                    try:
                        scenario(lab)
                        ok = True
                    finally:
                        ok = lab.cleanup(ok)
                    require(ok, f"Failed {name}")
                entry["passed"] = True
                print(f"PASS {name}")
            finally:
                net.close()
    finally:
        report["finishedUtc"] = datetime.now(timezone.utc).isoformat()
        (args.output_dir / "network_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
