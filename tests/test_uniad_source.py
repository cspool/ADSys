from __future__ import annotations

from pathlib import Path

import pytest

from adsys.uniad_source import PINNED_REVISION, inspect_uniad


@pytest.mark.skipif(not Path(".cache/UniAD").is_dir(), reason="bootstrap has not fetched UniAD")
def test_pinned_uniad_source_manifest() -> None:
    manifest = inspect_uniad(".cache/UniAD")
    assert manifest["expected_revision"] == PINNED_REVISION
    assert manifest["public_backbone"] == "ResNet"
    assert manifest["paper_backbone_override"] == "RegNet"
    assert manifest["neck"] == "FPN"
    assert manifest["num_queries"] == 900
    assert manifest["bev_shape"] == [200, 200]
    assert manifest["forward_stage_order"] == [
        "tracking/bev",
        "mapping",
        "motion",
        "occupancy",
        "planning",
    ]
