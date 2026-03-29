"""Tests for patient journey graph implementation."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


class TestPatientJourneyGraph:
    def test_create_journey(self):
        pj = PatientJourneyGraph("patient_001")
        assert pj.patient_id == "patient_001"
        assert pj.node_count() == 0

    def test_add_timestamped_events(self, base_time):
        pj = PatientJourneyGraph("patient_001")
        pj.add_event(ClinicalEvent(
            event_id="j1",
            event_type=ClinicalEventType.ASSESSMENT,
            description="Triage",
            timestamp=base_time,
        ))
        pj.add_event(ClinicalEvent(
            event_id="j2",
            event_type=ClinicalEventType.LAB_ORDER,
            description="Blood draw",
            timestamp=base_time + timedelta(minutes=10),
        ))
        assert pj.node_count() == 2

    def test_sorted_by_time(self, base_time):
        pj = PatientJourneyGraph("patient_001")
        # Add out of order
        pj.add_event(ClinicalEvent(
            event_id="j2", event_type=ClinicalEventType.LAB_ORDER,
            description="Blood draw", timestamp=base_time + timedelta(minutes=10),
        ))
        pj.add_event(ClinicalEvent(
            event_id="j1", event_type=ClinicalEventType.ASSESSMENT,
            description="Triage", timestamp=base_time,
        ))
        sorted_events = pj.get_events_sorted_by_time()
        assert sorted_events[0].event_id == "j1"
        assert sorted_events[1].event_id == "j2"

    def test_events_by_type(self, compliant_journey):
        assessments = compliant_journey.get_events_by_type(ClinicalEventType.ASSESSMENT)
        assert len(assessments) == 1

    def test_events_in_window(self, base_time, compliant_journey):
        events = compliant_journey.get_events_in_window(
            base_time, base_time + timedelta(minutes=20),
        )
        assert len(events) == 2  # assessment at t=0, lab at t=15

    def test_build_temporal_edges(self, compliant_journey):
        assert compliant_journey.edge_count() >= 2

    def test_serialization(self, compliant_journey):
        data = compliant_journey.to_dict()
        assert data["patient_id"] == "patient_001"

        pj2 = PatientJourneyGraph("")
        pj2.from_dict(data)
        assert pj2.node_count() == compliant_journey.node_count()
