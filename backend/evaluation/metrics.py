"""Metric definitions for the controlled evaluation (pure functions, unit-tested).

Binary detection task
---------------------
* **Positive** sample: a submitted file whose bytes differ from the registered original it is checked against
  (ground truth decided by the evaluation harness comparing bytes, independently of the system).
* **Negative** sample: a file byte-identical to its registered original.
* A sample is **flagged** when the system does NOT classify it AUTHENTIC (MODIFIED, INVALID_FILE,
  REFERENCE_UNTRUSTED or UNKNOWN all mean "not accepted as the registered original").

* Detection rate (true-positive rate, recall) = flagged positives / positives
* False-negative rate                       = positives classified AUTHENTIC / positives  (= 1 - detection rate)
* False-positive rate                       = flagged negatives / negatives

Every rate is reported with its count and a 95 % Wilson score interval, because observed rates of 0 % or
100 % on a finite sample do not establish that the true rate is exactly 0 or 1.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

Z_95 = 1.959963984540054


@dataclass(frozen=True)
class Rate:
    numerator: int
    denominator: int
    value: float | None
    ci_low: float | None
    ci_high: float | None

    def as_dict(self) -> dict:
        return asdict(self)

    def pct(self, digits: int = 2) -> str:
        if self.value is None:
            return "n/a (0 samples)"
        return (
            f"{100 * self.value:.{digits}f} % ({self.numerator}/{self.denominator}; "
            f"95 % CI {100 * self.ci_low:.{digits}f}–{100 * self.ci_high:.{digits}f} %)"
        )


def wilson_interval(successes: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion (well-behaved at 0 and 1, unlike the Wald interval)."""
    if total <= 0:
        raise ValueError("total must be positive")
    if not 0 <= successes <= total:
        raise ValueError("successes must be between 0 and total")
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def rate(numerator: int, denominator: int) -> Rate:
    if denominator == 0:
        return Rate(numerator, 0, None, None, None)
    low, high = wilson_interval(numerator, denominator)
    return Rate(numerator, denominator, numerator / denominator, low, high)


@dataclass(frozen=True)
class DetectionMetrics:
    positives: int
    negatives: int
    detection_rate: Rate
    false_negative_rate: Rate
    false_positive_rate: Rate
    true_negative_rate: Rate

    def as_dict(self) -> dict:
        return {
            "positives": self.positives,
            "negatives": self.negatives,
            "detection_rate": self.detection_rate.as_dict(),
            "false_negative_rate": self.false_negative_rate.as_dict(),
            "false_positive_rate": self.false_positive_rate.as_dict(),
            "true_negative_rate": self.true_negative_rate.as_dict(),
        }


def detection_metrics(samples: Iterable[tuple[bool, str]]) -> DetectionMetrics:
    """``samples`` = (is_tampered_ground_truth, classification) pairs."""
    tp = fn = fp = tn = 0
    for tampered, classification in samples:
        flagged = classification != "AUTHENTIC"
        if tampered:
            tp += flagged
            fn += not flagged
        else:
            fp += flagged
            tn += not flagged
    return DetectionMetrics(
        positives=tp + fn,
        negatives=fp + tn,
        detection_rate=rate(tp, tp + fn),
        false_negative_rate=rate(fn, tp + fn),
        false_positive_rate=rate(fp, fp + tn),
        true_negative_rate=rate(tn, fp + tn),
    )


def confusion(pairs: Iterable[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """Expected class -> actual class -> count."""
    table: dict[str, Counter] = {}
    for expected, actual in pairs:
        table.setdefault(expected, Counter())[actual] += 1
    return {e: dict(sorted(c.items())) for e, c in sorted(table.items())}


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile (q in [0, 100]) of a non-empty sequence."""
    if not values:
        raise ValueError("no values")
    if not 0 <= q <= 100:
        raise ValueError("q must be in [0, 100]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    return float(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower))


def summarize(values: Sequence[float]) -> dict | None:
    if not values:
        return None
    return {
        "n": len(values),
        "mean": sum(values) / len(values),
        "median": percentile(values, 50),
        "p95": percentile(values, 95),
        "min": float(min(values)),
        "max": float(max(values)),
    }
