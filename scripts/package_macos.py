#!/usr/bin/env python3
"""Assemble an arm64 application from an isolated SDK, then audit and sign it."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "BUPT-SipPhone"
MINIMUM = "13.0"
RPATH = "@executable_path/../Frameworks"
PLUGINS = ["platforms/libqcocoa.dylib", "platforms/libqoffscreen.dylib",
           "styles/libqmacstyle.dylib", "imageformats/libqjpeg.dylib"]


def output(*command):
    return subprocess.check_output(command, text=True).strip()


def version(value):
    return tuple(int(x) for x in value.split(".")[:2])


def application_version(executable):
    # Use the built client's version. The first VERSION in CMakeLists.txt
    # belongs to cmake_minimum_required, not to the application.
    result = output(executable, "--self-test", "--version")
    match = re.fullmatch(re.escape(NAME) + r" (\d+\.\d+\.\d+)", result)
    if not match:
        raise ValueError(f"Unexpected application version: {result!r}")
    return match[1]


def load_paths(binary):
    loads = output("otool", "-arch", "arm64", "-l", binary)
    return re.findall(r"^\s*path (.+?) \(offset ", loads, re.MULTILINE)


def dependencies(binary):
    return [line.strip().split(" (compatibility version")[0] for line in
            output("otool", "-arch", "arm64", "-L", binary).splitlines()[1:] if line.strip()]


def copy_binary(src, dest, executable=False):
    dest.parent.mkdir(exist_ok=True, parents=True)
    archs = output("lipo", "-archs", src).split()
    if "arm64" not in archs:
        raise ValueError(f"No arm64 slice in {src}")
    if len(archs) > 1:
        subprocess.run(["lipo", src, "-thin", "arm64", "-output", dest], check=True)
    else:
        shutil.copyfile(src, dest)
    dest.chmod(0o755)
    flags = []
    for path in load_paths(dest):
        flags += ["-delete_rpath", path]
    if executable:
        flags += ["-add_rpath", RPATH]
    if flags:
        subprocess.run(["install_name_tool", *flags, dest], check=True)


def copy_qt(qt, contents, executable):
    queue = [executable]
    for plugin in PLUGINS:
        dest = contents / "PlugIns" / plugin
        copy_binary(qt / "plugins" / plugin, dest)
        queue.append(dest)
    for binary in queue:
        for dep in dependencies(binary):
            if dep.startswith(("/System/Library/", "/usr/lib/")):
                continue
            match = re.fullmatch(r"@rpath/(Qt\w+)\.framework/Versions/A/\1", dep)
            if not match:
                raise ValueError(f"Unexpected dynamic dependency {dep} in {binary}")
            name = match[1]
            bundle = contents / "Frameworks" / (name + ".framework")
            if bundle.exists():
                continue
            target = bundle / "Versions/A"
            source = qt / "lib" / bundle.name / "Versions/A"
            copy_binary(source / name, target / name)
            shutil.copytree(source / "Resources", target / "Resources", copy_function=shutil.copyfile,
                            ignore=shutil.ignore_patterns("*.prl"))
            (bundle / "Versions/Current").symlink_to("A")
            (bundle / name).symlink_to("Versions/Current/" + name)
            (bundle / "Resources").symlink_to("Versions/Current/Resources")
            queue.append(target / name)
    return queue


def audit(app):
    contents = app / "Contents"
    executable = contents / "MacOS" / NAME
    files = [executable, contents / "Helpers/BUPT-LocalSIP", *(contents / "Frameworks").glob("*.framework/Versions/A/Qt*"),
             *(contents / "PlugIns").glob("*/*.dylib")]
    for plugin in PLUGINS:
        if not (contents / "PlugIns" / plugin).is_file():
            raise ValueError(f"Missing Qt plugin {plugin}")
    report = {}
    for file in files:
        archs = output("lipo", "-archs", file)
        minimum = re.search(r"\bminos ([0-9.]+)", output("otool", "-l", file))
        if archs != "arm64" or not minimum or version(minimum[1]) > version(MINIMUM):
            raise ValueError(f"Incompatible Mach-O {file} ({archs}, {minimum})")
        if load_paths(file) != ([RPATH] if file == executable else []):
            raise ValueError(f"Unexpected loader paths in {file}")
        for dep in dependencies(file):
            if dep.startswith(("/System/Library/", "/usr/lib/")):
                continue
            if not dep.startswith("@rpath/Qt") or not (contents / "Frameworks" / dep[7:]).is_file():
                raise ValueError(f"Unresolved dependency {dep} in {file}")
        report[str(file.relative_to(contents))] = dict(arch=archs, minos=minimum[1],
            sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    subprocess.run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", app], check=True)
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    if info["CFBundleShortVersionString"] != info["CFBundleVersion"] or \
            info["CFBundleVersion"] != application_version(executable):
        raise ValueError("Bundle version differs from the packaged application")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "DYLD_PRINT_LIBRARIES": "1", "LANG": "en_US.UTF-8"}
        check = subprocess.run([executable, "--self-test", "--null-audio", "--local-ip", "127.0.0.1"],
                               check=True, timeout=40, cwd=tmp, env=env, text=True, capture_output=True)
        for signature in ["Self-Test completed cleanly", "VIDEO: H264/", "VIDEO: VP8/", "AUDIO: opus/",
                          "AUDIO: PCMU/", "AUDIO: PCMA/", "QtSink Renderer", "BUPT Studio Cam"]:
            if signature not in check.stdout:
                raise ValueError(f"Missing {signature}")
        for line in check.stderr.splitlines():
            if "/opt/homebrew/" in line or "/usr/local/" in line:
                raise ValueError(f"Host dependency: {line}")
    return report


def build(base, qt, dest):
    app = dest / (NAME + ".app")
    if app.exists():
        raise FileExistsError(f"Please use a new destination: {dest}")
    contents = app / "Contents"
    resources = contents / "Resources"
    resources.mkdir(parents=True)
    version_text = application_version(base / "client-build" / NAME)
    info = dict(CFBundleDevelopmentRegion="zh_CN", CFBundleDisplayName=NAME, CFBundleExecutable=NAME,
                CFBundleIdentifier="cn.edu.bupt.sipphone", CFBundleInfoDictionaryVersion="6.0",
                CFBundleName=NAME, CFBundlePackageType="APPL", CFBundleShortVersionString=version_text,
                CFBundleVersion=version_text, LSMinimumSystemVersion=MINIMUM, NSHighResolutionCapable=True,
                NSCameraUsageDescription="用于本地预览和你选择发送的视频通话。",
                NSLocalNetworkUsageDescription="用于局域网 SIP 通信、直连以及 STUN、ICE 和 TURN 测试。",
                NSMicrophoneUsageDescription="用于语音通话和你主动开启的通话录音。")
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    (resources / "qt.conf").write_text("[Paths]\nPlugins = PlugIns\n")
    notices = resources / "Notices"
    shutil.copytree(ROOT / "client/notices", notices, copy_function=shutil.copyfile)
    for rel in ("opus/COPYING", "openh264/LICENSE", "libvpx/LICENSE", "libvpx/PATENTS"):
        shutil.copyfile(base / rel, notices / (rel.replace("/", "-") + ".txt"))
    if (ROOT / ".git").exists():
        rev = output("git", "-C", ROOT, "rev-parse", "HEAD")
        if output("git", "-C", ROOT, "status", "--porcelain", "--", "client", "scripts/package_macos.py",
                  "scripts/build_macos_portable.sh", "server/sip_server"):
            rev += " (modified build inputs)"
        (resources / "SOURCE_COMMIT.txt").write_text(rev + "\n")
    executable = contents / "MacOS" / NAME
    copy_binary(base / "client-build" / NAME, executable, executable=True)
    subprocess.run([sys.executable, ROOT / "client/scripts/package_local_sip.py",
                    contents / "Helpers", notices], check=True)
    binaries = copy_qt(qt, contents, executable)
    binaries.append(contents / "Helpers/BUPT-LocalSIP")
    subprocess.run(["xattr", "-cr", app], check=True)
    for binary in binaries[1:]:
        target = binary.parents[2] if binary.parent.name == "A" else binary
        subprocess.run(["codesign", "--force", "--sign", "-", target], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", app], check=True)
    manifest = audit(app)
    (dest / "mach-o.json").write_text(json.dumps(manifest, indent=2) + "\n")
    archive = dest / (NAME + "-macos-arm64.zip")
    subprocess.run(["ditto", "-c", "-k", "--keepParent", "--norsrc", app, archive], check=True)
    with tempfile.TemporaryDirectory(prefix="BUPT 解压验证 ") as tmp:
        subprocess.run(["ditto", "-x", "-k", archive, tmp], check=True)
        if audit(Path(tmp) / app.name) != manifest:
            raise ValueError("Archive extraction changed the bundle")
    print(f"Verified {len(manifest)} Mach-O files, SHA-256 {hashlib.sha256(archive.read_bytes()).hexdigest()}")
    print(archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--qt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.base.resolve(), args.qt.resolve(), args.output.resolve())
