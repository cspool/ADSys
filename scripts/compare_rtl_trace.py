#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_rtl_trace(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("TRACE,"):
            continue
        fields = line.split(",")
        rows.append(
            {
                "cycle": int(fields[1]),
                "accepted": bool(int(fields[2])),
                "issue_mask": int(fields[3], 16),
                "done_mask": int(fields[4], 16),
                "queue_count": int(fields[5]),
                "counters": [int(value) for value in fields[6:12]],
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected", required=True)
    parser.add_argument("--rtl-log", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    expected_document = json.loads(Path(args.expected).read_text(encoding="utf-8"))
    expected = expected_document["trace"]
    rtl = parse_rtl_trace(Path(args.rtl_log))
    if len(expected) != len(rtl):
        raise SystemExit(f"trace length mismatch: Python={len(expected)}, RTL={len(rtl)}")
    mismatches: list[dict[str, object]] = []
    for index, (python_row, rtl_row) in enumerate(zip(expected, rtl, strict=True)):
        projected = {
            "cycle": python_row["cycle"],
            "accepted": python_row["accepted"],
            "issue_mask": python_row["issue_mask"],
            "done_mask": python_row["done_mask"],
            "queue_count": python_row["queue_count"],
            "counters": python_row["counters"][:6],
        }
        if projected != rtl_row:
            mismatches.append({"index": index, "python": projected, "rtl": rtl_row})
    report = {
        "pass": not mismatches,
        "cycles": len(rtl),
        "instructions": len(expected_document["program"]),
        "mismatches": mismatches,
    }
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
