"""Tests for the deviation detection pipeline."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    DeviationType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.deviation.detector import DeviationDetector


class TestDeviationDetector:
    @pytest.fixture
    def detector(self):
        return DeviationDetector(temporal_tolerance_minutes=5.0)

    def test_compliant_journey(self, detector, simple_pathway, compliant_journey):
        report = detector.detect(simple_pathway, compliant_journey)
        # Should have no critical deviations (may have extra step for triage)
        critical = [d for d in report.deviations if d.severity >= 0.5]
        assert len(critical) == 0

    def test_missing_step_detected(self, detector, simple_pathway, missing_step_journey):
        report = detector.detect(simple_pathway, missing_step_journey)
        missing = [d for d in report.deviations if d.deviation_type == DeviationType.MISSING_STEP]
        assert len(missing) >= 1

    def test_delayed_step_detected(self, detector, simple_pathway, delayed_journey):
        report = detector.detect(simple_pathway, delayed_journey)
        # Should detect temporal violations
        temporal = [
            d for d in report.deviations
            if d.deviation_type in (DeviationType.DELAYED_STEP, DeviationType.TEMPORAL_VIOLATION)
        ]
        assert len(temporal) >= 1

    def test_compliance_score(self, detector, simple_pathway, compliant_journey):
        report = detector.detect(simple_pathway, compliant_journey)
        assert report.overall_compliance_score > 0.5

    def test_report_summary(self, detector, simple_pathway, missing_step_journey):
        report = detector.detect(simple_pathway, missing_step_journey)
        assert report.summary  # Non-empty summary
        assert report.patient_id == "patient_003"

    def test_report_metadata(self, detector, simple_pathway, compliant_journey):
        report = detector.detect(simple_pathway, compliant_journey)
        assert "alignment_match_rate" in report.metadata
        assert "total_pathway_events" in report.metadata


class TestDeviationDetectorWithContraindications:
    def test_contraindication_detection(self):
        detector = DeviationDetector()

        # Create a simple journey with metformin administration
        journey = PatientJourneyGraph("patient_ckd", "diabetes")
        journey.add_event(ClinicalEvent(
            event_id="med1",
            event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
            snomed_code="404002",
            description="Metformin 500mg",
            timestamp=datetime(2025, 1, 15, 10, 0),
        ))

        # Simple pathway
        pathway = PathwayGraph("diabetes", "Diabetes")
        pathway.add_event(ClinicalEvent(
            event_id="p1",
            event_type=ClinicalEventType.MEDICATION_ORDER,
            snomed_code="404002",
            description="Metformin Initiation",
        ))

        # Patient has CKD
        report = detector.detect(
            pathway, journey,
            patient_conditions=["ChronicKidneyDisease"],
        )

        contraindicated = [
            d for d in report.deviations
            if d.deviation_type == DeviationType.CONTRAINDICATED_ACTION
        ]
        assert len(contraindicated) >= 1
