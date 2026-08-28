from __future__ import annotations

from adsys.compiler import ExecutionMode
from adsys.config import load_hardware
from adsys.simulator import EventSimulator
from adsys.workload import load_workload


def _setup():
    hardware, simulation, _ = load_hardware("configs/m100.yaml")
    workload = load_workload("configs/uniad_paper.yaml")
    return hardware, simulation, workload


def test_simulator_emits_all_required_units_and_preserves_invariants() -> None:
    hardware, simulation, workload = _setup()
    simulator = EventSimulator(hardware, simulation)
    result = simulator.simulate_stage(workload.stage("BEVFormer"), "m100-full")
    units = {event.unit for event in result.events}
    assert {
        "CCB_DMA",
        "DDR",
        "ICB",
        "DRB",
        "HBSM_READ",
        "HBSM_WRITE",
        "TWU",
        "TCU",
        "CVU",
        "GSDU",
        "SU",
    } <= units
    assert result.latency_ms > 0
    assert result.traffic_bytes["DRB"] > 0
    assert 0 < result.utilization["TCU"] <= 1
    simulator.assert_invariants()
    temp = EventSimulator(hardware, simulation).simulate_stage(
        workload.stage("TempFusion"), "m100-full"
    )
    assert {"CSU", "DTDU", "GSDU"} <= {event.unit for event in temp.events}


def test_full_mode_reduces_latency_and_mesh_replication() -> None:
    hardware, simulation, workload = _setup()
    stage = workload.stage("MapFormer")
    sequential = EventSimulator(hardware, simulation).simulate_stage(
        stage, ExecutionMode.SEQUENTIAL
    )
    full = EventSimulator(hardware, simulation).simulate_stage(stage, ExecutionMode.M100_FULL)
    su_only = EventSimulator(hardware, simulation).simulate_stage(stage, ExecutionMode.M100_SU)
    assert full.latency_ms < sequential.latency_ms
    assert full.traffic_bytes.get("MESH", 0) < su_only.traffic_bytes.get("MESH", 0)
    assert full.traffic_bytes.get("DRB", 0) > 0


def test_fewer_clusters_cannot_improve_compute_bound_stage() -> None:
    hardware, simulation, workload = _setup()
    stage = workload.stage("RegNet")
    eight = EventSimulator(hardware, simulation).simulate_stage(stage, "m100-full")
    four_hardware = hardware.with_overrides(active_clusters=4)
    four = EventSimulator(four_hardware, simulation).simulate_stage(stage, "m100-full")
    assert four.latency_ms > eight.latency_ms
