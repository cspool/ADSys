from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import load_yaml

MIB = 1024 * 1024


@dataclass(frozen=True)
class StageProfile:
    name: str
    depends_on: tuple[str, ...]
    tcu_gops: float
    tcu_efficiency: float
    cvu_gops: float
    input_mib: float
    weight_mib: float
    intermediate_mib: float
    output_mib: float
    irregular_mib: float
    phase_pattern: tuple[str, ...]
    tpb_parallelism: int | None = None
    held_out: bool = False
    provenance: str = "unspecified"

    @property
    def input_bytes(self) -> int:
        return round(self.input_mib * MIB)

    @property
    def weight_bytes(self) -> int:
        return round(self.weight_mib * MIB)

    @property
    def intermediate_bytes(self) -> int:
        return round(self.intermediate_mib * MIB)

    @property
    def output_bytes(self) -> int:
        return round(self.output_mib * MIB)

    @property
    def irregular_bytes(self) -> int:
        return round(self.irregular_mib * MIB)

    def validate(self) -> None:
        if not self.name:
            raise ValueError("stage name cannot be empty")
        if not 0 < self.tcu_efficiency <= 1:
            raise ValueError(f"{self.name}: tcu_efficiency must be in (0, 1]")
        if self.tcu_gops < 0 or self.cvu_gops < 0:
            raise ValueError(f"{self.name}: operation counts cannot be negative")
        valid = {"tcu", "cvu", "dtdu", "gsdu", "csu"}
        unknown = set(self.phase_pattern) - valid
        if unknown:
            raise ValueError(f"{self.name}: unknown phase resource(s): {sorted(unknown)}")
        if self.tcu_gops and "tcu" not in self.phase_pattern:
            raise ValueError(f"{self.name}: TCU work has no TCU phase")
        if self.cvu_gops and "cvu" not in self.phase_pattern:
            raise ValueError(f"{self.name}: CVU work has no CVU phase")


@dataclass
class WorkloadProfile:
    name: str
    source: str
    source_revision: str
    sensors: dict[str, Any]
    active_clusters: int
    stages: list[StageProfile] = field(default_factory=list)

    def validate(self) -> None:
        names = {stage.name for stage in self.stages}
        if len(names) != len(self.stages):
            raise ValueError("duplicate workload stage name")
        for stage in self.stages:
            stage.validate()
            missing = set(stage.depends_on) - names
            if missing:
                raise ValueError(f"{stage.name}: unknown dependencies {sorted(missing)}")
        self.topological_stages()

    def topological_stages(self, include_held_out: bool = True) -> list[StageProfile]:
        selected = {
            stage.name: stage for stage in self.stages if include_held_out or not stage.held_out
        }
        dependencies = {
            name: {dependency for dependency in stage.depends_on if dependency in selected}
            for name, stage in selected.items()
        }
        ready = [name for name, deps in dependencies.items() if not deps]
        ordered: list[StageProfile] = []
        while ready:
            name = ready.pop(0)
            ordered.append(selected[name])
            for candidate, deps in dependencies.items():
                if name in deps:
                    deps.remove(name)
                    if (
                        not deps
                        and candidate not in {item.name for item in ordered}
                        and candidate not in ready
                    ):
                        ready.append(candidate)
        if len(ordered) != len(selected):
            raise ValueError("workload stage graph contains a cycle")
        return ordered

    def stage(self, name: str) -> StageProfile:
        for stage in self.stages:
            if stage.name == name:
                return stage
        raise KeyError(name)


def load_workload(path: str | Path) -> WorkloadProfile:
    raw = load_yaml(path)["workload"]
    stage_fields = set(StageProfile.__dataclass_fields__)
    stages = []
    for item in raw["stages"]:
        normalized = dict(item)
        normalized["depends_on"] = tuple(normalized.get("depends_on", ()))
        normalized["phase_pattern"] = tuple(normalized["phase_pattern"])
        stages.append(
            StageProfile(**{key: value for key, value in normalized.items() if key in stage_fields})
        )
    profile = WorkloadProfile(
        name=raw["name"],
        source=raw["source"],
        source_revision=raw["source_revision"],
        sensors=raw["sensors"],
        active_clusters=int(raw["active_clusters"]),
        stages=stages,
    )
    profile.validate()
    return profile
