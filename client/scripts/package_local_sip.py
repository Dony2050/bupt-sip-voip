"""Freeze the existing Python SIP server for the portable clients, at build time."""
import argparse
import importlib.metadata
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile

ROOT = Path(__file__).resolve().parents[2]
NAME = "BUPT-LocalSIP"


def bundle(destination, notices):
    src = ROOT / "server/sip_server/local_service.py"
    with tempfile.TemporaryDirectory(prefix="bupt-local-") as scratch:
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile",
                        "--noupx", "--name", NAME, "--log-level", "WARN", str(src)],
                       cwd=scratch, check=True)
        name = NAME + (".exe" if sys.platform == "win32" else "")
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(scratch) / "dist" / name, destination / name)
    notices.mkdir(parents=True, exist_ok=True)
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python.is_file():
        python = Path(sys.base_prefix) / "LICENSE.txt"
    shutil.copyfile(python, notices / "Python-LICENSE.txt")
    freezer = importlib.metadata.distribution("pyinstaller")
    copying = next(p for p in freezer.files if p.name == "COPYING.txt")
    shutil.copyfile(freezer.locate_file(copying), notices / "PyInstaller-COPYING.txt")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    cli.add_argument("notices", type=Path)
    args = cli.parse_args()
    bundle(args.destination, args.notices)
