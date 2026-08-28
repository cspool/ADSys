# ADSys: an open M100-style UniAD dataflow replica

ADSys implements the paper's core mechanism as source code: ONNX/StableHLO graph ingestion, mini-tensor decomposition, space-time TPB mapping, tensor-level instruction lowering, and a deterministic event simulator for the CCB, TPB clusters, TCU, CVU, DTDU, GSDU/CSU, SU, TWU, HBSM, DDR, Mesh, DRB, and ICB.

This is an evidence-bounded open reconstruction. It is **not** Li Auto's RTL, compiler, profiler, or simulator, and it does not claim access to MindVLA. Every undisclosed value is tagged as inferred or calibrated in configuration and reports.

## Reproduce

```bash
./scripts/bootstrap.sh
make test
make paper
```

`make paper` runs all four policies (`sequential`, `pipeline`, `m100-su`, and `m100-full`), checks the six Table III latency targets, executes the architecture ablations, and writes compact results under `artifacts/` and `experiments/h1_vertical_slice/results/`.

Useful direct commands:

```bash
.venv/bin/adsys inspect-uniad --root .cache/UniAD
.venv/bin/adsys inspect-onnx model.onnx
.venv/bin/adsys inspect-stablehlo module.mlir
.venv/bin/adsys simulate --mode m100-full --trace artifacts/full_trace.jsonl
.venv/bin/adsys evaluate --all-modes --output artifacts/paper_results.json
.venv/bin/adsys ablate --output artifacts/ablations.csv
```

The default workload is the M100 paper's UniAD vertical slice: six 1024×1536 RGB cameras, a RegNet/FPN backbone, BEVFormer/TempFusion, TrackFormer, and MapFormer on eight active clusters. The public UniAD v1.0.1 source is pinned at commit `7903eadbcf5a5592b90990c02ab9ff15ba332129`; its stage-2 configuration is parsed without importing legacy MMCV binaries.

## Evidence boundaries

- `configs/m100.yaml` contains hardware facts and labelled inferences.
- `configs/uniad_paper.yaml` contains source/paper workload demands; it has no target latency fields.
- `configs/paper_targets.yaml` is read only by the evaluator.
- `literature/m100.md` records source facts and calibration assumptions.
- `experiments/h1_vertical_slice/protocol.md` defines the locked pass gate.

