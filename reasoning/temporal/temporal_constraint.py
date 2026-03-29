"""Temporal constraint definitions for clinical pathway reasoning."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from knowledge_graph.graph_models import TemporalRelation


@dataclass
class TemporalViolation:
    """A violation of a temporal constraint."""

    source_event_id: str
    target_event_id: str
    expected_relation: TemporalRelation
    actual_relation: Optional[TemporalRelation]
    expected_max_minutes: Optional[int]
    actual_minutes: Optional[float]
    violation_magnitude_minutes: float = 0.0
    description: str = ""
    is_mandatory: bool = True

    @property
    def is_timing_violation(self) -> bool:
        """True if this is a timing violation (too early or too late)."""
        return self.expected_max_minutes is not None and self.actual_minutes is not None

    @property
    def is_ordering_violation(self) -> bool:
        """True if this is an ordering violation (wrong sequence)."""
        return self.actual_relation is not None and self.actual_relation != self.expected_relation

    @property
    def severity(self) -> float:
        """Compute severity of the violation (0.0 to 1.0)."""
        if self.is_ordering_violation:
            # Wrong order is more severe
            if self.actual_relation in (TemporalRelation.AFTER, TemporalRelation.MET_BY):
                return 0.9  # Completely reversed
            return 0.7  # Partial ordering issue

        if self.is_timing_violation and self.expected_max_minutes and self.expected_max_minutes > 0:
            # Severity proportional to how much the constraint is violated
            ratio = self.violation_magnitude_minutes / self.expected_max_minutes
            return min(1.0, 0.3 + 0.7 * min(ratio, 2.0) / 2.0)

        return 0.5  # Default severity


@dataclass
class TemporalCheckResult:
    """Result of checking temporal constraints against actual events."""

    violations: list[TemporalViolation] = field(default_factory=list)
    satisfied_constraints: int = 0
    total_constraints: int = 0
    unchecked_constraints: int = 0

    @property
    def is_compliant(self) -> bool:
        return len(self.violations) == 0

    @property
    def compliance_rate(self) -> float:
        if self.total_constraints == 0:
            return 1.0
        return self.satisfied_constraints / self.total_constraints
