"""Tests for the event assembly agent."""

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.event_assembly_agent import EventAssemblyAgent
from agents.ingestion.models import (
    CodedEntity,
    EntityType,
    IngestionResult,
    SectionType,
    TemporalAnchor,
)
from knowledge_graph.graph_models import ClinicalEventType


class TestEventAssemblyAgent:
    def _make_coded_entity(
        self, text: str, entity_type: EntityType, snomed_code: str = None,
        section: SectionType = SectionType.UNKNOWN, negated: bool = False,
        confidence: float = 0.9, code_confidence: float = 0.9,
    ) -> CodedEntity:
        return CodedEntity(
            text=text,
            entity_type=entity_type,
            section=section,
            snomed_code=snomed_code,
            code_confidence=code_confidence,
            confidence=confidence,
            negated=negated,
        )

    def test_basic_assembly(self):
        agent = EventAssemblyAgent(confidence_threshold=0.5)
        entities = [
            self._make_coded_entity("Vancomycin", EntityType.MEDICATION, "401001"),
            self._make_coded_entity("Sepsis", EntityType.CONDITION, "201001"),
        ]
        result = agent.execute({
            "entities": entities,
            "anchors": [],
            "patient_id": "test_patient",
        })
        assert result.success
        ingestion: IngestionResult = result.data
        assert len(ingestion.events) == 2
        assert ingestion.patient_id == "test_patient"

    def test_negated_entities_excluded(self):
        agent = EventAssemblyAgent()
        entities = [
            self._make_coded_entity("Sepsis", EntityType.CONDITION, negated=True),
            self._make_coded_entity("Fever", EntityType.SYMPTOM, negated=False),
        ]
        result = agent.execute({
            "entities": entities,
            "anchors": [],
            "patient_id": "p1",
        })
        assert result.success
        # Only non-negated entity should be in events
        all_events = result.data.events + result.data.low_confidence_events
        assert len(all_events) == 1
        assert all_events[0].description == "Fever"

    def test_low_confidence_separation(self):
        agent = EventAssemblyAgent(confidence_threshold=0.7)
        entities = [
            self._make_coded_entity("Vancomycin", EntityType.MEDICATION, "401001",
                                     confidence=0.95, code_confidence=0.9),
            self._make_coded_entity("Unknown Drug", EntityType.MEDICATION,
                                     confidence=0.3, code_confidence=0.0),
        ]
        result = agent.execute({
            "entities": entities,
            "anchors": [],
            "patient_id": "p1",
        })
        assert result.success
        assert len(result.data.events) >= 1  # high confidence
        assert len(result.data.low_confidence_events) >= 1  # low confidence

    def test_temporal_anchors_applied(self):
        agent = EventAssemblyAgent(confidence_threshold=0.3)
        ts = datetime(2025, 1, 15, 8, 45)
        entities = [
            self._make_coded_entity("Vancomycin", EntityType.MEDICATION, "401001"),
        ]
        anchors = [
            TemporalAnchor(entity_ref="Vancomycin", absolute_time=ts, confidence=0.9),
        ]
        result = agent.execute({
            "entities": entities,
            "anchors": anchors,
            "patient_id": "p1",
        })
        assert result.success
        event = result.data.events[0]
        assert event.timestamp == ts

    def test_section_context_affects_event_type(self):
        agent = EventAssemblyAgent(confidence_threshold=0.3)
        entities = [
            self._make_coded_entity("CT Head", EntityType.PROCEDURE,
                                     section=SectionType.IMAGING),
        ]
        result = agent.execute({
            "entities": entities,
            "anchors": [],
            "patient_id": "p1",
        })
        assert result.success
        event = result.data.events[0]
        assert event.event_type == ClinicalEventType.IMAGING

    def test_invalid_input(self):
        agent = EventAssemblyAgent()
        result = agent.execute("not a dict")
        assert result.failed
