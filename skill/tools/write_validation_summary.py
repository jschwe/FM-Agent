#!/usr/bin/env python3
"""Aggregate <work_dir>/bug_validation/*.result.json into summary.json.

Usage:
    python3 write_validation_summary.py <work_dir>

Schema produced (matches FM-Agent's verification.py):
    {
      "total_reported": <int>,
      "total_confirmed": <int>,
      "total_not_confirmed": <int>,
      "total_error": <int>,
      "bugs": [<each per-bug result>]
    }

Sort order: confirmed -> not_confirmed -> error, alphabetical by id within group.
"""
import json
import os
import sys


def write_validation_summary(work_dir):
    validation_dir = os.path.join(work_dir, "bug_validation")
    os.makedirs(validation_dir, exist_ok=True)

    bugs = []
    for fname in sorted(os.listdir(validation_dir)):
        if not fname.endswith(".result.json"):
            continue
        fpath = os.path.join(validation_dir, fname)
        try:
            with open(fpath, "r") as f:
                bugs.append(json.load(f))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[write_validation_summary] Could not read {fpath}: {exc}",
                  file=sys.stderr)

    confirmed = sum(1 for b in bugs if b.get("confirmation_status") == "confirmed")
    not_confirmed = sum(1 for b in bugs if b.get("confirmation_status") == "not_confirmed")
    errors = sum(1 for b in bugs if b.get("confirmation_status") == "error")

    status_order = {"confirmed": 0, "not_confirmed": 1, "error": 2}
    bugs.sort(key=lambda b: (status_order.get(b.get("confirmation_status"), 3),
                             b.get("id", "")))

    summary = {
        "total_reported": len(bugs),
        "total_confirmed": confirmed,
        "total_not_confirmed": not_confirmed,
        "total_error": errors,
        "bugs": bugs,
    }

    summary_path = os.path.join(validation_dir, "summary.json")
    tmp_path = summary_path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, summary_path)
    print(f"[write_validation_summary] Wrote {summary_path}: "
          f"reported={len(bugs)} confirmed={confirmed} "
          f"not_confirmed={not_confirmed} error={errors}",
          file=sys.stderr)
    return summary_path


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 write_validation_summary.py <work_dir>")
        sys.exit(0)
    if len(sys.argv) != 2:
        print("Usage: python3 write_validation_summary.py <work_dir>", file=sys.stderr)
        sys.exit(1)
    write_validation_summary(sys.argv[1])
    sys.exit(0)
