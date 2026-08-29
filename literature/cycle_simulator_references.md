# Cycle-simulator and RTL implementation references

## Chipyard / Gemmini

Local source: `/root/chipyard`, inspected at its pinned local Git revision during H4.

Patterns adopted:

- Chipyard's Verilator harness builds a standalone simulator around explicit clock/reset evaluation, optional VCD/FST tracing, assertions, deterministic seeds, and timeouts.
- Gemmini separates load, execute, and store controllers, exposes per-domain cycle counters, and uses ready/valid queues plus bounded stall assertions.
- ADSys applies these patterns as an Icarus/Verilator cycle harness, explicit issue/done/busy accounting, VCD-capable replay, and timeout-based self-checking testbenches. It does not import Chipyard Chisel generators or claim TileLink compatibility.

## MLX_dev

Source: <https://github.com/cspool/MLX_dev.git>  
Inspected commit: `21b359d06c4196808a5a2dc40a692478dce99a25`.

Patterns adopted after source inspection:

- Separate target-informed event models from physicalized per-cycle state and explicitly forbid result-side latency post-processing.
- Require Icarus/Verilator agreement for critical RTL, retain machine-readable instruction manifests, and run Yosys latch/driver checks.
- Distinguish default architectural parameters from reduced synthesis configurations and avoid process-specific PPA claims without a frozen liberty/technology stack.

ADSys independently implements M100-specific SU counters, mini-tensor instruction streams, TWU, banked HBSM, TCU/CVU/DMA, DRB/Mesh/ICB, TPB clusters, and the 14-cluster top. No MLX RTL or simulator source is copied into this repository.

