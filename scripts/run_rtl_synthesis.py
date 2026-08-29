#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ORCHESTRATOR_SOURCES = [
    "rtl/su/sync_unit.sv",
    "rtl/control/instruction_dispatcher.sv",
    "rtl/control/latency_unit.sv",
    "rtl/tpb/tpb_orchestrator.sv",
]
INTEGRATION_SOURCES = [
    "rtl/su/sync_unit.sv",
    "rtl/control/instruction_dispatcher.sv",
    "rtl/control/latency_unit.sv",
    "rtl/control/shared_service_unit.sv",
    "rtl/tpb/tpb_orchestrator.sv",
    "rtl/synth/orchestration_cluster_wrapper.sv",
]

CONFIGURATIONS = {
    "sync_unit": (["rtl/su/sync_unit.sv"], {}),
    "tensor_walker": (["rtl/twu/tensor_walker.sv"], {}),
    "banked_hbsm": (
        ["rtl/hbsm/banked_hbsm.sv"],
        {"TOTAL_BYTES": 256, "BANKS": 4, "REQUESTERS": 2, "DATA_W": 32},
    ),
    "tcu_dot_array": (["rtl/compute/tcu_dot_array.sv"], {"ROWS": 2, "COLS": 4, "DOT": 4}),
    "configurable_vector_unit": (
        ["rtl/compute/configurable_vector_unit.sv"],
        {"LANES": 4},
    ),
    "dma_engine": (["rtl/dma/dma_engine.sv"], {"DATA_W": 32}),
    "instruction_dispatcher": (
        ["rtl/control/instruction_dispatcher.sv"],
        {"DEPTH": 8, "COUNTERS": 8},
    ),
    "drb_broadcast": (
        ["rtl/interconnect/drb_broadcast.sv"],
        {"TARGETS": 4, "DATA_W": 32},
    ),
    "mesh_crossbar": (
        ["rtl/interconnect/mesh_crossbar.sv"],
        {"PORTS": 4, "DATA_W": 32},
    ),
    "ccb_control": (
        ["rtl/interconnect/ccb_icb_serializer.sv", "rtl/ccb/ccb_control.sv"],
        {"CLUSTERS": 2},
    ),
    "tpb_orchestrator": (ORCHESTRATOR_SOURCES, {"QUEUE_DEPTH": 2, "COUNTERS": 4}),
    "orchestration_cluster_wrapper": (
        INTEGRATION_SOURCES,
        {
            "TPBS": 2,
            "QUEUE_DEPTH": 2,
            "COUNTERS": 4,
        },
    ),
}


def main() -> None:
    output_dir = Path("artifacts/rtl/synthesis")
    output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for top, (sources, parameters) in CONFIGURATIONS.items():
        source_command = "read_verilog -sv -DADSYS_SYNTH_SMALL -Irtl " + " ".join(sources)
        commands = [source_command]
        if parameters:
            values = " ".join(f"-set {name} {value}" for name, value in parameters.items())
            commands.append(f"chparam {values} {top}")
        commands.extend(
            [
                f"hierarchy -check -top {top}",
                "proc",
                "opt",
                "memory_dff",
                "memory_collect",
                "opt",
                "check",
                "stat",
            ]
        )
        process = subprocess.run(
            ["yosys", "-Q", "-p", "; ".join(commands)],
            capture_output=True,
            text=True,
            check=False,
        )
        log = process.stdout + process.stderr
        (output_dir / f"{top}.log").write_text(log, encoding="utf-8")
        cells = [int(value) for value in re.findall(r"Number of cells:\s+(\d+)", log)]
        inferred_latch = bool(re.search(r"(?mi)^\s*Latch inferred", log))
        undriven = "has no driver" in log.lower()
        records.append(
            {
                "top": top,
                "parameters": parameters,
                "returncode": process.returncode,
                "cells": cells[-1] if cells else None,
                "inferred_latch": inferred_latch,
                "undriven_required_output": undriven,
            }
        )
    report = {
        "pass": all(
            record["returncode"] == 0
            and record["cells"] is not None
            and not record["inferred_latch"]
            and not record["undriven_required_output"]
            for record in records
        ),
        "records": records,
    }
    Path("artifacts/rtl/synthesis_summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, sort_keys=True))
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
