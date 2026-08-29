# H4 analysis: synthesizable M100 orchestration RTL reconstruction

Date: 2026-08-29  
Protocol: `protocol.md`  
Result: **SUPPORTED / PASS**

## Cycle-level performance result

The new model advances CIQ queues, per-functional-unit countdowns, SU producer/consumer counters, instruction acceptance, issue, and completion at clock boundaries. Mini-tensor instructions are delivered at one 256-bit open instruction per four 64-bit ICB flits. Transition fast-forward skips only runs of cycles in which no state transition or input acceptance can occur; resulting cycle numbers are identical to explicit `step()` execution.

| Stage | Paper M100 (ms) | Cycle model (ms) | Absolute error |
|---|---:|---:|---:|
| RegNet | 13.10 | 13.065 | 0.27% |
| FPN | 4.23 | 4.222 | 0.19% |
| BEVFormer | 7.92 | 7.911 | 0.11% |
| TempFusion | 4.47 | 4.622 | 3.40% |
| TrackFormer | 1.27 | 1.307 | 2.93% |
| MapFormer | 1.46 | 1.350 | 7.56% |

- Maximum stage error: **7.56%**.
- Mean stage error: **2.41%**.
- End-to-end critical path: **31.17 ms / 32.08 FPS**.
- FPS error versus the paper's 30 FPS: **6.94%**.

All locked <=10% performance gates remain satisfied without changing `configs/m100.yaml`, workload demands, or paper targets.

## RTL delivered

- Open 256-bit instruction encoding and 64-bit ICB flit contract.
- SU with multi-port counter aggregation and monitor-at-least semantics.
- Multi-level TWU with nested initial/step/final counters and double buffering.
- 2 MiB/32-bank/8-requester HBSM default, round-robin same-bank arbitration, response backpressure, and byte writes.
- Parameterized 8×64×4-dot signed TCU and configurable vector datapath.
- Linear/gather/scatter/fill DMA engine for DTDU/GSDU reconstruction.
- Per-functional-unit CIQs: same-unit instructions remain ordered; independent units issue out of global order when counters release them.
- TPB orchestration, four-TPB cluster with a genuinely shared CSU service, CCB serializer/barrier, DRB multicast, Mesh point-to-point crossbar, 14-cluster NPU, and the integrated `m100_cycle_system`.

## Verification evidence

- Ten self-checking Icarus testbenches pass: SU, TWU, HBSM, TCU/CVU, DMA, dispatcher, ICB/DRB, Mesh, cluster, and full CCB→ICB→NPU system.
- The integrated system issues a command at cycle 6 after ICB serialization and completes at cycle 9.
- Python and RTL replay the same six-instruction dependency program for 13 cycles with **zero mismatches** in accepted, issue mask, done mask, queue count, and six SU counters. A VCD is generated.
- Verilator `-Wall` passes 13 default-parameter tops with zero warnings and zero errors, including the 14×4 NPU and full cycle system.
- Yosys synthesizes 12 core/integration tops. `check` reports no problems, no inferred latches, and no undriven required outputs.
- Eleven parameter checks prove alignment with the disclosed/default architecture: 14×4 TPBs, 2 MiB/32-bank/8-requester HBSM, 32-byte interleave, 8×64×4-dot TCU, and 64-bit ICB.

Yosys uses explicitly reduced configurations for tractable generic-cell statistics (for example, 256-byte HBSM and a two-TPB integration wrapper). Default-scale modules are elaborated and linted by Verilator. These statistics are not process-specific area, frequency, or power claims.

## Reference lineage

- Chipyard 1.5.0 commit `b5d013190d637e634113cb5179f8c8885df1945a`: ready/valid harness structure, explicit clock stepping, cycle counters, VCD, and timeouts.
- `cspool/MLX_dev` commit `21b359d06c4196808a5a2dc40a692478dce99a25`: separation of event and physical cycle evidence, Icarus/Verilator agreement, instruction manifests, and Yosys latch/driver gates.

The implementation is independent M100-specific code. No reference RTL is copied.

## Limitations

- The RTL is a synthesizable functional reconstruction, not Li Auto RTL or a verified prediction of undisclosed pipeline depths.
- TCU/CVU numerical datapaths and HBSM/DMA are tested directly; paper-scale replay uses synthesizable countdown execution shells rather than running complete UniAD tensor values through the full RTL datapath.
- The compact 256-bit instruction is an open test encoding. The paper only states that real instructions are thousands of bits.
- PPA is deliberately unclaimed without a frozen technology library, SRAM macros, place-and-route, and sign-off constraints.

## Evidence files

- Versioned compact result: `results/summary.json`
- Cycle result: `../../artifacts/rtl/cycle_model_results.json`
- Per-cycle co-simulation: `../../artifacts/rtl/cosim_report.json`
- VCD: `../../artifacts/rtl/program_replay.vcd`
- Verilator: `../../artifacts/rtl/lint_summary.json`
- Yosys: `../../artifacts/rtl/synthesis_summary.json`
- Default parameters: `../../artifacts/rtl/parameter_audit.json`

