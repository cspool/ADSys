from __future__ import annotations

import math
from dataclasses import asdict
from typing import Any

from .config import HardwareConfig
from .ir import Graph, Op
from .workload import MIB, StageProfile, WorkloadProfile


def _round_up(value: int, multiple: int) -> int:
    return math.ceil(max(1, value) / multiple) * multiple


def _contraction_efficiency(op: Op, graph: Graph, hardware: HardwareConfig) -> float:
    kind = op.kind.lower().replace("stablehlo.", "")
    inputs = [graph.tensors[name] for name in op.inputs if name in graph.tensors]
    outputs = [graph.tensors[name] for name in op.outputs if name in graph.tensors]
    if not inputs or not outputs:
        return 0.75
    if kind in {"matmul", "gemm", "dot", "dot_general"} and len(inputs) >= 2:
        lhs = inputs[0].shape
        rhs = inputs[1].shape
        if len(lhs) >= 2 and len(rhs) >= 2:
            m, k, n = lhs[-2], lhs[-1], rhs[-1]
            logical = m * n * k
            padded = (
                _round_up(m, hardware.tcu_rows)
                * _round_up(n, hardware.tcu_columns)
                * _round_up(k, hardware.tcu_dot_width)
            )
            return logical / padded
    if kind in {"conv", "convolution"} and len(inputs) >= 2:
        output_shape = outputs[0].shape
        weight_shape = inputs[1].shape
        if len(output_shape) >= 4 and len(weight_shape) >= 2:
            rows = output_shape[0] * output_shape[-2] * output_shape[-1]
            columns = output_shape[1]
            reduction = math.prod(weight_shape[1:])
            logical = rows * columns * reduction
            padded = (
                _round_up(rows, hardware.tcu_rows)
                * _round_up(columns, hardware.tcu_columns)
                * _round_up(reduction, hardware.tcu_dot_width)
            )
            return logical / padded
    return 0.75


def _phase_pattern(graph: Graph) -> tuple[str, ...]:
    phases: list[str] = []
    for op in graph.topological_ops():
        resource = op.resource
        if not phases or phases[-1] != resource:
            phases.append(resource)
    if graph.total_arithmetic_ops and "tcu" not in phases:
        phases.insert(0, "tcu")
    if graph.total_vector_ops and "cvu" not in phases:
        phases.append("cvu")
    return tuple(phases or ["dtdu"])


def graph_to_stage(
    graph: Graph,
    hardware: HardwareConfig,
    name: str | None = None,
    depends_on: tuple[str, ...] = (),
) -> StageProfile:
    producers = graph.producer_map()
    initializer_names = set(graph.metadata.get("initializers", ()))
    runtime_inputs = set(graph.inputs) - initializer_names
    input_bytes = sum(
        graph.tensors[name].nbytes for name in runtime_inputs if name in graph.tensors
    )
    output_bytes = sum(
        graph.tensors[name].nbytes for name in graph.outputs if name in graph.tensors
    )
    weight_names = initializer_names & set(graph.tensors)
    if not weight_names:
        weight_names = set(graph.tensors) - set(graph.inputs) - set(producers)
    weight_bytes = sum(graph.tensors[name].nbytes for name in weight_names)
    intermediate_names = set(producers) - set(graph.outputs)
    intermediate_bytes = sum(graph.tensors[name].nbytes for name in intermediate_names)
    irregular_bytes = sum(
        op.read_bytes + op.write_bytes for op in graph.ops if op.resource == "gsdu"
    )
    contraction_ops = [op for op in graph.ops if op.resource == "tcu"]
    if contraction_ops:
        weighted = sum(
            max(1, op.arithmetic_ops) * _contraction_efficiency(op, graph, hardware)
            for op in contraction_ops
        )
        weight = sum(max(1, op.arithmetic_ops) for op in contraction_ops)
        efficiency = max(0.1, min(1.0, weighted / weight))
    else:
        efficiency = 1.0
    stage_name = name or graph.name
    profile = StageProfile(
        name=stage_name,
        depends_on=depends_on,
        tcu_gops=graph.total_arithmetic_ops / 1e9,
        tcu_efficiency=efficiency,
        cvu_gops=graph.total_vector_ops / 1e9,
        input_mib=input_bytes / MIB,
        weight_mib=weight_bytes / MIB,
        intermediate_mib=max(1, intermediate_bytes) / MIB,
        output_mib=max(1, output_bytes) / MIB,
        irregular_mib=irregular_bytes / MIB,
        phase_pattern=_phase_pattern(graph),
        provenance=f"Derived from {graph.metadata.get('frontend', 'unknown')} graph {graph.name}",
    )
    profile.validate()
    return profile


def workload_from_graph(graph: Graph, hardware: HardwareConfig) -> WorkloadProfile:
    stage = graph_to_stage(graph, hardware)
    workload = WorkloadProfile(
        name=f"graph:{graph.name}",
        source=graph.metadata.get("source", "in-memory graph"),
        source_revision="n/a",
        sensors={},
        active_clusters=hardware.active_clusters,
        stages=[stage],
    )
    workload.validate()
    return workload


def scoped_workload_from_graph(
    graph: Graph,
    hardware: HardwareConfig,
    scopes: list[str],
) -> WorkloadProfile:
    """Extract named stage subgraphs from ONNX node scopes.

    Exporters normally preserve module paths in node names (for example,
    ``BEVFormer/encoder/matmul``). Cross-scope tensor edges become stage
    dependencies, while each stage retains its own operator-level demand.
    """

    requested = list(dict.fromkeys(scopes))
    scope_of_op: dict[str, str] = {}
    for op in graph.ops:
        for scope in requested:
            if op.name == scope or op.name.startswith(f"{scope}/"):
                scope_of_op[op.name] = scope
                break
    missing = [scope for scope in requested if scope not in set(scope_of_op.values())]
    if missing:
        raise ValueError(f"graph contains no operators for scope(s): {missing}")

    producer = graph.producer_map()
    consumers: dict[str, list[str]] = {}
    for op in graph.ops:
        for tensor in op.inputs:
            consumers.setdefault(tensor, []).append(op.name)

    stages: list[StageProfile] = []
    for scope in requested:
        selected = [op for op in graph.ops if scope_of_op.get(op.name) == scope]
        selected_names = {op.name for op in selected}
        tensor_names = {name for op in selected for name in [*op.inputs, *op.outputs]}
        inputs = sorted(
            name
            for name in tensor_names
            if name not in producer or producer[name] not in selected_names
        )
        outputs = sorted(
            name
            for op in selected
            for name in op.outputs
            if name in graph.outputs
            or any(consumer not in selected_names for consumer in consumers.get(name, ()))
        )
        subgraph = Graph(
            name=scope,
            tensors={name: graph.tensors[name] for name in tensor_names if name in graph.tensors},
            ops=selected,
            inputs=inputs,
            outputs=outputs or list(selected[-1].outputs),
            metadata={**graph.metadata, "scope": scope},
        )
        dependencies = sorted(
            {
                scope_of_op[producer[name]]
                for name in inputs
                if name in producer
                and producer[name] in scope_of_op
                and scope_of_op[producer[name]] != scope
            },
            key=requested.index,
        )
        stages.append(
            graph_to_stage(subgraph, hardware, name=scope, depends_on=tuple(dependencies))
        )
    workload = WorkloadProfile(
        name=f"scoped-graph:{graph.name}",
        source=graph.metadata.get("source", "in-memory graph"),
        source_revision="n/a",
        sensors={},
        active_clusters=hardware.active_clusters,
        stages=stages,
    )
    workload.validate()
    return workload


def stage_profile_dict(stage: StageProfile) -> dict[str, Any]:
    return asdict(stage)
