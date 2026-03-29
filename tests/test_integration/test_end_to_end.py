"""End-to-end integration tests — full pipeline from FHIR bundle to deviation report."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from agents.coordinator import PipelineCoordinator, PipelineInput
from agents.deviation_detection_agent import DeviationDetectionAgent, DeviationDetectionInput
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


class TestEndToEndSepsis:
    """End-to-end tests using sepsis-like scenarios."""

    @pytest.fixture
    def sepsis_pathway(self):
        pathway = PathwayGraph("sepsis_e2e", "Sepsis SEP-1 (E2E)")
        events = [
            ClinicalEvent(event_id="p1", event_type=ClinicalEventType.ASSESSMENT,
                          snomed_code="304001", description="Sepsis Recognition"),
            ClinicalEvent(event_id="p2", event_type=ClinicalEventType.LAB_ORDER,
                          snomed_code="301001", description="Blood Culture Order"),
            ClinicalEvent(event_id="p3", event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
                          snomed_code="401001", description="Broad-Spectrum Antibiotic"),
            ClinicalEvent(event_id="p4", event_type=ClinicalEventType.LAB_ORDER,
                          snomed_code="301002", description="Serum Lactate"),
        ]
        for e in events:
            pathway.add_event(e)

        # p1 → p2 (BEFORE, immediately)
        pathway.add_edge(PathwayEdge(
            source_event_id="p1", target_event_id="p2",
            temporal_constraint=TemporalConstraint(
                source_event_id="p1", target_event_id="p2",
                relation=TemporalRelation.BEFORE, max_duration_minutes=10,
            ),
        ))
        # p1 → p3 (BEFORE, within 60 min)
        pathway.add_edge(PathwayEdge(
            source_event_id="p1", target_event_id="p3",
            temporal_constraint=TemporalConstraint(
                source_event_id="p1", target_event_id="p3",
                relation=TemporalRelation.BEFORE, max_duration_minutes=60,
            ),
        ))
        # p1 → p4 (BEFORE, within 180 min)
        pathway.add_edge(PathwayEdge(
            source_event_id="p1", target_event_id="p4",
            temporal_constraint=TemporalConstraint(
                source_event_id="p1", target_event_id="p4",
                relation=TemporalRelation.BEFORE, max_duration_minutes=180,
            ),
        ))
        return pathway

    def test_compliant_sepsis(self, sepsis_pathway):
        """Compliant journey should have high compliance score."""
        t = datetime(2025, 1, 15, 8, 0)
        journey = PatientJourneyGraph("e2e_compliant", "sepsis_e2e")
        for eid, etype, code, desc, offset_min in [
            ("j1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis recognized", 0),
            ("j2", ClinicalEventType.LAB_ORDER, "301001", "Cultures ordered", 3),
            ("j3", ClinicalEventType.MEDICATION_ADMINISTRATION, "401001", "Ceftriaxone given", 25),
            ("j4", ClinicalEventType.LAB_ORDER, "301002", "Lactate ordered", 15),
        ]:
            journey.add_event(ClinicalEvent(
                event_id=eid, event_type=etype, snomed_code=code,
                description=desc, timestamp=t + timedelta(minutes=offset_min),
            ))
        journey.build_temporal_edges()

        detector = DeviationDetector(temporal_tolerance_minutes=5)
        report = detector.detect(sepsis_pathway, journey)

        assert report.overall_compliance_score > 0.7
        critical = [d for d in report.deviations if d.severity >= 0.5]
        assert len(critical) == 0

    def test_delayed_antibiotics(self, sepsis_pathway):
        """Antibiotics at 90 min should trigger temporal violation."""
        t = datetime(2025, 1, 15, 8, 0)
        journey = PatientJourneyGraph("e2e_delayed_abx", "sepsis_e2e")
        for eid, etype, code, desc, offset_min in [
            ("j1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis recognized", 0),
            ("j2", ClinicalEventType.LAB_ORDER, "301001", "Cultures ordered", 5),
            ("j3", ClinicalEventType.MEDICATION_ADMINISTRATION, "401001", "Abx given LATE", 90),
            ("j4", ClinicalEventType.LAB_ORDER, "301002", "Lactate ordered", 20),
        ]:
            journey.add_event(ClinicalEvent(
                event_id=eid, event_type=etype, snomed_code=code,
                description=desc, timestamp=t + timedelta(minutes=offset_min),
            ))
        journey.build_temporal_edges()

        detector = DeviationDetector(temporal_tolerance_minutes=5)
        report = detector.detect(sepsis_pathway, journey)

        temporal = [
            d for d in report.deviations
            if d.deviation_type in (DeviationType.DELAYED_STEP, DeviationType.TEMPORAL_VIOLATION)
        ]
        assert len(temporal) >= 1

    def test_missing_cultures(self, sepsis_pathway):
        """Missing blood cultures should be detected."""
        t = datetime(2025, 1, 15, 8, 0)
        journey = PatientJourneyGraph("e2e_no_cultures", "sepsis_e2e")
        for eid, etype, code, desc, offset_min in [
            ("j1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis recognized", 0),
            # No blood cultures!
            ("j3", ClinicalEventType.MEDICATION_ADMINISTRATION, "401001", "Abx given", 30),
            ("j4", ClinicalEventType.LAB_ORDER, "301002", "Lactate ordered", 15),
        ]:
            journey.add_event(ClinicalEvent(
                event_id=eid, event_type=etype, snomed_code=code,
                description=desc, timestamp=t + timedelta(minutes=offset_min),
            ))
        journey.build_temporal_edges()

        detector = DeviationDetector(temporal_tolerance_minutes=5)
        report = detector.detect(sepsis_pathway, journey)

        missing = [d for d in report.deviations if d.deviation_type == DeviationType.MISSING_STEP]
        assert len(missing) >= 1


class TestEndToEndPipeline:
    """Test the full coordinator pipeline end-to-end."""

    def test_pipeline_with_structured_input(self):
        """Test pipeline with structured EHR data and pre-built pathway."""
        pathway = PathwayGraph("simple_e2e", "Simple E2E")
        pathway.add_event(ClinicalEvent(
            event_id="p1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304001", description="Assessment",
        ))
        pathway.add_event(ClinicalEvent(
            event_id="p2", event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301001", description="Lab Order",
        ))
        pathway.add_edge(PathwayEdge(
            source_event_id="p1", target_event_id="p2",
            temporal_constraint=TemporalConstraint(
                source_event_id="p1", target_event_id="p2",
                relation=TemporalRelation.BEFORE, max_duration_minutes=60,
            ),
        ))

        ehr_data = {
            "patient_id": "e2e_patient",
            "condition": "test",
            "events": [
                {
                    "event_id": "j1", "event_type": "assessment",
                    "snomed_code": "304001", "description": "Assessment done",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "j2", "event_type": "lab_order",
                    "snomed_code": "301001", "description": "Lab ordered",
                    "timestamp": "2025-01-15T08:30:00",
                },
            ],
        }

        coordinator = PipelineCoordinator(skip_explanation=False)
        result = coordinator.run(PipelineInput(pathway=pathway, journey=ehr_data))

        assert result.success
        assert result.report is not None
        assert result.explanation is not None
        assert result.compliance_score > 0.5

    def test_pipeline_round_trip(self):
        """Test that the detection agent can be used standalone."""
        pathway = PathwayGraph("standalone", "Standalone Test")
        pathway.add_event(ClinicalEvent(
            event_id="p1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001", description="Step 1",
        ))

        journey = PatientJourneyGraph("standalone_patient", "standalone")
        journey.add_event(ClinicalEvent(
            event_id="j1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001", description="Step 1 done",
            timestamp=datetime(2025, 1, 15, 8, 0),
        ))

        agent = DeviationDetectionAgent()
        result = agent.execute(DeviationDetectionInput(pathway=pathway, journey=journey))
        assert result.success
        assert result.data.overall_compliance_score > 0.0
