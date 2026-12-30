"""Check the real macOS header and saved R3 profiles without contacting either registrar."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile

from test_local_dual import choose_port, command, require, wait_for

# Only the loopback TCP test controller is needed. In particular, deny UDP
# even to our own interface, which may be the live campus registrar.
OFFLINE = """(version 1)
(allow default)
(deny network-outbound (remote ip "*:*"))
(allow network-outbound (remote tcp "localhost:*"))
"""
CAMPUS = os.environ.get("BUPT_CAMPUS_HOST", "10.0.0.10")
VPS = os.environ.get("BUPT_VPS_HOST", "203.0.113.10")
TURN = VPS + ":3478"


@contextmanager
def client(binary, folder):
    port = choose_port(set())
    args = ["/usr/bin/sandbox-exec", "-p", OFFLINE, binary, "--data-dir", folder,
            "--control-port", str(port), "--colorbar", "--null-audio"]
    proc = subprocess.Popen(args, env=dict(os.environ, QT_QPA_PLATFORM="offscreen", BUPT_LAN_TEST="1"),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for(port, lambda s: s["ok"], "control port", 20)
        yield port
    finally:
        if proc.poll() is None:
            try:
                command(port, "quit")
            except OSError:
                proc.terminate()
        require(proc.wait(12) == 0, "client did not close cleanly")


def exercise(binary, folder, user, screenshots):
    path = folder / "default.json"
    peer = "3004" if user == "3001" else "3001"
    # R3 wrote the active account only. The two test values are synthetic.
    original = dict(username=user, registrarHost=VPS, registrarPort=15060, useTcp=user == "3001",
                    rememberPasswords=True, password="test-sip-" + user, turnPass="test-turn-" + user,
                    turnUser=user, turnServer=TURN, stunServer=TURN, enableIce=True, enableTurn=True, forceRelay=True)
    path.write_text(json.dumps(dict(schemaVersion=2, accountConfig=original, contactBooks={})))

    def check(port, scene):
        state = wait_for(port, lambda s: s["initialized"] and s["activeScene"] == scene, scene, 15)
        vps = scene == "vps"
        host, sip = (VPS, 15060) if vps else (CAMPUS, 5060)
        require(state["guideScene"] == scene and host in state["presetLabel"], "stale header or guide")
        require(not state["localServerPort"] and not state["companionPid"], "started a local service")
        require(state["dialTarget"] == f"sip:{peer}@{host}:{sip}", "incorrect default dial target")
        require(state["turnOverTcp"] == (vps and user == "3001"), "incorrect TURN transport")
        account = json.loads(path.read_text())["accountConfig"]
        require(account["username"] == user and account["registrarPort"] == sip and
                account["registrarHost"] == host and not account.get("localUdpPort") and
                not account.get("localAddress"), "incorrect identity, server or binding")
        if vps:
            require(all(account[k] == v for k, v in original.items()), "R3 configuration was lost")
        else:
            require(not any(account[k] for k in ("enableIce", "enableTurn", "forceRelay", "useTcp", "stunServer"))
                    and not account["password"] and not account["turnPass"], "relay settings leaked into LAN")
        if screenshots:
            command(port, "screenshot", path=str(screenshots / f"{user}-{scene}.png"))

    with client(binary, folder) as port:
        check(port, "vps")
        command(port, "select_guide", scene="campus_lan")
        require(command(port)["activeScene"] == "vps", "preview applied a preset")
        command(port, "activate_scene", scene="campus_lan")
        check(port, "campus_lan")
    with client(binary, folder) as port:
        check(port, "campus_lan")
        for scene in ("vps", "campus_lan", "vps"):
            command(port, "activate_scene", scene=scene)
            check(port, scene)
        command(port, "activate_scene", scene="lan")
        draft = command(port, "lan_form")
        require(draft["port"] == 5060 and draft["server"] != VPS and not draft["tcp"], "VPS leaked into custom LAN")
        require(command(port)["activeScene"] == "vps", "opening the custom LAN form changed the account")
    with client(binary, folder) as port:
        check(port, "vps")
    print("PASS", user, "VPS -> campus -> restart -> VPS -> campus -> VPS -> restart", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    for extension in ("3001", "3004"):
        with tempfile.TemporaryDirectory(prefix="bupt-modes-") as tmp:
            exercise(args.binary.resolve(), Path(tmp), extension, args.screenshots)
