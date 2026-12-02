"""Tests for the evaluation metrics and a small end-to-end run of the evaluation harness."""

from __future__ import annotations

import json

import pytest

from evaluation import metrics as m
from evaluation.battery import BATTERY
from evaluation.dataset import generate
from evaluation.runner import Config, Evaluation, decodes


def test_wilson_interval_known_values():
    # Reference values computed with the closed-form Wilson formula (z = 1.96).
    low, high = m.wilson_interval(0, 10)
    assert low == 0 and high == pytest.approx(0.2775, abs=1e-4)
    low, high = m.wilson_interval(10, 10)
    assert low == pytest.approx(0.7225, abs=1e-4) and high == pytest.approx(1.0)
    low, high = m.wilson_interval(50, 100)
    assert low == pytest.approx(0.4038, abs=1e-4) and high == pytest.approx(0.5962, abs=1e-4)
    with pytest.raises(ValueError):
        m.wilson_interval(1, 0)
    with pytest.raises(ValueError):
        m.wilson_interval(5, 4)


def test_rate_and_empty_denominator():
    r = m.rate(3, 4)
    assert r.value == 0.75 and r.ci_low < 0.75 < r.ci_high
    assert "75.00 % (3/4" in r.pct()
    empty = m.rate(0, 0)
    assert empty.value is None and "n/a" in empty.pct()


def test_detection_metrics_definitions():
    samples = [(True, "MODIFIED"), (True, "INVALID_FILE"), (True, "UNKNOWN"), (True, "AUTHENTIC"),
               (False, "AUTHENTIC"), (False, "AUTHENTIC"), (False, "MODIFIED")]
    d = m.detection_metrics(samples)
    assert (d.positives, d.negatives) == (4, 3)
    assert d.detection_rate.numerator == 3 and d.detection_rate.value == 0.75
    assert d.false_negative_rate.numerator == 1
    assert d.false_positive_rate.numerator == 1 and d.true_negative_rate.numerator == 2


def test_confusion_and_percentiles():
    table = m.confusion([("A", "A"), ("A", "B"), ("B", "B"), ("A", "A")])
    assert table == {"A": {"A": 2, "B": 1}, "B": {"B": 1}}
    assert m.percentile([1, 2, 3, 4], 50) == 2.5
    assert m.percentile([5], 95) == 5
    assert m.percentile([1, 2, 3, 4, 5], 100) == 5
    s = m.summarize([1.0, 2.0, 3.0])
    assert s == {"n": 3, "mean": 2.0, "median": 2.0, "p95": pytest.approx(2.9), "min": 1.0, "max": 3.0}
    assert m.summarize([]) is None
    with pytest.raises(ValueError):
        m.percentile([], 50)


def test_dataset_is_deterministic_and_distinct():
    a = generate(7, 4, 2, quick=True)
    b = generate(7, 4, 2, quick=True)
    assert [x.data for x in a] == [x.data for x in b]
    assert len({x.data for x in a}) == 6
    assert [x.role for x in a] == ["registered"] * 4 + ["unregistered"] * 2
    assert all(decodes(x.data) for x in a)
    assert generate(8, 1, 0, quick=True)[0].data != a[0].data


def test_battery_covers_every_operation():
    from app.offensive import OPERATIONS

    assert {(s.category, s.operation) for s in BATTERY} == set(OPERATIONS)


def test_small_end_to_end_evaluation(tmp_path):
    out = tmp_path / "results"
    result = Evaluation(Config(out_dir=out, registered=2, unregistered=1, quick=True, outside_lab=False,
                               tamper_subset=2, benchmark_sizes_mb=(1,))).run()
    for name in ("metrics.json", "report.md", "attacks.csv", "verifications.csv", "reference_tampering.csv"):
        assert (out / name).is_file()
    saved = json.loads((out / "metrics.json").read_text())
    assert saved["detection"]["A_explicit"]["positives"] > 0
    assert result["detection"]["A_explicit"]["detection_rate"]["value"] == 1.0
    assert result["detection"]["A_explicit"]["false_positive_rate"]["value"] == 0.0
    assert result["mismatches"] == []
    assert result["reference_tampering"]["detected"]["value"] == 1.0
    assert result["attacks"]["unexpected_outcomes"] == []
    assert "## 2. Detection performance" in (out / "report.md").read_text()


def test_every_reference_tampering_scenario_runs_and_is_detected(tmp_path):
    """Regression: two scenarios once pointed different rows at the same forged hash (unique constraint)."""
    result = Evaluation(Config(out_dir=tmp_path / "r", registered=6, unregistered=1, quick=True, outside_lab=False,
                               tamper_subset=6, benchmark_sizes_mb=(1,),
                               battery_labels=("single pixel", "truncate 50%"))).run()
    rows = [r for r in result["reference_tampering"]["rows"] if r["tamper"] != "none"]
    assert len({r["tamper"] for r in rows}) == 6
    assert all(r["reference_trusted"] is False for r in rows)
    assert all(r["explicit_classification"] == "REFERENCE_UNTRUSTED" for r in rows)
    assert result["mismatches"] == []
