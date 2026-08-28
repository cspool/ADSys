from __future__ import annotations

from adsys.config import load_hardware
from adsys.twu import LoopLevel, TensorWalker, bank_efficiency, hbsm_bank


def test_disclosed_tcu_geometry_matches_derived_peak() -> None:
    hardware, _, provenance = load_hardware("configs/m100.yaml")
    assert (
        hardware.tcu_ops_per_cycle
        == hardware.tcu_rows * hardware.tcu_columns * hardware.tcu_dot_width * 2
    )
    assert hardware.active_tpbs == 32
    assert 188.0 < hardware.peak_tops < 189.0
    assert provenance["clusters"] == "disclosed"
    assert provenance["clock_ghz"] == "calibrated"


def test_paper_three_level_twu_pattern() -> None:
    walker = TensorWalker(
        (
            LoopLevel(0, 500, 2000),
            LoopLevel(0, 20, 400),
            LoopLevel(0, 3, 12),
        )
    )
    addresses = walker.addresses()
    assert len(addresses) == 5 * 21 * 5
    assert addresses[:5] == [0, 3, 6, 9, 12]
    assert addresses[-1] == 2412
    doubled = walker.double_buffered_addresses(2, 4096)
    assert doubled[len(addresses)] == 4096


def test_hbsm_bank_mapping_and_efficiency() -> None:
    assert hbsm_bank(0) == 0
    assert hbsm_bank(32) == 1
    assert hbsm_bank(32 * 32) == 0
    assert bank_efficiency(64, 96, 32, 32) == 1.0
