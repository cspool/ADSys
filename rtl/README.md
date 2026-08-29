# ADSys M100-style RTL reconstruction

This directory is a synthesizable, functional SystemVerilog reconstruction of the mechanisms disclosed by the M100 paper. It is not Li Auto RTL and does not claim undisclosed pipeline timing or process-specific PPA.

## Hierarchy

- `include/m100_defs.svh`, `m100_pkg.sv`: 256-bit open instruction encoding, functional-unit IDs, 64-bit destination mask, dependency/update fields.
- `su/sync_unit.sv`: multi-port counter aggregation and monitor-at-least release.
- `twu/tensor_walker.sv`: nested-loop addresses and double-buffer alternation.
- `hbsm/banked_hbsm.sv`: default 2 MiB, 32 banks, 8 requester ports, 32-byte lines, same-bank round-robin arbitration.
- `compute/`: parameterized 8×64×4-dot TCU and configurable signed vector operations.
- `dma/dma_engine.sv`: linear, gather, scatter, and fill modes.
- `control/`: per-functional-unit CIQs, countdown execution units, and shared cluster CPU service.
- `interconnect/`: deterministic DRB multicast, point-to-point Mesh crossbar, CCB serializer, and ICB receiver.
- `tpb/`, `cluster/`, `ccb/`: TPB orchestration/datapath shell, four-TPB cluster, shared CSU, and CCB barrier.
- `top/m100_npu_top.sv`: default 14 clusters × 4 TPBs.
- `top/m100_cycle_system.sv`: CCB → 64-bit ICB → receiver → NPU end-to-end cycle top.

The compiler bridge in `src/adsys/rtl_bridge.py` lowers space-time mappings into the same bit encoding. `src/adsys/cycle_model.py` is the tick reference used for exact RTL comparison.

## Verification

```bash
./scripts/bootstrap_rtl.sh
make rtl
```

`make rtl` produces:

- ten Icarus self-check logs and a VCD;
- `artifacts/rtl/cosim_report.json` for the 13-cycle exact Python/RTL trace;
- `artifacts/rtl/lint_summary.json` for 13 default-parameter Verilator tops;
- `artifacts/rtl/synthesis_summary.json` for 12 Yosys cores/wrappers;
- `artifacts/rtl/parameter_audit.json` for disclosed default alignment;
- `artifacts/rtl/cycle_model_results.json` for the paper-scale cycle model.

Yosys uses reduced parameters to keep generic-cell expansion tractable; default architecture sizes are linted/elaborated by Verilator. No synthesis cell count is interpreted as M100 silicon area.

