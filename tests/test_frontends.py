from __future__ import annotations

from pathlib import Path

import onnx
from onnx import TensorProto, helper

from adsys.config import load_hardware
from adsys.frontends import load_onnx, load_stablehlo
from adsys.graph_profile import graph_to_stage
from adsys.simulator import EventSimulator


def test_onnx_frontend_extracts_compute_and_resources(tmp_path: Path) -> None:
    x = helper.make_tensor_value_info("x", TensorProto.FLOAT16, [1, 8, 8, 8])
    y = helper.make_tensor_value_info("y", TensorProto.FLOAT16, [1, 16, 6, 6])
    weights = helper.make_tensor("w", TensorProto.FLOAT16, [16, 8, 3, 3], [0.0] * (16 * 8 * 3 * 3))
    conv = helper.make_node("Conv", ["x", "w"], ["conv_out"], name="conv")
    relu = helper.make_node("Relu", ["conv_out"], ["y"], name="relu")
    graph_proto = helper.make_graph([conv, relu], "tiny", [x], [y], [weights])
    model = helper.make_model(graph_proto, opset_imports=[helper.make_opsetid("", 18)])
    path = tmp_path / "tiny.onnx"
    onnx.save(model, path)

    graph = load_onnx(path)
    assert [op.name for op in graph.topological_ops()] == ["conv", "relu"]
    assert graph.resource_counts() == {"tcu": 1, "cvu": 1}
    assert graph.total_arithmetic_ops == 1 * 16 * 6 * 6 * 8 * 3 * 3 * 2
    assert graph.tensors["y"].shape == (1, 16, 6, 6)
    hardware, simulation, _ = load_hardware("configs/m100.yaml")
    stage = graph_to_stage(graph, hardware)
    result = EventSimulator(hardware, simulation).simulate_stage(stage, "m100-full")
    assert result.latency_cycles > 0
    assert any(event.unit == "TCU" for event in result.events)


def test_stablehlo_frontend_extracts_dot_and_vector_ops(tmp_path: Path) -> None:
    path = tmp_path / "module.mlir"
    path.write_text(
        """
module {
  func.func @main(%arg0: tensor<32x64xf16>, %arg1: tensor<64x128xf16>) -> tensor<32x128xf16> {
    %0 = stablehlo.dot_general %arg0, %arg1 : (tensor<32x64xf16>, tensor<64x128xf16>) -> tensor<32x128xf16>
    %1 = stablehlo.add %0, %0 : tensor<32x128xf16>
    return %1 : tensor<32x128xf16>
  }
}
""",
        encoding="utf-8",
    )
    graph = load_stablehlo(path)
    assert graph.name == "main"
    assert graph.outputs == ["%1"]
    assert graph.resource_counts() == {"tcu": 1, "cvu": 1}
    assert graph.total_arithmetic_ops == 32 * 128 * 64 * 2
    assert graph.total_vector_ops == 32 * 128


def test_stablehlo_multiline_operation_keeps_result_shape(tmp_path: Path) -> None:
    path = tmp_path / "multiline.mlir"
    path.write_text(
        """
module {
  func.func @main(%a: tensor<900x256xf16>, %b: tensor<256x256xf16>) -> tensor<900x256xf16> {
    %0 = stablehlo.dot_general %a, %b
      : (tensor<900x256xf16>, tensor<256x256xf16>) -> tensor<900x256xf16>
    return %0 : tensor<900x256xf16>
  }
}
""",
        encoding="utf-8",
    )
    graph = load_stablehlo(path)
    assert graph.total_arithmetic_ops == 900 * 256 * 256 * 2
