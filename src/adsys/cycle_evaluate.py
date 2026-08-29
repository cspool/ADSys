from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .compiler import compile_stage
from .config import HardwareConfig, SimulationConfig, load_yaml
from .cycle_model import simulate_program_fast
from .evaluate import DEFAULT_TARGETS
from .rtl_bridge import UNIT_CODES, mapping_to_rtl_program
from .workload import WorkloadProfile


@dataclass(frozen=True)
class CycleStageResult:
    stage: str
    instruction_count: int
    total_cycles: int
    latency_ms: float
    skipped_cycles: int
    utilization: dict[str, float]
    final_counters: tuple[int, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "instruction_count": self.instruction_count,
            "total_cycles": self.total_cycles,
            "latency_ms": self.latency_ms,
            "skipped_cycles": self.skipped_cycles,
            "utilization": self.utilization,
            "final_counters": list(self.final_counters),
        }


def simulate_cycle_stage(
    stage_name: str,
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    workload: WorkloadProfile,
    queue_depth: int = 16,
    icb_flits_per_instruction: int = 4,
) -> CycleStageResult:
    stage = workload.stage(stage_name)
    mapping = compile_stage(stage, hardware, simulation, "m100-full")
    program = mapping_to_rtl_program(
        mapping,
        hardware,
        selected_tpbs={0},
        granularity="mini_tensor",
    )
    run = simulate_program_fast(
        program,
        queue_depth=queue_depth,
        feed_interval=icb_flits_per_instruction,
    )
    reverse_units = {value: key.upper() for key, value in UNIT_CODES.items()}
    utilization = {
        reverse_units[index]: cycles / run.total_cycles
        for index, cycles in enumerate(run.unit_busy_cycles)
        if cycles
    }
    return CycleStageResult(
        stage=stage_name,
        instruction_count=len(program),
        total_cycles=run.total_cycles,
        latency_ms=run.total_cycles / hardware.clock_hz * 1e3,
        skipped_cycles=run.skipped_cycles,
        utilization=utilization,
        final_counters=run.counters,
    )


def evaluate_cycle_model(
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    workload: WorkloadProfile,
    targets_path: str | Path = DEFAULT_TARGETS,
) -> dict[str, Any]:
    targets = load_yaml(targets_path)
    stages = workload.topological_stages(include_held_out=False)
    results: dict[str, CycleStageResult] = {}
    errors: list[float] = []
    target_rows: dict[str, Any] = {}
    finishes: dict[str, float] = {}
    paths: dict[str, list[str]] = {}
    for stage in stages:
        result = simulate_cycle_stage(stage.name, hardware, simulation, workload)
        results[stage.name] = result
        target = float(targets["targets"][stage.name]["m100_ms"])
        error = abs(result.latency_ms - target) / target * 100
        errors.append(error)
        target_rows[stage.name] = {
            "paper_m100_ms": target,
            "cycle_model_ms": result.latency_ms,
            "absolute_percentage_error": error,
            "within_10_percent": error <= 10.0,
        }
        available = [(finishes[name], paths[name]) for name in stage.depends_on if name in finishes]
        start, prefix = max(available, default=(0.0, []), key=lambda item: item[0])
        finishes[stage.name] = start + result.latency_ms
        paths[stage.name] = [*prefix, stage.name]
    terminal = max(finishes, key=finishes.get)
    end_to_end_ms = finishes[terminal]
    fps = 1000.0 / end_to_end_ms
    fps_target = float(targets["frame_rate"]["m100_fps"])
    fps_error = abs(fps - fps_target) / fps_target * 100
    maximum = max(errors)
    mean = sum(errors) / len(errors)
    return {
        "schema_version": 1,
        "model": "tick-accurate TPB orchestration with transition fast-forward",
        "clock_ghz": hardware.clock_ghz,
        "icb_flits_per_instruction": 4,
        "queue_depth": 16,
        "stage_results": {name: result.to_dict() for name, result in results.items()},
        "paper_evaluation": {
            "stage_targets": target_rows,
            "max_absolute_percentage_error": maximum,
            "mean_absolute_percentage_error": mean,
            "end_to_end_ms": end_to_end_ms,
            "simulated_fps": fps,
            "paper_m100_fps": fps_target,
            "fps_absolute_percentage_error": fps_error,
            "critical_path": paths[terminal],
        },
        "pass": maximum <= 10.0 and mean <= 7.0 and fps_error <= 10.0,
    }
