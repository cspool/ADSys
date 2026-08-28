from __future__ import annotations

from adsys.compiler import ExecutionMode, compile_stage
from adsys.config import load_hardware
from adsys.workload import load_workload


def test_space_time_mapping_has_tiles_phases_and_ordered_instructions() -> None:
    hardware, simulation, _ = load_hardware("configs/m100.yaml")
    stage = load_workload("configs/uniad_paper.yaml").stage("BEVFormer")
    mapping = compile_stage(stage, hardware, simulation, ExecutionMode.M100_FULL)
    assert len(mapping.tensors) >= hardware.active_tpbs * simulation.tiles_per_tpb_min
    assert {tile.tpb for tile in mapping.tensors} == set(range(32))
    assert [phase.resource for phase in mapping.phases] == list(stage.phase_pattern)
    assert len(mapping.instructions) == len(mapping.phases) * mapping.active_tpbs
    tpb_zero = [instruction for instruction in mapping.instructions if instruction.tpb == 0]
    assert [instruction.phase for instruction in tpb_zero] == list(range(len(mapping.phases)))
    assert all(instruction.update_counter is not None for instruction in tpb_zero)


def test_execution_modes_change_mechanism_not_workload() -> None:
    hardware, simulation, _ = load_hardware("configs/m100.yaml")
    stage = load_workload("configs/uniad_paper.yaml").stage("FPN")
    sequential = compile_stage(stage, hardware, simulation, "sequential")
    full = compile_stage(stage, hardware, simulation, "m100-full")
    assert [(phase.resource, phase.work_gops) for phase in sequential.phases] == [
        (phase.resource, phase.work_gops) for phase in full.phases
    ]
    assert sequential.metadata["policy"]["hardware_su"] is False
    assert full.metadata["policy"]["hardware_su"] is True
    assert full.metadata["policy"]["drb_broadcast"] is True
