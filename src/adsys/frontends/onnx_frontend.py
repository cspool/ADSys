from __future__ import annotations

from contextlib import suppress
from pathlib import Path
from typing import Any

import onnx
from onnx import TensorProto, shape_inference

from ..ir import Graph, Op, Tensor


def _shape(value_info: Any) -> tuple[int, ...]:
    tensor_type = value_info.type.tensor_type
    if not tensor_type.HasField("shape"):
        return ()
    dims: list[int] = []
    for dim in tensor_type.shape.dim:
        if dim.HasField("dim_value") and dim.dim_value > 0:
            dims.append(int(dim.dim_value))
        else:
            dims.append(1)
    return tuple(dims)


def _dtype(value_info: Any) -> str:
    code = value_info.type.tensor_type.elem_type
    if not code:
        return "float16"
    name = TensorProto.DataType.Name(code).lower()
    aliases = {"float": "float32", "double": "float64"}
    return aliases.get(name, name)


def _tensor_from_initializer(initializer: Any) -> Tensor:
    name = TensorProto.DataType.Name(initializer.data_type).lower()
    aliases = {"float": "float32", "double": "float64"}
    return Tensor(
        initializer.name, tuple(int(dim) for dim in initializer.dims), aliases.get(name, name)
    )


def _attribute(attribute: Any) -> Any:
    kind = attribute.type
    if kind == onnx.AttributeProto.INT:
        return int(attribute.i)
    if kind == onnx.AttributeProto.FLOAT:
        return float(attribute.f)
    if kind == onnx.AttributeProto.STRING:
        return attribute.s.decode("utf-8", errors="replace")
    if kind == onnx.AttributeProto.INTS:
        return [int(value) for value in attribute.ints]
    if kind == onnx.AttributeProto.FLOATS:
        return [float(value) for value in attribute.floats]
    if kind == onnx.AttributeProto.STRINGS:
        return [value.decode("utf-8", errors="replace") for value in attribute.strings]
    return None


def _elements(graph: Graph, name: str) -> int:
    tensor = graph.tensors.get(name)
    return tensor.elements if tensor else 0


def _bytes(graph: Graph, names: list[str]) -> int:
    return sum(graph.tensors[name].nbytes for name in names if name in graph.tensors)


def _operation_counts(
    graph: Graph, kind: str, inputs: list[str], outputs: list[str], attrs: dict[str, Any]
) -> tuple[int, int]:
    normalized = kind.lower()
    output_elements = sum(_elements(graph, name) for name in outputs)
    arithmetic = 0
    vector = 0
    if normalized == "conv" and len(inputs) >= 2 and inputs[1] in graph.tensors:
        weight = graph.tensors[inputs[1]].shape
        kernel_work = 1
        if len(weight) >= 2:
            kernel_work = weight[1]
            for dim in weight[2:]:
                kernel_work *= dim
        arithmetic = output_elements * kernel_work * 2
    elif normalized in {"matmul", "gemm"} and len(inputs) >= 2:
        lhs = graph.tensors.get(inputs[0])
        rhs = graph.tensors.get(inputs[1])
        reduction = 1
        if lhs and lhs.shape:
            reduction = lhs.shape[-1]
        elif rhs and len(rhs.shape) >= 2:
            reduction = rhs.shape[-2]
        arithmetic = output_elements * reduction * 2
    elif normalized in {"batchnormalization", "layernormalization", "softmax"}:
        vector = output_elements * (5 if normalized == "softmax" else 4)
    elif normalized in {
        "add",
        "sub",
        "mul",
        "div",
        "relu",
        "sigmoid",
        "tanh",
        "exp",
        "sqrt",
        "pow",
        "clip",
        "max",
        "min",
    }:
        vector = output_elements
    elif normalized in {"reducemean", "reducesum", "reducemax", "reducemin"}:
        vector = sum(_elements(graph, name) for name in inputs)
    elif normalized in {"gather", "scatternd", "gatherelements", "scatterelements", "gridsample"}:
        vector = output_elements
    else:
        vector = output_elements
    return arithmetic, vector


def load_onnx(path: str | Path, infer_shapes: bool = True) -> Graph:
    model = onnx.load(str(path), load_external_data=False)
    if infer_shapes:
        with suppress(onnx.checker.ValidationError, RuntimeError, ValueError):
            model = shape_inference.infer_shapes(model, strict_mode=False, data_prop=False)

    proto = model.graph
    graph = Graph(name=proto.name or Path(path).stem)
    initializers = {initializer.name for initializer in proto.initializer}
    for initializer in proto.initializer:
        graph.add_tensor(_tensor_from_initializer(initializer))
    for value in [*proto.input, *proto.value_info, *proto.output]:
        tensor = Tensor(value.name, _shape(value), _dtype(value))
        previous = graph.tensors.get(value.name)
        if previous is None or previous.shape == ():
            graph.tensors[value.name] = tensor

    graph.inputs = [value.name for value in proto.input if value.name not in initializers]
    graph.outputs = [value.name for value in proto.output]
    for index, node in enumerate(proto.node):
        inputs = [name for name in node.input if name]
        outputs = [name for name in node.output if name]
        attrs = {attribute.name: _attribute(attribute) for attribute in node.attribute}
        arithmetic, vector = _operation_counts(graph, node.op_type, inputs, outputs, attrs)
        graph.add_op(
            Op(
                name=node.name or f"{node.op_type}_{index}",
                kind=node.op_type,
                inputs=inputs,
                outputs=outputs,
                attrs=attrs,
                arithmetic_ops=arithmetic,
                vector_ops=vector,
                read_bytes=_bytes(graph, inputs),
                write_bytes=_bytes(graph, outputs),
            )
        )
    graph.metadata.update(
        {
            "frontend": "onnx",
            "source": str(Path(path).resolve()),
            "ir_version": int(model.ir_version),
            "opsets": {
                entry.domain or "ai.onnx": int(entry.version) for entry in model.opset_import
            },
            "initializers": sorted(initializers),
        }
    )
    graph.validate()
    return graph
