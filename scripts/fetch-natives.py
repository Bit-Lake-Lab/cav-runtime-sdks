#!/usr/bin/env python3
"""Download the runtime's desktop libraries named in natives.json, check them, and
lay them out as natives/<platform>/<lib> plus natives/include/cavs_mesh.h.

Usage: python3 scripts/fetch-natives.py [--archive PATH]

--archive uses a tarball already on disk instead of downloading it; its SHA-256 is
checked all the same.
"""
import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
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
    ap.add_argument("--archive", type=Path)
    args = ap.parse_args()

    spec = json.loads((ROOT / "natives.json").read_text())
    out = ROOT / "natives"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        archive = args.archive
        if archive is None:
            archive = tmp / "natives.tar.gz"
            print(f"downloading {spec['url']}")
            with urllib.request.urlopen(spec["url"]) as r, archive.open("wb") as f:
                shutil.copyfileobj(r, f)
        got = sha256(archive)
        if got != spec["sha256"]:
            print(f"checksum mismatch: {got} != {spec['sha256']}", file=sys.stderr)
            return 1
        with tarfile.open(archive) as t:
            t.extractall(tmp / "x", filter="data")
        (top,) = [p for p in (tmp / "x").iterdir() if p.is_dir()]
        built = (top / "BUILT_FROM").read_text().strip()
        if built != spec["built_from"]:
            print(f"archive built from {built}, natives.json says {spec['built_from']}", file=sys.stderr)
            return 1
        if out.exists():
            shutil.rmtree(out)
        (out / "include").mkdir(parents=True)
        shutil.copy2(top / "include" / "cavs_mesh.h", out / "include" / "cavs_mesh.h")
        shutil.copy2(top / "LICENSE-BINARIES.md", out / "LICENSE-BINARIES.upstream.md")
        for platform, info in spec["platforms"].items():
            src = top / info["dir"] / info["lib"]
            (out / platform).mkdir()
            shutil.copy2(src, out / platform / info["lib"])
            print(f"{platform}: {info['lib']} ({src.stat().st_size // (1 << 20)} MB)")
        (out / "BUILT_FROM").write_text(built + "\n")
    print(f"runtime {spec['runtime']} ({spec['built_from'][:7]}) in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
