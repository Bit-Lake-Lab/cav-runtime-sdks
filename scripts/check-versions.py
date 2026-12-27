#!/usr/bin/env python3
"""Check that every package names the same version, and that CHANGELOG.md has it.

Usage: python3 scripts/check-versions.py [git ref name]
With a tag (v<version>) as the ref, the tag must name that version too.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find(path: str, pattern: str) -> str:
    m = re.search(pattern, (ROOT / path).read_text(), re.M)
    if not m:
        sys.exit(f"{path}: no version found")
    return m.group(1)


versions = {
    "python/pyproject.toml": find("python/pyproject.toml", r'^version = "([^"]+)"'),
    "python/src/cav_runtime/__init__.py": find("python/src/cav_runtime/__init__.py", r'^__version__ = "([^"]+)"'),
    "node/package.json": json.loads((ROOT / "node/package.json").read_text())["version"],
    "node/src/index.ts": find("node/src/index.ts", r'^export const VERSION = "([^"]+)"'),
    "CHANGELOG.md": find("CHANGELOG.md", r"^## \[(\d[^\]]*)\]"),
}
if len(sys.argv) > 1 and sys.argv[1].startswith("v"):
    versions["tag"] = sys.argv[1][1:]
if len(set(versions.values())) != 1:
    for where, v in versions.items():
        print(f"{v:>10}  {where}")
    sys.exit("the versions disagree")
print(f"version {next(iter(versions.values()))} everywhere")
