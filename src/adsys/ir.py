from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import reduce
from operator import mul
from typing import Any

DTYPE_BITS = {
    "bool": 1,
    "int4": 4,
    "uint4": 4,
    "int8": 8,
    "uint8": 8,
    "float8": 8,
    "int16": 16,
    "uint16": 16,
    "float16": 16,
    "bfloat16": 16,
    "int32": 32,
    "uint32": 32,
    "float32": 32,
    "int64": 64,
    "uint64": 64,
    "float64": 64,
}


@dataclass(frozen=True)
class Tensor:
    name: str
    shape: tuple[int, ...]
    dtype: str = "float16"

    @property
    def elements(self) -> int:
        if not self.shape:
            return 1
        return reduce(mul, (max(1, dim) for dim in self.shape), 1)

    @property
    def nbytes(self) -> int:
        bits = DTYPE_BITS.get(self.dtype, 16)
        return (self.elements * bits + 7) // 8


@dataclass
class Op:
    name: str
    kind: str
    inputs: list[str]
    outputs: list[str]
    attrs: dict[str, Any] = field(default_factory=dict)
    arithmetic_ops: int = 0
    vector_ops: int = 0
    read_bytes: int = 0
    write_bytes: int = 0

    @property
    def resource(self) -> str:
        contraction = {"conv", "convolution", "matmul", "gemm", "dot", "dot_general"}
        movement = {"transpose", "reshape", "concat", "slice", "broadcast", "pad"}
        irregular = {"gather", "scatter", "grid_sample", "deformable_attention"}
        scalar = {"nonzero", "topk", "nms", "sort", "if", "while"}
        normalized = self.kind.lower().replace("stablehlo.", "")
        if normalized in contraction:
            return "tcu"
        if normalized in movement:
            return "dtdu"
        if normalized in irregular:
            return "gsdu"
        if normalized in scalar:
            return "csu"
        return "cvu"


@dataclass
class Graph:
    name: str
    tensors: dict[str, Tensor] = field(default_factory=dict)
    ops: list[Op] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def add_tensor(self, tensor: Tensor) -> None:
        previous = self.tensors.get(tensor.name)
        if previous is not None and previous != tensor:
            raise ValueError(f"conflicting tensor definition for {tensor.name}")
        self.tensors[tensor.name] = tensor

    def add_op(self, op: Op) -> None:
        if any(existing.name == op.name for existing in self.ops):
            raise ValueError(f"duplicate op name: {op.name}")
        self.ops.append(op)

    def producer_map(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for op in self.ops:
            for output in op.outputs:
                if output in result:
                    raise ValueError(f"tensor {output} has multiple producers")
                result[output] = op.name
        return result

    def topological_ops(self) -> list[Op]:
        producer = self.producer_map()
        by_name = {op.name: op for op in self.ops}
        dependencies = {
            op.name: {producer[name] for name in op.inputs if name in producer} for op in self.ops
        }
        ready = sorted(name for name, deps in dependencies.items() if not deps)
        ordered: list[Op] = []
        while ready:
            name = ready.pop(0)
            ordered.append(by_name[name])
            for candidate, deps in dependencies.items():
                if name in deps:
                    deps.remove(name)
                    if (
                        not deps
                        and candidate not in {op.name for op in ordered}
                        and candidate not in ready
                    ):
                        ready.append(candidate)
                        ready.sort()
        if len(ordered) != len(self.ops):
            unresolved = sorted(set(by_name) - {op.name for op in ordered})
            raise ValueError(f"graph contains a cycle or unresolved dependency: {unresolved}")
        return ordered

    def validate(self) -> None:
        self.topological_ops()
        known = set(self.tensors) | set(self.inputs)
        produced: set[str] = set()
        for op in self.topological_ops():
            missing = set(op.inputs) - known - produced
            if missing:
                raise ValueError(f"op {op.name} uses unknown tensor(s): {sorted(missing)}")
            produced.update(op.outputs)
        missing_outputs = set(self.outputs) - known - produced
        if missing_outputs:
            raise ValueError(f"unknown graph output(s): {sorted(missing_outputs)}")

    @property
    def total_arithmetic_ops(self) -> int:
        return sum(op.arithmetic_ops for op in self.ops)

    @property
    def total_vector_ops(self) -> int:
        return sum(op.vector_ops for op in self.ops)

    @property
    def total_io_bytes(self) -> int:
        return sum(op.read_bytes + op.write_bytes for op in self.ops)

    def resource_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for op in self.ops:
            counts[op.resource] = counts.get(op.resource, 0) + 1
        return counts

    def subgraph(self, names: Iterable[str], name: str | None = None) -> Graph:
        selected = set(names)
        ops = [op for op in self.ops if op.name in selected]
        tensor_names = {tensor for op in ops for tensor in op.inputs + op.outputs}
        graph = Graph(
            name=name or f"{self.name}-subgraph",
            tensors={key: value for key, value in self.tensors.items() if key in tensor_names},
            ops=ops,
            inputs=[tensor for tensor in self.inputs if tensor in tensor_names],
            outputs=[tensor for tensor in self.outputs if tensor in tensor_names],
            metadata=dict(self.metadata),
        )
        graph.validate()
        return graph
