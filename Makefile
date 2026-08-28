.PHONY: bootstrap test lint paper simulate ablate graph-artifacts clean

bootstrap:
	./scripts/bootstrap.sh

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests

simulate:
	mkdir -p artifacts
	.venv/bin/adsys simulate --mode m100-full --trace artifacts/full_trace.jsonl

graph-artifacts:
	mkdir -p artifacts
	.venv/bin/python scripts/export_representative_uniad_onnx.py --output artifacts/uniad_vertical_slice.onnx
	.venv/bin/adsys profile-graph --onnx artifacts/uniad_vertical_slice.onnx --scopes RegNet,FPN,BEVFormer,TempFusion,TrackFormer,MapFormer --output artifacts/onnx_stage_profiles.json
	.venv/bin/adsys profile-graph --stablehlo examples/attention.mlir --output artifacts/stablehlo_stage_profile.json

paper: graph-artifacts
	mkdir -p artifacts experiments/h1_vertical_slice/results
	.venv/bin/adsys calibrate --output artifacts/calibration.json
	.venv/bin/adsys evaluate --all-modes --output artifacts/paper_results.json
	.venv/bin/adsys ablate --output artifacts/ablations.csv
	.venv/bin/adsys report --results artifacts/paper_results.json --ablations artifacts/ablations.csv --output artifacts/report.html
	cp artifacts/paper_results.json experiments/h1_vertical_slice/results/summary.json

clean:
	rm -rf build dist htmlcov .pytest_cache .ruff_cache
