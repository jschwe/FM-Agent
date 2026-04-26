#!/usr/bin/env python3
"""List extracted-function files belonging to a given phase.

Usage:
    python3 get_phase_files.py <work_dir> <phase_num>

Reads <work_dir>/phases.json and prints, one per line, the relative path of
every extracted function file that belongs to <phase_num>. Paths are relative
to <work_dir>/extracted_functions.

Exit codes:
    0 - success
    1 - usage error
    2 - phases.json missing or phase not found
"""
import json
import os
import sys


def get_phase_files(work_dir, phase_num):
    phases_path = os.path.join(work_dir, "phases.json")
    if not os.path.isfile(phases_path):
        print(f"[get_phase_files] ERROR: {phases_path} not found", file=sys.stderr)
        sys.exit(2)
    with open(phases_path, "r") as f:
        phases_data = json.load(f)

    input_dir = os.path.join(work_dir, "extracted_functions")

    try:
        phase = next(p for p in phases_data["phases"] if p["phase"] == phase_num)
    except StopIteration:
        print(f"[get_phase_files] ERROR: phase {phase_num} not found", file=sys.stderr)
        sys.exit(2)

    phase_files = []
    for module in phase["modules"]:
        for src_file in module["source_files"]:
            dir_part = os.path.dirname(src_file)
            base = os.path.basename(src_file)
            dot_idx = base.rfind(".")
            if dot_idx >= 0:
                subdir = base[:dot_idx] + "-" + base[dot_idx + 1:]
            else:
                subdir = base
            extracted_dir = os.path.join(input_dir, dir_part, subdir)
            if os.path.isdir(extracted_dir):
                for fname in sorted(os.listdir(extracted_dir)):
                    fpath = os.path.join(extracted_dir, fname)
                    if os.path.isfile(fpath):
                        phase_files.append(os.path.relpath(fpath, input_dir))
    return phase_files


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 get_phase_files.py <work_dir> <phase_num>")
        sys.exit(0)
    if len(sys.argv) != 3:
        print("Usage: python3 get_phase_files.py <work_dir> <phase_num>", file=sys.stderr)
        sys.exit(1)
    try:
        phase_num = int(sys.argv[2])
    except ValueError:
        print(f"[get_phase_files] ERROR: phase_num must be int, got {sys.argv[2]!r}",
              file=sys.stderr)
        sys.exit(1)
    files = get_phase_files(sys.argv[1], phase_num)
    for rel in files:
        print(rel)
    sys.exit(0)
