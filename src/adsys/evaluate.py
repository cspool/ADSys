from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .compiler import ExecutionMode
from .config import HardwareConfig, SimulationConfig, load_hardware, load_yaml
from .simulator import EventSimulator, WorkloadResult
from .workload import WorkloadProfile, load_workload

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HARDWARE = PROJECT_ROOT / "configs/m100.yaml"
DEFAULT_WORKLOAD = PROJECT_ROOT / "configs/uniad_paper.yaml"
DEFAULT_TARGETS = PROJECT_ROOT / "configs/paper_targets.yaml"


def evaluate_result(
    result: WorkloadResult, targets_path: str | Path = DEFAULT_TARGETS
) -> dict[str, Any]:
    targets = load_yaml(targets_path)
    rows: dict[str, Any] = {}
    errors: list[float] = []
    for stage_name, target in targets["targets"].items():
        if stage_name not in result.stages:
            continue
        simulated = result.stages[stage_name].latency_ms
        paper = float(target["m100_ms"])
        error = abs(simulated - paper) / paper * 100
        errors.append(error)
        rows[stage_name] = {
            "simulated_ms": simulated,
            "paper_m100_ms": paper,
            "paper_thor_u_ms": float(target["thor_u_ms"]),
            "absolute_error_ms": abs(simulated - paper),
            "absolute_percentage_error": error,
            "within_10_percent": error <= 10.0,
        }
    frame_target = float(targets["frame_rate"]["m100_fps"])
    frame_error = abs(result.fps - frame_target) / frame_target * 100
    maximum = max(errors, default=float("inf"))
    mean = sum(errors) / len(errors) if errors else float("inf")
    return {
        "mode": result.mode,
        "stage_targets": rows,
        "max_absolute_percentage_error": maximum,
        "mean_absolute_percentage_error": mean,
        "simulated_fps": result.fps,
        "paper_m100_fps": frame_target,
        "fps_absolute_percentage_error": frame_error,
        "pass": maximum <= 10.0 and mean <= 7.0 and frame_error <= 10.0,
    }


def run_modes(
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    workload: WorkloadProfile,
    modes: Iterable[ExecutionMode],
    targets_path: str | Path = DEFAULT_TARGETS,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    evaluations: dict[str, Any] = {}
    for mode in modes:
        simulator = EventSimulator(hardware, simulation)
        workload_result = simulator.simulate_workload(workload, mode, include_held_out=False)
        results[mode.value] = workload_result.summary()
        evaluations[mode.value] = evaluate_result(workload_result, targets_path)
    return {
        "schema_version": 1,
        "hardware": {
            "clock_ghz": hardware.clock_ghz,
            "active_clusters": hardware.active_clusters,
            "active_tpbs": hardware.active_tpbs,
            "peak_tops": hardware.peak_tops,
            "ddr_bandwidth_gbps": hardware.ddr_bandwidth_gbps,
        },
        "simulation": asdict(simulation),
        "workload": workload.name,
        "results": results,
        "paper_evaluation": evaluations,
        "pass": evaluations.get(ExecutionMode.M100_FULL.value, {}).get("pass", False),
    }


def run_paper_evaluation(
    hardware_path: str | Path = DEFAULT_HARDWARE,
    workload_path: str | Path = DEFAULT_WORKLOAD,
    targets_path: str | Path = DEFAULT_TARGETS,
    all_modes: bool = True,
) -> dict[str, Any]:
    hardware, simulation, provenance = load_hardware(hardware_path)
    workload = load_workload(workload_path)
    modes = list(ExecutionMode) if all_modes else [ExecutionMode.M100_FULL]
    report = run_modes(hardware, simulation, workload, modes, targets_path)
    report["provenance"] = provenance
    report["target_source"] = load_yaml(targets_path)["source"]
    return report


def _aggregate_metrics(result: WorkloadResult) -> dict[str, float]:
    traffic = sum(sum(stage.traffic_bytes.values()) for stage in result.stages.values())
    sync = sum(stage.sync_wait_cycles for stage in result.stages.values())
    software = sum(stage.software_sync_overhead_cycles for stage in result.stages.values())
    tcu_busy = sum(stage.utilization.get("TCU", 0.0) for stage in result.stages.values())
    return {
        "latency_ms": result.end_to_end_ms,
        "fps": result.fps,
        "traffic_gib": traffic / 1024**3,
        "sync_wait_ms": sync / 1.44e9 * 1e3,
        "software_sync_overhead_ms": software / 1.44e9 * 1e3,
        "mean_stage_tcu_utilization": tcu_busy / max(1, len(result.stages)),
    }


def run_ablations(
    hardware_path: str | Path = DEFAULT_HARDWARE,
    workload_path: str | Path = DEFAULT_WORKLOAD,
) -> list[dict[str, Any]]:
    base_hardware, base_simulation, _ = load_hardware(hardware_path)
    workload = load_workload(workload_path)
    rows: list[dict[str, Any]] = []

    def run(
        family: str,
        value: Any,
        hardware: HardwareConfig,
        simulation: SimulationConfig,
        mode: ExecutionMode = ExecutionMode.M100_FULL,
    ) -> None:
        result = EventSimulator(hardware, simulation).simulate_workload(workload, mode)
        rows.append(
            {"family": family, "value": value, "mode": mode.value, **_aggregate_metrics(result)}
        )

    for size in (128, 256, 512, 1024, 2048):
        run(
            "mini_tensor_kib",
            size,
            base_hardware,
            base_simulation.with_overrides(mini_tensor_kib=size),
        )
    for clusters in (2, 4, 6, 8, 10, 12, 14):
        run(
            "active_clusters",
            clusters,
            base_hardware.with_overrides(active_clusters=clusters),
            base_simulation,
        )
    for banks in (8, 16, 32, 64):
        run("hbsm_banks", banks, base_hardware.with_overrides(hbsm_banks=banks), base_simulation)
    for capacity in (0.5, 1.0, 2.0, 4.0):
        run(
            "hbsm_mib_per_tpb",
            capacity,
            base_hardware.with_overrides(hbsm_mib_per_tpb=capacity),
            base_simulation,
        )
    for bandwidth in (64.0, 128.0, 192.0, 256.0, 384.0):
        run(
            "mesh_bandwidth_gbps",
            bandwidth,
            base_hardware.with_overrides(mesh_bandwidth_gbps=bandwidth),
            base_simulation,
        )
    for bandwidth in (64.0, 128.0, 192.0, 256.0, 384.0, 512.0):
        run(
            "drb_bandwidth_gbps",
            bandwidth,
            base_hardware.with_overrides(drb_bandwidth_gbps=bandwidth),
            base_simulation,
        )
    for scale in (0.25, 0.5, 1.0, 2.0):
        run(
            "tpb_dma_throughput_scale",
            scale,
            base_hardware.with_overrides(
                dtdu_bytes_per_cycle=max(1, round(base_hardware.dtdu_bytes_per_cycle * scale)),
                gsdu_bytes_per_cycle=max(1, round(base_hardware.gsdu_bytes_per_cycle * scale)),
            ),
            base_simulation,
        )
    for engines in (1, 2, 4):
        run(
            "ccb_dma_engines",
            engines,
            base_hardware.with_overrides(ccb_dma_engines=engines),
            base_simulation,
        )
    for bandwidth in (64.0, 128.0, 192.0, 273.0, 384.0, 512.0):
        run(
            "ddr_bandwidth_gbps",
            bandwidth,
            base_hardware.with_overrides(ddr_bandwidth_gbps=bandwidth),
            base_simulation,
        )
    for mode in ExecutionMode:
        run("execution_mode", mode.value, base_hardware, base_simulation, mode)
    run("su_enabled", 0, base_hardware, base_simulation, ExecutionMode.PIPELINE)
    run("su_enabled", 1, base_hardware, base_simulation, ExecutionMode.M100_SU)
    run("drb_enabled", 0, base_hardware, base_simulation, ExecutionMode.M100_SU)
    run("drb_enabled", 1, base_hardware, base_simulation, ExecutionMode.M100_FULL)
    return rows


def write_json(path: str | Path, value: Any) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        output.write_text("", encoding="utf-8")
        return
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
