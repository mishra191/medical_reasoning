"""Tests for evaluation metrics."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import Deviation, DeviationType
from evaluation.metrics import (
    DetectionMetrics,
    aggregate_metrics,
    evaluate_scenario,
    format_metrics_table,
)
from evaluation.scenarios import ExpectedDeviation


class TestDetectionMetrics:
    def test_perfect_precision(self):
        m = DetectionMetrics(true_positives=10, false_positives=0, false_negatives=0)
        assert m.precision == 1.0
        assert m.recall == 1.0
        assert m.f1 == 1.0

    def test_imperfect_metrics(self):
        m = DetectionMetrics(true_positives=8, false_positives=2, false_negatives=1)
        assert m.precision == 0.8
        assert abs(m.recall - 8 / 9) < 0.01
        assert m.f1 > 0.0

    def test_no_predictions(self):
        m = DetectionMetrics(true_positives=0, false_positives=0, false_negatives=5)
        assert m.precision == 1.0  # No FPs
        assert m.recall == 0.0

    def test_severity_mae(self):
        m = DetectionMetrics(severity_errors=[0.1, -0.2, 0.15])
        assert abs(m.severity_mae - 0.15) < 0.01

    def test_empty_severity(self):
        m = DetectionMetrics()
        assert m.severity_mae == 0.0


class TestEvaluateScenario:
    def test_perfect_match(self):
        actual = [
            Deviation(
                deviation_id="d1",
                deviation_type=DeviationType.MISSING_STEP,
                severity=0.7,
                explanation="Missing lab order",
            )
        ]
        expected = [
            ExpectedDeviation(
                deviation_type=DeviationType.MISSING_STEP,
                severity_min=0.5,
                severity_max=0.9,
            )
        ]
        metrics = evaluate_scenario(actual, expected, 0.6, 0.5, 0.7)
        assert metrics.true_positives == 1
        assert metrics.false_positives == 0
        assert metrics.false_negatives == 0

    def test_false_negative(self):
        actual = []
        expected = [
            ExpectedDeviation(
                deviation_type=DeviationType.MISSING_STEP,
                severity_min=0.5,
                severity_max=0.9,
            )
        ]
        metrics = evaluate_scenario(actual, expected, 1.0, 0.5, 0.7)
        assert metrics.false_negatives == 1
        assert metrics.true_positives == 0

    def test_false_positive(self):
        actual = [
            Deviation(
                deviation_id="d1",
                deviation_type=DeviationType.EXTRA_STEP,
                severity=0.5,
                explanation="Unexpected extra step",
            )
        ]
        expected = []
        metrics = evaluate_scenario(actual, expected, 0.8, 0.9, 1.0)
        assert metrics.false_positives == 1

    def test_compliant_scenario(self):
        metrics = evaluate_scenario([], [], 0.95, 0.9, 1.0)
        assert metrics.true_positives == 0
        assert metrics.false_positives == 0
        assert metrics.false_negatives == 0


class TestAggregateMetrics:
    def test_aggregate_two(self):
        m1 = DetectionMetrics(true_positives=3, false_positives=1, false_negatives=0)
        m2 = DetectionMetrics(true_positives=2, false_positives=0, false_negatives=1)
        agg = aggregate_metrics([m1, m2])
        assert agg.true_positives == 5
        assert agg.false_positives == 1
        assert agg.false_negatives == 1

    def test_format_table(self):
        m = DetectionMetrics(true_positives=10, false_positives=2, false_negatives=1)
        table = format_metrics_table(m, "Test")
        assert "Test" in table
        assert "Precision" in table
