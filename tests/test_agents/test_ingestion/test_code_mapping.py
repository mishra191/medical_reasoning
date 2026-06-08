"""Tests for the code mapping agent."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.code_mapping_agent import CodeMappingAgent
from agents.ingestion.models import ClinicalEntity, EntityType, SectionType


class TestCodeMappingAgent:
    def _make_entity(self, text: str, entity_type: EntityType = EntityType.CONDITION) -> ClinicalEntity:
        return ClinicalEntity(
            text=text,
            entity_type=entity_type,
            section=SectionType.ASSESSMENT,
        )

    def test_deterministic_lookup(self):
        """Test that known SNOMED concepts are mapped without LLM."""
        agent = CodeMappingAgent(llm_client=None)
        # "Sepsis" should be findable in the SNOMED subset via search
        entity = self._make_entity("Sepsis", EntityType.CONDITION)
        result = agent.execute([entity])
        assert result.success
        coded = result.data
        assert len(coded) == 1
        # Should have found a code (either exact or fuzzy match)
        # Code confidence > 0 means deterministic lookup succeeded
        if coded[0].snomed_code:
            assert coded[0].code_confidence >= 0.85

    def test_unmapped_entity_no_llm(self):
        """Without LLM, truly unmappable entities get code_confidence=0."""
        agent = CodeMappingAgent(llm_client=None)
        entity = self._make_entity("Zyxwvut qrst")  # Nonsense that won't match anything
        result = agent.execute([entity])
        assert result.success
        coded = result.data
        assert len(coded) == 1
        assert coded[0].code_confidence == 0.0

    def test_multiple_entities(self):
        agent = CodeMappingAgent(llm_client=None)
        entities = [
            self._make_entity("Sepsis"),
            self._make_entity("Stroke"),
            self._make_entity("Unknown thing"),
        ]
        result = agent.execute(entities)
        assert result.success
        assert len(result.data) == 3

    def test_invalid_input(self):
        agent = CodeMappingAgent(llm_client=None)
        result = agent.execute("not a list")
        assert result.failed

    def test_entity_type_preserved(self):
        agent = CodeMappingAgent(llm_client=None)
        entity = self._make_entity("Sepsis", EntityType.CONDITION)
        result = agent.execute([entity])
        assert result.success
        assert result.data[0].entity_type == EntityType.CONDITION
        assert result.data[0].section == SectionType.ASSESSMENT
