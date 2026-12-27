#!/usr/bin/env python3
"""Download the runtime's libraries named in natives.json (the runtime-<version>
release of this repository), check them, and lay them out as
natives/<platform>/<lib> plus natives/include/cavs_mesh.h.

Usage: python3 scripts/fetch-natives.py [--from DIR] [--platform NAME ...]

--from takes the archives from a folder instead of downloading them; their SHA-256
is checked all the same. --platform fetches only those platforms (all by default).
"""
import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="source", type=Path)
    ap.add_argument("--platform", action="append")
    args = ap.parse_args()

    spec = json.loads((ROOT / "natives.json").read_text())
    platforms = args.platform or list(spec["platforms"])
    out = ROOT / "natives"
    if out.exists():
        shutil.rmtree(out)
    (out / "include").mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for platform in platforms:
            info = spec["platforms"][platform]
            archive = (args.source / info["archive"]) if args.source else tmp / info["archive"]
            if not args.source:
                print(f"downloading {info['archive']}")
                with urllib.request.urlopen(spec["release"] + info["archive"]) as r, archive.open("wb") as f:
                    shutil.copyfileobj(r, f)
            got = sha256(archive)
            if got != info["sha256"]:
                print(f"{info['archive']}: checksum {got}, natives.json pins {info['sha256']}", file=sys.stderr)
                return 1
            x = tmp / platform
            if archive.suffix == ".zip":
                with zipfile.ZipFile(archive) as z:
                    z.extractall(x)
            else:
                with tarfile.open(archive) as t:
                    t.extractall(x, filter="data")
            built = (x / "BUILT_FROM").read_text().strip()
            if built != spec["built_from"]:
                print(f"{info['archive']} built from {built}, natives.json says {spec['built_from']}", file=sys.stderr)
                return 1
            (out / platform).mkdir()
            shutil.copy2(x / info["lib"], out / platform / info["lib"])
            shutil.copy2(x / "cavs_mesh.h", out / "include" / "cavs_mesh.h")
            shutil.copy2(x / "LICENSE-BINARIES.md", out / "LICENSE-BINARIES.upstream.md")
            print(f"{platform}: {info['lib']} ({(x / info['lib']).stat().st_size // (1 << 20)} MB)")
        (out / "BUILT_FROM").write_text(spec["built_from"] + "\n")
    print(f"runtime {spec['runtime']} ({spec['built_from'][:7]}) in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
