#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from adsys.cycle_model import simulate_program
from adsys.rtl_bridge import RTLInstruction, write_memh


def reference_program() -> list[RTLInstruction]:
    return [
        RTLInstruction(unit=0, work_cycles=3, update_index=0, name="tcu_produce"),
        RTLInstruction(
            unit=0,
            monitor_enable=1,
            monitor_index=0,
            expected=1,
            work_cycles=2,
            update_index=1,
            name="tcu_consume_same_unit",
        ),
        RTLInstruction(unit=1, work_cycles=1, update_index=2, name="cvu_independent"),
        RTLInstruction(
            unit=2,
            monitor_enable=1,
            monitor_index=0,
            expected=1,
            work_cycles=2,
            update_index=3,
            name="dtdu_after_tcu",
        ),
        RTLInstruction(
            unit=3,
            monitor_enable=1,
            monitor_index=2,
            expected=1,
            work_cycles=2,
            update_index=4,
            name="gsdu_after_cvu",
        ),
        RTLInstruction(
            unit=5,
            monitor_enable=1,
            monitor_index=3,
            expected=1,
            work_cycles=1,
            update_index=5,
            name="su_tail",
        ),
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="artifacts/rtl")
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    program = reference_program()
    traces = simulate_program(program, queue_depth=8)
    write_memh(output / "program.memh", program)
    manifest = {
        "program": [instruction.to_dict() for instruction in program],
        "trace": [trace.to_dict() for trace in traces],
    }
    (output / "expected_trace.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"instructions": len(program), "cycles": len(traces)}))


if __name__ == "__main__":
    main()
