#!/usr/bin/env python3
"""Diagnostic: print READY/PENDING for every file listed in a layer JSON.

Usage:
    python3 scan_layer_status.py <input_dir> <layer_files_json>

<layer_files_json> is a JSON file containing a list of relative paths, e.g.
    ["mod/a-rs/foo.rs", "mod/b-rs/bar.rs"]

For each entry, prints either "READY <abspath>" or "PENDING <abspath>" to
stdout, one per line. Exit 0 on success.
"""
import json
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)
from file_utils import is_file_ready  # noqa: E402


def scan(input_dir, layer_files_json):
    with open(layer_files_json, "r") as f:
        rels = json.load(f)
    if not isinstance(rels, list):
        raise ValueError(
            f"{layer_files_json}: expected JSON list, got {type(rels).__name__}"
        )
    for rel in rels:
        abspath = os.path.join(input_dir, rel)
        status = "READY" if is_file_ready(abspath) else "PENDING"
        print(f"{status} {abspath}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 scan_layer_status.py <input_dir> <layer_files_json>")
        sys.exit(0)
    if len(sys.argv) != 3:
        print("Usage: python3 scan_layer_status.py <input_dir> <layer_files_json>",
              file=sys.stderr)
        sys.exit(1)
    scan(sys.argv[1], sys.argv[2])
    sys.exit(0)
