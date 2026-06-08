"""Tests for the pathway validation agent."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.guideline.validation_agent import PathwayValidationAgent, ValidationReport
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.pathway_graph import PathwayGraph


def _build_valid_pathway() -> PathwayGraph:
    """Build a valid 4-step pathway for testing."""
    pg = PathwayGraph("test_valid", "Valid Test Pathway")
    pg.add_event(ClinicalEvent(
        event_id="s1", event_type=ClinicalEventType.ASSESSMENT,
        snomed_code="100001", description="Initial assessment",
    ))
    pg.add_event(ClinicalEvent(
        event_id="s2", event_type=ClinicalEventType.LAB_ORDER,
        snomed_code="100002", description="Blood cultures",
    ))
    pg.add_event(ClinicalEvent(
        event_id="s3", event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
        snomed_code="100003", description="Antibiotics",
    ))
    pg.add_event(ClinicalEvent(
        event_id="s4", event_type=ClinicalEventType.PROCEDURE,
        snomed_code="100004", description="IV fluid bolus",
    ))
    pg.add_edge(PathwayEdge(
        source_event_id="s1", target_event_id="s2",
        temporal_constraint=TemporalConstraint(
            source_event_id="s1", target_event_id="s2",
            relation=TemporalRelation.BEFORE, max_duration_minutes=30,
        ),
    ))
    pg.add_edge(PathwayEdge(source_event_id="s2", target_event_id="s3"))
    pg.add_edge(PathwayEdge(source_event_id="s2", target_event_id="s4"))
    return pg


class TestPathwayValidationAgent:
    def test_valid_pathway(self):
        agent = PathwayValidationAgent(llm_client=None)
        pathway = _build_valid_pathway()
        result = agent.execute({"pathway": pathway})
        assert result.success
        report: ValidationReport = result.data
        assert report.is_valid
        assert report.confidence_score > 0.5

    def test_empty_pathway(self):
        agent = PathwayValidationAgent(llm_client=None)
        pathway = PathwayGraph("empty", "Empty")
        result = agent.execute({"pathway": pathway})
        assert result.success
        report: ValidationReport = result.data
        assert not report.is_valid
        assert any(i.category == "structural" for i in report.issues)

    def test_missing_snomed_codes(self):
        agent = PathwayValidationAgent(llm_client=None)
        pg = PathwayGraph("no_codes", "No Codes")
        pg.add_event(ClinicalEvent(
            event_id="s1", event_type=ClinicalEventType.ASSESSMENT,
            description="Test",  # No snomed_code
        ))
        pg.add_event(ClinicalEvent(
            event_id="s2", event_type=ClinicalEventType.PROCEDURE,
            description="Test2",
        ))
        pg.add_edge(PathwayEdge(source_event_id="s1", target_event_id="s2"))
        result = agent.execute({"pathway": pg})
        assert result.success
        report: ValidationReport = result.data
        assert report.code_coverage_score == 0.0
        assert any(i.category == "snomed" for i in report.issues)

    def test_contradictory_temporal_constraints(self):
        agent = PathwayValidationAgent(llm_client=None)
        pg = PathwayGraph("bad_temporal", "Bad Temporal")
        pg.add_event(ClinicalEvent(
            event_id="s1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001", description="A",
        ))
        pg.add_event(ClinicalEvent(
            event_id="s2", event_type=ClinicalEventType.PROCEDURE,
            snomed_code="100002", description="B",
        ))
        pg.add_edge(PathwayEdge(
            source_event_id="s1", target_event_id="s2",
            temporal_constraint=TemporalConstraint(
                source_event_id="s1", target_event_id="s2",
                relation=TemporalRelation.BEFORE,
                min_duration_minutes=60,
                max_duration_minutes=30,  # Contradiction: min > max
            ),
        ))
        result = agent.execute({"pathway": pg})
        assert result.success
        report: ValidationReport = result.data
        assert any(i.category == "temporal" and "Contradictory" in i.description for i in report.issues)

    def test_implausible_time_constraint(self):
        agent = PathwayValidationAgent(llm_client=None)
        pg = PathwayGraph("implausible", "Implausible")
        pg.add_event(ClinicalEvent(
            event_id="s1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001", description="A",
        ))
        pg.add_event(ClinicalEvent(
            event_id="s2", event_type=ClinicalEventType.PROCEDURE,
            snomed_code="100002", description="B",
        ))
        pg.add_edge(PathwayEdge(
            source_event_id="s1", target_event_id="s2",
            temporal_constraint=TemporalConstraint(
                source_event_id="s1", target_event_id="s2",
                relation=TemporalRelation.BEFORE,
                max_duration_minutes=0,  # Zero or negative
            ),
        ))
        result = agent.execute({"pathway": pg})
        assert result.success
        report: ValidationReport = result.data
        assert any(i.category == "plausibility" for i in report.issues)

    def test_missing_essential_components(self):
        """Pathway with only assessments, no treatment or diagnostics."""
        agent = PathwayValidationAgent(llm_client=None)
        pg = PathwayGraph("incomplete", "Incomplete")
        pg.add_event(ClinicalEvent(
            event_id="s1", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001", description="Assessment 1",
        ))
        pg.add_event(ClinicalEvent(
            event_id="s2", event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100002", description="Assessment 2",
        ))
        pg.add_edge(PathwayEdge(source_event_id="s1", target_event_id="s2"))
        result = agent.execute({"pathway": pg})
        assert result.success
        report: ValidationReport = result.data
        assert any(i.category == "completeness" for i in report.issues)

    def test_invalid_input(self):
        agent = PathwayValidationAgent(llm_client=None)
        result = agent.execute("not a dict")
        assert result.failed
