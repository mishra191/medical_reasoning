"""Clinical NER agent — extracts clinical entities from parsed sections."""

from __future__ import annotations

from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalEntity, ClinicalSection, EntityType, SectionType

SYSTEM_PROMPT = """You are a clinical named entity recognition specialist. Given a section of
a clinical note, extract all clinical entities.

Output JSON:
{
  "entities": [
    {
      "text": "exact text span from the note",
      "entity_type": "medication|procedure|condition|lab_test|vital_sign|symptom|anatomy|device",
      "span_start": 0,
      "span_end": 10,
      "confidence": 0.95
    }
  ]
}

Rules:
- Extract medications (drug names, doses, routes, frequencies)
- Extract procedures (surgeries, interventions, assessments performed)
- Extract conditions (diagnoses, diseases, syndromes)
- Extract lab tests and their values
- Extract vital signs and their values
- Extract symptoms reported by the patient
- Use the exact text span from the note
- Assign confidence based on clarity (1.0 for unambiguous, lower for uncertain)
- Do NOT extract negated entities here — negation is handled separately
"""

# Section-specific guidance for more targeted extraction
SECTION_HINTS = {
    SectionType.MEDICATIONS: "Focus on medication names, dosages, routes, and frequencies.",
    SectionType.LABS: "Focus on lab test names, values, units, and reference ranges.",
    SectionType.VITALS: "Focus on vital sign measurements: BP, HR, RR, Temp, SpO2, weight.",
    SectionType.PROCEDURES: "Focus on procedures performed, their results, and complications.",
    SectionType.ASSESSMENT: "Focus on diagnoses, differential diagnoses, and clinical impressions.",
    SectionType.HPI: "Focus on symptoms, onset, duration, severity, and associated conditions.",
    SectionType.PLAN: "Focus on planned treatments, follow-ups, and ordered tests.",
}


class ClinicalNERAgent(BaseAgent):
    """Extracts clinical entities from parsed note sections using LLM."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.CLINICAL_NER)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Extract clinical entities from sections.

        Args:
            input_data: list[ClinicalSection] from the section parser.

        Returns:
            AgentResult with list[ClinicalEntity] as data.
        """
        self._start_timer()

        if not isinstance(input_data, list):
            return self._make_result(
                success=False,
                error=f"Expected list[ClinicalSection], got {type(input_data).__name__}",
            )

        try:
            all_entities: list[ClinicalEntity] = []

            # Batch small sections together to reduce LLM calls
            batched_text_parts = []
            batched_sections = []
            current_batch = ""
            current_sections = []

            for section in input_data:
                if not section.text.strip():
                    continue
                if len(current_batch) + len(section.text) > 3000:
                    # Flush current batch
                    if current_batch:
                        batched_text_parts.append(current_batch)
                        batched_sections.append(current_sections)
                    current_batch = f"[{section.section_type.value}]\n{section.text}"
                    current_sections = [section]
                else:
                    current_batch += f"\n\n[{section.section_type.value}]\n{section.text}"
                    current_sections.append(section)

            if current_batch:
                batched_text_parts.append(current_batch)
                batched_sections.append(current_sections)

            # Process each batch
            for batch_text, sections in zip(batched_text_parts, batched_sections):
                try:
                    entities = self._extract_from_batch(batch_text, sections)
                    all_entities.extend(entities)
                except Exception as e:
                    # Try individual sections as fallback
                    for section in sections:
                        try:
                            entities = self._extract_from_section(section)
                            all_entities.extend(entities)
                        except Exception:
                            continue

            return self._make_result(
                success=True,
                data=all_entities,
                entity_count=len(all_entities),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _extract_from_batch(self, batch_text: str, sections: list[ClinicalSection]) -> list[ClinicalEntity]:
        """Extract entities from a batch of sections in one LLM call."""
        if not self.llm.available:
            return []

        section_types = [s.section_type.value for s in sections]
        hints = [SECTION_HINTS.get(s.section_type, "") for s in sections if s.section_type in SECTION_HINTS]
        hint_text = " ".join(hints) if hints else ""

        parsed = self.llm.send_for_json(
            user_message=f"Extract clinical entities from these sections:{' ' + hint_text if hint_text else ''}\n\n{batch_text}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=4096,
        )

        entities = []
        default_section = sections[0].section_type if sections else SectionType.UNKNOWN
        for e in parsed.get("entities", []):
            try:
                etype = EntityType(e["entity_type"])
            except ValueError:
                etype = EntityType.CONDITION
            entities.append(ClinicalEntity(
                text=e["text"],
                entity_type=etype,
                section=default_section,
                span_start=e.get("span_start", 0),
                span_end=e.get("span_end", 0),
                confidence=e.get("confidence", 0.8),
            ))

        return entities

    def _extract_from_section(self, section: ClinicalSection) -> list[ClinicalEntity]:
        """Extract entities from a single section (fallback)."""
        if not section.text.strip() or not self.llm.available:
            return []

        parsed = self.llm.send_for_json(
            user_message=f"Extract clinical entities from this {section.section_type.value} section:\n\n{section.text}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=4096,
        )

        entities = []
        for e in parsed.get("entities", []):
            try:
                etype = EntityType(e["entity_type"])
            except ValueError:
                etype = EntityType.CONDITION
            entities.append(ClinicalEntity(
                text=e["text"],
                entity_type=etype,
                section=section.section_type,
                span_start=e.get("span_start", 0),
                span_end=e.get("span_end", 0),
                confidence=e.get("confidence", 0.8),
            ))

        return entities
