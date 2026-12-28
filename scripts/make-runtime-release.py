#!/usr/bin/env python3
"""Build the assets of a `runtime-<version>` release: the runtime library of each
platform, in its own archive, and the XCFramework the Swift package uses.

The SDKs pin these assets by SHA-256 (natives.json, go/natives.go, Package.swift), so a
`runtime-<version>` release is made once per runtime version and never changed.

    scripts/make-runtime-release.py \\
        --jvm cavs-kmp-natives-<v>-jvm.tar.gz \\    # darwin-arm64, linux-x64, win32-x64
        --ios cavs-kmp-natives-<v>-ios.tar.gz \\    # iOS device and simulator static libraries
        --linux-arm64 libmesh_ffi.so \\              # built at the same commit
        --macos-static libmesh_ffi.a \\              # built at the same commit
        --out dist/runtime

The cavs-kmp archives carry BUILT_FROM, the runtime commit; the two libraries built
here must come from that commit too (the runtime's scripts/build-sdk.sh, with
`cargo zigbuild --target aarch64-unknown-linux-gnu.2.28` and, for macOS,
`cargo rustc --crate-type staticlib --target aarch64-apple-darwin`).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MTIME = 1767225600  # 2026-01-01: fixed, so the archives depend on their files only

MODULE_MAP = """module CavRuntimeFFI {
    header "cavs_mesh.h"
    export *
}
"""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract(archive: Path, into: Path) -> Path:
    with tarfile.open(archive) as t:
        t.extractall(into, filter="data")
    (top,) = [p for p in into.iterdir() if p.is_dir()]
    return top


def tar_gz(out: Path, files: dict[str, Path]) -> None:
    with out.open("wb") as raw:
        import gzip

        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=MTIME) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as t:
                for name, src in files.items():
                    info = tarfile.TarInfo(name)
                    info.size = src.stat().st_size
                    info.mtime = MTIME
                    info.mode = 0o755 if name.endswith((".so", ".dylib")) else 0o644
                    with src.open("rb") as f:
                        t.addfile(info, f)


def zip_files(out: Path, files: dict[str, Path]) -> None:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, src in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with src.open("rb") as f:
                z.writestr(info, f.read())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jvm", type=Path, required=True)
    ap.add_argument("--ios", type=Path, required=True)
    ap.add_argument("--linux-arm64", type=Path, required=True)
    ap.add_argument("--macos-static", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    pin = json.loads((ROOT / "natives.json").read_text())
    version = pin["runtime"]
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        jvm = extract(args.jvm, tmp / "jvm")
        ios = extract(args.ios, tmp / "ios")
        commit = (jvm / "BUILT_FROM").read_text().split()[0]
        if (ios / "BUILT_FROM").read_text().split()[0] != commit:
            sys.exit("the jvm and ios archives come from different runtime commits")
        if commit != pin["built_from"]:
            sys.exit(f"the archives come from {commit}, natives.json pins {pin['built_from']}")
        header = jvm / "include" / "cavs_mesh.h"
        if not header.exists():
            header = ios / "include" / "cavs_mesh.h"
        built_from = tmp / "BUILT_FROM"
        built_from.write_text(f"{commit}\n")
        common = {"cavs_mesh.h": header, "LICENSE-BINARIES.md": ROOT / "LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt": ROOT / "THIRD-PARTY-NOTICES.txt", "BUILT_FROM": built_from}

        libs = {
            "darwin-arm64": (jvm / "darwin-aarch64" / "libmesh_ffi.dylib", "tar.gz"),
            "linux-x64": (jvm / "linux-x86_64" / "libmesh_ffi.so", "tar.gz"),
            "linux-arm64": (args.linux_arm64, "tar.gz"),
            "win32-x64": (jvm / "windows-x86_64" / "mesh_ffi.dll", "zip"),
        }
        assets: dict[str, dict[str, str]] = {}
        for platform, (lib, kind) in libs.items():
            name = f"cav-runtime-natives-{version}-{platform}.{kind}"
            files = {lib.name: lib, **common}
            (tar_gz if kind == "tar.gz" else zip_files)(out / name, files)
            assets[platform] = {"archive": name, "sha256": sha256(out / name), "lib": lib.name}
            print(f"{name}: {lib.name} {lib.stat().st_size} bytes")

        # The XCFramework: one static library per Apple platform, the header and a
        # module map, so Swift can `import CavRuntimeFFI`.
        headers = tmp / "Headers"
        headers.mkdir()
        shutil.copy2(header, headers / "cavs_mesh.h")
        (headers / "module.modulemap").write_text(MODULE_MAP)
        xcf = tmp / "CavRuntimeFFI.xcframework"
        cmd = ["xcodebuild", "-create-xcframework"]
        for lib in (ios / "ios-arm64" / "libmesh_ffi.a", ios / "ios-simulator-arm64" / "libmesh_ffi.a", args.macos_static):
            cmd += ["-library", str(lib), "-headers", str(headers)]
        subprocess.run(cmd + ["-output", str(xcf)], check=True, stdout=subprocess.DEVNULL)
        name = f"CavRuntimeFFI-{version}.xcframework.zip"
        files = {}
        for p in sorted(xcf.rglob("*")):
            if p.is_file():
                files[str(Path(xcf.name) / p.relative_to(xcf))] = p
        for terms in ("LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt"):
            files[f"CavRuntimeFFI.xcframework/{terms}"] = ROOT / terms
        files["CavRuntimeFFI.xcframework/BUILT_FROM"] = built_from
        zip_files(out / name, files)
        assets["apple"] = {"archive": name, "sha256": sha256(out / name), "lib": "CavRuntimeFFI.xcframework"}
        print(f"{name}: {len(files)} files")

    sums = "".join(f"{a['sha256']}  {a['archive']}\n" for a in assets.values())
    (out / "SHA256SUMS").write_text(sums)
    (out / "assets.json").write_text(json.dumps({"runtime": version, "built_from": commit, "assets": assets}, indent=2) + "\n")
    print(sums, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
