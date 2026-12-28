#!/usr/bin/env python3
"""Package the committed course source and the two verified desktop distributions."""
from __future__ import annotations

import argparse
import json
from copy import copy
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED, BadZipFile

from verify_delivery import (ROOT, MAC_ZIP, WIN_ZIP, STAMPS, check, check_fingerprints,
                             file_hash, load, sha, verify)

PREFIX = "BUPT-SipPhone/"
SOURCE = "BUPT-SipPhone-源代码.zip"
SUBMISSION = "BUPT-SipPhone-课程交付.zip"
OMIT = ("demo/profiles", "course_materials", "captures/legacy-tap")
START = """北京邮电大学《计算机网络实验》  音视频 SIP 通信系统
李宇星 2026110864    林艺翔 2026110865    指导教师 张海旸

先完整解压本目录。课程报告在 report，现场汇报在 presentation。
投影或电脑缺少中文字体时优先用 PDF。答辩讲解与出处见 PPTX 备注。

Windows x64
  双击 release-windows/BUPT-SipPhone-win64/BUPT-SipPhone.exe。
  只需两台终端直连时可直接使用程序，保留旁边的 DLL 和插件。
  单机分机演示还需要 Python 3.9 或以上。先运行 demo/win_start_server.bat，
  再运行 demo/win_start_3001.bat 和 demo/win_start_3002.bat。
  结束时关闭客户端，在服务器窗口按 Ctrl+C。

Apple Silicon
  在 release-macos 内用访达解压其中的 ZIP，保留框架符号链接。
  在本目录的终端执行 ./demo/start_dual_demo.command --virtual --no-turn
  结束时执行 ./demo/stop_demo.command。程序为临时签名，未获 Apple 公证。

演示与证据
  建议提前用 Python 3.9+ 跑一次七项自检。Windows 双击 demo/preflight.bat，
  Mac 解压 app 后运行 ./demo/preflight.command。两者都只在本机使用测试音和虚拟图像。
  完整操作见 README.md 与 docs/验收与验证.md。
  真人通话须选真实设备并按系统提示授权。校内服务器与分机以当期安排为准。
  浏览器打开 docs/抓包复核.html，原始文件在 captures。请保留相对位置。
  测试账号为公开教学凭据，服务只用于受控实验网。不要录入真实会话隐私。

离线复核（Python 3.9+）
  python scripts/verify_delivery.py --binaries
  安装 TShark 后可追加 --recheck。具体环境与命令见 docs/交付与复现.md。
"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).strip()


def allowed(name):
    if not name.startswith(PREFIX) or "\\" in name or ":" in name:
        return False
    rel = name[len(PREFIX):].rstrip("/")
    return (not rel.startswith("/") and ".." not in PurePosixPath(rel).parts
            and not any(rel == part or rel.startswith(part + "/") for part in OMIT))


def check_source_export(revision, exported):
    """Compare every exported file to the clean checkout, including new sources and documents."""
    names = git("ls-tree", "-r", "-z", "--name-only", revision).decode().rstrip("\0").split("\0")
    expected = {name for name in names if allowed(PREFIX + name)}
    actual = {p.relative_to(exported).as_posix() for p in exported.rglob("*") if p.is_file()}
    check(expected == actual, f"Source export inventory mismatch: {sorted(expected ^ actual)}")
    fingerprints = {}
    for name in expected:
        blob = (ROOT / name).read_bytes()
        fingerprints[name] = sha(blob if b"\0" in blob else blob.replace(b"\r\n", b"\n"))
    check_fingerprints(exported.resolve(), fingerprints)


def add_entry(target, hashes, entry, contents):
    name = entry.filename
    check(allowed(name) and name not in hashes and not stat.S_ISLNK(entry.external_attr >> 16),
          f"Unexpected archive entry: {name}")
    target.writestr(entry, contents)
    hashes[name] = sha(contents)


def assemble(source, destination, root=ROOT):
    hashes = {}
    with ZipFile(source) as src, ZipFile(root / WIN_ZIP) as win, \
            ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=6) as out:
        out.comment = src.comment
        stamp = src.infolist()[0].date_time
        for obj in src.infolist():
            add_entry(out, hashes, copy(obj), src.read(obj))
        for obj in win.infolist():
            info = copy(obj)
            info.filename = PREFIX + "release-windows/" + obj.filename
            info.date_time = stamp
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            add_entry(out, hashes, info, win.read(obj))
        for rel, contents in ((str(MAC_ZIP.as_posix()), (root / MAC_ZIP).read_bytes()),
                              ("先读.txt", START.replace("\n", "\r\n").encode("utf-8-sig"))):
            info = ZipInfo(PREFIX+rel, stamp)
            info.create_system = 3
            info.compress_type = ZIP_STORED if rel.endswith(".zip") else ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            add_entry(out, hashes, info, contents)
    with ZipFile(destination) as z:
        check(len(hashes) == len(z.namelist()) and set(hashes) == set(z.namelist()), "Duplicate ZIP names")
        for name, wanted in hashes.items():
            check(sha(z.read(name)) == wanted, f"Archive round-trip mismatch: {name}")
    return len(hashes)


def prepare_manifest(destination):
    """Prepare a separate candidate for review after all three platforms ran."""
    check(not destination.exists(), "Use a new candidate file")
    captures = load(ROOT / "captures/analysis_summary.json")
    build_keys = ("commit", "runId", "binarySha256")
    revision = captures["commit"]
    # Computing a new checksum list can never turn an old communication test
    # into evidence for a changed application or changed recording script.
    check(len(revision) == 40 and revision.isalnum() and
          git("rev-parse", "--verify", revision+"^{commit}").decode() == revision, "Missing capture revision")
    # The export-only workflow consumes an already-built artifact. It is
    # fingerprinted with the materials, and cannot affect the application.
    diff = git("diff", "--name-only", "-z", revision, "--", "client", "server", ".github/workflows",
               ":(exclude).github/workflows/verify-delivery.yml",
               "scripts/run_e2e_capture.py", "scripts/run_network_lab.py", "scripts/analyze_pcaps.py",
               "scripts/lab_packets.py", "scripts/build_macos_portable.sh", "scripts/package_macos.py")
    check(not diff, "Rebuild and re-run tests before changing the evidence snapshot")
    manifest = {"linux": {k: captures[k] for k in build_keys}}
    for key, name in (("macos", MAC_ZIP), ("windows", WIN_ZIP)):
        report = load(ROOT / name.parent / "e2e_run_report.json")
        check(report["commit"] == revision, "All three builds must use the same application sources")
        entry = manifest[key] = {k: report[k] for k in build_keys if report[k]}
        entry["zipSha256"] = file_hash(ROOT / name)
    with ZipFile(ROOT / WIN_ZIP) as archive:
        manifest["windows"]["files"] = {
            name.partition("/")[2]: sha(archive.read(name)) for name in sorted(archive.namelist())
        }

    files = manifest["files"] = {}
    # The large evidence files are independently hashed via the capture
    # manifests. The review HTML is also regenerated byte-for-byte in memory.
    skip = {STAMPS, "docs/抓包复核.html", "docs/抓包索引.md"}
    for name in sorted(git("ls-files", "-z").decode().rstrip("\0").split("\0")):
        if name in skip or not allowed(PREFIX+name) or name.endswith((".pcapng", ".wav")):
            continue
        blob = (ROOT / name).read_bytes()
        files[name] = sha(blob if b"\0" in blob else blob.replace(b"\r\n", b"\n"))
    verify(require_zip=True, recheck=True, candidate=manifest)
    with destination.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(manifest, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(f"Review {destination} against {STAMPS} before installing a new snapshot.")


def package(output, just_source=False):
    output = output.absolute()
    check(not output.exists(), f"Choose a new output directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    revision = git("rev-parse", "HEAD").decode()
    # Ignore private local histories. They are also excluded by .gitattributes,
    # and allowed() checks actual archive names independently.
    diff = git("diff", "--name-only", "-z", "HEAD", "--", ".", *[f":(exclude){p}" for p in OMIT])
    check(not diff, "Uncommitted changes to delivery files. Review and commit the intended files first.")
    verify(require_zip=not just_source, current=just_source)
    with TemporaryDirectory(prefix=".bupt-pack-", dir=output.parent) as tmp:
        scratch = Path(tmp)
        bundle = scratch / "bundle"
        bundle.mkdir()
        source = bundle / SOURCE
        git("archive", "--format=zip", "--prefix="+PREFIX, "--output="+str(source), revision)
        with ZipFile(source) as z:
            check(z.comment.decode() == revision and z.testzip() is None, "Source archive provenance mismatch")
            for obj in z.infolist():
                check(allowed(obj.filename) and not stat.S_ISLNK(obj.external_attr >> 16),
                      f"Source export includes a local or invalid path: {obj.filename}")
        if not just_source:
            full = bundle / SUBMISSION
            print(f"Checked {assemble(source, full)} ZIP entries")
            # Recheck the extracted tree rather than running tests against the developer's working tree.
            with ZipFile(full) as z:
                z.extractall(scratch / "复验 副本")
        else:
            with ZipFile(source) as z:
                z.extractall(scratch / "复验 副本")
        exported = scratch / "复验 副本" / PREFIX
        if just_source:
            check_source_export(revision, exported)
        subprocess.run([sys.executable, "-B", "scripts/verify_delivery.py",
                        "--current" if just_source else "--binaries"], cwd=exported, check=True)
        checksums = "".join(f"{file_hash(f)}  {f.name}\n" for f in sorted(bundle.glob("*.zip")))
        (bundle / "SHA256SUMS.txt").write_bytes(checksums.encode("utf-8"))
        (bundle / "SOURCE_REVISION.txt").write_bytes((revision + "\n").encode("ascii"))
        check(not output.exists(), "Output destination changed during export")
        bundle.rename(output)
    print(f"Source revision {revision}\n{checksums}{output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "交付", help="New directory only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source-only", action="store_true", help="Export and verify current HEAD without desktop binaries")
    mode.add_argument("--prepare-manifest", type=Path, help="Check the three runs and write a new candidate JSON only")
    opts = parser.parse_args()
    try:
        if opts.prepare_manifest:
            prepare_manifest(opts.prepare_manifest)
        else:
            package(opts.output_dir, opts.source_only)
    except (OSError, ValueError, KeyError, RuntimeError, BadZipFile, subprocess.CalledProcessError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        sys.exit(1)
