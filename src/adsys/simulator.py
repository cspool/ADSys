from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from .compiler import POLICIES, ExecutionMode, Phase, SpaceTimeMapping, compile_stage
from .config import HardwareConfig, SimulationConfig
from .twu import bank_efficiency
from .workload import StageProfile, WorkloadProfile


@dataclass
class Event:
    event_id: int
    stage: str
    name: str
    unit: str
    resource: str
    lane: int
    start_cycle: int
    end_cycle: int
    ready_cycle: int
    tile: int | None = None
    phase: int | None = None
    bytes: int = 0
    operations: float = 0.0
    wait_kind: str | None = None
    dependencies: tuple[int, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_cycles(self) -> int:
        return self.end_cycle - self.start_cycle

    @property
    def queue_wait_cycles(self) -> int:
        return self.start_cycle - self.ready_cycle

    def to_dict(self, clock_hz: float) -> dict[str, Any]:
        raw = asdict(self)
        raw["start_us"] = self.start_cycle / clock_hz * 1e6
        raw["end_us"] = self.end_cycle / clock_hz * 1e6
        raw["duration_us"] = self.duration_cycles / clock_hz * 1e6
        return raw


class ResourcePool:
    def __init__(self, name: str, lanes: int):
        self.name = name
        self.intervals: list[list[tuple[int, int]]] = [[] for _ in range(lanes)]

    @property
    def lane_count(self) -> int:
        return len(self.intervals)

    def _earliest_gap(self, lane: int, ready: int, duration: int) -> int:
        start = ready
        for occupied_start, occupied_end in self.intervals[lane]:
            if start + duration <= occupied_start:
                break
            if start < occupied_end:
                start = occupied_end
        return start

    def reserve(
        self, ready: int, duration: int, lane_hint: int | None = None
    ) -> tuple[int, int, int]:
        duration = max(0, int(math.ceil(duration)))
        if lane_hint is None:
            candidates = [
                (self._earliest_gap(index, ready, duration), index)
                for index in range(self.lane_count)
            ]
            start, lane = min(candidates)
        else:
            lane = lane_hint % self.lane_count
            start = self._earliest_gap(lane, ready, duration)
        end = start + duration
        self.intervals[lane].append((start, end))
        self.intervals[lane].sort()
        return lane, start, end


@dataclass
class StageResult:
    stage: str
    mode: str
    latency_cycles: int
    latency_ms: float
    events: list[Event]
    utilization: dict[str, float]
    traffic_bytes: dict[str, int]
    sync_wait_cycles: int
    software_sync_overhead_cycles: int
    mapping: SpaceTimeMapping

    def summary(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "mode": self.mode,
            "latency_cycles": self.latency_cycles,
            "latency_ms": self.latency_ms,
            "utilization": self.utilization,
            "traffic_bytes": self.traffic_bytes,
            "sync_wait_cycles": self.sync_wait_cycles,
            "software_sync_overhead_cycles": self.software_sync_overhead_cycles,
            "event_count": len(self.events),
            "tile_count": len(self.mapping.tensors),
        }


@dataclass
class WorkloadResult:
    workload: str
    mode: str
    stages: dict[str, StageResult]
    end_to_end_ms: float
    fps: float
    critical_path: list[str]
    stage_offsets_ms: dict[str, float]

    def summary(self) -> dict[str, Any]:
        return {
            "workload": self.workload,
            "mode": self.mode,
            "end_to_end_ms": self.end_to_end_ms,
            "fps": self.fps,
            "critical_path": self.critical_path,
            "stage_offsets_ms": self.stage_offsets_ms,
            "stages": {name: result.summary() for name, result in self.stages.items()},
        }


class EventSimulator:
    def __init__(self, hardware: HardwareConfig, simulation: SimulationConfig):
        self.hardware = hardware
        self.simulation = simulation
        self.events: list[Event] = []
        self.pools: dict[str, ResourcePool] = {}
        self._next_id = 0

    def _pool(self, name: str, lanes: int = 1) -> ResourcePool:
        pool = self.pools.get(name)
        if pool is None:
            pool = ResourcePool(name, lanes)
            self.pools[name] = pool
        elif pool.lane_count != lanes:
            raise ValueError(f"resource {name} requested with inconsistent lane count")
        return pool

    def _event(
        self,
        *,
        stage: str,
        name: str,
        unit: str,
        resource: str,
        ready: int,
        duration: float,
        lanes: int = 1,
        lane_hint: int | None = None,
        tile: int | None = None,
        phase: int | None = None,
        bytes: int = 0,
        operations: float = 0.0,
        wait_kind: str | None = None,
        dependencies: tuple[int, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> Event:
        lane, start, end = self._pool(resource, lanes).reserve(
            ready, math.ceil(duration), lane_hint
        )
        event = Event(
            event_id=self._next_id,
            stage=stage,
            name=name,
            unit=unit,
            resource=resource,
            lane=lane,
            start_cycle=start,
            end_cycle=end,
            ready_cycle=ready,
            tile=tile,
            phase=phase,
            bytes=bytes,
            operations=operations,
            wait_kind=wait_kind,
            dependencies=dependencies,
            metadata=metadata or {},
        )
        self._next_id += 1
        self.events.append(event)
        if unit == "CCB_DMA":
            self._mirror_event(event, "DDR", f"logical.ddr.{event.event_id}")
        elif unit in {"HBSM_READ", "HBSM_WRITE"}:
            self._mirror_event(event, "TWU", f"logical.twu.{event.event_id}")
        return event

    def _mirror_event(self, source: Event, unit: str, resource: str) -> Event:
        """Expose two blocks occupied concurrently without adding latency."""

        event = Event(
            event_id=self._next_id,
            stage=source.stage,
            name=f"{source.name}.{unit.lower()}",
            unit=unit,
            resource=resource,
            lane=source.lane,
            start_cycle=source.start_cycle,
            end_cycle=source.end_cycle,
            ready_cycle=source.ready_cycle,
            tile=source.tile,
            phase=source.phase,
            bytes=source.bytes,
            operations=source.operations,
            dependencies=source.dependencies,
            metadata={**source.metadata, "mirrors_event": source.event_id},
        )
        self._next_id += 1
        self.events.append(event)
        return event

    def _logical_wait_event(
        self,
        stage: str,
        name: str,
        start: int,
        end: int,
        tile: int,
        phase: int,
        dependencies: tuple[int, ...],
    ) -> Event | None:
        if end <= start:
            return None
        event = Event(
            event_id=self._next_id,
            stage=stage,
            name=name,
            unit="SU_WAIT",
            resource=f"logical.su_wait.{tile}.{phase}",
            lane=0,
            start_cycle=start,
            end_cycle=end,
            ready_cycle=start,
            tile=tile,
            phase=phase,
            wait_kind="dependency",
            dependencies=dependencies,
        )
        self._next_id += 1
        self.events.append(event)
        return event

    def _dispatch(self, mapping: SpaceTimeMapping) -> dict[tuple[int, int], Event]:
        result: dict[tuple[int, int], Event] = {}
        cycles = self.hardware.instruction_bits / self.hardware.icb_bits_per_cycle
        for instruction in mapping.instructions:
            event = self._event(
                stage=mapping.stage,
                name=instruction.instruction_id,
                unit="ICB",
                resource="npu.icb",
                ready=0,
                duration=cycles,
                phase=instruction.phase,
                metadata={"destination_tpb": instruction.tpb, "bits": instruction.bits},
            )
            result[(instruction.phase, instruction.tpb)] = event
        return result

    def _dma_duration(self, size_bytes: int) -> float:
        lane_bandwidth = self.hardware.bytes_per_cycle_ddr / self.hardware.ccb_dma_engines
        return size_bytes / lane_bandwidth

    def _prefetch(
        self,
        stage: StageProfile,
        mapping: SpaceTimeMapping,
        mode: ExecutionMode,
    ) -> tuple[dict[int, Event], dict[int, Event], list[Event]]:
        policy = POLICIES[mode]
        tiles = mapping.tensors
        chunk_count = min(len(tiles), mapping.active_tpbs * 2)
        input_events: dict[int, Event] = {}
        weight_events: dict[int, Event] = {}
        all_events: list[Event] = []
        input_chunk = math.ceil(stage.input_bytes / len(tiles)) if tiles else 0
        weight_chunk = math.ceil(stage.weight_bytes / chunk_count) if chunk_count else 0
        for index, _tile in enumerate(tiles):
            input_size = min(input_chunk, max(0, stage.input_bytes - index * input_chunk))
            if input_size:
                event = self._event(
                    stage=stage.name,
                    name=f"input.{index}",
                    unit="CCB_DMA",
                    resource="ccb.dma",
                    lanes=self.hardware.ccb_dma_engines,
                    ready=0,
                    duration=self._dma_duration(input_size),
                    tile=index,
                    bytes=input_size,
                )
                input_events[index] = event
                all_events.append(event)
            if index >= chunk_count or weight_chunk <= 0:
                continue
            size = min(weight_chunk, max(0, stage.weight_bytes - index * weight_chunk))
            if not size:
                continue
            dma = self._event(
                stage=stage.name,
                name=f"weight.ddr.{index}",
                unit="CCB_DMA",
                resource="ccb.dma",
                lanes=self.hardware.ccb_dma_engines,
                ready=0,
                duration=self._dma_duration(size),
                bytes=size,
            )
            all_events.append(dma)
            if policy.drb_broadcast:
                delivered = self._event(
                    stage=stage.name,
                    name=f"weight.drb.{index}",
                    unit="DRB",
                    resource="npu.drb",
                    ready=dma.end_cycle + self.hardware.drb_hop_cycles,
                    duration=size / self.hardware.bytes_per_cycle_drb,
                    bytes=size,
                    dependencies=(dma.event_id,),
                )
                all_events.append(delivered)
                weight_events[index] = delivered
            else:
                cluster_deliveries: list[Event] = []
                for cluster in range(self.hardware.active_clusters):
                    delivered = self._event(
                        stage=stage.name,
                        name=f"weight.mesh.{index}.c{cluster}",
                        unit="MESH",
                        resource="npu.mesh",
                        lanes=self.hardware.active_clusters,
                        lane_hint=cluster,
                        ready=dma.end_cycle + self.hardware.mesh_hop_cycles,
                        duration=size / self.hardware.bytes_per_cycle_mesh,
                        bytes=size,
                        dependencies=(dma.event_id,),
                    )
                    cluster_deliveries.append(delivered)
                    all_events.append(delivered)
                weight_events[index] = max(cluster_deliveries, key=lambda event: event.end_cycle)
        return input_events, weight_events, all_events

    def _phase_duration(
        self, phase: Phase, stage: StageProfile, tile_count: int
    ) -> tuple[float, float, int]:
        if phase.resource == "tcu":
            operations = phase.work_gops * 1e9 / tile_count
            cycles = operations / (self.hardware.tcu_ops_per_cycle * stage.tcu_efficiency)
            return cycles + self.hardware.tcu_startup_cycles, operations, 0
        if phase.resource == "cvu":
            operations = phase.work_gops * 1e9 / tile_count
            cycles = operations / self.hardware.cvu_ops_per_cycle
            return cycles + self.hardware.cvu_startup_cycles, operations, 0
        if phase.resource == "dtdu":
            size = math.ceil(phase.transfer_bytes / tile_count)
            return size / self.hardware.dtdu_bytes_per_cycle, 0.0, size
        if phase.resource == "gsdu":
            size = math.ceil(phase.transfer_bytes / tile_count)
            return (
                size / self.hardware.gsdu_bytes_per_cycle + self.hardware.gsdu_startup_cycles,
                0.0,
                size,
            )
        return self.hardware.software_sync_cycles, 0.0, 0

    def simulate_stage(self, stage: StageProfile, mode: ExecutionMode | str) -> StageResult:
        parsed_mode = mode if isinstance(mode, ExecutionMode) else ExecutionMode.parse(mode)
        policy = POLICIES[parsed_mode]
        mapping = compile_stage(stage, self.hardware, self.simulation, parsed_mode)
        self.events = []
        self.pools = {}
        self._next_id = 0
        dispatch = self._dispatch(mapping)
        input_events, weight_events, _ = self._prefetch(stage, mapping, parsed_mode)
        tile_count = len(mapping.tensors)
        chunk_count = min(tile_count, mapping.active_tpbs * 2)
        prior: dict[int, Event] = {}
        phase_events: dict[tuple[int, int], Event] = {}
        phase_finishes: dict[int, list[Event]] = {}
        bank_ratio = bank_efficiency(
            tile_count,
            self.simulation.bank_stride_bytes,
            self.hardware.hbsm_banks,
            self.hardware.hbsm_interleave_bytes,
        )

        for phase in mapping.phases:
            phase_finishes[phase.index] = []
            if phase.index and not policy.mini_tensor_streaming:
                previous_end = max(event.end_cycle for event in phase_finishes[phase.index - 1])
                barrier = self._event(
                    stage=stage.name,
                    name=f"barrier.p{phase.index}",
                    unit="BARRIER",
                    resource="ccb.barrier",
                    ready=previous_end,
                    duration=self.hardware.barrier_cycles,
                    wait_kind="software_sync",
                    dependencies=tuple(event.event_id for event in phase_finishes[phase.index - 1]),
                )
                barrier_ready = barrier.end_cycle
            else:
                barrier_ready = 0

            group_barriers: dict[int, Event] = {}
            if phase.index and policy.mini_tensor_streaming and not policy.hardware_su:
                group_size = policy.software_group_tiles
                for group_start in range(0, tile_count, group_size):
                    group = range(group_start, min(tile_count, group_start + group_size))
                    producers = [prior[index] for index in group]
                    ready = max(event.end_cycle for event in producers)
                    group_barriers[group_start // group_size] = self._event(
                        stage=stage.name,
                        name=f"software.sync.p{phase.index}.g{group_start // group_size}",
                        unit="SOFTWARE_SYNC",
                        resource="ccb.software_sync",
                        ready=ready,
                        duration=self.hardware.software_sync_cycles,
                        wait_kind="software_sync",
                        dependencies=tuple(event.event_id for event in producers),
                    )

            for tile in mapping.tensors:
                instruction = dispatch[(phase.index, tile.tpb)]
                dependencies: list[Event] = [instruction]
                if phase.index == 0:
                    if tile.index in input_events:
                        dependencies.append(input_events[tile.index])
                    if weight_events:
                        dependencies.append(weight_events[tile.index % chunk_count])
                    ready = max(event.end_cycle for event in dependencies)
                elif not policy.mini_tensor_streaming:
                    dependencies.append(prior[tile.index])
                    ready = max(barrier_ready, instruction.end_cycle)
                elif policy.hardware_su:
                    producer = prior[tile.index]
                    dependencies.append(producer)
                    monitor_start = instruction.end_cycle
                    self._logical_wait_event(
                        stage.name,
                        f"su.monitor.p{phase.index}.tile{tile.index}",
                        monitor_start,
                        producer.end_cycle,
                        tile.index,
                        phase.index,
                        (producer.event_id,),
                    )
                    update = self._event(
                        stage=stage.name,
                        name=f"su.release.p{phase.index}.tile{tile.index}",
                        unit="SU",
                        resource=f"tpb{tile.tpb:02d}.su",
                        ready=producer.end_cycle,
                        duration=self.hardware.su_update_cycles,
                        tile=tile.index,
                        phase=phase.index,
                        dependencies=(producer.event_id,),
                    )
                    dependencies.append(update)
                    ready = max(update.end_cycle, instruction.end_cycle)
                else:
                    group = tile.index // policy.software_group_tiles
                    sync = group_barriers[group]
                    dependencies.extend((prior[tile.index], sync))
                    ready = max(sync.end_cycle, instruction.end_cycle)

                hbsm_capacity_bytes = round(self.hardware.hbsm_mib_per_tpb * 1024 * 1024)
                residency_overflow = (
                    policy.double_buffering and 2 * mapping.mini_tensor_bytes > hbsm_capacity_bytes
                )
                if phase.index and (not policy.hbsm_residency or residency_overflow):
                    transfer_size = max(1, math.ceil(stage.intermediate_bytes / tile_count))
                    mesh = self._event(
                        stage=stage.name,
                        name=f"spill.p{phase.index}.tile{tile.index}",
                        unit="MESH",
                        resource="npu.mesh",
                        lanes=self.hardware.active_clusters,
                        lane_hint=tile.cluster,
                        ready=ready + self.hardware.mesh_hop_cycles,
                        duration=transfer_size / self.hardware.bytes_per_cycle_mesh,
                        tile=tile.index,
                        phase=phase.index,
                        bytes=transfer_size,
                        dependencies=tuple(event.event_id for event in dependencies),
                    )
                    dependencies.append(mesh)
                    ready = mesh.end_cycle

                stream_bytes = max(1, math.ceil(stage.intermediate_bytes / tile_count))
                port_bandwidth = (
                    self.hardware.hbsm_bytes_per_cycle / self.hardware.hbsm_requester_ports
                )
                hbsm_cycles = stream_bytes / (port_bandwidth * bank_ratio)
                read = self._event(
                    stage=stage.name,
                    name=f"hbsm.read.p{phase.index}.tile{tile.index}",
                    unit="HBSM_READ",
                    resource=f"tpb{tile.tpb:02d}.hbsm",
                    lanes=self.hardware.hbsm_requester_ports,
                    lane_hint=(tile.index + phase.index) % self.hardware.hbsm_requester_ports,
                    ready=ready,
                    duration=hbsm_cycles,
                    tile=tile.index,
                    phase=phase.index,
                    bytes=stream_bytes,
                    dependencies=tuple(event.event_id for event in dependencies),
                    metadata={"bank_efficiency": bank_ratio},
                )
                compute_ready = read.start_cycle + self.hardware.hbsm_latency_cycles
                duration, operations, transfer_bytes = self._phase_duration(
                    phase, stage, tile_count
                )
                compute_resource = (
                    f"cluster{tile.cluster:02d}.cpu"
                    if phase.resource == "csu"
                    else f"tpb{tile.tpb:02d}.{phase.resource}"
                )
                compute = self._event(
                    stage=stage.name,
                    name=f"{phase.resource}.p{phase.index}.tile{tile.index}",
                    unit=phase.resource.upper(),
                    resource=compute_resource,
                    ready=compute_ready,
                    duration=duration,
                    tile=tile.index,
                    phase=phase.index,
                    bytes=transfer_bytes,
                    operations=operations,
                    dependencies=(read.event_id,),
                    metadata={"streaming_dependencies": [read.event_id]},
                )
                write_size = (
                    stream_bytes
                    if phase.index < len(mapping.phases) - 1
                    else max(1, math.ceil(stage.output_bytes / tile_count))
                )
                write = self._event(
                    stage=stage.name,
                    name=f"hbsm.write.p{phase.index}.tile{tile.index}",
                    unit="HBSM_WRITE",
                    resource=f"tpb{tile.tpb:02d}.hbsm",
                    lanes=self.hardware.hbsm_requester_ports,
                    lane_hint=(tile.index + phase.index + 1) % self.hardware.hbsm_requester_ports,
                    ready=compute.start_cycle,
                    duration=write_size / (port_bandwidth * bank_ratio),
                    tile=tile.index,
                    phase=phase.index,
                    bytes=write_size,
                    dependencies=(compute.event_id,),
                    metadata={"streaming_dependencies": [compute.event_id]},
                )
                finish_time = max(read.end_cycle, compute.end_cycle, write.end_cycle)
                finish = self._event(
                    stage=stage.name,
                    name=f"complete.p{phase.index}.tile{tile.index}",
                    unit="COMPLETE",
                    resource=f"logical.complete.{phase.index}.{tile.index}",
                    ready=finish_time,
                    duration=0,
                    tile=tile.index,
                    phase=phase.index,
                    dependencies=(read.event_id, compute.event_id, write.event_id),
                )
                phase_events[(phase.index, tile.index)] = compute
                phase_finishes[phase.index].append(finish)
                prior[tile.index] = finish

        output_events: list[Event] = []
        output_chunk = math.ceil(stage.output_bytes / tile_count)
        for tile in mapping.tensors:
            size = min(output_chunk, max(0, stage.output_bytes - tile.index * output_chunk))
            if not size:
                continue
            output = self._event(
                stage=stage.name,
                name=f"output.{tile.index}",
                unit="CCB_DMA",
                resource="ccb.dma",
                lanes=self.hardware.ccb_dma_engines,
                ready=prior[tile.index].end_cycle,
                duration=self._dma_duration(size),
                tile=tile.index,
                bytes=size,
                dependencies=(prior[tile.index].event_id,),
            )
            output_events.append(output)

        self.assert_invariants()
        latency_cycles = max((event.end_cycle for event in self.events), default=0)
        traffic: dict[str, int] = {}
        busy: dict[str, int] = {}
        sync_wait = 0
        software_overhead = 0
        for event in self.events:
            traffic[event.unit] = traffic.get(event.unit, 0) + event.bytes
            busy[event.unit] = busy.get(event.unit, 0) + event.duration_cycles
            if event.unit == "SU_WAIT":
                sync_wait += event.duration_cycles
            if event.wait_kind == "software_sync":
                software_overhead += event.duration_cycles
        lane_capacity = {
            "TCU": mapping.active_tpbs,
            "CVU": mapping.active_tpbs,
            "DTDU": mapping.active_tpbs,
            "GSDU": mapping.active_tpbs,
            "CSU": mapping.active_tpbs,
            "CCB_DMA": self.hardware.ccb_dma_engines,
            "DDR": self.hardware.ccb_dma_engines,
            "MESH": self.hardware.active_clusters,
            "DRB": 1,
            "ICB": 1,
            "HBSM_READ": mapping.active_tpbs * self.hardware.hbsm_requester_ports,
            "HBSM_WRITE": mapping.active_tpbs * self.hardware.hbsm_requester_ports,
            "TWU": mapping.active_tpbs * 3,
        }
        utilization = {
            unit: min(1.0, cycles / max(1, latency_cycles * lane_capacity.get(unit, 1)))
            for unit, cycles in busy.items()
            if unit in lane_capacity
        }
        return StageResult(
            stage=stage.name,
            mode=parsed_mode.value,
            latency_cycles=latency_cycles,
            latency_ms=latency_cycles / self.hardware.clock_hz * 1e3,
            events=list(self.events),
            utilization=utilization,
            traffic_bytes=traffic,
            sync_wait_cycles=sync_wait,
            software_sync_overhead_cycles=software_overhead,
            mapping=mapping,
        )

    def assert_invariants(self) -> None:
        by_id = {event.event_id: event for event in self.events}
        for event in self.events:
            if event.start_cycle < 0 or event.end_cycle < event.start_cycle:
                raise AssertionError(f"invalid event interval: {event.name}")
            for dependency in event.dependencies:
                if dependency not in by_id:
                    raise AssertionError(f"{event.name}: unknown dependency {dependency}")
                streaming = set(event.metadata.get("streaming_dependencies", ()))
                if (
                    event.unit != "SU_WAIT"
                    and dependency not in streaming
                    and by_id[dependency].end_cycle > event.start_cycle
                ):
                    raise AssertionError(
                        "causality violation: "
                        f"{event.name} starts before {by_id[dependency].name} ends"
                    )
        resources: dict[tuple[str, int], list[Event]] = {}
        for event in self.events:
            if event.resource.startswith("logical.") or event.duration_cycles == 0:
                continue
            resources.setdefault((event.resource, event.lane), []).append(event)
        for key, events in resources.items():
            ordered = sorted(events, key=lambda event: (event.start_cycle, event.event_id))
            for left, right in zip(ordered, ordered[1:], strict=False):
                if left.end_cycle > right.start_cycle:
                    raise AssertionError(f"resource overlap on {key}: {left.name} / {right.name}")

    def simulate_workload(
        self,
        workload: WorkloadProfile,
        mode: ExecutionMode | str,
        include_held_out: bool = False,
    ) -> WorkloadResult:
        parsed_mode = mode if isinstance(mode, ExecutionMode) else ExecutionMode.parse(mode)
        policy = POLICIES[parsed_mode]
        stages = workload.topological_stages(include_held_out=include_held_out)
        results = {stage.name: self.simulate_stage(stage, parsed_mode) for stage in stages}
        if not policy.stage_parallelism:
            order = [stage.name for stage in stages]
            stage_offsets: dict[str, float] = {}
            cursor = 0.0
            for name in order:
                stage_offsets[name] = cursor
                cursor += results[name].latency_ms
            end_to_end = cursor
            critical_path = order
        else:
            finishes: dict[str, float] = {}
            paths: dict[str, list[str]] = {}
            stage_offsets = {}
            for stage in stages:
                if stage.depends_on:
                    available = [
                        (finishes[name], paths[name])
                        for name in stage.depends_on
                        if name in finishes
                    ]
                    start, prefix = max(available, default=(0.0, []), key=lambda item: item[0])
                else:
                    start, prefix = 0.0, []
                stage_offsets[stage.name] = start
                finishes[stage.name] = start + results[stage.name].latency_ms
                paths[stage.name] = [*prefix, stage.name]
            terminal = max(finishes, key=finishes.get)
            end_to_end = finishes[terminal]
            critical_path = paths[terminal]
        return WorkloadResult(
            workload=workload.name,
            mode=parsed_mode.value,
            stages=results,
            end_to_end_ms=end_to_end,
            fps=1000.0 / end_to_end if end_to_end else math.inf,
            critical_path=critical_path,
            stage_offsets_ms=stage_offsets,
        )
