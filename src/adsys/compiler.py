from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from .config import HardwareConfig, SimulationConfig
from .workload import StageProfile


class ExecutionMode(StrEnum):
    SEQUENTIAL = "sequential"
    PIPELINE = "pipeline"
    M100_SU = "m100-su"
    M100_FULL = "m100-full"

    @classmethod
    def parse(cls, value: str) -> ExecutionMode:
        aliases = {
            "seq": cls.SEQUENTIAL,
            "su": cls.M100_SU,
            "full": cls.M100_FULL,
            "m100_su": cls.M100_SU,
            "m100_full": cls.M100_FULL,
        }
        try:
            return aliases.get(value.lower(), cls(value.lower()))
        except ValueError as error:
            raise ValueError(f"unknown execution mode: {value}") from error


@dataclass(frozen=True)
class ModePolicy:
    mode: ExecutionMode
    mini_tensor_streaming: bool
    hardware_su: bool
    drb_broadcast: bool
    hbsm_residency: bool
    double_buffering: bool
    stage_parallelism: bool
    software_group_tiles: int


POLICIES = {
    ExecutionMode.SEQUENTIAL: ModePolicy(
        ExecutionMode.SEQUENTIAL, False, False, False, False, False, False, 1
    ),
    ExecutionMode.PIPELINE: ModePolicy(
        ExecutionMode.PIPELINE, True, False, False, True, True, True, 8
    ),
    ExecutionMode.M100_SU: ModePolicy(
        ExecutionMode.M100_SU, True, True, False, True, True, True, 0
    ),
    ExecutionMode.M100_FULL: ModePolicy(
        ExecutionMode.M100_FULL, True, True, True, True, True, True, 0
    ),
}


@dataclass(frozen=True)
class MiniTensor:
    index: int
    offset_bytes: int
    size_bytes: int
    tpb: int
    cluster: int
    buffer_slot: int


@dataclass(frozen=True)
class Phase:
    index: int
    resource: str
    work_gops: float = 0.0
    transfer_bytes: int = 0


@dataclass(frozen=True)
class TPBInstruction:
    instruction_id: str
    stage: str
    phase: int
    resource: str
    tpb: int
    cluster: int
    bits: int
    update_counter: int | None
    monitor_counter: int | None
    expected_value: int | None


@dataclass
class SpaceTimeMapping:
    stage: str
    mode: str
    active_tpbs: int
    mini_tensor_bytes: int
    tensors: list[MiniTensor]
    phases: list[Phase]
    instructions: list[TPBInstruction]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "mode": self.mode,
            "active_tpbs": self.active_tpbs,
            "mini_tensor_bytes": self.mini_tensor_bytes,
            "tensors": [asdict(item) for item in self.tensors],
            "phases": [asdict(item) for item in self.phases],
            "instructions": [asdict(item) for item in self.instructions],
            "metadata": self.metadata,
        }


def _split_work(total: float, pattern: tuple[str, ...], resource: str) -> list[float]:
    count = pattern.count(resource)
    if not count:
        return []
    weights = list(range(1, count + 1))
    normalizer = sum(weights)
    return [total * weight / normalizer for weight in weights]


def compile_stage(
    stage: StageProfile,
    hardware: HardwareConfig,
    simulation: SimulationConfig,
    mode: ExecutionMode | str,
) -> SpaceTimeMapping:
    parsed_mode = mode if isinstance(mode, ExecutionMode) else ExecutionMode.parse(mode)
    policy = POLICIES[parsed_mode]
    physical_tpbs = hardware.active_tpbs
    parallel_tpbs = min(physical_tpbs, stage.tpb_parallelism or physical_tpbs)
    minimum_tiles = parallel_tpbs * simulation.tiles_per_tpb_min
    byte_tiles = math.ceil(
        max(stage.intermediate_bytes, stage.input_bytes) / simulation.mini_tensor_bytes
    )
    tile_count = min(simulation.max_tiles, max(minimum_tiles, byte_tiles, parallel_tpbs))
    logical_bytes = max(stage.intermediate_bytes, stage.input_bytes, 1)
    actual_tile_bytes = math.ceil(logical_bytes / tile_count)
    tensors = [
        MiniTensor(
            index=index,
            offset_bytes=index * actual_tile_bytes,
            size_bytes=min(actual_tile_bytes, max(0, logical_bytes - index * actual_tile_bytes)),
            tpb=index % parallel_tpbs,
            cluster=(index % parallel_tpbs) // hardware.tpb_per_cluster,
            buffer_slot=index % (2 if policy.double_buffering else 1),
        )
        for index in range(tile_count)
    ]

    tcu_work = iter(_split_work(stage.tcu_gops, stage.phase_pattern, "tcu"))
    cvu_work = iter(_split_work(stage.cvu_gops, stage.phase_pattern, "cvu"))
    dtdu_parts = max(1, stage.phase_pattern.count("dtdu"))
    gsdu_parts = max(1, stage.phase_pattern.count("gsdu"))
    phases: list[Phase] = []
    for index, resource in enumerate(stage.phase_pattern):
        phases.append(
            Phase(
                index=index,
                resource=resource,
                work_gops=next(tcu_work)
                if resource == "tcu"
                else next(cvu_work)
                if resource == "cvu"
                else 0.0,
                transfer_bytes=(
                    stage.intermediate_bytes // dtdu_parts
                    if resource == "dtdu"
                    else stage.irregular_bytes // gsdu_parts
                    if resource == "gsdu"
                    else 0
                ),
            )
        )

    instructions: list[TPBInstruction] = []
    for phase in phases:
        for tpb in range(parallel_tpbs):
            counter = tpb * len(phases) + phase.index
            instructions.append(
                TPBInstruction(
                    instruction_id=f"{stage.name}.p{phase.index}.t{tpb}",
                    stage=stage.name,
                    phase=phase.index,
                    resource=phase.resource,
                    tpb=tpb,
                    cluster=tpb // hardware.tpb_per_cluster,
                    bits=hardware.instruction_bits,
                    update_counter=counter if policy.hardware_su else None,
                    monitor_counter=counter - 1 if policy.hardware_su and phase.index else None,
                    expected_value=1 if policy.hardware_su and phase.index else None,
                )
            )

    return SpaceTimeMapping(
        stage=stage.name,
        mode=parsed_mode.value,
        active_tpbs=parallel_tpbs,
        mini_tensor_bytes=actual_tile_bytes,
        tensors=tensors,
        phases=phases,
        instructions=instructions,
        metadata={
            "policy": asdict(policy),
            "logical_tensor_bytes": logical_bytes,
            "tile_count": tile_count,
            "double_buffer_slots": 2 if policy.double_buffering else 1,
            "tcu_efficiency": stage.tcu_efficiency,
        },
    )
