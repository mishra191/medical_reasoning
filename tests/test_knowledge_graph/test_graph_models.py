"""Tests for core data models."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    Deviation,
    DeviationReport,
    DeviationType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)


class TestClinicalEvent:
    def test_create_event(self):
        event = ClinicalEvent(
            event_id="e1",
            event_type=ClinicalEventType.ASSESSMENT,
            description="Initial Assessment",
        )
        assert event.event_id == "e1"
        assert event.event_type == ClinicalEventType.ASSESSMENT
        assert event.timestamp is None
        assert event.metadata == {}

    def test_event_with_codes(self):
        event = ClinicalEvent(
            event_id="e2",
            event_type=ClinicalEventType.LAB_RESULT,
            snomed_code="100001",
            icd10_code="R65.20",
            description="Serum Lactate Result",
        )
        assert event.snomed_code == "100001"
        assert event.icd10_code == "R65.20"

    def test_event_equality(self):
        e1 = ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A")
        e2 = ClinicalEvent(event_id="e1", event_type=ClinicalEventType.LAB_ORDER, description="B")
        e3 = ClinicalEvent(event_id="e2", event_type=ClinicalEventType.ASSESSMENT, description="A")
        assert e1 == e2  # same event_id
        assert e1 != e3

    def test_event_hashable(self):
        e1 = ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A")
        e2 = ClinicalEvent(event_id="e2", event_type=ClinicalEventType.ASSESSMENT, description="B")
        s = {e1, e2}
        assert len(s) == 2


class TestTemporalConstraint:
    def test_before_constraint(self):
        tc = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
            is_mandatory=True,
        )
        assert tc.relation == TemporalRelation.BEFORE
        assert tc.max_duration_minutes == 60

    def test_during_constraint(self):
        tc = TemporalConstraint(
            source_event_id="e1",
            target_event_id="e2",
            relation=TemporalRelation.DURING,
            is_mandatory=True,
        )
        assert tc.min_duration_minutes is None


class TestDeviation:
    def test_create_deviation(self):
        d = Deviation(
            deviation_type=DeviationType.MISSING_STEP,
            severity=0.9,
            explanation="Blood cultures not drawn before antibiotics",
        )
        assert d.deviation_type == DeviationType.MISSING_STEP
        assert d.severity == 0.9
        assert d.deviation_id  # auto-generated

    def test_deviation_report(self):
        report = DeviationReport(
            patient_id="p1",
            pathway_id="sepsis",
            pathway_name="Sepsis SEP-1",
            deviations=[
                Deviation(
                    deviation_type=DeviationType.DELAYED_STEP,
                    severity=0.6,
                    explanation="Antibiotics delayed by 30 minutes",
                ),
            ],
            overall_compliance_score=0.7,
        )
        assert not report.is_compliant
        assert len(report.critical_deviations) == 0

    def test_compliant_report(self):
        report = DeviationReport(
            patient_id="p2",
            pathway_id="sepsis",
            pathway_name="Sepsis SEP-1",
        )
        assert report.is_compliant
        assert len(report.critical_deviations) == 0

    def test_critical_deviations(self):
        report = DeviationReport(
            patient_id="p3",
            pathway_id="sepsis",
            pathway_name="Sepsis SEP-1",
            deviations=[
                Deviation(deviation_type=DeviationType.MISSING_STEP, severity=0.9, explanation="Missing"),
                Deviation(deviation_type=DeviationType.DELAYED_STEP, severity=0.3, explanation="Slight delay"),
                Deviation(deviation_type=DeviationType.CONTRAINDICATED_ACTION, severity=1.0, explanation="Contraindicated"),
            ],
            overall_compliance_score=0.2,
        )
        crits = report.critical_deviations
        assert len(crits) == 2
        assert all(d.severity >= 0.8 for d in crits)


class TestPathwayEdge:
    def test_edge_with_constraint(self):
        edge = PathwayEdge(
            source_event_id="e1",
            target_event_id="e2",
            temporal_constraint=TemporalConstraint(
                source_event_id="e1",
                target_event_id="e2",
                relation=TemporalRelation.BEFORE,
                max_duration_minutes=60,
            ),
            is_mandatory=True,
        )
        assert edge.temporal_constraint is not None
        assert edge.condition is None

    def test_edge_with_condition(self):
        edge = PathwayEdge(
            source_event_id="e1",
            target_event_id="e2",
            condition=ConditionalBranch(
                condition_field="lactate_level",
                condition_operator=">=",
                condition_value=4.0,
                target_event_id="e2",
                description="If lactate >= 4",
            ),
        )
        assert edge.condition is not None
        assert edge.condition.condition_value == 4.0
