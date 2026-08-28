# H1 protocol: M100 UniAD vertical slice

Status: **locked before implementation/results**  
Type: **confirmatory**  
Date: 2026-08-28

## Hypothesis

A discrete-event implementation of the disclosed M100 dataflow contract can reproduce every M100 UniAD module latency in Table III within 10% using a single global clock calibration and resource/shape efficiency terms shared across workloads.

## Inputs

1. Hardware constants transcribed in `literature/m100.md`.
2. Public UniAD stage DAG and the fixed six-camera 1024×1536 configuration.
3. Table II operation totals as workload-level validation checks, not execution-time values.
4. Table III latency targets, consumed only by the evaluator after simulation.

## Required implementation path

1. Parse ONNX and textual StableHLO into a common tensor/operator graph.
2. Partition tensors into configurable mini-tensors and emit a space-time mapping.
3. Lower mapped operators into TPB instructions/events for CCB DMA, ICB, Mesh/DRB, HBSM/TWU, TCU, CVU, DTDU, GSDU/CSU, and SU.
4. Execute the events with resource queues, functional-unit order, data dependencies, producer/consumer counters, HBSM banking, and explicit transfers.
5. Support `sequential`, `pipeline`, `m100-su`, and `m100-full` policies using the same workload and hardware configuration.
6. Export event traces, stage summaries, utilization, traffic, synchronization wait, FPS, and a timeline.

## Calibration boundary

- The simulator package must not import the target-latency file.
- One NPU clock (`1.44 GHz`, inferred from the disclosed TCU and BEVFormer dimensions) is fixed before evaluation.
- Unit throughputs/latencies missing from the paper must be machine-readable and provenance-labelled.
- Shape efficiency may be computed from tile padding, dependency depth, bank conflicts, and explicit vector/data-movement demand. It may not be a target-latency lookup.
- Any later data-fitted term must be shared across at least two workloads and reported as calibrated.

## Primary metric and pass condition

For each of RegNet, FPN, BEVFormer, TempFusion, TrackFormer, and MapFormer:

`absolute_percentage_error = abs(simulated_ms - paper_ms) / paper_ms * 100`

H1 passes only if:

- maximum absolute percentage error ≤ 10%; and
- mean absolute percentage error ≤ 7%; and
- no NaN/Inf, negative duration, causality violation, resource overlap violation, or unsatisfied SU counter remains.

## Mechanism checks

- HBSM/DRB traffic accounting conserves bytes at graph boundaries.
- Each consumer mini-tensor starts after its producer data-ready event or declared streaming threshold.
- Per-functional-unit instruction order is preserved.
- `m100-full` must reduce end-to-end latency and synchronization wait relative to `sequential` on the same graph.
- Disabling DRB must increase replicated weight traffic for fan-out/broadcast workloads.
- Reducing active clusters must not improve compute-bound latency.

## Exploratory outputs

After the confirmatory run, the same simulator will sweep mini-tensor size, active clusters, SU, DRB, HBSM capacity/banks, DMA bandwidth, and DDR bandwidth. These ablations are exploratory because the paper publishes no matching values.

