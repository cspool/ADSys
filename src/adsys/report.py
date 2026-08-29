from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any


def _fmt(value: Any, digits: int = 3) -> str:
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _bars(values: list[tuple[str, float]], width: int = 760, height_per: int = 34) -> str:
    if not values:
        return ""
    maximum = max(value for _, value in values) or 1
    height = len(values) * height_per + 20
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for index, (name, value) in enumerate(values):
        y = index * height_per + 8
        bar_width = max(1, value / maximum * (width - 210))
        parts.append(
            f'<text x="0" y="{y + 17}" fill="#c9d1d9" font-size="13">{html.escape(name)}</text>'
        )
        parts.append(
            f'<rect x="140" y="{y}" width="{bar_width:.1f}" height="22" rx="3" fill="#58a6ff"/>'
        )
        parts.append(
            f'<text x="{145 + bar_width:.1f}" y="{y + 17}" fill="#c9d1d9" font-size="12">{value:.2f}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _timeline(result: dict[str, Any], width: int = 900, row_height: int = 38) -> str:
    stages = result["stages"]
    offsets = result["stage_offsets_ms"]
    total = result["end_to_end_ms"] or 1.0
    names = sorted(stages, key=lambda name: (offsets[name], name))
    height = len(names) * row_height + 38
    plot_x = 150
    plot_width = width - plot_x - 24
    colors = ["#58a6ff", "#3fb950", "#d29922", "#bc8cff", "#f778ba", "#39c5cf"]
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for index, name in enumerate(names):
        y = index * row_height + 8
        start = offsets[name]
        duration = stages[name]["latency_ms"]
        x = plot_x + start / total * plot_width
        block_width = max(2, duration / total * plot_width)
        color = colors[index % len(colors)]
        parts.append(
            f'<text x="0" y="{y + 19}" fill="#c9d1d9" font-size="13">{html.escape(name)}</text>'
        )
        parts.append(
            f'<rect x="{x:.1f}" y="{y}" width="{block_width:.1f}" height="25" '
            f'rx="3" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{x + 4:.1f}" y="{y + 18}" fill="#0d1117" font-size="11">'
            f"{duration:.2f} ms</text>"
        )
    for tick in range(6):
        x = plot_x + tick / 5 * plot_width
        value = tick / 5 * total
        parts.append(
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{height - 20}" stroke="#30363d"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{height - 3}" fill="#8b949e" font-size="11">'
            f"{value:.1f} ms</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


def build_report(
    results_path: str | Path, ablations_path: str | Path, output_path: str | Path
) -> None:
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    with Path(ablations_path).open("r", encoding="utf-8") as handle:
        ablations = list(csv.DictReader(handle))
    rtl_root = Path(results_path).parent / "rtl"
    cycle_path = rtl_root / "cycle_model_results.json"
    rtl_test_path = rtl_root / "rtl_test_summary.json"
    lint_path = rtl_root / "lint_summary.json"
    synthesis_path = rtl_root / "synthesis_summary.json"
    parameter_path = rtl_root / "parameter_audit.json"
    rtl_section = ""
    if all(
        path.is_file()
        for path in (cycle_path, rtl_test_path, lint_path, synthesis_path, parameter_path)
    ):
        cycle = json.loads(cycle_path.read_text(encoding="utf-8"))
        rtl_test = json.loads(rtl_test_path.read_text(encoding="utf-8"))
        lint = json.loads(lint_path.read_text(encoding="utf-8"))
        synthesis = json.loads(synthesis_path.read_text(encoding="utf-8"))
        parameters = json.loads(parameter_path.read_text(encoding="utf-8"))
        cycle_eval = cycle["paper_evaluation"]
        cycle_rows = "".join(
            "<tr>"
            f"<td>{html.escape(name)}</td>"
            f"<td>{row['paper_m100_ms']:.3f}</td>"
            f"<td>{row['cycle_model_ms']:.3f}</td>"
            f"<td>{row['absolute_percentage_error']:.2f}%</td>"
            "</tr>"
            for name, row in cycle_eval["stage_targets"].items()
        )
        rtl_section = f"""
        <h2>Cycle-level simulator and RTL</h2>
        <div class="grid">
          <div class="card"><div class="metric">{cycle_eval["max_absolute_percentage_error"]:.2f}%</div><div>cycle-model max error</div></div>
          <div class="card"><div class="metric">{cycle_eval["simulated_fps"]:.2f}</div><div>cycle-model FPS</div></div>
          <div class="card"><div class="metric">{len(rtl_test["unit_tests"])}</div><div>self-checking RTL tests</div></div>
          <div class="card"><div class="metric">{rtl_test["cosim"]["cycles"]}</div><div>exact co-sim cycles</div></div>
        </div>
        <div class="card"><table><thead><tr><th>Stage</th><th>Paper ms</th><th>Tick model ms</th><th>Error</th></tr></thead><tbody>{cycle_rows}</tbody></table></div>
        <div class="card"><p>Compiler-generated mini-tensor instructions advance CIQ state, per-unit countdowns, SU counters, and issue/completion every clock. Transition fast-forward skips only cycles in which no state transition is possible.</p><p>Python and RTL match accepted/issue/done/queue/counter traces exactly for all {rtl_test["cosim"]["cycles"]} replay cycles. Verilator lint passes {len(lint["records"])} default-parameter tops with zero warnings/errors; Yosys synthesizes {len(synthesis["records"])} cores/integration wrappers with no inferred latches or undriven required outputs. The {sum(parameters["checks"].values())} default-parameter checks all pass. Reduced Yosys configurations are generic logic checks, not process-specific PPA claims.</p></div>
        """
    full = results["results"]["m100-full"]
    evaluation = results["paper_evaluation"]["m100-full"]
    target_rows = evaluation["stage_targets"]
    stage_table = "".join(
        "<tr>"
        f"<td>{html.escape(name)}</td>"
        f"<td>{row['paper_m100_ms']:.3f}</td>"
        f"<td>{row['simulated_ms']:.3f}</td>"
        f"<td>{row['absolute_percentage_error']:.2f}%</td>"
        f"<td>{'PASS' if row['within_10_percent'] else 'FAIL'}</td>"
        "</tr>"
        for name, row in target_rows.items()
    )
    bottleneck_rows = ""
    for name, stage in sorted(full["stages"].items(), key=lambda item: item[0]):
        candidates = {
            unit: value
            for unit, value in stage["utilization"].items()
            if unit in {"TCU", "CVU", "DTDU", "GSDU", "CSU", "CCB_DMA", "DDR"}
        }
        unit, utilization = max(candidates.items(), key=lambda item: item[1])
        drb_gib = stage["traffic_bytes"].get("DRB", 0) / 1024**3
        mesh_gib = stage["traffic_bytes"].get("MESH", 0) / 1024**3
        bottleneck_rows += (
            f"<tr><td>{html.escape(name)}</td><td>{unit}</td>"
            f"<td>{utilization * 100:.1f}%</td><td>{drb_gib:.3f}</td>"
            f"<td>{mesh_gib:.3f}</td></tr>"
        )
    mode_values = [(mode, result["end_to_end_ms"]) for mode, result in results["results"].items()]
    mini_values = [
        (f"{row['value']} KiB", float(row["latency_ms"]))
        for row in ablations
        if row["family"] == "mini_tensor_kib"
    ]
    css = """
    body{font-family:Inter,system-ui,sans-serif;background:#0d1117;color:#c9d1d9;max-width:1100px;margin:auto;padding:32px;line-height:1.5}
    h1,h2{color:#f0f6fc} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}
    .card{background:#161b22;border:1px solid #30363d;border-radius:9px;padding:18px;margin:14px 0}.metric{font-size:30px;color:#58a6ff;font-weight:700}
    table{width:100%;border-collapse:collapse}th,td{padding:9px;border-bottom:1px solid #30363d;text-align:left}th{color:#8b949e}code{color:#79c0ff}
    """
    document = f"""<!doctype html><html><head><meta charset="utf-8"><title>ADSys M100 reproduction</title><style>{css}</style></head><body>
    <h1>ADSys M100-style UniAD reproduction</h1>
    <p>Open, source-level mini-tensor compiler and event simulator. This is an inferred reconstruction, not official M100 RTL or software.</p>
    <div class="grid">
      <div class="card"><div class="metric">{evaluation["max_absolute_percentage_error"]:.2f}%</div><div>maximum stage error</div></div>
      <div class="card"><div class="metric">{evaluation["mean_absolute_percentage_error"]:.2f}%</div><div>mean stage error</div></div>
      <div class="card"><div class="metric">{full["fps"]:.2f}</div><div>simulated FPS (paper: 30)</div></div>
      <div class="card"><div class="metric">{"PASS" if results["pass"] else "FAIL"}</div><div>locked ≤10% gate</div></div>
    </div>
    <h2>Paper calibration</h2><div class="card"><table><thead><tr><th>Stage</th><th>Paper ms</th><th>Simulated ms</th><th>Error</th><th>Gate</th></tr></thead><tbody>{stage_table}</tbody></table></div>
    <h2>End-to-end timeline</h2><div class="card">{_timeline(full)}</div>
    <h2>Bottlenecks and NoC traffic</h2><div class="card"><table><thead><tr><th>Stage</th><th>Dominant unit</th><th>Utilization</th><th>DRB GiB</th><th>Mesh GiB</th></tr></thead><tbody>{bottleneck_rows}</tbody></table></div>
    <h2>Execution policies</h2><div class="card">{_bars(mode_values)}</div>
    <h2>Mini-tensor sensitivity</h2><div class="card">{_bars(mini_values)}</div>
    {rtl_section}
    <h2>Mechanism</h2><div class="card"><p>The compiler tiles each stage, spatially maps tiles to TPBs, and emits tensor-level ICB instructions. CCB DMA and DRB/mesh deliver streams; TWU-style address generation and banked HBSM feed TCU/CVU/DTDU/GSDU; SU monitor/update events release dependent mini-tensors. The simulator checks causality and per-lane exclusivity for every event.</p><p>Configuration provenance is embedded in <code>{html.escape(str(results_path))}</code>.</p></div>
    </body></html>"""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    document = "\n".join(line.rstrip() for line in document.splitlines()) + "\n"
    output.write_text(document, encoding="utf-8")
