#!/usr/bin/env python3
"""Build one wheel for each platform in natives.json, each carrying its runtime library.

Usage (from python/): python scripts/build_wheels.py [--platform darwin-arm64 ...]

Needs ../natives (scripts/fetch-natives.py) and the `build` and `wheel` packages.
Wheels are written to python/dist/.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent

#: The platform tag of each wheel: macOS 13 and glibc 2.28 are what the libraries need.
TAGS = {
    "darwin-arm64": "macosx_13_0_arm64",
    "linux-x64": "manylinux_2_28_x86_64",
    "linux-arm64": "manylinux_2_28_aarch64",
    "win32-x64": "win_amd64",
}


def run(*cmd: str, cwd: Path = HERE) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", action="append", choices=sorted(TAGS))
    args = ap.parse_args()
    spec = json.loads((ROOT / "natives.json").read_text())
    platforms = args.platform or list(spec["platforms"])

    for name in ("LICENSE", "NOTICE", "LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt"):
        shutil.copy2(ROOT / name, HERE / name)
    lib_dir = HERE / "src" / "cav_runtime" / "_lib"
    dist = HERE / "dist"
    tmp = dist / "tmp"
    dist.mkdir(exist_ok=True)

    for platform in platforms:
        info = spec["platforms"][platform]
        src = ROOT / "natives" / platform / info["lib"]
        if not src.exists():
            print(f"missing {src}: run scripts/fetch-natives.py", file=sys.stderr)
            return 1
        if lib_dir.exists():
            shutil.rmtree(lib_dir)
        lib_dir.mkdir(parents=True)
        shutil.copy2(src, lib_dir / info["lib"])
        if tmp.exists():
            shutil.rmtree(tmp)
        run(sys.executable, "-m", "build", "--wheel", "--outdir", str(tmp))
        (wheel,) = tmp.glob("*.whl")
        run(
            sys.executable, "-m", "wheel", "tags", "--remove",
            "--python-tag", "py3", "--abi-tag", "none", "--platform-tag", TAGS[platform],
            str(wheel),
        )
        for built in tmp.glob("*.whl"):
            shutil.move(str(built), dist / built.name)
            print(f"{platform}: dist/{built.name} ({(dist / built.name).stat().st_size // (1 << 20)} MB)")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(lib_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
