"""Tests for the section parser agent."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.section_parser_agent import SectionParserAgent
from agents.ingestion.models import SectionType


SAMPLE_NOTE = """History of Present Illness:
Patient presents with chest pain and shortness of breath.

Vital Signs:
BP 130/85, HR 88, Temp 37.0C

Labs:
Troponin 0.04, BMP normal

Assessment:
Acute chest pain, rule out ACS.

Plan:
Serial troponins, cardiology consult.
"""


class TestSectionParserAgent:
    def test_regex_based_parsing(self):
        agent = SectionParserAgent(llm_client=None)
        result = agent.execute(SAMPLE_NOTE)
        assert result.success
        sections = result.data
        assert len(sections) >= 4
        types = [s.section_type for s in sections]
        assert SectionType.HPI in types
        assert SectionType.VITALS in types
        assert SectionType.LABS in types

    def test_single_section_fallback(self):
        agent = SectionParserAgent(llm_client=None)
        result = agent.execute("Just some free text without any section headers.")
        assert result.success
        sections = result.data
        assert len(sections) == 1
        assert sections[0].section_type == SectionType.UNKNOWN

    def test_empty_input(self):
        agent = SectionParserAgent(llm_client=None)
        result = agent.execute("")
        assert result.success

    def test_invalid_input_type(self):
        agent = SectionParserAgent(llm_client=None)
        result = agent.execute(123)
        assert result.failed

    def test_preserves_section_text(self):
        agent = SectionParserAgent(llm_client=None)
        result = agent.execute(SAMPLE_NOTE)
        assert result.success
        hpi = next(s for s in result.data if s.section_type == SectionType.HPI)
        assert "chest pain" in hpi.text
