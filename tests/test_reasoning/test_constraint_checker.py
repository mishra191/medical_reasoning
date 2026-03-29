"""Tests for temporal constraint checker."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    TemporalConstraint,
    TemporalRelation,
)
from reasoning.temporal.constraint_checker import TemporalConstraintChecker


class TestTemporalConstraintChecker:
    def test_satisfied_before_constraint(self):
        checker = TemporalConstraintChecker(tolerance_minutes=0)
        constraint = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
        )
        source = ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 1, 8, 0),
        )
        target = ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=datetime(2025, 1, 1, 8, 30),
        )
        violation = checker.check_single_pair(constraint, source, target)
        assert violation is None

    def test_violated_before_constraint(self):
        checker = TemporalConstraintChecker(tolerance_minutes=0)
        constraint = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=30,
        )
        source = ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 1, 8, 0),
        )
        target = ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=datetime(2025, 1, 1, 9, 0),  # 60 min > 30 max
        )
        violation = checker.check_single_pair(constraint, source, target)
        assert violation is not None
        assert violation.violation_magnitude_minutes == 30.0

    def test_wrong_order_detected(self):
        checker = TemporalConstraintChecker(tolerance_minutes=0)
        constraint = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
        )
        source = ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 1, 9, 0),
        )
        target = ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=datetime(2025, 1, 1, 8, 0),  # Before source!
        )
        violation = checker.check_single_pair(constraint, source, target)
        assert violation is not None
        assert violation.is_ordering_violation

    def test_tolerance_applied(self):
        checker = TemporalConstraintChecker(tolerance_minutes=10)
        constraint = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
        )
        source = ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 1, 8, 0),
        )
        target = ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=datetime(2025, 1, 1, 9, 5),  # 65 min, within tolerance
        )
        violation = checker.check_single_pair(constraint, source, target)
        assert violation is None  # Within 60 + 10 tolerance

    def test_no_timestamp_no_violation(self):
        checker = TemporalConstraintChecker()
        constraint = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
        )
        source = ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A",  # No timestamp
        )
        target = ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=datetime(2025, 1, 1, 9, 0),
        )
        violation = checker.check_single_pair(constraint, source, target)
        assert violation is None
