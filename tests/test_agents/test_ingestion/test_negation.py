"""Tests for the negation detection agent."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.negation_detection_agent import NegationDetectionAgent
from agents.ingestion.models import ClinicalEntity, EntityType, SectionType


class TestNegationDetectionAgent:
    def _make_entity(self, text: str) -> ClinicalEntity:
        return ClinicalEntity(
            text=text,
            entity_type=EntityType.CONDITION,
            section=SectionType.HPI,
        )

    def test_no_negation(self):
        agent = NegationDetectionAgent(llm_client=None)
        entity = self._make_entity("fever")
        result = agent.execute({
            "entities": [entity],
            "text": "Patient presents with fever and chills.",
        })
        assert result.success
        assert not result.data[0].negated

    def test_simple_pre_negation(self):
        agent = NegationDetectionAgent(llm_client=None)
        entity = self._make_entity("fever")
        result = agent.execute({
            "entities": [entity],
            "text": "Patient denies fever or chills.",
        })
        assert result.success
        assert result.data[0].negated

    def test_no_evidence_of(self):
        agent = NegationDetectionAgent(llm_client=None)
        entity = self._make_entity("pneumonia")
        result = agent.execute({
            "entities": [entity],
            "text": "No evidence of pneumonia on chest X-ray.",
        })
        assert result.success
        assert result.data[0].negated

    def test_without_pattern(self):
        agent = NegationDetectionAgent(llm_client=None)
        entity = self._make_entity("edema")
        result = agent.execute({
            "entities": [entity],
            "text": "Extremities without edema bilaterally.",
        })
        assert result.success
        assert result.data[0].negated

    def test_multiple_entities_mixed(self):
        agent = NegationDetectionAgent(llm_client=None)
        entities = [
            self._make_entity("fever"),
            self._make_entity("chest pain"),
        ]
        result = agent.execute({
            "entities": entities,
            "text": "Patient has fever. No chest pain reported.",
        })
        assert result.success
        assert not result.data[0].negated  # fever: affirmed
        assert result.data[1].negated  # chest pain: negated

    def test_invalid_input(self):
        agent = NegationDetectionAgent(llm_client=None)
        result = agent.execute("not a dict")
        assert result.failed
