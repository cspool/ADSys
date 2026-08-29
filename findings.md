# Research Findings

## Research Question

Can a transparent, source-level implementation of M100-style mini-tensor orchestration reproduce the paper's UniAD module latencies within 10%, while exposing the causal contribution of explicit data movement and synchronization?

## Current Understanding

M100's central mechanism is not a novel arithmetic primitive alone. It is a compiler/runtime contract that partitions tensors into mini-tensors, maps graph operators spatially across TPBs, and lets TCU, CVU, DMA, and CPU units execute a loosely ordered instruction stream when HBSM data and SU counters become ready. CCB DMA, Mesh/DRB, banked HBSM, and double-buffered TWUs allow data movement to overlap compute.

The same contract now exists at three levels: an end-to-end event model, a tick-accurate state machine over compiler-emitted mini-tensor instructions, and synthesizable RTL. Per-functional-unit CIQs make the ordering rule structural: the head of one unit cannot be bypassed, while other units can issue independently when SU counters release them.

The paper discloses enough structure for an evidence-bounded open simulator, but not enough for an official replica. ADSys therefore separates disclosed, derived, inferred, and calibrated values in machine-readable configuration. The simulator never imports the target-latency file; only the evaluator and the one-parameter calibration tool do.

## Key Results

The locked six-stage run passes: maximum absolute percentage error is 6.58%, mean error is 3.66%, and simulated throughput is 31.28 FPS versus the paper's 30 FPS (4.26% error). Stage errors are RegNet 0.66%, FPN 1.51%, BEVFormer 6.58%, TempFusion 4.35%, TrackFormer 3.78%, and MapFormer 5.07%.

Eight active clusters contain 32 TPBs. Each TPB's 8×64 array performs four-element dot products, or 4,096 arithmetic operations/cycle. At the inferred 1.44 GHz clock, peak throughput is 188.74 TOPS; the paper's BEVFormer point is 188.50 TOPS. A shared effective CVU rate of 108 ops/cycle minimizes worst-case error across all three vector-heavy calibrated stages.

The final BEVFormer evidence contains 640 mini-tensors, six phases, 192 tensor instructions, and 32,384 events, including explicit ICB, CCB-DMA/DDR, DRB, HBSM/TWU, TCU, CVU, GSDU, and SU events. Causality, dependencies, and per-lane exclusivity are checked for every event.

The cycle-level model independently replays per-mini-tensor instructions and reaches 7.56% maximum / 2.41% mean stage error, with 32.08 FPS. Ten RTL testbenches, a 13-cycle zero-mismatch Python/RTL replay, 13 warning-free Verilator tops, 12 latch-free Yosys tops, and 11 default-parameter checks all pass.

## Patterns and Insights

- RegNet/FPN and transformer subgraphs cannot share one flat utilization constant; shape, vector work, data movement, and dependency depth must be represented explicitly.
- Table III is a final-system calibration target. Sequential/Pipeline/M100-SU ablations are predictions because the paper does not publish those values.
- RegNet, FPN, and BEVFormer are TCU-bound at 99.1%, 98.3%, and 93.7% utilization. TempFusion, TrackFormer, and MapFormer are CVU-bound at roughly 98%, 82%, and 90%.
- Sequential→M100-Full reduces the critical path from 38.23 to 31.97 ms (16.4%). SU removes 0.282 ms of software synchronization accounting but most of it overlaps useful work. DRB leaves compute-bound latency almost unchanged while reducing accounted hierarchy traffic by 7.46%.
- DDR scaling shows diminishing returns beyond 192–273 GB/s; 64 GB/s raises latency to about 37.97 ms. Increasing active clusters from 8 to 14 predicts 31.28→46.1 FPS if the clusters are not reserved for cockpit tasks.
- The held-out prediction path estimates MotionFormer 2.20 ms, OccFormer 5.00 ms, Planner 2.02 ms, and the nine-stage critical path at 24.28 FPS. These values are predictions, not validated M100 results.
- Tensor-level dependency counters must be incremented per mini-tensor rather than only at whole-tensor completion; this is what lets TCU/CVU/DMA phases overlap in the tick model while preserving correctness.
- A per-functional-unit CIQ is both simpler to synthesize and a closer realization of the paper's ordering rule than compacting a global queue every cycle.

## Lessons and Constraints

- Do not claim official RTL, simulator behavior, or MindVLA reproduction.
- Do not use the target latency as an execution-time lookup. Targets may only be consumed by the calibration/evaluation layer.
- Keep paper-calibrated workloads separate from held-out source-derived workloads.
- Resource queues must reserve the earliest legal interval, not append blindly; otherwise pre-booked later HBSM writes create artificial pipeline bubbles.
- A lower synchronization overhead does not necessarily reduce the critical path by the same amount because orchestration overlaps most of that work.
- Default architecture elaboration and synthesis statistics serve different purposes: Verilator checks the disclosed 14×4/2 MiB defaults, while small Yosys configurations prove synthesizability without pretending generic cells are M100 PPA.

## Open Questions

- Can the full trained UniAD checkpoint be exported without legacy MMCV custom-op binaries and validated on nuScenes inputs?
- Can independent M100 or cycle-accurate open-hardware measurements validate the held-out prediction/planning stages?
- Energy/area validation still requires technology-specific CACTI/Accelergy inputs not disclosed by the paper.
- Complete bit-accurate UniAD inference through TCU/CVU/HBSM RTL remains beyond the performance replay, which uses synthesizable countdown shells after separately validating numerical datapaths.

## Optimization Trajectory

Worst-stage error improved from 19.06% in the first complete run to 9.99% after interval scheduling/shared calibration, then to 6.58% in the fixed final model. The final reduction came from correcting resource semantics and applying one shared CVU parameter, not per-stage latency lookup.

The later H4 cycle model, using the frozen configuration, achieves 7.56% worst-stage error and closes exact Python/RTL behavior for the microarchitecture state transition path.
