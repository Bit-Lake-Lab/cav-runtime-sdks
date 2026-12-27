#!/usr/bin/env python3
"""Check that every package names the same version, and that CHANGELOG.md has it; that the
SDKs that pin the runtime binaries (Go, Swift) pin what natives.json does; and that
dotnet/LICENSE.md is current.

Usage: python3 scripts/check-versions.py [git ref name]
With a tag (v<version>) as the ref, the tag must name that version too.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find(path: str, pattern: str) -> str:
    m = re.search(pattern, (ROOT / path).read_text(), re.M)
    if not m:
        sys.exit(f"{path}: no match for {pattern}")
    return m.group(1)


versions = {
    "python/pyproject.toml": find("python/pyproject.toml", r'^version = "([^"]+)"'),
    "python/src/cav_runtime/__init__.py": find("python/src/cav_runtime/__init__.py", r'^__version__ = "([^"]+)"'),
    "node/package.json": json.loads((ROOT / "node/package.json").read_text())["version"],
    "node/src/index.ts": find("node/src/index.ts", r'^export const VERSION = "([^"]+)"'),
    "go/natives.go": find("go/natives.go", r'^const Version = "([^"]+)"'),
    "swift/Sources/CavRuntime/Runtime.swift": find("swift/Sources/CavRuntime/Runtime.swift", r'^public let cavRuntimeSDKVersion = "([^"]+)"'),
    "dotnet/…/BitLakeLab.Cav.Runtime.csproj": find("dotnet/src/BitLakeLab.Cav.Runtime/BitLakeLab.Cav.Runtime.csproj", r"<Version>([^<]+)</Version>"),
    "dotnet/…/CavRuntime.cs": find("dotnet/src/BitLakeLab.Cav.Runtime/CavRuntime.cs", r'public const string Version = "([^"]+)"'),
    "CHANGELOG.md": find("CHANGELOG.md", r"^## \[(\d[^\]]*)\]"),
}
if len(sys.argv) > 1 and sys.argv[1].startswith("v"):
    versions["tag"] = sys.argv[1][1:]
if len(set(versions.values())) != 1:
    for where, v in versions.items():
        print(f"{v:>10}  {where}")
    sys.exit("the versions disagree")
print(f"version {next(iter(versions.values()))} everywhere")

spec = json.loads((ROOT / "natives.json").read_text())
pins = {
    "go/natives.go RuntimeVersion": (find("go/natives.go", r'^const RuntimeVersion = "([^"]+)"'), spec["runtime"]),
    "Package.swift runtimeVersion": (find("Package.swift", r'^let runtimeVersion = "([^"]+)"'), spec["runtime"]),
    "Package.swift ffiChecksum": (find("Package.swift", r'^let ffiChecksum = "([^"]+)"'), spec["apple"]["sha256"]),
}
go = (ROOT / "go/natives.go").read_text()
for platform, info in spec["platforms"].items():
    pins[f"go/natives.go {platform}"] = (info["sha256"] if info["sha256"] in go and info["archive"] in go else "missing", info["sha256"])
bad = [f"{where}: {got} (natives.json: {want})" for where, (got, want) in pins.items() if got != want]
if bad:
    sys.exit("pins disagree with natives.json:\n  " + "\n  ".join(bad))
print(f"runtime {spec['runtime']} pinned everywhere")

subprocess.run([sys.executable, str(ROOT / "scripts/write-dotnet-license.py"), "--check"], check=True)
