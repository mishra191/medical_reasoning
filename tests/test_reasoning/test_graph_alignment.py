"""Tests for graph alignment algorithm."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.deviation.graph_alignment import GraphAligner


class TestGraphAligner:
    def test_exact_match(self, simple_pathway, compliant_journey):
        aligner = GraphAligner()
        result = aligner.align(simple_pathway, compliant_journey)
        assert len(result.matches) == 3
        assert len(result.unmatched_pathway_events) == 0

    def test_missing_event(self, simple_pathway, missing_step_journey):
        aligner = GraphAligner()
        result = aligner.align(simple_pathway, missing_step_journey)
        assert len(result.unmatched_pathway_events) >= 1
        unmatched_codes = [e.snomed_code for e in result.unmatched_pathway_events]
        assert "100002" in unmatched_codes  # Missing lab order

    def test_event_mapping(self, simple_pathway, compliant_journey):
        aligner = GraphAligner()
        result = aligner.align(simple_pathway, compliant_journey)
        mapping = result.event_mapping
        assert len(mapping) == 3
        # All pathway events should be mapped
        for p_event in simple_pathway.get_events():
            assert p_event.event_id in mapping

    def test_match_rate(self, simple_pathway, compliant_journey):
        aligner = GraphAligner()
        result = aligner.align(simple_pathway, compliant_journey)
        assert result.match_rate == 1.0

    def test_partial_match_rate(self, simple_pathway, missing_step_journey):
        aligner = GraphAligner()
        result = aligner.align(simple_pathway, missing_step_journey)
        assert result.match_rate < 1.0
