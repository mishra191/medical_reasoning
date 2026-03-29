"""Evaluation metrics — precision, recall, F1, severity MAE."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from knowledge_graph.graph_models import Deviation, DeviationType, DeviationReport
from evaluation.scenarios import ExpectedDeviation


@dataclass
class DetectionMetrics:
    """Metrics for deviation detection evaluation."""

    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    severity_errors: list[float] = field(default_factory=list)
    type_matches: int = 0
    type_total: int = 0
    compliance_score_errors: list[float] = field(default_factory=list)

    @property
    def precision(self) -> float:
        denom = self.true_positives + self.false_positives
        return self.true_positives / denom if denom > 0 else 1.0

    @property
    def recall(self) -> float:
        denom = self.true_positives + self.false_negatives
        return self.true_positives / denom if denom > 0 else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) > 0 else 0.0

    @property
    def severity_mae(self) -> float:
        return sum(abs(e) for e in self.severity_errors) / len(self.severity_errors) if self.severity_errors else 0.0

    @property
    def type_accuracy(self) -> float:
        return self.type_matches / self.type_total if self.type_total > 0 else 1.0

    @property
    def compliance_score_mae(self) -> float:
        if not self.compliance_score_errors:
            return 0.0
        return sum(abs(e) for e in self.compliance_score_errors) / len(self.compliance_score_errors)


def evaluate_scenario(
    actual_deviations: list[Deviation],
    expected_deviations: list[ExpectedDeviation],
    actual_compliance_score: float,
    expected_score_min: float,
    expected_score_max: float,
) -> DetectionMetrics:
    """Evaluate detection results against expected deviations for a single scenario.

    Matching strategy:
    - Match by deviation_type (primary) + severity range overlap
    - Each expected deviation can match at most one actual deviation
    - Unmatched expected → false negative
    - Unmatched actual → false positive (only if not a minor/info-level deviation)

    Returns:
        DetectionMetrics for this scenario.
    """
    metrics = DetectionMetrics()

    # Track which actual deviations have been matched
    matched_actual: set[int] = set()

    for expected in expected_deviations:
        best_match_idx = None
        best_severity_error = float("inf")

        for i, actual in enumerate(actual_deviations):
            if i in matched_actual:
                continue

            # Match by deviation type
            if actual.deviation_type == expected.deviation_type:
                severity_mid = (expected.severity_min + expected.severity_max) / 2
                error = abs(actual.severity - severity_mid)
                if error < best_severity_error:
                    best_severity_error = error
                    best_match_idx = i

        if best_match_idx is not None:
            metrics.true_positives += 1
            matched_actual.add(best_match_idx)
            actual = actual_deviations[best_match_idx]

            # Type accuracy
            metrics.type_total += 1
            if actual.deviation_type == expected.deviation_type:
                metrics.type_matches += 1

            # Severity error (distance from expected range midpoint)
            severity_mid = (expected.severity_min + expected.severity_max) / 2
            metrics.severity_errors.append(actual.severity - severity_mid)
        else:
            metrics.false_negatives += 1

    # Count significant unmatched actual deviations as false positives
    for i, actual in enumerate(actual_deviations):
        if i not in matched_actual and actual.severity >= 0.3:
            metrics.false_positives += 1

    # Compliance score evaluation
    expected_mid = (expected_score_min + expected_score_max) / 2
    metrics.compliance_score_errors.append(actual_compliance_score - expected_mid)

    return metrics


def aggregate_metrics(all_metrics: list[DetectionMetrics]) -> DetectionMetrics:
    """Aggregate metrics across multiple scenarios."""
    total = DetectionMetrics()
    for m in all_metrics:
        total.true_positives += m.true_positives
        total.false_positives += m.false_positives
        total.false_negatives += m.false_negatives
        total.severity_errors.extend(m.severity_errors)
        total.type_matches += m.type_matches
        total.type_total += m.type_total
        total.compliance_score_errors.extend(m.compliance_score_errors)
    return total


def format_metrics_table(metrics: DetectionMetrics, label: str = "System") -> str:
    """Format metrics as a readable table."""
    lines = [
        f"{'=' * 50}",
        f"  {label} — Evaluation Results",
        f"{'=' * 50}",
        f"  Precision:           {metrics.precision:.3f}",
        f"  Recall:              {metrics.recall:.3f}",
        f"  F1 Score:            {metrics.f1:.3f}",
        f"  Type Accuracy:       {metrics.type_accuracy:.3f}",
        f"  Severity MAE:        {metrics.severity_mae:.3f}",
        f"  Compliance Score MAE:{metrics.compliance_score_mae:.3f}",
        f"{'─' * 50}",
        f"  TP: {metrics.true_positives}  FP: {metrics.false_positives}  FN: {metrics.false_negatives}",
        f"{'=' * 50}",
    ]
    return "\n".join(lines)
