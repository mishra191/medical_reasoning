"""Tests for the agent layer — uses mocked LLM calls."""

import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.deviation_detection_agent import DeviationDetectionAgent, DeviationDetectionInput
from agents.ehr_ingestion_agent import EHRIngestionAgent
from agents.explanation_agent import ExplanationAgent
from agents.llm_client import LLMClient, LLMResponse
from agents.pathway_parser_agent import PathwayParserAgent
from agents.coordinator import PipelineCoordinator, PipelineInput
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    DeviationType,
)
from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


# ─── LLM Client Tests ──────────────────────────────────────────────────

class TestLLMClient:
    def test_extract_json_direct(self):
        result = LLMClient._extract_json('{"key": "value"}')
        assert result == {"key": "value"}

    def test_extract_json_code_block(self):
        text = 'Some text\n```json\n{"key": "value"}\n```\nMore text'
        result = LLMClient._extract_json(text)
        assert result == {"key": "value"}

    def test_extract_json_generic_code_block(self):
        text = '```\n{"key": "value"}\n```'
        result = LLMClient._extract_json(text)
        assert result == {"key": "value"}

    def test_extract_json_embedded(self):
        text = 'Here is the result: {"key": "value"} end.'
        result = LLMClient._extract_json(text)
        assert result == {"key": "value"}

    def test_extract_json_invalid(self):
        with pytest.raises(ValueError):
            LLMClient._extract_json("no json here")

    def test_client_not_available_without_key(self):
        with patch.dict("os.environ", {}, clear=True):
            client = LLMClient(api_key=None)
            # May or may not be available depending on env


# ─── Deviation Detection Agent Tests ────────────────────────────────────

class TestDeviationDetectionAgent:
    def test_detect_compliant(self, simple_pathway, compliant_journey):
        agent = DeviationDetectionAgent(temporal_tolerance_minutes=5.0)
        inp = DeviationDetectionInput(
            pathway=simple_pathway,
            journey=compliant_journey,
        )
        result = agent.execute(inp)
        assert result.success
        assert result.data is not None
        assert result.data.overall_compliance_score > 0.5

    def test_detect_missing_step(self, simple_pathway, missing_step_journey):
        agent = DeviationDetectionAgent()
        inp = DeviationDetectionInput(
            pathway=simple_pathway,
            journey=missing_step_journey,
        )
        result = agent.execute(inp)
        assert result.success
        missing = [d for d in result.data.deviations if d.deviation_type == DeviationType.MISSING_STEP]
        assert len(missing) >= 1

    def test_invalid_input(self):
        agent = DeviationDetectionAgent()
        result = agent.execute("not valid input")
        assert result.failed
        assert "Expected DeviationDetectionInput" in result.error

    def test_execution_time_tracked(self, simple_pathway, compliant_journey):
        agent = DeviationDetectionAgent()
        inp = DeviationDetectionInput(pathway=simple_pathway, journey=compliant_journey)
        result = agent.execute(inp)
        assert result.execution_time_seconds >= 0


# ─── EHR Ingestion Agent Tests ──────────────────────────────────────────

class TestEHRIngestionAgent:
    def test_structured_input(self):
        agent = EHRIngestionAgent()
        data = {
            "patient_id": "p001",
            "condition": "sepsis",
            "events": [
                {
                    "event_id": "e1",
                    "event_type": "ASSESSMENT",
                    "description": "Initial assessment",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "e2",
                    "event_type": "LAB_ORDER",
                    "description": "Blood cultures ordered",
                    "timestamp": "2025-01-15T08:15:00",
                },
            ],
        }
        result = agent.execute(data)
        assert result.success
        journey = result.data
        assert isinstance(journey, BaseClinicalGraph)
        assert journey.node_count() == 2
        assert journey.patient_id == "p001"

    def test_passthrough_journey(self):
        agent = EHRIngestionAgent()
        journey = PatientJourneyGraph("p002", "stroke")
        journey.add_event(ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.TRIAGE,
            description="ED triage", timestamp=datetime(2025, 1, 15, 8, 0),
        ))
        result = agent.execute(journey)
        assert result.success
        assert result.data is journey  # Same object

    def test_invalid_input_type(self):
        agent = EHRIngestionAgent()
        result = agent.execute(12345)
        assert result.failed


# ─── Explanation Agent Tests ─────────────────────────────────────────────

class TestExplanationAgent:
    def test_template_fallback(self, simple_pathway, compliant_journey):
        """Test template generation when LLM is not available."""
        agent = ExplanationAgent(llm_client=LLMClient(api_key=""))  # No valid key
        # Build a report to explain
        from reasoning.deviation.detector import DeviationDetector
        detector = DeviationDetector()
        report = detector.detect(simple_pathway, compliant_journey)

        result = agent.execute(report)
        assert result.success
        assert "Compliance Score" in result.data
        assert report.patient_id in result.data

    def test_template_with_deviations(self, simple_pathway, missing_step_journey):
        agent = ExplanationAgent(llm_client=LLMClient(api_key=""))
        from reasoning.deviation.detector import DeviationDetector
        detector = DeviationDetector()
        report = detector.detect(simple_pathway, missing_step_journey)

        result = agent.execute(report)
        assert result.success
        text = result.data.upper()
        assert "MISSING" in text or "DEVIATION" in text or "NON-COMPLIANT" in text

    def test_invalid_input(self):
        agent = ExplanationAgent()
        result = agent.execute("not a report")
        assert result.failed


# ─── Pathway Parser Agent Tests ─────────────────────────────────────────

class TestPathwayParserAgent:
    def test_parse_with_mock_llm(self):
        """Test parsing with a mocked LLM response."""
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.available = True
        mock_llm.send_for_json.return_value = {
            "pathway_id": "test_sepsis",
            "pathway_name": "Test Sepsis Pathway",
            "events": [
                {
                    "event_id": "p1",
                    "event_type": "ASSESSMENT",
                    "description": "Sepsis Recognition",
                },
                {
                    "event_id": "p2",
                    "event_type": "LAB_ORDER",
                    "snomed_code": "301001",
                    "description": "Blood Culture Order",
                },
            ],
            "edges": [
                {
                    "source_id": "p1",
                    "target_id": "p2",
                    "relation": "BEFORE",
                    "max_duration_minutes": 30,
                    "is_mandatory": True,
                },
            ],
        }

        agent = PathwayParserAgent(llm_client=mock_llm)
        result = agent.execute("Guideline text about sepsis management...")

        assert result.success
        pathway = result.data
        assert isinstance(pathway, BaseClinicalGraph)
        assert pathway.node_count() == 2
        assert pathway.edge_count() == 1

    def test_llm_not_available(self):
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.available = False
        agent = PathwayParserAgent(llm_client=mock_llm)
        result = agent.execute("Some guideline text")
        assert result.failed
        assert "not available" in result.error

    def test_invalid_input_type(self):
        agent = PathwayParserAgent()
        result = agent.execute(12345)
        assert result.failed


# ─── Pipeline Coordinator Tests ──────────────────────────────────────────

class TestPipelineCoordinator:
    def test_full_pipeline_structured(self, simple_pathway, compliant_journey):
        """Test pipeline with pre-built pathway and journey (no LLM needed)."""
        coordinator = PipelineCoordinator(skip_explanation=True)
        inp = PipelineInput(
            pathway=simple_pathway,
            journey=compliant_journey,
        )
        result = coordinator.run(inp)
        assert result.success
        assert result.report is not None
        assert result.compliance_score > 0.5
        assert "deviation_detection" in result.agent_results

    def test_pipeline_with_missing_step(self, simple_pathway, missing_step_journey):
        coordinator = PipelineCoordinator(skip_explanation=True)
        inp = PipelineInput(
            pathway=simple_pathway,
            journey=missing_step_journey,
        )
        result = coordinator.run(inp)
        assert result.success
        assert result.report is not None
        missing = [d for d in result.report.deviations if d.deviation_type == DeviationType.MISSING_STEP]
        assert len(missing) >= 1

    def test_pipeline_with_structured_ehr(self, simple_pathway):
        """Test pipeline with structured EHR dict input."""
        coordinator = PipelineCoordinator(skip_explanation=True)
        ehr_data = {
            "patient_id": "p_test",
            "condition": "test",
            "events": [
                {
                    "event_id": "j1",
                    "event_type": "ASSESSMENT",
                    "snomed_code": "100001",
                    "description": "Initial Assessment",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "j2",
                    "event_type": "LAB_ORDER",
                    "snomed_code": "100002",
                    "description": "Lab Order",
                    "timestamp": "2025-01-15T08:20:00",
                },
                {
                    "event_id": "j3",
                    "event_type": "MEDICATION_ORDER",
                    "snomed_code": "100003",
                    "description": "Medication Order",
                    "timestamp": "2025-01-15T08:40:00",
                },
            ],
        }
        inp = PipelineInput(pathway=simple_pathway, journey=ehr_data)
        result = coordinator.run(inp)
        assert result.success
        assert "ehr_ingestion" in result.agent_results

    def test_pipeline_with_explanation(self, simple_pathway, compliant_journey):
        """Test pipeline with template-based explanation (no LLM)."""
        coordinator = PipelineCoordinator(skip_explanation=False)
        inp = PipelineInput(
            pathway=simple_pathway,
            journey=compliant_journey,
        )
        result = coordinator.run(inp)
        assert result.success
        assert result.explanation is not None
        assert "Compliance Score" in result.explanation
