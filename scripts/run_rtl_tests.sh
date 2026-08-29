#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." >/dev/null 2>&1 && pwd -P)"
BUILD_DIR="${PROJECT_DIR}/artifacts/rtl/build"
LOG_DIR="${PROJECT_DIR}/artifacts/rtl/logs"
mkdir -p "${BUILD_DIR}" "${LOG_DIR}"
cd "${PROJECT_DIR}"

run_tb() {
  local top="$1"
  shift
  iverilog -g2012 -I rtl -s "${top}" -o "${BUILD_DIR}/${top}.vvp" "$@"
  vvp "${BUILD_DIR}/${top}.vvp" | tee "${LOG_DIR}/${top}.log"
  rg -q "PASS ${top}" "${LOG_DIR}/${top}.log"
}

run_tb tb_sync_unit rtl/su/sync_unit.sv rtl/tb/tb_sync_unit.sv
run_tb tb_tensor_walker rtl/twu/tensor_walker.sv rtl/tb/tb_tensor_walker.sv
run_tb tb_hbsm rtl/hbsm/banked_hbsm.sv rtl/tb/tb_hbsm.sv
run_tb tb_compute \
  rtl/compute/tcu_dot_array.sv rtl/compute/configurable_vector_unit.sv \
  rtl/tb/tb_compute.sv
run_tb tb_dma rtl/dma/dma_engine.sv rtl/tb/tb_dma.sv
run_tb tb_dispatcher rtl/control/instruction_dispatcher.sv rtl/tb/tb_dispatcher.sv
run_tb tb_interconnect \
  rtl/interconnect/ccb_icb_serializer.sv rtl/interconnect/icb_receiver.sv \
  rtl/interconnect/drb_broadcast.sv rtl/tb/tb_interconnect.sv
run_tb tb_mesh rtl/interconnect/mesh_crossbar.sv rtl/tb/tb_mesh.sv

rtl_cluster_sources=(
  rtl/su/sync_unit.sv
  rtl/twu/tensor_walker.sv
  rtl/hbsm/banked_hbsm.sv
  rtl/control/instruction_dispatcher.sv
  rtl/control/latency_unit.sv
  rtl/control/shared_service_unit.sv
  rtl/tpb/tpb_orchestrator.sv
  rtl/tpb/tensor_processing_block.sv
  rtl/cluster/tpb_cluster.sv
)
run_tb tb_cluster "${rtl_cluster_sources[@]}" rtl/tb/tb_cluster.sv
run_tb tb_cycle_system \
  "${rtl_cluster_sources[@]}" \
  rtl/top/m100_npu_top.sv rtl/interconnect/ccb_icb_serializer.sv \
  rtl/interconnect/icb_receiver.sv rtl/ccb/ccb_control.sv \
  rtl/top/m100_cycle_system.sv rtl/tb/tb_cycle_system.sv

.venv/bin/python scripts/generate_rtl_vectors.py --output-dir artifacts/rtl
iverilog -g2012 -I rtl -s tb_program_replay \
  -o "${BUILD_DIR}/tb_program_replay.vvp" \
  rtl/su/sync_unit.sv rtl/control/instruction_dispatcher.sv \
  rtl/control/latency_unit.sv rtl/tpb/tpb_orchestrator.sv \
  rtl/tb/tb_program_replay.sv
vvp "${BUILD_DIR}/tb_program_replay.vvp" \
  "+PROGRAM=${PROJECT_DIR}/artifacts/rtl/program.memh" +COUNT=6 \
  "+VCD=${PROJECT_DIR}/artifacts/rtl/program_replay.vcd" \
  | tee "${LOG_DIR}/tb_program_replay.log"
.venv/bin/python scripts/compare_rtl_trace.py \
  --expected artifacts/rtl/expected_trace.json \
  --rtl-log "${LOG_DIR}/tb_program_replay.log" \
  --output artifacts/rtl/cosim_report.json

.venv/bin/python - <<'PY'
import json
from pathlib import Path

root = Path("artifacts/rtl/logs")
tests = [
    "tb_sync_unit", "tb_tensor_walker", "tb_hbsm", "tb_compute",
    "tb_dma", "tb_dispatcher", "tb_interconnect", "tb_mesh", "tb_cluster",
    "tb_cycle_system",
]
report = {
    "pass": all(f"PASS {name}" in (root / f"{name}.log").read_text() for name in tests),
    "unit_tests": tests,
    "cosim": json.loads(Path("artifacts/rtl/cosim_report.json").read_text()),
}
Path("artifacts/rtl/rtl_test_summary.json").write_text(
    json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
if not report["pass"] or not report["cosim"]["pass"]:
    raise SystemExit(1)
print(json.dumps(report, sort_keys=True))
PY
