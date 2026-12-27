#!/usr/bin/env python3
"""Write dotnet/LICENSE.md, the NuGet package's licence file: NuGet takes one licence,
and the SDK's code (Apache-2.0) and the runtime binaries (LICENSE-BINARIES.md) have
different terms, so the file holds both. `--check` fails if the file is out of date."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "dotnet" / "LICENSE.md"


def content() -> str:
    apache = (ROOT / "LICENSE").read_text()
    binaries = (ROOT / "LICENSE-BINARIES.md").read_text()
    return (
        "# Licences\n\n"
        "The SDK's code is licensed under the Apache License 2.0, below. The CAV Runtime "
        "binaries in `runtimes/` are not: their terms follow it, and are also in "
        "`LICENSE-BINARIES.md`.\n\n"
        "## Apache License 2.0\n\n```text\n" + apache.rstrip("\n") + "\n```\n\n" + binaries
    )


if __name__ == "__main__":
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text() != content():
            sys.exit("dotnet/LICENSE.md is out of date: run scripts/write-dotnet-license.py")
        print("dotnet/LICENSE.md is current")
    else:
        TARGET.write_text(content())
        print(f"wrote {TARGET.relative_to(ROOT)}")
