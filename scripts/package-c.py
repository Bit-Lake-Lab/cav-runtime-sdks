#!/usr/bin/env python3
"""Build the C/C++ archives, one per platform, from natives/ (scripts/fetch-natives.py):

    cav-runtime-c-<version>-<platform>/
      include/cavs_mesh.h, include/cav_runtime.hpp
      lib/libmesh_ffi.dylib | lib/libmesh_ffi.so | bin/mesh_ffi.dll + lib/mesh_ffi.lib
      lib/cmake/cav-runtime/   (find_package(cav-runtime) -> cav::runtime)
      examples/  LICENSE  NOTICE  LICENSE-BINARIES.md  THIRD-PARTY-NOTICES.txt  README.md

Usage: python3 scripts/package-c.py [--platform win32-x64 ...] [--out dist]

The Windows import library (mesh_ffi.lib) is made from the header's functions with
llvm-dlltool ($LLVM_DLLTOOL, or llvm-dlltool on the PATH).
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def version() -> str:
    text = (ROOT / "python" / "pyproject.toml").read_text()
    return re.search(r'^version = "([^"]+)"', text, re.M).group(1)


def dlltool() -> str:
    found = os.environ.get("LLVM_DLLTOOL") or shutil.which("llvm-dlltool")
    if not found:
        versioned = sorted(glob.glob("/usr/bin/llvm-dlltool-*")) + sorted(
            glob.glob("/opt/homebrew/opt/llvm*/bin/llvm-dlltool")
        )
        found = versioned[-1] if versioned else None
    if not found:
        sys.exit("llvm-dlltool not found: install LLVM or set LLVM_DLLTOOL")
    return found


def import_library(header: Path, dll: str, out: Path) -> None:
    names = sorted(set(re.findall(r"\b(cavs_mesh_[a-z0-9_]+)\s*\(", header.read_text())))
    with tempfile.TemporaryDirectory() as tmp:
        deffile = Path(tmp) / "mesh_ffi.def"
        deffile.write_text(f"LIBRARY {dll}\nEXPORTS\n" + "".join(f"  {n}\n" for n in names))
        subprocess.run([dlltool(), "-m", "i386:x86-64", "-d", str(deffile), "-l", str(out)], check=True)
    print(f"  import library: {len(names)} functions")


def config_version(v: str) -> str:
    major, minor = v.split(".")[:2]
    return f"""set(PACKAGE_VERSION "{v}")
# 0.x: the same minor version is compatible; from 1.0, the same major version.
if(PACKAGE_FIND_VERSION VERSION_GREATER PACKAGE_VERSION)
  set(PACKAGE_VERSION_COMPATIBLE FALSE)
elseif("{major}" STREQUAL "0" AND NOT PACKAGE_FIND_VERSION_MINOR STREQUAL "{minor}" AND DEFINED PACKAGE_FIND_VERSION_MINOR)
  set(PACKAGE_VERSION_COMPATIBLE FALSE)
elseif(NOT "{major}" STREQUAL "0" AND NOT PACKAGE_FIND_VERSION_MAJOR STREQUAL "{major}")
  set(PACKAGE_VERSION_COMPATIBLE FALSE)
else()
  set(PACKAGE_VERSION_COMPATIBLE TRUE)
  if(PACKAGE_FIND_VERSION STREQUAL PACKAGE_VERSION)
    set(PACKAGE_VERSION_EXACT TRUE)
  endif()
endif()
"""


def main() -> int:
    spec = json.loads((ROOT / "natives.json").read_text())
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", action="append", choices=sorted(spec["platforms"]))
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    args = ap.parse_args()
    v = version()
    args.out.mkdir(parents=True, exist_ok=True)
    header = ROOT / "natives" / "include" / "cavs_mesh.h"
    if not header.exists():
        sys.exit("natives/ is missing: run scripts/fetch-natives.py")

    for platform in args.platform or list(spec["platforms"]):
        lib = spec["platforms"][platform]["lib"]
        name = f"cav-runtime-c-{v}-{platform}"
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp) / name
            (top / "include").mkdir(parents=True)
            shutil.copy2(header, top / "include")
            shutil.copy2(ROOT / "c" / "include" / "cav_runtime.hpp", top / "include")
            cmake = top / "lib" / "cmake" / "cav-runtime"
            cmake.mkdir(parents=True)
            shutil.copy2(ROOT / "c" / "cmake" / "cav-runtimeConfig.cmake", cmake)
            (cmake / "cav-runtimeConfigVersion.cmake").write_text(config_version(v))
            src = ROOT / "natives" / platform / lib
            if platform.startswith("win32"):
                (top / "bin").mkdir()
                shutil.copy2(src, top / "bin" / lib)
                import_library(header, lib, top / "lib" / "mesh_ffi.lib")
            else:
                shutil.copy2(src, top / "lib" / lib)
            shutil.copytree(ROOT / "c" / "examples", top / "examples")
            for f in ("LICENSE", "NOTICE", "LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt"):
                shutil.copy2(ROOT / f, top / f)
            shutil.copy2(ROOT / "c" / "README.md", top / "README.md")
            (top / "BUILT_FROM").write_text(f"runtime {spec['runtime']} ({spec['built_from']})\n")
            if platform.startswith("win32"):
                archive = args.out / f"{name}.zip"
                with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                    for p in sorted(top.rglob("*")):
                        z.write(p, p.relative_to(top.parent))
            else:
                archive = args.out / f"{name}.tar.gz"
                with tarfile.open(archive, "w:gz") as t:
                    t.add(top, arcname=name)
        print(f"{platform}: {archive.relative_to(ROOT) if archive.is_relative_to(ROOT) else archive} "
              f"({archive.stat().st_size // (1 << 20)} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
