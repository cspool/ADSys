# H4 protocol: synthesizable M100 orchestration RTL reconstruction

Status: **locked before RTL implementation/results**  
Type: **confirmatory**  
Date: 2026-08-29

## Hypothesis

A parameterized, synthesizable SystemVerilog reconstruction can implement the disclosed M100 orchestration contract and match the Python reference for instruction dispatch, producer/consumer synchronization, tensor address walking, HBSM banking/arbitration, compute/vector datapaths, DMA movement, and TPB-cluster integration, without changing the already locked performance calibration.

## Evidence boundary

- This is an open functional RTL reconstruction, not Li Auto RTL, timing closure, PPA sign-off, or a claim about undisclosed microarchitecture.
- Default architectural parameters must match disclosed paper values where available: 14 clusters, four TPBs/cluster, 2 MiB HBSM/TPB, 32 banks, eight requesters, 32-byte interleave, 8×64×4-dot TCU, and 64-bit/cycle ICB.
- Small parameter overrides may be used in fast unit tests, but default-size modules must elaborate and pass lint/synthesis.
- The existing M100 latency calibration and workload demands are frozen. RTL work may not edit target latencies or tune simulator performance parameters.

## Required RTL

1. Shared package/instruction encoding with functional-unit opcode, dependency counter, expected value, update counter, work/transfer length, and destination mask.
2. Synchronization Unit with software-selected update/monitor counters and monitor-at-least semantics.
3. Nested-loop Tensor Walker with configurable initial/step/final values and double-buffer offset.
4. Banked HBSM with address interleaving, per-bank round-robin arbitration, byte-write enables, and deterministic response routing.
5. Parameterized TCU dot-product array and configurable vector pipeline datapaths.
6. DTDU/GSDU-style DMA engine with linear/gather/scatter addressing and completion signaling.
7. Loosely ordered dispatcher: ready instructions may issue out of global order, while earlier instructions targeting the same functional unit cannot be bypassed.
8. TPB execution shell, four-TPB cluster with shared CPU service, CCB instruction source/barrier, ICB chain, DRB broadcast, and Mesh point-to-point reconstruction.
9. NPU top-level defaulting to 14 clusters and four TPBs per cluster.

## Verification gates

- `iverilog`/`vvp` or Verilator simulation passes self-checking tests for SU, TWU, HBSM, TCU/CVU, DMA, dispatcher ordering, buses, and integrated TPB cluster.
- Python compiler emits deterministic RTL instruction/vector files; RTL replay matches Python expected issue/completion/counter traces exactly.
- Verilator `--lint-only -Wall` passes the complete RTL file list with no fatal diagnostics.
- Yosys synthesizes all core modules and an integration wrapper with zero inferred latches and no undriven required outputs; reports are saved.
- Default parameter audit proves alignment with `configs/m100.yaml` and the paper evidence ledger.
- Existing Python tests and paper performance gate remain green: six-stage max error <=10%, mean <=7%, FPS error <=10%.

## Exploratory outputs

- RTL cycle counts and synthesized generic-cell statistics are exploratory. They are not used to claim process-specific M100 area, frequency, or power.
- Any reduced-size test configuration must be clearly distinguished from default architectural parameters.

