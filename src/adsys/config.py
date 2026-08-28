from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class HardwareConfig:
    name: str
    clock_ghz: float
    clusters: int
    tpb_per_cluster: int
    active_clusters: int
    ccb_sram_mib: float
    ccb_dma_engines: int
    ddr_bandwidth_gbps: float
    mesh_bandwidth_gbps: float
    drb_bandwidth_gbps: float
    icb_bits_per_cycle: int
    instruction_bits: int
    hbsm_mib_per_tpb: float
    hbsm_banks: int
    hbsm_bank_bytes_per_cycle: int
    hbsm_requester_ports: int
    hbsm_interleave_bytes: int
    hbsm_latency_cycles: int
    tcu_rows: int
    tcu_columns: int
    tcu_dot_width: int
    tcu_ops_per_cycle: int
    tcu_startup_cycles: int
    cvu_ops_per_cycle: int
    cvu_startup_cycles: int
    dtdu_bytes_per_cycle: int
    gsdu_bytes_per_cycle: int
    gsdu_startup_cycles: int
    su_update_cycles: int
    software_sync_cycles: int
    barrier_cycles: int
    mesh_hop_cycles: int
    drb_hop_cycles: int

    @property
    def clock_hz(self) -> float:
        return self.clock_ghz * 1e9

    @property
    def active_tpbs(self) -> int:
        return self.active_clusters * self.tpb_per_cluster

    @property
    def peak_tops(self) -> float:
        return self.active_tpbs * self.tcu_ops_per_cycle * self.clock_hz / 1e12

    @property
    def bytes_per_cycle_ddr(self) -> float:
        return self.ddr_bandwidth_gbps * 1e9 / self.clock_hz

    @property
    def bytes_per_cycle_mesh(self) -> float:
        return self.mesh_bandwidth_gbps * 1e9 / self.clock_hz

    @property
    def bytes_per_cycle_drb(self) -> float:
        return self.drb_bandwidth_gbps * 1e9 / self.clock_hz

    @property
    def hbsm_bytes_per_cycle(self) -> int:
        return self.hbsm_banks * self.hbsm_bank_bytes_per_cycle

    def with_overrides(self, **kwargs: Any) -> HardwareConfig:
        unknown = set(kwargs) - {field.name for field in fields(self)}
        if unknown:
            raise ValueError(f"unknown hardware override(s): {sorted(unknown)}")
        updated = replace(self, **kwargs)
        updated.validate()
        return updated

    def validate(self) -> None:
        positive = (
            "clock_ghz",
            "clusters",
            "tpb_per_cluster",
            "active_clusters",
            "ccb_dma_engines",
            "ddr_bandwidth_gbps",
            "hbsm_banks",
            "hbsm_requester_ports",
            "tcu_ops_per_cycle",
            "cvu_ops_per_cycle",
        )
        for key in positive:
            if getattr(self, key) <= 0:
                raise ValueError(f"{key} must be positive")
        if self.active_clusters > self.clusters:
            raise ValueError("active_clusters cannot exceed physical clusters")


@dataclass(frozen=True)
class SimulationConfig:
    mini_tensor_kib: int = 512
    tiles_per_tpb_min: int = 4
    max_tiles: int = 1024
    bank_stride_bytes: int = 128
    random_seed: int = 20260828

    @property
    def mini_tensor_bytes(self) -> int:
        return self.mini_tensor_kib * 1024

    def with_overrides(self, **kwargs: Any) -> SimulationConfig:
        unknown = set(kwargs) - {field.name for field in fields(self)}
        if unknown:
            raise ValueError(f"unknown simulation override(s): {sorted(unknown)}")
        updated = replace(self, **kwargs)
        if updated.mini_tensor_kib <= 0 or updated.max_tiles <= 0:
            raise ValueError("mini-tensor size and max_tiles must be positive")
        return updated


def _value(raw: Any) -> Any:
    if isinstance(raw, dict) and "value" in raw:
        return raw["value"]
    return raw


def load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"expected a YAML mapping in {path}")
    return data


def load_hardware(path: str | Path) -> tuple[HardwareConfig, SimulationConfig, dict[str, Any]]:
    raw = load_yaml(path)
    architecture = raw.get("architecture", {})
    values = {key: _value(value) for key, value in architecture.items()}
    hardware = HardwareConfig(**values)
    hardware.validate()
    simulation = SimulationConfig(**raw.get("simulation", {}))
    provenance = {
        key: value.get("provenance", "unspecified")
        for key, value in architecture.items()
        if isinstance(value, dict)
    }
    return hardware, simulation, provenance
