#!/usr/bin/env python3
"""Run the delivered app on loopback with isolated profiles, two tones and synthetic video."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from verify_delivery import (BASIC, STAMPS, WINDOWS_DIR, check, check_observations, check_recordings,
                             check_windows, file_hash, load)

TASKS = {
    "register": "在临时呼叫中心注册、注销并重新注册",
    "direct": "双端直连、视频解码、消息和反向回拨",
    "proxy": "分机互拨、按键、静音、录音、保持与视频停发",
    "ivr": "拨打 12345，检查 PCMA 音频与保持恢复",
    "lifecycle": "第三方忙线、拒接重拨、切换账号和录音中退出",
    "tcp": "SIP over TCP、文字消息与语音分机",
    "upgrade": "从语音升级视频，检查主动发送和暂停状态",
}
SCOPE = "使用回环网络、测试音和虚拟图像。实体设备、跨机互通、校内平台及 NAT 需另测。"


def installed():
    # A standalone desktop build may postdate the frozen course experiment.
    # Keep the same binary checks, using its own release manifest when present.
    desktop = ROOT / "docs/桌面发行校验.json"
    stamps = load(desktop if desktop.is_file() else ROOT / STAMPS)
    if sys.platform == "win32":
        spec = stamps["windows"]
        binary = ROOT / "release-windows" / WINDOWS_DIR / "BUPT-SipPhone.exe"
        check(binary.is_file(), "请完整解压 Windows 程序目录，保留 DLL 和 Qt 插件")
        check_windows(ROOT, spec, False)
        qt = "windows"
    elif sys.platform == "darwin":
        spec = stamps["macos"]
        app = ROOT / "release-macos/BUPT-SipPhone.app"
        binary = app / "Contents/MacOS/BUPT-SipPhone"
        check(binary.is_file(), "请先在 release-macos 中用访达解压内层 ZIP，保留 .app 的目录结构")
        marker = app / "Contents/Resources/SOURCE_COMMIT.txt"
        check(marker.read_text(encoding="ascii").strip() == spec["commit"], "Mac 程序源码版本不匹配")
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True)
        qt = "offscreen"
    else:
        raise ValueError("此入口用于 macOS 或 Windows 课程包。开发构建请使用 scripts/run_e2e_capture.py")
    check(file_hash(binary) == spec["binarySha256"], "程序摘要不匹配，请核对本批发行文件")
    return binary, spec, qt


def run(binary, qt, folder):
    output = folder / "run"
    command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/run_e2e_capture.py"),
               "--binary", str(binary), "--no-capture", "--isolated-path", "--qt-platform", qt,
               "--scenarios", ",".join(BASIC), "--output-dir", str(output)]
    # Keep diagnostic details local. Never launch a second run on top of a failed one.
    with (folder / "run.log").open("x", encoding="utf-8") as log:
        with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUTF8="1")) as proc:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                if line.startswith("=== "):
                    name = line.split()[1]
                    if name in BASIC:
                        print(f"  [{BASIC.index(name)+1}/{len(BASIC)}] {TASKS[name]}", flush=True)
            check(proc.wait() == 0, "通信测试未完成，请查看本轮 run.log 末尾和最后一项操作")
    return output


def summary(folder, spec, qt):
    path = folder / "e2e_run_report.json"
    log = load(path)
    check(log["binarySha256"] == spec["binarySha256"], "实际运行的程序与自检前不一致")
    # The runner's commit describes its checkout, which may be empty in a ZIP.
    # The application revision comes from the verified executable and its marker.
    check_observations(log, path, platform.system(), qt, BASIC)
    check_recordings(folder, log)
    lines = [f"七项通信自检通过    {log['system']} {log['platform']}    {log['startedUtc']}",
             f"应用提交    {spec['commit']}", f"程序 SHA-256    {log['binarySha256']}"]
    for name, title in (("direct", "直连"), ("proxy", "代理")):
        events = log["scenarios"][name]["events"]
        first = [next(e for e in events if e["event"] == "media" and e["user"] == user)
                 for user in ("3001", "3002")]
        frames = " / ".join(str(e["remoteFrames"]) for e in first)
        lines.append(f"{title}    {first[0]['audioCodec']} + {first[0]['videoCodec']}    "
                     f"3001 / 3002 首次采样已解码 {frames} 帧")
    tones = {e["event"]: e["amplitudes"] for e in log["scenarios"]["proxy"]["events"] if "amplitudes" in e}
    for freq in ("440", "660"):
        lines.append(f"接收端 {freq} Hz 幅度    静音前 {tones['recording'][freq]:.2f}    "
                     f"3001 静音后 {tones['muted_at_receiver'][freq]:.2f}")
    return "\n".join(lines + ["三段 WAV 已复算。未采集网络报文。", SCOPE]) + "\n"


def main():
    parser = argparse.ArgumentParser(description="在本机检查课程发行程序并自动完成七项通信实验")
    parser.add_argument("--output-dir", type=Path, help="尚不存在的短路径，默认另建临时目录")
    args = parser.parse_args()
    print(SCOPE, flush=True)
    binary, spec, qt = installed()
    if args.output_dir:
        folder = args.output_dir.resolve()
        folder.mkdir(parents=True, exist_ok=False)
    else:
        folder = Path(tempfile.mkdtemp(prefix="bupt-check-"))
    print(f"程序核对通过。请等待窗口自行关闭。本轮文件保存在 {folder}", flush=True)
    check(len(str(folder / "run/call_recording_3001_3002.wav").encode("utf-8")) < 260,
          "输出目录过长，请用 --output-dir 指定较短的新目录")
    result = summary(run(binary, qt, folder), spec, qt)
    with (folder / "本次自检.txt").open("x", encoding="utf-8-sig") as out:
        out.write(result)
    print("\n" + result + f"结果、日志与测试音录音    {folder}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("自检已中止。没有生成通过结论。")
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"自检未通过    {error}")
