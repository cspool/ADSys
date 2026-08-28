#!/usr/bin/env python3
"""Export a small-weight, full-shape UniAD vertical-slice ONNX graph.

The graph is a structural extraction fixture, not an accuracy model. Node scopes
match the six paper stages and preserve the fixed six-camera 1024x1536 contract.
The paper-scale operation totals remain in configs/uniad_paper.yaml.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper


def _weight(name: str, shape: tuple[int, ...]) -> onnx.TensorProto:
    return numpy_helper.from_array(np.zeros(shape, dtype=np.float16), name=name)


def _i64(name: str, values: list[int]) -> onnx.TensorProto:
    return numpy_helper.from_array(np.asarray(values, dtype=np.int64), name=name)


def build_model() -> onnx.ModelProto:
    camera = helper.make_tensor_value_info("camera", TensorProto.FLOAT16, [6, 3, 1024, 1536])
    previous_bev = helper.make_tensor_value_info("previous_bev", TensorProto.FLOAT16, [40000, 256])
    track_output = helper.make_tensor_value_info("track_output", TensorProto.FLOAT16, [900, 256])
    map_output = helper.make_tensor_value_info("map_output", TensorProto.FLOAT16, [300, 256])
    initializers = [
        _weight("regnet_w", (64, 3, 7, 7)),
        _weight("fpn_w", (256, 64, 1, 1)),
        _weight("bev_w", (256, 256)),
        _weight("track_w", (256, 256)),
        _weight("map_w", (256, 256)),
        _i64("bev_flat_shape", [-1, 256]),
        _i64("bev_starts", [0]),
        _i64("bev_ends", [40000]),
        _i64("track_starts", [0]),
        _i64("track_ends", [900]),
        _i64("map_starts", [0]),
        _i64("map_ends", [300]),
        _i64("slice_axes", [0]),
        _i64("slice_steps", [1]),
    ]
    nodes = [
        helper.make_node(
            "Conv",
            ["camera", "regnet_w"],
            ["regnet_feature"],
            name="RegNet/stem/conv",
            pads=[3, 3, 3, 3],
            strides=[2, 2],
        ),
        helper.make_node("Relu", ["regnet_feature"], ["regnet_relu"], name="RegNet/stem/relu"),
        helper.make_node(
            "Conv", ["regnet_relu", "fpn_w"], ["fpn_feature"], name="FPN/lateral/conv"
        ),
        helper.make_node(
            "Transpose",
            ["fpn_feature"],
            ["fpn_nhwc"],
            name="BEVFormer/layout/transpose",
            perm=[0, 2, 3, 1],
        ),
        helper.make_node(
            "Reshape",
            ["fpn_nhwc", "bev_flat_shape"],
            ["fpn_tokens"],
            name="BEVFormer/layout/reshape",
        ),
        helper.make_node(
            "Slice",
            ["fpn_tokens", "bev_starts", "bev_ends", "slice_axes", "slice_steps"],
            ["bev_queries"],
            name="BEVFormer/query/slice",
        ),
        helper.make_node(
            "MatMul",
            ["bev_queries", "bev_w"],
            ["bev_output"],
            name="BEVFormer/encoder/matmul",
        ),
        helper.make_node(
            "Add",
            ["bev_output", "previous_bev"],
            ["fused_bev"],
            name="TempFusion/temporal/add",
        ),
        helper.make_node(
            "Slice",
            ["fused_bev", "track_starts", "track_ends", "slice_axes", "slice_steps"],
            ["track_queries"],
            name="TrackFormer/query/slice",
        ),
        helper.make_node(
            "MatMul",
            ["track_queries", "track_w"],
            ["track_output"],
            name="TrackFormer/decoder/matmul",
        ),
        helper.make_node(
            "Slice",
            ["fused_bev", "map_starts", "map_ends", "slice_axes", "slice_steps"],
            ["map_queries"],
            name="MapFormer/query/slice",
        ),
        helper.make_node(
            "MatMul",
            ["map_queries", "map_w"],
            ["map_output"],
            name="MapFormer/decoder/matmul",
        ),
    ]
    graph = helper.make_graph(
        nodes,
        "UniAD_M100_vertical_slice",
        [camera, previous_bev],
        [track_output, map_output],
        initializers,
    )
    model = helper.make_model(
        graph,
        producer_name="adsys-open-reconstruction",
        opset_imports=[helper.make_opsetid("", 18)],
    )
    model.doc_string = (
        "Structural ONNX fixture derived from public UniAD v1.0.1 configuration; "
        "not a trained accuracy model."
    )
    onnx.checker.check_model(model)
    return model


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/uniad_vertical_slice.onnx")
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(build_model(), output)
    print(output)


if __name__ == "__main__":
    main()
