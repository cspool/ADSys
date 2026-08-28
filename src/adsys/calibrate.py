from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .config import HardwareConfig, SimulationConfig, load_yaml
from .evaluate import DEFAULT_TARGETS
from .simulator import EventSimulator
from .workload import WorkloadProfile

VECTOR_CALIBRATION_STAGES = ("TempFusion", "TrackFormer", "MapFormer")


def score_cvu_candidate(
    candidate: int,
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    workload: WorkloadProfile,
    targets: dict[str, Any],
    stage_names: Iterable[str] = VECTOR_CALIBRATION_STAGES,
) -> dict[str, Any]:
    candidate_hardware = hardware.with_overrides(cvu_ops_per_cycle=candidate)
    rows: dict[str, Any] = {}
    errors: list[float] = []
    for name in stage_names:
        result = EventSimulator(candidate_hardware, simulation).simulate_stage(
            workload.stage(name), "m100-full"
        )
        target = float(targets["targets"][name]["m100_ms"])
        error = abs(result.latency_ms - target) / target * 100
        errors.append(error)
        rows[name] = {
            "simulated_ms": result.latency_ms,
            "target_ms": target,
            "absolute_percentage_error": error,
        }
    mean = sum(errors) / len(errors)
    maximum = max(errors)
    return {
        "cvu_ops_per_cycle": candidate,
        "mean_absolute_percentage_error": mean,
        "max_absolute_percentage_error": maximum,
        "objective": mean + 0.25 * maximum,
        "stages": rows,
    }


def calibrate_cvu(
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    workload: WorkloadProfile,
    targets_path: str | Path = DEFAULT_TARGETS,
) -> dict[str, Any]:
    targets = load_yaml(targets_path)
    coarse = [
        score_cvu_candidate(value, hardware, simulation, workload, targets)
        for value in range(72, 153, 8)
    ]
    coarse_best = min(coarse, key=lambda row: row["objective"])
    center = int(coarse_best["cvu_ops_per_cycle"])
    fine_values = range(max(1, center - 8), center + 9)
    fine = [
        score_cvu_candidate(value, hardware, simulation, workload, targets) for value in fine_values
    ]
    best = min(fine, key=lambda row: row["objective"])
    return {
        "parameter": "cvu_ops_per_cycle",
        "scope": list(VECTOR_CALIBRATION_STAGES),
        "target_source": targets["source"],
        "coarse_candidates": coarse,
        "fine_candidates": fine,
        "best": best,
        "configured_value": hardware.cvu_ops_per_cycle,
        "configured_value_matches_best": hardware.cvu_ops_per_cycle == best["cvu_ops_per_cycle"],
    }
