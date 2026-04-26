#!/usr/bin/env python3
"""Print 0-based indices of batches whose functions are not all spec-ready.

Usage:
    python3 pending_batches.py <proj_dir> <manifest_path>

The manifest JSON must have the form
    {"batches": [{"file": ..., "functions": ["rel/path/...", ...]}, ...]}

For each batch, every function path is resolved against <proj_dir> and checked
with file_utils.is_file_ready. Batches with at least one not-ready function are
considered pending and their batch index is written to stdout, one per line.
"""
import json
import os
import sys

# Ensure we can import the sibling file_utils module regardless of CWD.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)
from file_utils import is_file_ready  # noqa: E402


def pending_batches(proj_dir, manifest_path):
    with open(manifest_path, "r") as f:
        manifest = json.load(f)
    batches = manifest.get("batches", [])
    pending = []
    for idx, batch in enumerate(batches):
        for func_rel in batch.get("functions", []):
            full_path = os.path.join(proj_dir, func_rel)
            if not is_file_ready(full_path):
                pending.append(idx)
                break
    return pending


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 pending_batches.py <proj_dir> <manifest_path>")
        sys.exit(0)
    if len(sys.argv) != 3:
        print("Usage: python3 pending_batches.py <proj_dir> <manifest_path>", file=sys.stderr)
        sys.exit(1)
    for idx in pending_batches(sys.argv[1], sys.argv[2]):
        print(idx)
    sys.exit(0)
