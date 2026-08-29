#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
from pathlib import Path

TOP_SOURCES = {
    "sync_unit": ["rtl/su/sync_unit.sv"],
    "tensor_walker": ["rtl/twu/tensor_walker.sv"],
    "banked_hbsm": ["rtl/hbsm/banked_hbsm.sv"],
    "tcu_dot_array": ["rtl/compute/tcu_dot_array.sv"],
    "configurable_vector_unit": ["rtl/compute/configurable_vector_unit.sv"],
    "dma_engine": ["rtl/dma/dma_engine.sv"],
    "instruction_dispatcher": ["rtl/control/instruction_dispatcher.sv"],
    "drb_broadcast": ["rtl/interconnect/drb_broadcast.sv"],
    "mesh_crossbar": ["rtl/interconnect/mesh_crossbar.sv"],
    "ccb_control": [
        "rtl/interconnect/ccb_icb_serializer.sv",
        "rtl/ccb/ccb_control.sv",
    ],
    "tpb_cluster": [
        "rtl/su/sync_unit.sv",
        "rtl/twu/tensor_walker.sv",
        "rtl/hbsm/banked_hbsm.sv",
        "rtl/control/instruction_dispatcher.sv",
        "rtl/control/latency_unit.sv",
        "rtl/control/shared_service_unit.sv",
        "rtl/tpb/tpb_orchestrator.sv",
        "rtl/tpb/tensor_processing_block.sv",
        "rtl/cluster/tpb_cluster.sv",
    ],
    "m100_npu_top": [
        "rtl/su/sync_unit.sv",
        "rtl/twu/tensor_walker.sv",
        "rtl/hbsm/banked_hbsm.sv",
        "rtl/control/instruction_dispatcher.sv",
        "rtl/control/latency_unit.sv",
        "rtl/control/shared_service_unit.sv",
        "rtl/tpb/tpb_orchestrator.sv",
        "rtl/tpb/tensor_processing_block.sv",
        "rtl/cluster/tpb_cluster.sv",
        "rtl/top/m100_npu_top.sv",
    ],
    "m100_cycle_system": [
        "rtl/m100_pkg.sv",
        "rtl/su/sync_unit.sv",
        "rtl/twu/tensor_walker.sv",
        "rtl/hbsm/banked_hbsm.sv",
        "rtl/control/instruction_dispatcher.sv",
        "rtl/control/latency_unit.sv",
        "rtl/control/shared_service_unit.sv",
        "rtl/tpb/tpb_orchestrator.sv",
        "rtl/tpb/tensor_processing_block.sv",
        "rtl/cluster/tpb_cluster.sv",
        "rtl/top/m100_npu_top.sv",
        "rtl/interconnect/ccb_icb_serializer.sv",
        "rtl/interconnect/icb_receiver.sv",
        "rtl/ccb/ccb_control.sv",
        "rtl/top/m100_cycle_system.sv",
    ],
}


def main() -> None:
    output_dir = Path("artifacts/rtl/lint")
    output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    common = [
        "verilator",
        "--lint-only",
        "-Wall",
        "-Wno-fatal",
        "-Wno-WIDTH",
        "-Wno-WIDTHCONCAT",
        "-Wno-BLKSEQ",
        "-Wno-UNUSED",
        "-Wno-UNOPTFLAT",
        "-Wno-MULTITOP",
        "-Wno-DECLFILENAME",
        "-Wno-PINCONNECTEMPTY",
        "-Irtl",
    ]
    for top, sources in TOP_SOURCES.items():
        process = subprocess.run(
            [*common, "--top-module", top, *sources],
            capture_output=True,
            text=True,
            check=False,
        )
        log = process.stdout + process.stderr
        (output_dir / f"{top}.log").write_text(log, encoding="utf-8")
        records.append(
            {
                "top": top,
                "returncode": process.returncode,
                "fatal_diagnostics": log.count("%Error"),
                "warnings": log.count("%Warning"),
            }
        )
    report = {
        "pass": all(
            record["returncode"] == 0 and record["fatal_diagnostics"] == 0 for record in records
        ),
        "records": records,
    }
    Path("artifacts/rtl/lint_summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, sort_keys=True))
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
