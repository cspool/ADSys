from __future__ import annotations

from adsys.config import load_hardware
from adsys.cycle_evaluate import evaluate_cycle_model
from adsys.cycle_model import simulate_program
from adsys.rtl_bridge import RTLInstruction
from adsys.workload import load_workload


def test_instruction_pack_round_trip() -> None:
    instruction = RTLInstruction(
        unit=3,
        operation=17,
        monitor_index=4,
        expected=9,
        update_index=5,
        update_amount=2,
        work_cycles=1234,
        base_address=0x12345678,
        destination_mask=0x100000001,
        monitor_enable=1,
        update_enable=1,
        name="roundtrip",
    )
    decoded = RTLInstruction.unpack(instruction.pack())
    assert decoded == RTLInstruction(**{**instruction.__dict__, "name": ""})


def test_cycle_model_preserves_same_unit_order_and_releases_dependencies() -> None:
    program = [
        RTLInstruction(unit=0, work_cycles=3, update_index=0),
        RTLInstruction(
            unit=0,
            monitor_enable=1,
            monitor_index=0,
            expected=1,
            work_cycles=1,
            update_index=1,
        ),
        RTLInstruction(unit=1, work_cycles=1, update_index=2),
    ]
    trace = simulate_program(program, queue_depth=8)
    issue_cycles = {
        unit: [row.cycle for row in trace if row.issue_mask & (1 << unit)] for unit in (0, 1)
    }
    assert issue_cycles[1][0] < issue_cycles[0][1]
    assert issue_cycles[0][0] < issue_cycles[0][1]
    assert trace[-1].counters[:3] == (1, 1, 1)


def test_cycle_level_paper_gate() -> None:
    hardware, simulation, _ = load_hardware("configs/m100.yaml")
    workload = load_workload("configs/uniad_paper.yaml")
    result = evaluate_cycle_model(hardware, simulation, workload)
    assert result["pass"] is True
    assert result["paper_evaluation"]["max_absolute_percentage_error"] <= 10.0
    assert result["paper_evaluation"]["mean_absolute_percentage_error"] <= 7.0
    assert result["paper_evaluation"]["fps_absolute_percentage_error"] <= 10.0
