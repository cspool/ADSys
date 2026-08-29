# Research Log

Chronological, append-only record of decisions and evidence.

| # | Date | Type | Summary |
|---|------|------|---------|
| 1 | 2026-08-28 | bootstrap | The workspace contained only the Chinese objective and a Docker launcher. The referenced `/data3` paper files were absent, so arXiv:2604.17862v1 was retrieved from the public source. Hardware constants and UniAD Table II/III targets were transcribed into `literature/m100.md`. The host exposes two RTX 4090 GPUs, 64 CPU threads, 251 GiB RAM, and an obsolete system Python; project-local Python 3.11 via uv was selected. |
| 2 | 2026-08-28 | inner-loop | Locked H1 before implementation. Built ONNX/StableHLO frontends, public-UniAD source/config inspection, scoped graph extraction, mini-tensor compiler, TPB instruction lowering, and a deterministic multi-resource event simulator. |
| 3 | 2026-08-28 | inner-loop | Initial complete run had 19.06% worst-stage error. Diagnosed an append-only reservation artifact that prevented legal HBSM/TWU events from occupying earlier gaps; replaced it with earliest-gap interval scheduling. |
| 4 | 2026-08-28 | inner-loop | Globally calibrated one CVU effective-throughput parameter across TempFusion, TrackFormer, and MapFormer, minimizing worst-case error. Final H1: max error 6.58%, mean 3.66%, 31.28 FPS vs 30 FPS. All 13 tests and event invariants pass. |
| 5 | 2026-08-28 | inner-loop | Ran 52 exploratory ablations. Sequential→Full latency fell 38.23→31.97 ms (16.4%); SU removed 0.282 ms software-sync work; DRB reduced accounted hierarchy traffic 7.46%. DDR bandwidth has a knee near 192–273 GB/s. |
| 6 | 2026-08-28 | outer-loop | CONCLUDE. RegNet/FPN/BEVFormer are TCU-bound (93.7–99.1%); TempFusion/TrackFormer/MapFormer are CVU-bound (82–98%). Held-out MotionFormer/OccFormer/Planner predict 2.20/5.00/2.02 ms, but no independent M100 truth exists. Generated the final HTML report and evidence bundle. |
| 7 | 2026-08-29 | pivot | User expanded the objective to require RTL. Re-opened the project as H4; current audit found no `rtl/`, testbench, synthesis report, or compiler-to-RTL co-simulation evidence. Existing compiler/simulator and <=10% performance result remain the locked baseline. |
| 8 | 2026-08-29 | inner-loop | Inspected Chipyard 1.5.0 and `cspool/MLX_dev` commit `21b359d...`. Adopted explicit ready/valid stepping, cycle counters/timeouts, dual-simulator agreement, instruction manifests, and synthesis audits; no source was copied. |
| 9 | 2026-08-29 | inner-loop | Implemented tick model and synthesizable SU, TWU, 32-bank HBSM, 8×64×4 TCU, CVU, DMA, per-unit CIQs, shared CSU, DRB/Mesh/ICB, TPB cluster, CCB, 14-cluster NPU, and full cycle-system RTL. |
| 10 | 2026-08-29 | inner-loop | H4 passes. Cycle-model max/mean error 7.56%/2.41%, 32.08 FPS. Ten RTL tests pass; Python/RTL match all fields for 13 cycles; 13 Verilator tops and 12 Yosys tops pass with no warnings/errors, latches, or required-output driver defects. |
| 11 | 2026-08-29 | outer-loop | CONCLUDE. The compiler→mini-tensor RTL instruction→cycle model→SystemVerilog path is closed. Default parameter audit passes 11/11. Reduced Yosys statistics are retained only as synthesizability evidence; official RTL and process PPA remain explicitly unclaimed. |
