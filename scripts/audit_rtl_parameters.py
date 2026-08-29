#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml


def contains_parameter(path: str, name: str, expected: str) -> bool:
    text = Path(path).read_text(encoding="utf-8")
    pattern = rf"parameter\s+integer\s+{re.escape(name)}\s*=\s*{re.escape(expected)}"
    return re.search(pattern, text) is not None


def contains_macro(path: str, name: str, expected: int) -> bool:
    text = Path(path).read_text(encoding="utf-8")
    return re.search(rf"`define\s+{re.escape(name)}\s+{expected}\b", text) is not None


def main() -> None:
    config = yaml.safe_load(Path("configs/m100.yaml").read_text(encoding="utf-8"))["architecture"]

    def value(name: str) -> object:
        return config[name]["value"]

    checks = {
        "clusters_14": contains_parameter("rtl/top/m100_npu_top.sv", "CLUSTERS", "14")
        and value("clusters") == 14,
        "tpbs_per_cluster_4": contains_parameter("rtl/top/m100_npu_top.sv", "TPBS_PER_CLUSTER", "4")
        and value("tpb_per_cluster") == 4,
        "hbsm_2mib": contains_parameter("rtl/hbsm/banked_hbsm.sv", "TOTAL_BYTES", "2*1024*1024")
        and value("hbsm_mib_per_tpb") == 2,
        "hbsm_32_banks": contains_parameter("rtl/hbsm/banked_hbsm.sv", "BANKS", "32")
        and value("hbsm_banks") == 32,
        "hbsm_8_requesters": contains_parameter("rtl/hbsm/banked_hbsm.sv", "REQUESTERS", "8")
        and value("hbsm_requester_ports") == 8,
        "hbsm_32byte_line": contains_parameter("rtl/hbsm/banked_hbsm.sv", "DATA_W", "256")
        and value("hbsm_interleave_bytes") == 32,
        "tcu_8x64x4": contains_parameter("rtl/compute/tcu_dot_array.sv", "ROWS", "8")
        and contains_parameter("rtl/compute/tcu_dot_array.sv", "COLS", "64")
        and contains_parameter("rtl/compute/tcu_dot_array.sv", "DOT", "4")
        and value("tcu_rows") == 8
        and value("tcu_columns") == 64
        and value("tcu_dot_width") == 4,
        "tcu_4096_ops_per_cycle": value("tcu_ops_per_cycle")
        == value("tcu_rows") * value("tcu_columns") * value("tcu_dot_width") * 2,
        "icb_64bit_flit": contains_parameter("rtl/ccb/ccb_control.sv", "FLIT_W", "64")
        and value("icb_bits_per_cycle") == 64,
        "instruction_256bit_open_encoding": contains_macro(
            "rtl/include/m100_defs.svh", "M100_INSTR_W", 256
        ),
        "destination_mask_64bit": contains_macro("rtl/include/m100_defs.svh", "M100_DEST_W", 64),
    }
    report = {
        "pass": all(checks.values()),
        "checks": checks,
        "disclosed_defaults": {
            "clusters": value("clusters"),
            "tpbs_per_cluster": value("tpb_per_cluster"),
            "hbsm_mib_per_tpb": value("hbsm_mib_per_tpb"),
            "hbsm_banks": value("hbsm_banks"),
            "hbsm_requesters": value("hbsm_requester_ports"),
            "tcu_geometry": [value("tcu_rows"), value("tcu_columns"), value("tcu_dot_width")],
            "icb_bits_per_cycle": value("icb_bits_per_cycle"),
        },
        "inferred_open_encoding_bits": 256,
    }
    output = Path("artifacts/rtl/parameter_audit.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
