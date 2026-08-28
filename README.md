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

The locked run passes with 6.58% maximum stage error, 3.66% mean stage error, and 31.28 simulated FPS versus the paper's 30 FPS. The self-contained report is [to_human/m100_uniad_reproduction.html](to_human/m100_uniad_reproduction.html).

Useful direct commands:

```bash
.venv/bin/adsys inspect-uniad --root .cache/UniAD
.venv/bin/adsys inspect-onnx model.onnx
.venv/bin/adsys inspect-stablehlo module.mlir
.venv/bin/adsys profile-graph --onnx model.onnx --scopes RegNet,FPN,BEVFormer,TempFusion,TrackFormer,MapFormer
.venv/bin/adsys calibrate --output artifacts/calibration.json
.venv/bin/adsys simulate --mode m100-full --trace artifacts/full_trace.jsonl
.venv/bin/adsys evaluate --all-modes --output artifacts/paper_results.json
.venv/bin/adsys ablate --output artifacts/ablations.csv
```

The default workload is the M100 paper's UniAD vertical slice: six 1024×1536 RGB cameras, a RegNet/FPN backbone, BEVFormer/TempFusion, TrackFormer, and MapFormer on eight active clusters. The public UniAD v1.0.1 source is pinned at commit `7903eadbcf5a5592b90990c02ab9ff15ba332129`; its stage-2 configuration is parsed without importing legacy MMCV binaries.

`scripts/export_representative_uniad_onnx.py` produces a full-input-shape structural graph with the six named source scopes. It validates graph extraction and lowering but is not a trained accuracy model. Paper-scale simulation uses the published Table-II operation totals plus source-derived phase/data demands. MotionFormer, OccFormer, and Planner are excluded from calibration and emitted as held-out predictions.

## Locked results

| Stage | Paper M100 (ms) | ADSys (ms) | Absolute error |
|---|---:|---:|---:|
| RegNet | 13.10 | 13.186 | 0.66% |
| FPN | 4.23 | 4.294 | 1.51% |
| BEVFormer | 7.92 | 8.441 | 6.58% |
| TempFusion | 4.47 | 4.665 | 4.35% |
| TrackFormer | 1.27 | 1.318 | 3.78% |
| MapFormer | 1.46 | 1.386 | 5.07% |

The predicted full perception critical path is 31.97 ms / 31.28 FPS. Sequential execution is 38.23 ms; mini-tensor pipelining plus full orchestration reduces it by 16.4%. SU removes 0.282 ms of modeled software synchronization work (mostly overlapped), and DRB cuts accounted hierarchy traffic by 7.46% at the paper bandwidth.

## Evidence boundaries

- `configs/m100.yaml` contains hardware facts and labelled inferences.
- `configs/uniad_paper.yaml` contains source/paper workload demands; it has no target latency fields.
- `configs/paper_targets.yaml` is read only by the evaluator.
- `literature/m100.md` records source facts and calibration assumptions.
- `experiments/h1_vertical_slice/protocol.md` defines the locked pass gate.
- `experiments/h1_vertical_slice/analysis.md` separates confirmatory results from exploratory ablations and held-out predictions.
- `artifacts/bevformer_tpb_trace.jsonl` and `artifacts/bevformer_mapping.json` are regenerated event/mapping evidence (ignored by Git because the trace is large).
