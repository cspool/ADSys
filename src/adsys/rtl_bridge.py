from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .compiler import SpaceTimeMapping
from .config import HardwareConfig

INSTR_WIDTH = 256
UNIT_CODES = {"tcu": 0, "cvu": 1, "dtdu": 2, "gsdu": 3, "csu": 4, "su": 5}
FIELD_LAYOUT = {
    "unit": (0, 3),
    "operation": (3, 6),
    "monitor_index": (9, 6),
    "expected": (15, 16),
    "update_index": (31, 6),
    "update_amount": (37, 16),
    "work_cycles": (53, 32),
    "base_address": (85, 32),
    "destination_mask": (117, 64),
    "monitor_enable": (181, 1),
    "update_enable": (182, 1),
}


@dataclass(frozen=True)
class RTLInstruction:
    unit: int
    operation: int = 0
    monitor_index: int = 0
    expected: int = 0
    update_index: int = 0
    update_amount: int = 1
    work_cycles: int = 1
    base_address: int = 0
    destination_mask: int = 1
    monitor_enable: int = 0
    update_enable: int = 1
    name: str = ""

    def pack(self) -> int:
        value = 0
        for field, (offset, width) in FIELD_LAYOUT.items():
            field_value = int(getattr(self, field))
            if field_value < 0 or field_value >= 1 << width:
                raise ValueError(f"{field}={field_value} does not fit in {width} bits")
            value |= field_value << offset
        return value

    @classmethod
    def unpack(cls, value: int, name: str = "") -> RTLInstruction:
        decoded = {
            field: (value >> offset) & ((1 << width) - 1)
            for field, (offset, width) in FIELD_LAYOUT.items()
        }
        return cls(**decoded, name=name)

    @property
    def hex_word(self) -> str:
        return f"{self.pack():0{INSTR_WIDTH // 4}x}"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "raw_hex": self.hex_word}


def _phase_cycles(
    mapping: SpaceTimeMapping,
    phase_index: int,
    hardware: HardwareConfig,
) -> int:
    phase = mapping.phases[phase_index]
    tpbs = mapping.active_tpbs
    if phase.resource == "tcu":
        efficiency = float(mapping.metadata["tcu_efficiency"])
        return (
            math.ceil(phase.work_gops * 1e9 / (tpbs * hardware.tcu_ops_per_cycle * efficiency))
            + hardware.tcu_startup_cycles
        )
    if phase.resource == "cvu":
        return math.ceil(phase.work_gops * 1e9 / (tpbs * hardware.cvu_ops_per_cycle)) + (
            hardware.cvu_startup_cycles
        )
    if phase.resource == "dtdu":
        return math.ceil(phase.transfer_bytes / (tpbs * hardware.dtdu_bytes_per_cycle))
    if phase.resource == "gsdu":
        return math.ceil(phase.transfer_bytes / (tpbs * hardware.gsdu_bytes_per_cycle)) + (
            hardware.gsdu_startup_cycles
        )
    return hardware.software_sync_cycles


def mapping_to_rtl_program(
    mapping: SpaceTimeMapping,
    hardware: HardwareConfig,
    cycle_scale: int = 1,
    selected_tpbs: set[int] | None = None,
    granularity: str = "tensor",
) -> list[RTLInstruction]:
    if cycle_scale <= 0:
        raise ValueError("cycle_scale must be positive")
    selected = selected_tpbs or set(range(mapping.active_tpbs))
    if granularity not in {"tensor", "mini_tensor"}:
        raise ValueError("granularity must be tensor or mini_tensor")
    result: list[RTLInstruction] = []
    if granularity == "mini_tensor":
        for phase in mapping.phases:
            phase_tiles = [tile for tile in mapping.tensors if tile.tpb in selected]
            local_ordinal: dict[int, int] = {tpb: 0 for tpb in selected}
            for tile in phase_tiles:
                ordinal = local_ordinal[tile.tpb]
                local_ordinal[tile.tpb] += 1
                if phase.resource == "tcu":
                    efficiency = float(mapping.metadata["tcu_efficiency"])
                    raw_cycles = (
                        math.ceil(
                            phase.work_gops
                            * 1e9
                            / (len(mapping.tensors) * hardware.tcu_ops_per_cycle * efficiency)
                        )
                        + hardware.tcu_startup_cycles
                    )
                elif phase.resource == "cvu":
                    raw_cycles = (
                        math.ceil(
                            phase.work_gops
                            * 1e9
                            / (len(mapping.tensors) * hardware.cvu_ops_per_cycle)
                        )
                        + hardware.cvu_startup_cycles
                    )
                elif phase.resource == "dtdu":
                    raw_cycles = math.ceil(
                        phase.transfer_bytes
                        / (len(mapping.tensors) * hardware.dtdu_bytes_per_cycle)
                    )
                elif phase.resource == "gsdu":
                    raw_cycles = (
                        math.ceil(
                            phase.transfer_bytes
                            / (len(mapping.tensors) * hardware.gsdu_bytes_per_cycle)
                        )
                        + hardware.gsdu_startup_cycles
                    )
                else:
                    raw_cycles = hardware.software_sync_cycles
                cycles = max(1, math.ceil(raw_cycles / cycle_scale))
                result.append(
                    RTLInstruction(
                        unit=UNIT_CODES[phase.resource],
                        monitor_index=max(0, phase.index - 1),
                        expected=ordinal + 1 if phase.index else 0,
                        update_index=phase.index,
                        update_amount=1,
                        work_cycles=cycles,
                        base_address=tile.offset_bytes & 0xFFFFFFFF,
                        destination_mask=1 << tile.tpb,
                        monitor_enable=int(phase.index > 0),
                        update_enable=1,
                        name=f"{mapping.stage}.p{phase.index}.tile{tile.index}.t{tile.tpb}",
                    )
                )
        return result

    for instruction in mapping.instructions:
        if instruction.tpb not in selected:
            continue
        phase = mapping.phases[instruction.phase]
        cycles = max(
            1, math.ceil(_phase_cycles(mapping, instruction.phase, hardware) / cycle_scale)
        )
        result.append(
            RTLInstruction(
                unit=UNIT_CODES[phase.resource],
                operation=0,
                monitor_index=max(0, instruction.phase - 1),
                expected=1 if instruction.phase else 0,
                update_index=instruction.phase,
                update_amount=1,
                work_cycles=cycles,
                destination_mask=1 << instruction.tpb,
                monitor_enable=int(instruction.phase > 0),
                update_enable=1,
                name=instruction.instruction_id,
            )
        )
    return result


def write_memh(path: str | Path, program: list[RTLInstruction]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(instruction.hex_word for instruction in program) + "\n")
