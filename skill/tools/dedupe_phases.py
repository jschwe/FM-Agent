#!/usr/bin/env python3
"""Deduplicate source files across modules and phases in <work_dir>/phases.json.

Usage:
    python3 dedupe_phases.py <work_dir>

Reads <work_dir>/phases.json, deduplicates `source_files` across modules and
phases (keeping the earliest occurrence by phase number, first occurrence within
a phase), drops phases that end up empty, renumbers phases sequentially, and
rewrites depends_on_phases references.
"""
import json
import os
import sys


def dedupe_phases(work_dir):
    phases_path = os.path.join(work_dir, "phases.json")
    with open(phases_path, "r") as f:
        data = json.load(f)

    seen = set()
    removed = 0
    phases_to_remove = []
    for phase in sorted(data["phases"], key=lambda p: p["phase"]):
        for module in phase["modules"]:
            original = module["source_files"]
            deduped = []
            for sf in original:
                if sf not in seen:
                    seen.add(sf)
                    deduped.append(sf)
                else:
                    removed += 1
                    print(
                        f"Removed duplicate file '{sf}' from phase {phase['phase']} "
                        f"module '{module['name']}'",
                        file=sys.stderr,
                    )
            module["source_files"] = deduped
        total_files = sum(len(m["source_files"]) for m in phase["modules"])
        if total_files == 0:
            print(
                f"Removing phase {phase['phase']}: no source files remain after deduplication",
                file=sys.stderr,
            )
            phases_to_remove.append(phase)
    for phase in phases_to_remove:
        data["phases"].remove(phase)

    # Renumber phases sequentially and update depends_on_phases references
    old_to_new = {}
    for idx, phase in enumerate(sorted(data["phases"], key=lambda p: p["phase"]), start=1):
        old_to_new[phase["phase"]] = idx
        phase["phase"] = idx
    for phase in data["phases"]:
        phase["depends_on_phases"] = [
            old_to_new[dep] for dep in phase.get("depends_on_phases", [])
            if dep in old_to_new
        ]

    tmp_path = phases_path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_path, phases_path)

    print(f"dedupe_phases: removed {removed} duplicate file entries", file=sys.stderr)
    return removed


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 dedupe_phases.py <work_dir>", file=sys.stderr)
        sys.exit(0 if (len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help")) else 1)
    dedupe_phases(sys.argv[1])
    sys.exit(0)
