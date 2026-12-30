#!/usr/bin/env python3
"""Wrap a tested Windows deployment with a single root directory and stable ZIP metadata."""
import argparse
import json
import shutil
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from verify_delivery import (BASIC, ROOT, WIN_ZIP, WINDOWS_DIR, check, check_run, check_windows_files,
                             file_hash, load)


def package(folder, report, output):
    check(folder.is_dir() and not output.exists(), "Use a deployed Windows directory and a new ZIP path")
    build = load(report)
    check(re.fullmatch("[a-f0-9]{40}", build["commit"]) and build["platform"] == "AMD64",
          "Expected a Windows x64 build at a known revision")
    check_run(report, build, "Windows", "windows", BASIC)
    files = {}
    for p in sorted(folder.rglob("*"), key=lambda item: item.as_posix()):
        check(not p.is_symlink(), f"Unexpected link: {p}")
        if p.is_dir() or p.name == ".DS_Store":
            continue
        rel = p.relative_to(folder).as_posix()
        check(rel in ("BUPT-SipPhone.exe", "helpers/BUPT-LocalSIP.exe", "README_Windows.txt", "SOURCE_COMMIT.txt")
              or (rel.startswith("Notices/") and rel.endswith(".txt")) or rel.lower().endswith(".dll"),
              f"Unexpected file in application folder: {rel}")
        files[rel] = file_hash(p)
    required = {"BUPT-SipPhone.exe", "helpers/BUPT-LocalSIP.exe", "Qt6Core.dll", "Qt6Network.dll", "Qt6Gui.dll", "Qt6Widgets.dll",
                "platforms/qwindows.dll", "imageformats/qjpeg.dll", "SDL2.dll", "opus.dll",
                "msvcp140.dll", "vcruntime140.dll", "README_Windows.txt", "SOURCE_COMMIT.txt",
                "Notices/THIRD_PARTY.txt", "Notices/pjproject-COPYING.txt", "Notices/VCPKG_VERSIONS.txt"}
    check(required <= files.keys() and any(n.lower().startswith("openh264") for n in files),
          f"Missing dependency or documentation: {sorted(required - files.keys())} (check OpenH264 too)")
    build["files"] = files
    check_windows_files(files, lambda n: (folder / n).read_bytes(), build)
    output.parent.mkdir(parents=True, exist_ok=True)
    prefix = WINDOWS_DIR + "/"
    with TemporaryDirectory(dir=output.parent) as scratch:
        tmp = Path(scratch) / "windows.zip"
        with ZipFile(tmp, "x") as archive:
            for rel in files:
                entry = ZipInfo(prefix + rel)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, (folder / rel).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(tmp) as archive:
            check(archive.namelist() == [prefix + name for name in files], "ZIP inventory mismatch")
            check_windows_files(files, lambda n: archive.read(prefix + n), build)
        # Publish only after every member has been re-read. Never overwrite a previous package.
        with tmp.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    digest = file_hash(output)
    print(f"Verified {len(files)} files. SHA-256 {digest}  {output}")
    return {"windows": {"commit": build["commit"], "runId": str(build.get("runId", "")),
                        "binarySha256": build["binarySha256"], "zipSha256": digest, "files": files}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input-dir", type=Path, default=ROOT / WIN_ZIP.parent / WINDOWS_DIR)
    cli.add_argument("--report", type=Path, default=ROOT / WIN_ZIP.parent / "e2e_run_report.json")
    cli.add_argument("--output", type=Path, default=ROOT / WIN_ZIP)
    cli.add_argument("--manifest", type=Path, help="Write the verified ZIP catalog for build_windows_single.ps1")
    args = cli.parse_args()
    try:
        check(not args.manifest or not args.manifest.exists(), "Use a new manifest path")
        catalog = package(args.input_dir, args.report, args.output)
        if args.manifest:
            with args.manifest.open("x", encoding="utf-8") as f:
                json.dump(catalog, f, indent=2, ensure_ascii=False)
                f.write("\n")
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        sys.exit(1)
