# Research Findings

## Research Question

Can a transparent, source-level implementation of M100-style mini-tensor orchestration reproduce the paper's UniAD module latencies within 10%, while exposing the causal contribution of explicit data movement and synchronization?

## Current Understanding

M100's central mechanism is not a novel arithmetic primitive alone. It is a compiler/runtime contract that partitions tensors into mini-tensors, maps graph operators spatially across TPBs, and lets TCU, CVU, DMA, and CPU units execute a loosely ordered instruction stream when HBSM data and SU counters become ready. CCB DMA, Mesh/DRB, banked HBSM, and double-buffered TWUs allow data movement to overlap compute.

The paper discloses enough structure for an evidence-bounded open simulator, but not enough for an official replica. The implementation must therefore distinguish disclosed constants, inferred parameters, and calibrated parameters in machine-readable configuration and reports.

## Key Results

No experiment has been run yet. A useful dimensional cross-check is already available: 8 active clusters contain 32 TPBs. Each TPB's 8×64 array performs four-element dot products, or 4,096 arithmetic operations/cycle. At an inferred 1.44 GHz, peak throughput is 188.74 TOPS; the paper's BEVFormer point is 1,492.9 GFLOP / 7.92 ms = 188.50 TOPS. This makes a single global clock calibration plausible.

## Patterns and Insights

- RegNet/FPN and transformer subgraphs cannot share one flat utilization constant; shape, vector work, data movement, and dependency depth must be represented explicitly.
- Table III is a final-system calibration target. Sequential/Pipeline/M100-SU ablations are predictions because the paper does not publish those values.

## Lessons and Constraints

- Do not claim official RTL, simulator behavior, or MindVLA reproduction.
- Do not use the target latency as an execution-time lookup. Targets may only be consumed by the calibration/evaluation layer.
- Keep paper-calibrated workloads separate from held-out source-derived workloads.

## Open Questions

- Can public UniAD source be exported to ONNX on current CUDA/PyTorch without legacy MMCV binaries?
- What inferred CVU/DTDU/GSDU throughput values jointly explain TrackFormer and MapFormer?
- How sensitive is end-to-end FPS to mini-tensor size and HBSM bank conflicts?

## Optimization Trajectory

The first confirmatory run is pending.

