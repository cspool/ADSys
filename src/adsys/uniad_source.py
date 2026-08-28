from __future__ import annotations

import ast
import hashlib
import runpy
from pathlib import Path
from typing import Any

PINNED_REVISION = "7903eadbcf5a5592b90990c02ab9ff15ba332129"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _types(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        if isinstance(value.get("type"), str):
            found.append(value["type"])
        for nested in value.values():
            found.extend(_types(nested))
    elif isinstance(value, (list, tuple)):
        for nested in value:
            found.extend(_types(nested))
    return found


def _forward_call_order(detector_path: Path) -> list[str]:
    tree = ast.parse(detector_path.read_text(encoding="utf-8"), filename=str(detector_path))
    target: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "forward_test"
        ):
            target = node
            break
    if target is None:
        return []
    calls: list[tuple[int, str]] = []
    for node in ast.walk(target):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        if (
            isinstance(owner, ast.Attribute)
            and isinstance(owner.value, ast.Name)
            and owner.value.id == "self"
        ):
            calls.append((node.lineno, owner.attr))
        elif isinstance(owner, ast.Name) and owner.id == "self":
            calls.append((node.lineno, node.func.attr))
    aliases = {
        "simple_test_track": "tracking/bev",
        "seg_head": "mapping",
        "motion_head": "motion",
        "occ_head": "occupancy",
        "planning_head": "planning",
    }
    result: list[str] = []
    for _, name in sorted(calls):
        canonical = aliases.get(name)
        if canonical and canonical not in result:
            result.append(canonical)
    return result


def inspect_uniad(root: str | Path) -> dict[str, Any]:
    root_path = Path(root).resolve()
    config_path = root_path / "projects/configs/stage2_e2e/base_e2e.py"
    detector_path = root_path / "projects/mmdet3d_plugin/uniad/detectors/uniad_e2e.py"
    if not config_path.is_file() or not detector_path.is_file():
        raise FileNotFoundError(f"not a UniAD v1 source tree: {root_path}")
    namespace = runpy.run_path(str(config_path))
    model = namespace["model"]
    track = model["pts_bbox_head"]
    transformer = track["transformer"]
    manifest = {
        "source_root": str(root_path),
        "expected_revision": PINNED_REVISION,
        "config": str(config_path.relative_to(root_path)),
        "config_sha256": _sha256(config_path),
        "detector_sha256": _sha256(detector_path),
        "public_backbone": model["img_backbone"]["type"],
        "paper_backbone_override": "RegNet",
        "neck": model["img_neck"]["type"],
        "num_queries": model["num_query"],
        "bev_shape": [track["bev_h"], track["bev_w"]],
        "embed_dims": transformer["embed_dims"],
        "bev_encoder_layers": transformer["encoder"]["num_layers"],
        "track_decoder_layers": transformer["decoder"]["num_layers"],
        "motion_decoder_layers": model["motion_head"]["transformerlayers"]["num_layers"],
        "occupancy_decoder_layers": model["occ_head"]["transformer_decoder"]["num_layers"],
        "planning_steps": namespace["planning_steps"],
        "forward_stage_order": _forward_call_order(detector_path),
        "registered_module_types": sorted(set(_types(model))),
    }
    return manifest
