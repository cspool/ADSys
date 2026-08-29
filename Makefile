.PHONY: bootstrap test lint paper simulate ablate graph-artifacts rtl rtl-test rtl-lint rtl-synth cycle clean

bootstrap:
	./scripts/bootstrap.sh

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests scripts

rtl: rtl-test rtl-lint rtl-synth cycle
	.venv/bin/python scripts/package_rtl_results.py

rtl-test:
	./scripts/run_rtl_tests.sh

rtl-lint:
	.venv/bin/python scripts/run_rtl_lint.py

rtl-synth:
	.venv/bin/python scripts/run_rtl_synthesis.py

cycle:
	mkdir -p artifacts/rtl
	.venv/bin/adsys cycle-sim --output artifacts/rtl/cycle_model_results.json
	.venv/bin/python scripts/audit_rtl_parameters.py

simulate:
	mkdir -p artifacts
	.venv/bin/adsys simulate --mode m100-full --trace artifacts/full_trace.jsonl

graph-artifacts:
	mkdir -p artifacts
	.venv/bin/python scripts/export_representative_uniad_onnx.py --output artifacts/uniad_vertical_slice.onnx
	.venv/bin/adsys profile-graph --onnx artifacts/uniad_vertical_slice.onnx --scopes RegNet,FPN,BEVFormer,TempFusion,TrackFormer,MapFormer --output artifacts/onnx_stage_profiles.json
	.venv/bin/adsys profile-graph --stablehlo examples/attention.mlir --output artifacts/stablehlo_stage_profile.json

paper: graph-artifacts rtl
	mkdir -p artifacts experiments/h1_vertical_slice/results
	.venv/bin/adsys calibrate --output artifacts/calibration.json
	.venv/bin/adsys evaluate --all-modes --output artifacts/paper_results.json
	.venv/bin/adsys ablate --output artifacts/ablations.csv
	.venv/bin/adsys simulate --mode m100-full --include-held-out --output artifacts/held_out_predictions.json
	.venv/bin/adsys simulate --stage BEVFormer --mode m100-full --trace artifacts/bevformer_tpb_trace.jsonl --mapping artifacts/bevformer_mapping.json --output artifacts/bevformer_summary.json
	.venv/bin/adsys report --results artifacts/paper_results.json --ablations artifacts/ablations.csv --output artifacts/report.html
	.venv/bin/adsys report --results artifacts/paper_results.json --ablations artifacts/ablations.csv --output to_human/m100_uniad_reproduction.html
	cp artifacts/paper_results.json experiments/h1_vertical_slice/results/summary.json

clean:
	rm -rf build dist htmlcov .pytest_cache .ruff_cache
