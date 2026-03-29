"""Severity scoring for detected deviations."""

from __future__ import annotations

from knowledge_graph.graph_models import Deviation, DeviationType
from reasoning.deviation.deviation_types import DEFAULT_SEVERITY_WEIGHTS


class DeviationScorer:
    """Scores deviations based on type, temporal magnitude, and ontological distance."""

    def __init__(self, severity_weights: dict[DeviationType, float] | None = None):
        self.severity_weights = severity_weights or DEFAULT_SEVERITY_WEIGHTS

    def score(self, deviation: Deviation) -> float:
        """Compute the final severity score for a deviation."""
        base_weight = self.severity_weights.get(deviation.deviation_type, 0.5)

        # Adjust based on temporal magnitude
        temporal_factor = self._temporal_factor(deviation)

        # Combine factors
        score = base_weight * temporal_factor

        return min(1.0, max(0.0, score))

    def score_and_update(self, deviation: Deviation) -> Deviation:
        """Score a deviation and update its severity field."""
        deviation.severity = self.score(deviation)
        return deviation

    def compute_overall_compliance(self, deviations: list[Deviation]) -> float:
        """Compute overall compliance score from a list of deviations."""
        if not deviations:
            return 1.0

        # Weighted average of deviation severities, subtracted from 1.0
        total_weight = 0.0
        weighted_severity = 0.0

        for d in deviations:
            weight = self.severity_weights.get(d.deviation_type, 0.5)
            total_weight += weight
            weighted_severity += d.severity * weight

        if total_weight == 0:
            return 1.0

        avg_severity = weighted_severity / total_weight
        return max(0.0, 1.0 - avg_severity)

    def _temporal_factor(self, deviation: Deviation) -> float:
        """Compute temporal scaling factor based on constraint violation magnitude."""
        if deviation.temporal_constraint_violated is None:
            return 1.0

        constraint = deviation.temporal_constraint_violated
        if constraint.max_duration_minutes is None:
            return 1.0

        # Look for actual timing in evidence
        actual_minutes = deviation.evidence.get("actual_minutes")
        if actual_minutes is None:
            return 1.0

        max_minutes = constraint.max_duration_minutes
        if max_minutes <= 0:
            return 1.0

        # Scale: at 2x the limit → factor 1.2, at 3x → 1.3, etc.
        ratio = actual_minutes / max_minutes
        if ratio <= 1.0:
            return 0.8  # Within limits, slight reduction
        else:
            return min(1.3, 0.8 + 0.2 * min(ratio, 3.0))
