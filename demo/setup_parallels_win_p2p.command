#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 - "$root" "$@" <<'PY'
"""One-click initializer for Parallels Windows VM <-> macOS P2P auto-launch.

Run once on any Apple Silicon / Intel Mac with Parallels Desktop + Windows VM.
After setup, switching to "P2P 直连 (Mac ↔ Win)" in BUPT-SipPhone automatically
resumes/foregrounds the Windows VM and launches BUPT-SipPhone.exe (3004:5068).
"""
from __future__ import annotations

import argparse
import csv
import functools
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from xml.sax.saxutils import escape as xml_escape
import zipfile

PRLCTL = "/usr/local/bin/prlctl"

VBS_LAUNCHER = r'''Option Explicit
On Error Resume Next

Dim fso, shell, wmi, logPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
Set wmi = GetObject("winmgmts:\\.\root\cimv2")
logPath = "C:\BUPT-SipPhone\launch.log"

Sub WriteLog(msg)
    On Error Resume Next
    Dim f
    Set f = fso.OpenTextFile(logPath, 8, True)
    f.WriteLine "[" & Now() & "] " & msg
    f.Close
End Sub

Dim ip, adapters, ad, addr
ip = "10.211.55.3"
Set adapters = wmi.ExecQuery("SELECT IPAddress FROM Win32_NetworkAdapterConfiguration WHERE IPEnabled = True")
For Each ad In adapters
    If IsArray(ad.IPAddress) Then
        For Each addr In ad.IPAddress
            If Left(addr, 10) = "10.211.55." Then
                ip = addr
                Exit For
            End If
        Next
    End If
Next

Dim procs, p, existingPid, focused
existingPid = 0
Set procs = wmi.ExecQuery("SELECT ProcessId FROM Win32_Process WHERE Name = 'BUPT-SipPhone.exe'")
For Each p In procs
    existingPid = p.ProcessId
    Exit For
Next

If existingPid > 0 Then
    focused = shell.AppActivate(existingPid)
    If Not focused Then focused = shell.AppActivate("BUPT-SipPhone")
    WriteLog "Already running pid=" & existingPid & " focused=" & focused & " ip=" & ip
    WScript.Quit 0
End If

Dim lockFile
lockFile = "C:\BUPT-SipPhone\profiles\win_3004.json.lock"
If fso.FileExists(lockFile) Then
    fso.DeleteFile lockFile, True
End If

shell.CurrentDirectory = "C:\BUPT-SipPhone\BUPT-SipPhone-win64"
Dim cmd
cmd = """C:\BUPT-SipPhone\BUPT-SipPhone-win64\BUPT-SipPhone.exe"" --data-dir ""C:\BUPT-SipPhone\profiles"" --profile win_3004 --p2p --user 3004 --local-ip " & ip & " --port 5068 --studio-cam --null-audio"
shell.Run cmd, 1, False
WriteLog "Started BUPT-SipPhone.exe ip=" & ip

Dim i
focused = False
For i = 1 To 25
    WScript.Sleep 300
    If shell.AppActivate("BUPT-SipPhone") Then
        focused = True
        WriteLog "Focused new window after " & (i * 300) & "ms"
        Exit For
    End If
Next
If Not focused Then
    WriteLog "Launched (focus timeout)"
End If
'''


def build_task_xml(user_id: str) -> bytes:
    xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>BUPT-SipPhone Parallels Windows P2P Demo Launcher</Description>
  </RegistrationInfo>
  <Triggers />
  <Principals>
    <Principal id="Author">
      <UserId>{xml_escape(user_id)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>Queue</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT12H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>wscript.exe</Command>
      <Arguments>//B //Nologo C:\\BUPT-SipPhone\\launch_win_p2p.vbs</Arguments>
    </Exec>
  </Actions>
</Task>
"""
    return xml.replace("\n", "\r\n").encode("utf-16")


def run_prlctl(*args: str, retries: int = 1, delay: float = 1.0) -> subprocess.CompletedProcess:
    last = None
    for attempt in range(retries):
        p = subprocess.run([PRLCTL, *args], stdin=subprocess.DEVNULL, capture_output=True)
        last = p
        if p.returncode == 0:
            return p
        if attempt + 1 < retries:
            time.sleep(delay)
    return last


def decode_win(blob: bytes) -> str:
    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
        try:
            return blob.decode(enc)
        except UnicodeDecodeError:
            continue
    return blob.decode("utf-8", errors="replace")


def exec_win(vm: str, cmd: str, *, retries: int = 6, check: bool = True) -> str:
    p = run_prlctl("exec", vm, "cmd.exe", "/c", cmd, retries=retries, delay=1.2)
    out = decode_win(p.stdout).strip()
    err = decode_win(p.stderr).strip()
    if check and p.returncode != 0:
        raise RuntimeError(f"Windows 命令执行失败 (rc={p.returncode}): {cmd}\nstdout: {out}\nstderr: {err}")
    return out


def detect_host_bridge_ip() -> str:
    p = subprocess.run(["/sbin/ifconfig"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    m = re.search(r"\binet\s+(10\.211\.55\.\d+)\b", p.stdout)
    if not m:
        raise RuntimeError(
            "未检测到 Parallels 共享网桥 (10.211.55.*)。请先启动 Parallels Desktop 并确认虚拟机网络模式为「共享网络」。"
        )
    return m.group(1)


def detect_windows_vm(preferred: str | None) -> tuple[str, str, str]:
    p = run_prlctl("list", "-a", "-i", "-j", retries=2)
    if p.returncode != 0:
        raise RuntimeError(f"无法读取 Parallels 虚拟机列表：{decode_win(p.stderr)}")
    vms = json.loads(p.stdout.decode("utf-8"))
    if not vms:
        raise RuntimeError("未发现任何 Parallels 虚拟机。")
    if preferred:
        for vm in vms:
            if vm.get("Name") == preferred:
                return vm["Name"], str(vm.get("State", "")).lower(), str(vm.get("Home", "")).rstrip("/")
        raise RuntimeError(f"未找到名为「{preferred}」的 Parallels 虚拟机。")
    rank_map = {"running": 4, "paused": 3, "suspended": 2, "stopped": 1}
    best = None
    best_rank = 0
    for vm in vms:
        name = str(vm.get("Name", "")).strip()
        if "windows" not in name.lower():
            continue
        rank = rank_map.get(str(vm.get("State", "")).lower(), 0)
        if rank > best_rank:
            best_rank = rank
            best = (name, str(vm.get("State", "")).lower(), str(vm.get("Home", "")).rstrip("/"))
    if not best:
        raise RuntimeError("未找到名称包含 Windows 的 Parallels 虚拟机，可用 --vm <虚拟机名> 手动指定。")
    return best


def ensure_vm_ready(vm: str, state: str, home: str) -> None:
    if state == "paused":
        print(f"正在恢复已暂停的虚拟机「{vm}」...")
        run_prlctl("resume", vm, retries=2)
    elif state in ("suspended", "stopped"):
        print(f"正在启动虚拟机「{vm}」...")
        run_prlctl("start", vm, retries=2)
    if home and Path(home).exists():
        subprocess.run(["/usr/bin/open", home], stdin=subprocess.DEVNULL, capture_output=True)
    print("等待 Windows 与 Parallels Tools 就绪...")
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        p = run_prlctl("exec", vm, "cmd.exe", "/c", "echo READY", retries=1)
        if p.returncode == 0 and b"READY" in p.stdout:
            return
        time.sleep(2.0)
    raise RuntimeError(
        f"等待「{vm}」的 Parallels Tools 响应超时。请确认虚拟机已完成开机登录且已安装 Parallels Tools。"
    )


def detect_interactive_user(vm: str) -> str:
    out = exec_win(vm, 'tasklist /FI "IMAGENAME eq explorer.exe" /V /FO CSV /NH', retries=6)
    candidates: list[str] = []
    for row in csv.reader(io.StringIO(out)):
        if len(row) >= 7 and row[0].lower() == "explorer.exe":
            user = row[6].strip()
            if user and "\\" in user and user.upper() != "N/A":
                if row[2].strip().lower() == "console":
                    return user
                candidates.append(user)
    if candidates:
        return candidates[0]
    raise RuntimeError(
        "未检测到已登录的 Windows 桌面会话（explorer.exe）。请先在 Parallels 窗口中解锁并登录到 Windows 桌面，再重新运行本脚本。"
    )


def prepare_windows_zip(root: Path, explicit: Path | None, scratch: Path) -> Path:
    if explicit:
        target = explicit.expanduser().resolve()
        if target.is_file() and target.suffix.lower() == ".zip":
            return target
        if target.is_dir() and (target / "BUPT-SipPhone.exe").is_file():
            return pack_dir_to_zip(target, scratch / "BUPT-SipPhone-win64.zip")
        raise RuntimeError(f"指定的 Windows 客户端路径无效：{target}")

    zip_path = root / "release-windows" / "BUPT-SipPhone-win64.zip"
    if zip_path.is_file():
        return zip_path
    dir_path = root / "release-windows" / "BUPT-SipPhone-win64"
    if dir_path.is_dir() and (dir_path / "BUPT-SipPhone.exe").is_file():
        return pack_dir_to_zip(dir_path, scratch / "BUPT-SipPhone-win64.zip")
    raise RuntimeError(
        "未找到 Windows 便携客户端。\n"
        f"请将 BUPT-SipPhone-win64.zip 或解压后的 BUPT-SipPhone-win64/ 放到：\n"
        f"  {root / 'release-windows'}\n"
        "或通过 --win-pkg <路径> 指定。"
    )


def pack_dir_to_zip(src_dir: Path, dst_zip: Path) -> Path:
    print(f"正在临时打包 {src_dir.name} ...")
    with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for f in sorted(src_dir.rglob("*")):
            if f.is_file() and f.name != ".DS_Store":
                zf.write(f, f"BUPT-SipPhone-win64/{f.relative_to(src_dir).as_posix()}")
    return dst_zip


def make_handler(token: str, files: dict[str, Path | bytes]):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            prefix = f"/{token}/"
            if not self.path.startswith(prefix):
                self.send_error(404)
                return
            key = self.path[len(prefix):]
            item = files.get(key)
            if item is None:
                self.send_error(404)
                return
            if isinstance(item, Path):
                size = item.stat().st_size
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with item.open("rb") as fh:
                    shutil.copyfileobj(fh, self.wfile, 1024 * 256)
            else:
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(item)))
                self.end_headers()
                self.wfile.write(item)

        def log_message(self, format, *args):
            pass

    return Handler


def main() -> int:
    root = Path(sys.argv[1]).resolve()
    parser = argparse.ArgumentParser(
        prog="setup_parallels_win_p2p.command",
        description="一键初始化另一台 Mac 的 Parallels Windows 虚拟机，使其支持 BUPT-SipPhone 的 P2P 自动联动。",
    )
    parser.add_argument("--vm", help="指定 Parallels 虚拟机名称（默认自动识别 Windows 虚拟机）")
    parser.add_argument("--win-pkg", type=Path, help="指定 BUPT-SipPhone-win64.zip 或解压目录")
    parser.add_argument("--no-verify", action="store_true", help="仅完成部署，跳过最后一次自动拉起联调验证")
    args = parser.parse_args(sys.argv[2:])

    if not Path(PRLCTL).exists():
        print("错误：未检测到 /usr/local/bin/prlctl，请先安装并打开 Parallels Desktop。", file=sys.stderr)
        return 2

    vm, state, home = detect_windows_vm(args.vm)
    print(f"[1/6] 已识别 Parallels 虚拟机：{vm}（当前状态：{state}）")
    ensure_vm_ready(vm, state, home)

    host_ip = detect_host_bridge_ip()
    win_user = detect_interactive_user(vm)
    print(f"[2/6] Mac 共享网桥 IP：{host_ip} | Windows 登录用户：{win_user}")

    with tempfile.TemporaryDirectory(prefix="bupt-win-p2p-setup-") as tmp:
        scratch = Path(tmp)
        win_zip = prepare_windows_zip(root, args.win_pkg, scratch)
        print(f"[3/6] 已就绪 Windows 客户端包：{win_zip} ({win_zip.stat().st_size / (1024 * 1024):.1f} MiB)")

        token = secrets.token_hex(12)
        payloads: dict[str, Path | bytes] = {
            "pkg.zip": win_zip,
            "launch_win_p2p.vbs": VBS_LAUNCHER.replace("\n", "\r\n").encode("ascii"),
            "task.xml": build_task_xml(win_user),
        }
        server = ThreadingHTTPServer((host_ip, 0), make_handler(token, payloads))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base_url = f"http://{host_ip}:{port}/{token}"

        try:
            print("[4/6] 正在向 Windows 虚拟机传输并解压客户端与启动脚本...")
            exec_win(vm, "taskkill /IM BUPT-SipPhone.exe /F 2>nul & exit /b 0", check=False)
            exec_win(vm, r"if not exist C:\BUPT-SipPhone\profiles mkdir C:\BUPT-SipPhone\profiles")
            exec_win(
                vm,
                f'curl.exe -fsSL "{base_url}/pkg.zip" -o C:\\BUPT-SipPhone\\BUPT-SipPhone-win64.zip'
                f' && curl.exe -fsSL "{base_url}/launch_win_p2p.vbs" -o C:\\BUPT-SipPhone\\launch_win_p2p.vbs'
                f' && curl.exe -fsSL "{base_url}/task.xml" -o C:\\BUPT-SipPhone\\task.xml',
            )
            exec_win(
                vm,
                r"if exist C:\BUPT-SipPhone\BUPT-SipPhone-win64 rmdir /S /Q C:\BUPT-SipPhone\BUPT-SipPhone-win64"
                r" && tar.exe -xf C:\BUPT-SipPhone\BUPT-SipPhone-win64.zip -C C:\BUPT-SipPhone"
                r" && if not exist C:\BUPT-SipPhone\BUPT-SipPhone-win64\BUPT-SipPhone.exe exit /b 42",
            )
        finally:
            server.shutdown()
            server.server_close()

    print("[5/6] 正在配置 Windows 计划任务 (BUPT_P2P_Demo) 与防火墙入站放行规则...")
    exec_win(
        vm,
        r"schtasks /Create /F /TN BUPT_P2P_Demo /XML C:\BUPT-SipPhone\task.xml"
        r" && del /F /Q C:\BUPT-SipPhone\task.xml 2>nul",
    )
    exe_path = r"C:\BUPT-SipPhone\BUPT-SipPhone-win64\BUPT-SipPhone.exe"
    exec_win(
        vm,
        'netsh advfirewall firewall delete rule name="BUPT-SipPhone TCP" >nul 2>&1'
        ' & netsh advfirewall firewall delete rule name="BUPT-SipPhone UDP" >nul 2>&1'
        f' & netsh advfirewall firewall add rule name="BUPT-SipPhone TCP" dir=in action=allow program="{exe_path}" protocol=TCP profile=any enable=yes >nul'
        f' && netsh advfirewall firewall add rule name="BUPT-SipPhone UDP" dir=in action=allow program="{exe_path}" protocol=UDP profile=any enable=yes >nul',
    )

    win_ip = "10.211.55.3"
    ip_out = exec_win(vm, "ipconfig | findstr 10.211.55.", check=False)
    for m in re.finditer(r"(10\.211\.55\.(\d+))", ip_out):
        oct4 = int(m.group(2))
        if m.group(1) != host_ip and 2 < oct4 < 255:
            win_ip = m.group(1)
            break

    if not args.no_verify:
        print("[6/6] 正在验证计划任务自动拉起 Windows 端 BUPT-SipPhone (3004:5068)...")
        exec_win(vm, "schtasks /Run /TN BUPT_P2P_Demo")
        ready = False
        for _ in range(18):
            time.sleep(1.0)
            ns = exec_win(vm, "netstat -ano -p UDP | findstr 5068", check=False)
            if ":5068" in ns:
                print(f"      Windows 端已就绪：{ns.splitlines()[0].strip()}")
                ready = True
                break
        if not ready:
            print("警告：计划任务已触发，但 18 秒内未检测到 UDP 5068 监听，请查看虚拟机 C:\\BUPT-SipPhone\\launch.log。", file=sys.stderr)
            return 1
    else:
        print("[6/6] 已按 --no-verify 跳过联调拉起验证。")

    print("\n================ 初始化完成 ================")
    print(f"  Parallels 虚拟机 ：{vm}（用户 {win_user}）")
    print(f"  Mac 宿主机 P2P   ：sip:3001@{host_ip}:5062")
    print(f"  Windows 端 P2P   ：sip:3004@{win_ip}:5068")
    print("  后续演示只需双击 demo/start_classroom_demo.command，")
    print("  在 Mac 窗口右上角选择「P2P 直连 (Mac ↔ Win)」即可自动弹出并联动双端。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"初始化失败：{exc}", file=sys.stderr)
        sys.exit(1)
PY
