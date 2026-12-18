"""Stage a pinned MicroManager wheel on a private host with preinstalled dependencies."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError("Invalid release pin, package or installation state")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(site, wheel, pin):
    require(re.fullmatch("[0-9a-f]{64}", pin) and sha(wheel) == pin)
    require(site.resolve(strict=True) == site and site.is_dir())
    with zipfile.ZipFile(wheel) as archive:
        manifest = {
            n
            for n in archive.namelist()
            if n.startswith("micromanager_pptx/") and not n.endswith("/")
        }
        require(
            "micromanager_pptx/__init__.py" in manifest
            and len(archive.namelist()) == len(set(archive.namelist()))
        )
        found = set()
        for f in site.rglob("*"):
            require(
                f.resolve(strict=True) == f
                and not f.is_symlink()
                and not getattr(f, "is_junction", lambda: False)()
            )
            name = f.relative_to(site).as_posix()
            if f.is_dir():
                continue
            require(f.is_file() and f.stat().st_nlink == 1)
            require(name in manifest and f.read_bytes() == archive.read(name))
            found.add(name)
        require(manifest == found)
    return site


def stage(base, wheel, pin):
    require(re.fullmatch("[0-9a-f]{64}", pin) and sha(wheel) == pin)
    dest = base / pin
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=base) as folder:
            tmp = Path(folder) / "site"
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--offline",
                    "--no-deps",
                    "--no-cache",
                    "--link-mode",
                    "copy",
                    "--python",
                    sys.executable,
                    "--target",
                    str(tmp),
                    str(wheel),
                ],
                check=True,
                timeout=90,
            )
            package = Path(folder) / "runtime"
            package.mkdir()
            (tmp / "micromanager_pptx").rename(package / "micromanager_pptx")
            verify(package, wheel, pin)
            package.rename(dest)
    return verify(dest, wheel, pin)


def active(base, wheel, pin):
    pointer = base / "current.json"
    require(pointer.resolve(strict=True) == pointer and pointer.stat().st_size < 512)
    require(json.loads(pointer.read_bytes())["current"] == pin)
    return verify(base / pin, wheel, pin)


def switch(base, wheel, pin, rollback=False):
    """One administrator at a time. Switch future launches after a clean import."""
    require(base == base.resolve(strict=True) and base.is_dir())
    pointer = base / "current.json"
    previous = None
    if os.path.lexists(pointer):
        require(
            pointer.resolve(strict=True) == pointer and pointer.stat().st_size < 512
        )
        state = json.loads(pointer.read_bytes())
        previous = state["current"]
        if rollback:
            require(state["previous"] == pin)
    else:
        require(not rollback)
    site = verify(base / pin, wheel, pin) if rollback else stage(base, wheel, pin)
    code = """import sys, pathlib
sys.path.insert(0,sys.argv[1])
import micromanager_pptx as mm
from micromanager_pptx import governed_delivery
import openpyxl,cryptography,defusedxml
if not pathlib.Path(mm.__file__).is_relative_to(sys.argv[1]):
    raise RuntimeError("Unpinned import")
if (pathlib.Path(sys.argv[1])/'micromanager_pptx/workbook_gate.py').is_file():
    from micromanager_pptx import workbook_gate,book_worker
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(site)], timeout=35, check=True
    )
    verify(site, wheel, pin)
    if previous != pin:
        with tempfile.NamedTemporaryFile(dir=base, delete=False) as f:
            tmp = Path(f.name)
            f.write(json.dumps({"current": pin, "previous": previous}).encode())
            f.flush()
            os.fsync(f.fileno())
        try:
            os.replace(tmp, pointer)
        finally:
            tmp.unlink(missing_ok=True)
    return active(base, wheel, pin)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("stage", "activate", "verify", "rollback"))
    cli.add_argument("base", type=Path)
    cli.add_argument("wheel", type=Path)
    cli.add_argument("pin")
    args = cli.parse_args()
    base = args.base.resolve(strict=True)
    wheel = args.wheel.resolve(strict=True)
    if args.command == "verify":
        site = active(base, wheel, args.pin)
    elif args.command == "stage":
        site = stage(base, wheel, args.pin)
    else:
        site = switch(base, wheel, args.pin, args.command == "rollback")
    print(site)


if __name__ == "__main__":
    main()
