#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def load(name: str) -> dict[str, object]:
    return json.loads((Path("artifacts/rtl") / name).read_text(encoding="utf-8"))


def version(command: list[str]) -> str:
    process = subprocess.run(command, capture_output=True, text=True, check=True)
    return (process.stdout or process.stderr).splitlines()[0]


def main() -> None:
    cycle = load("cycle_model_results.json")
    tests = load("rtl_test_summary.json")
    lint = load("lint_summary.json")
    synthesis = load("synthesis_summary.json")
    parameters = load("parameter_audit.json")
    report = {
        "schema_version": 1,
        "experiment": "H4 synthesizable M100 orchestration RTL reconstruction",
        "pass": all(item["pass"] for item in (cycle, tests, lint, synthesis, parameters)),
        "cycle_model": cycle["paper_evaluation"],
        "rtl_tests": tests,
        "verilator_lint": lint,
        "yosys_synthesis": synthesis,
        "default_parameter_audit": parameters,
        "reference_lineage": {
            "chipyard_commit": "b5d013190d637e634113cb5179f8c8885df1945a",
            "chipyard_tag": "1.5.0",
            "mlx_dev_commit": "21b359d06c4196808a5a2dc40a692478dce99a25",
        },
        "tools": {
            "iverilog": version(["iverilog", "-V"]),
            "verilator": version(["verilator", "--version"]),
            "yosys": version(["yosys", "-V"]),
        },
        "claims": {
            "official_m100_rtl": False,
            "process_specific_ppa": False,
            "cycle_accurate_orchestration": True,
            "target_informed_not_independent": True,
        },
    }
    output = Path("experiments/h4_rtl_reconstruction/results/summary.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"pass": report["pass"], "output": str(output)}, sort_keys=True))
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
