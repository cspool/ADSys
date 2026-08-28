from __future__ import annotations

import re
from pathlib import Path

from ..ir import Graph, Op, Tensor

_TENSOR_RE = re.compile(r"tensor<([^>]+)>")
_ASSIGN_RE = re.compile(
    r"^\s*(%[\w.$#-]+)\s*=\s*(?:\"(stablehlo\.[\w_]+)\"|(?:stablehlo\.)?([\w_]+))\s*(.*)$"
)
_OPERAND_RE = re.compile(r"%[\w.$#-]+")


def _parse_tensor_type(text: str) -> tuple[tuple[int, ...], str]:
    match = _TENSOR_RE.search(text)
    if not match:
        return (), "float16"
    pieces = match.group(1).split("x")
    dtype = pieces[-1]
    dims: list[int] = []
    for piece in pieces[:-1]:
        if piece in {"?", "*"}:
            dims.append(1)
        elif piece.lstrip("-").isdigit():
            dims.append(max(1, int(piece)))
    aliases = {"f16": "float16", "bf16": "bfloat16", "f32": "float32", "f64": "float64"}
    if dtype.startswith("i") and dtype[1:].isdigit():
        dtype = f"int{dtype[1:]}"
    return tuple(dims), aliases.get(dtype, dtype)


def _elements(shape: tuple[int, ...]) -> int:
    result = 1
    for dim in shape:
        result *= max(1, dim)
    return result


def _counts(kind: str, input_tensors: list[Tensor], output: Tensor) -> tuple[int, int]:
    normalized = kind.replace("stablehlo.", "")
    output_elements = output.elements
    if normalized in {"dot", "dot_general"} and len(input_tensors) >= 2:
        reduction = input_tensors[0].shape[-1] if input_tensors[0].shape else 1
        return output_elements * reduction * 2, 0
    if normalized == "convolution" and len(input_tensors) >= 2:
        kernel = input_tensors[1].shape
        reduction = _elements(kernel[:-1]) if len(kernel) >= 2 else 1
        return output_elements * reduction * 2, 0
    if normalized in {"reduce", "reduce_window"}:
        return 0, sum(tensor.elements for tensor in input_tensors)
    return 0, output_elements


def _operation_statements(text: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        is_assignment = stripped.startswith("%") and "=" in stripped
        if is_assignment:
            if current:
                statements.append(" ".join(current))
            current = [stripped]
        elif current and not stripped.startswith(("return ", "stablehlo.return", "}")):
            current.append(stripped)
        elif current:
            statements.append(" ".join(current))
            current = []
    if current:
        statements.append(" ".join(current))
    return statements


def load_stablehlo(path: str | Path) -> Graph:
    source_path = Path(path)
    text = source_path.read_text(encoding="utf-8")
    graph = Graph(name=source_path.stem)

    func_match = re.search(
        r"func\.func\s+@([\w.$-]+)\s*\((.*?)\)\s*(?:->\s*([^\{]+))?\{", text, flags=re.S
    )
    if func_match:
        graph.name = func_match.group(1)
        arguments = func_match.group(2)
        for name, type_text in re.findall(r"(%[\w.$#-]+)\s*:\s*(tensor<[^>]+>)", arguments):
            shape, dtype = _parse_tensor_type(type_text)
            graph.add_tensor(Tensor(name, shape, dtype))
            graph.inputs.append(name)

    for index, statement in enumerate(_operation_statements(text)):
        match = _ASSIGN_RE.match(statement)
        if not match:
            continue
        output_name = match.group(1)
        kind = match.group(2) or f"stablehlo.{match.group(3)}"
        tail = match.group(4)
        operands = [name for name in _OPERAND_RE.findall(tail) if name != output_name]
        type_parts = _TENSOR_RE.findall(tail)
        if type_parts:
            shape, dtype = _parse_tensor_type(f"tensor<{type_parts[-1]}>")
        else:
            shape, dtype = (), "float16"
        output_tensor = Tensor(output_name, shape, dtype)
        graph.tensors[output_name] = output_tensor
        inputs = [graph.tensors[name] for name in operands if name in graph.tensors]
        arithmetic, vector = _counts(kind, inputs, output_tensor)
        graph.add_op(
            Op(
                name=f"{output_name.lstrip('%')}_{index}",
                kind=kind,
                inputs=operands,
                outputs=[output_name],
                arithmetic_ops=arithmetic,
                vector_ops=vector,
                read_bytes=sum(tensor.nbytes for tensor in inputs),
                write_bytes=output_tensor.nbytes,
            )
        )

    returns = re.findall(r"(?:return|stablehlo\.return)\s+([^:\n]+)", text)
    if returns:
        graph.outputs = _OPERAND_RE.findall(returns[-1])
    elif graph.ops:
        graph.outputs = list(graph.ops[-1].outputs)
    graph.metadata = {"frontend": "stablehlo", "source": str(source_path.resolve())}
    graph.validate()
    return graph
