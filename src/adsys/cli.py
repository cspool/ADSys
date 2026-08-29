from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .calibrate import calibrate_cvu
from .compiler import ExecutionMode, compile_stage
from .config import load_hardware
from .cycle_evaluate import evaluate_cycle_model, simulate_cycle_stage
from .evaluate import (
    DEFAULT_HARDWARE,
    DEFAULT_TARGETS,
    DEFAULT_WORKLOAD,
    run_ablations,
    run_paper_evaluation,
    write_csv,
    write_json,
)
from .frontends import load_onnx, load_stablehlo
from .graph_profile import graph_to_stage, scoped_workload_from_graph, stage_profile_dict
from .report import build_report
from .simulator import EventSimulator
from .uniad_source import inspect_uniad
from .workload import load_workload


def _graph_summary(graph: Any) -> dict[str, Any]:
    return {
        "name": graph.name,
        "inputs": graph.inputs,
        "outputs": graph.outputs,
        "operators": len(graph.ops),
        "tensors": len(graph.tensors),
        "arithmetic_gops": graph.total_arithmetic_ops / 1e9,
        "vector_gops": graph.total_vector_ops / 1e9,
        "io_mib": graph.total_io_bytes / 1024**2,
        "resource_counts": graph.resource_counts(),
        "metadata": graph.metadata,
    }


def _emit(value: Any, output: str | None = None) -> None:
    rendered = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def _common_paths(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--hardware", default=str(DEFAULT_HARDWARE))
    parser.add_argument("--workload", default=str(DEFAULT_WORKLOAD))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adsys", description="M100-style orchestrated-dataflow simulator"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    uniad = subparsers.add_parser(
        "inspect-uniad", help="extract public UniAD source/config metadata"
    )
    uniad.add_argument("--root", required=True)
    uniad.add_argument("--output")

    onnx_parser = subparsers.add_parser("inspect-onnx", help="parse and summarize an ONNX graph")
    onnx_parser.add_argument("path")
    onnx_parser.add_argument("--output")

    hlo_parser = subparsers.add_parser("inspect-stablehlo", help="parse textual StableHLO")
    hlo_parser.add_argument("path")
    hlo_parser.add_argument("--output")

    profile_parser = subparsers.add_parser(
        "profile-graph", help="derive a simulator stage profile from ONNX or StableHLO"
    )
    _common_paths(profile_parser)
    source = profile_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--onnx")
    source.add_argument("--stablehlo")
    profile_parser.add_argument("--name")
    profile_parser.add_argument(
        "--scopes", help="comma-separated ONNX node scopes to extract as stages"
    )
    profile_parser.add_argument("--output")

    compile_parser = subparsers.add_parser(
        "compile", help="emit space-time mapping and TPB instructions"
    )
    _common_paths(compile_parser)
    compile_parser.add_argument("--stage", required=True)
    compile_parser.add_argument(
        "--mode", default="m100-full", choices=[mode.value for mode in ExecutionMode]
    )
    compile_parser.add_argument("--output")

    simulate = subparsers.add_parser("simulate", help="run one stage or the paper vertical slice")
    _common_paths(simulate)
    simulate.add_argument("--stage")
    graph_source = simulate.add_mutually_exclusive_group()
    graph_source.add_argument("--onnx")
    graph_source.add_argument("--stablehlo")
    simulate.add_argument("--scopes", help="comma-separated graph scopes to simulate")
    simulate.add_argument(
        "--mode", default="m100-full", choices=[mode.value for mode in ExecutionMode]
    )
    simulate.add_argument("--trace")
    simulate.add_argument("--mapping")
    simulate.add_argument("--output")
    simulate.add_argument("--include-held-out", action="store_true")

    evaluate = subparsers.add_parser("evaluate", help="evaluate against paper targets")
    _common_paths(evaluate)
    evaluate.add_argument("--targets", default=str(DEFAULT_TARGETS))
    evaluate.add_argument("--all-modes", action="store_true")
    evaluate.add_argument("--output")

    cycle = subparsers.add_parser(
        "cycle-sim", help="run the tick-accurate TPB microarchitecture model"
    )
    _common_paths(cycle)
    cycle.add_argument("--stage")
    cycle.add_argument("--targets", default=str(DEFAULT_TARGETS))
    cycle.add_argument("--output")

    calibrate = subparsers.add_parser(
        "calibrate", help="fit one globally shared disclosed-gap parameter"
    )
    _common_paths(calibrate)
    calibrate.add_argument("--targets", default=str(DEFAULT_TARGETS))
    calibrate.add_argument("--output")

    ablate = subparsers.add_parser("ablate", help="run architectural sensitivity sweeps")
    _common_paths(ablate)
    ablate.add_argument("--output")

    report = subparsers.add_parser("report", help="render a self-contained HTML report")
    report.add_argument("--results", required=True)
    report.add_argument("--ablations", required=True)
    report.add_argument("--output", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "inspect-uniad":
        _emit(inspect_uniad(args.root), args.output)
        return 0
    if args.command == "inspect-onnx":
        _emit(_graph_summary(load_onnx(args.path)), args.output)
        return 0
    if args.command == "inspect-stablehlo":
        _emit(_graph_summary(load_stablehlo(args.path)), args.output)
        return 0
    if args.command == "profile-graph":
        hardware, _, _ = load_hardware(args.hardware)
        graph = load_onnx(args.onnx) if args.onnx else load_stablehlo(args.stablehlo)
        if args.scopes:
            scoped = scoped_workload_from_graph(
                graph, hardware, [item.strip() for item in args.scopes.split(",")]
            )
            value = {
                "name": scoped.name,
                "stages": [stage_profile_dict(stage) for stage in scoped.stages],
            }
        else:
            value = stage_profile_dict(graph_to_stage(graph, hardware, args.name))
        _emit(value, args.output)
        return 0
    if args.command == "compile":
        hardware, simulation, _ = load_hardware(args.hardware)
        workload = load_workload(args.workload)
        mapping = compile_stage(workload.stage(args.stage), hardware, simulation, args.mode)
        _emit(mapping.to_dict(), args.output)
        return 0
    if args.command == "simulate":
        hardware, simulation, _ = load_hardware(args.hardware)
        simulator = EventSimulator(hardware, simulation)
        if args.onnx or args.stablehlo:
            graph = load_onnx(args.onnx) if args.onnx else load_stablehlo(args.stablehlo)
            if args.scopes:
                workload = scoped_workload_from_graph(
                    graph, hardware, [item.strip() for item in args.scopes.split(",")]
                )
                workload_result = simulator.simulate_workload(workload, args.mode)
                summary = workload_result.summary()
                summary["graph"] = _graph_summary(graph)
                trace_events = [
                    (event, workload_result.stage_offsets_ms[name])
                    for name, stage in workload_result.stages.items()
                    for event in stage.events
                ]
                mapping = None
            else:
                stage_result = simulator.simulate_stage(
                    graph_to_stage(graph, hardware, args.stage), args.mode
                )
                summary = stage_result.summary()
                summary["graph"] = _graph_summary(graph)
                trace_events = stage_result.events
                mapping = stage_result.mapping
                workload = None
        else:
            workload = load_workload(args.workload)
        if not (args.onnx or args.stablehlo) and args.stage:
            stage_result = simulator.simulate_stage(workload.stage(args.stage), args.mode)
            summary = stage_result.summary()
            trace_events = stage_result.events
            mapping = stage_result.mapping
        elif not (args.onnx or args.stablehlo):
            workload_result = simulator.simulate_workload(
                workload, args.mode, args.include_held_out
            )
            summary = workload_result.summary()
            trace_events = [
                (event, workload_result.stage_offsets_ms[name])
                for name, stage in workload_result.stages.items()
                for event in stage.events
            ]
            mapping = None
        if args.trace:
            trace_path = Path(args.trace)
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            with trace_path.open("w", encoding="utf-8") as handle:
                for event in trace_events:
                    if isinstance(event, tuple):
                        item, offset_ms = event
                    else:
                        item, offset_ms = event, 0.0
                    row = item.to_dict(hardware.clock_hz)
                    row["pipeline_start_us"] = row["start_us"] + offset_ms * 1000
                    row["pipeline_end_us"] = row["end_us"] + offset_ms * 1000
                    handle.write(json.dumps(row, sort_keys=True) + "\n")
        if args.mapping:
            if mapping is None:
                if workload is None:
                    raise AssertionError("workload mapping requested without a workload")
                mappings = {
                    name: compile_stage(stage, hardware, simulation, args.mode).to_dict()
                    for name, stage in (
                        (stage.name, stage)
                        for stage in workload.topological_stages(args.include_held_out)
                    )
                }
                write_json(args.mapping, mappings)
            else:
                write_json(args.mapping, mapping.to_dict())
        _emit(summary, args.output)
        return 0
    if args.command == "evaluate":
        report = run_paper_evaluation(args.hardware, args.workload, args.targets, args.all_modes)
        _emit(report, args.output)
        return 0 if report["pass"] else 2
    if args.command == "cycle-sim":
        hardware, simulation, _ = load_hardware(args.hardware)
        workload = load_workload(args.workload)
        if args.stage:
            value = simulate_cycle_stage(args.stage, hardware, simulation, workload).to_dict()
            status = 0
        else:
            value = evaluate_cycle_model(hardware, simulation, workload, targets_path=args.targets)
            status = 0 if value["pass"] else 2
        _emit(value, args.output)
        return status
    if args.command == "calibrate":
        hardware, simulation, _ = load_hardware(args.hardware)
        workload = load_workload(args.workload)
        result = calibrate_cvu(hardware, simulation, workload, targets_path=args.targets)
        _emit(result, args.output)
        return 0 if result["configured_value_matches_best"] else 2
    if args.command == "ablate":
        rows = run_ablations(args.hardware, args.workload)
        if args.output:
            write_csv(args.output, rows)
        else:
            _emit(rows)
        return 0
    if args.command == "report":
        build_report(args.results, args.ablations, args.output)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
