from __future__ import annotations

from adsys.evaluate import run_paper_evaluation


def test_paper_latency_gate_is_within_ten_percent() -> None:
    report = run_paper_evaluation(all_modes=False)
    evaluation = report["paper_evaluation"]["m100-full"]
    assert evaluation["max_absolute_percentage_error"] <= 10.0
    assert evaluation["mean_absolute_percentage_error"] <= 7.0
    assert evaluation["fps_absolute_percentage_error"] <= 10.0
    assert report["pass"] is True
