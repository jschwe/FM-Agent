#!/usr/bin/env python3
"""Check that external binaries the fm-agent skill needs are on PATH.

Usage:
    python3 preflight.py

Always-required:
    python3 (>= 3.9), jq

Required when probe execution will run on a Rust project:
    cargo

Exits 0 if everything required is present. Exits 1 with one line per missing
tool on stderr otherwise. The skill's SKILL.md is expected to call this once
near the start of a run and surface the failure to the user.
"""
import shutil
import subprocess
import sys


def _have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def main() -> int:
    missing = []
    advisories = []

    # Always required
    if not _have("python3"):
        missing.append("python3 (>= 3.9) — install via your package manager")
    if not _have("jq"):
        missing.append("jq — `apt-get install jq` (Debian/Ubuntu) or `brew install jq` (macOS)")

    # Probe execution per language; warn rather than fail since v1 only ships a Rust recipe
    if not _have("cargo"):
        advisories.append(
            "cargo not found — Rust probe execution in Stage 7 will report "
            "confirmation_status=error. Install rustup if Rust verification is needed."
        )

    # Python version sanity
    py_ver = sys.version_info
    if py_ver < (3, 9):
        missing.append(
            f"python3 >= 3.9 required (found {py_ver.major}.{py_ver.minor}.{py_ver.micro})"
        )

    if missing:
        print("[preflight] Missing required dependencies:", file=sys.stderr)
        for m in missing:
            print(f"  - {m}", file=sys.stderr)
        if advisories:
            print("\n[preflight] Advisories:", file=sys.stderr)
            for a in advisories:
                print(f"  - {a}", file=sys.stderr)
        return 1

    print("[preflight] OK")
    if advisories:
        print("[preflight] Advisories:")
        for a in advisories:
            print(f"  - {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
