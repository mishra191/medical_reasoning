"""Temporal extraction agent — resolves dates, relative times, and event sequences."""

from __future__ import annotations

from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalEntity, TemporalAnchor

SYSTEM_PROMPT = """You are a clinical temporal information extraction specialist. Given clinical
entities and the original text, extract temporal information for each entity.

Output JSON:
{
  "anchors": [
    {
      "entity_ref": "entity text",
      "absolute_time": "ISO 8601 datetime or null",
      "relative_expression": "e.g. '2 hours after admission' or null",
      "reference_point": "e.g. 'admission' or 'onset' or null",
      "confidence": 0.9
    }
  ]
}

Rules:
- Extract absolute dates/times when mentioned (e.g., "2025-01-15 08:00", "January 15th at 8am")
- Resolve relative times (e.g., "2 hours after admission", "on day 3", "POD 1")
- Identify temporal sequences (e.g., "before the CT scan", "following intubation")
- If a reference datetime is available, convert relative expressions to absolute times
- Assign confidence: 1.0 for explicit timestamps, 0.8 for relative with clear reference, 0.5 for inferred
- If no temporal information exists for an entity, omit it from the output
"""


class TemporalExtractionAgent(BaseAgent):
    """Extracts temporal anchors for clinical entities using LLM."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.TEMPORAL_EXTRACTION)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Extract temporal anchors.

        Args:
            input_data: dict with keys:
                - "entities": list[ClinicalEntity]
                - "text": original clinical text
                - "reference_time": optional ISO datetime string for resolving relative times

        Returns:
            AgentResult with list[TemporalAnchor] as data.
        """
        self._start_timer()

        if not isinstance(input_data, dict) or "entities" not in input_data:
            return self._make_result(
                success=False,
                error="Expected dict with 'entities' and 'text' keys",
            )

        try:
            entities = input_data["entities"]
            text = input_data.get("text", "")
            ref_time = input_data.get("reference_time")

            if not self.llm.available:
                return self._make_result(success=True, data=[], anchors_found=0)

            # Process in batches to avoid LLM output truncation.
            # Each batch of 30 entities can comfortably fit in 8K tokens.
            BATCH_SIZE = 30
            ref_hint = f"\nReference datetime: {ref_time}" if ref_time else ""

            # Truncate text to keep prompt manageable
            text_for_prompt = text[:6000]

            all_anchors = []
            for batch_start in range(0, len(entities), BATCH_SIZE):
                batch = entities[batch_start:batch_start + BATCH_SIZE]
                entity_texts = [e.text[:80] for e in batch]

                try:
                    parsed = self.llm.send_for_json(
                        user_message=(
                            f"Extract temporal information for these {len(batch)} clinical entities:\n"
                            f"Entities: {entity_texts}{ref_hint}\n\n"
                            f"Clinical text:\n{text_for_prompt}"
                        ),
                        system_prompt=SYSTEM_PROMPT,
                        max_tokens=8192,
                    )
                except Exception as batch_err:
                    # Skip failed batch, continue with the rest
                    continue

                from datetime import datetime
                for a in parsed.get("anchors", []):
                    abs_time = None
                    if a.get("absolute_time"):
                        try:
                            abs_time = datetime.fromisoformat(a["absolute_time"])
                        except (ValueError, TypeError):
                            pass

                    all_anchors.append(TemporalAnchor(
                        entity_ref=a.get("entity_ref", ""),
                        absolute_time=abs_time,
                        relative_expression=a.get("relative_expression"),
                        reference_point=a.get("reference_point"),
                        confidence=a.get("confidence", 0.7),
                    ))

            return self._make_result(
                success=True,
                data=all_anchors,
                anchors_found=len(all_anchors),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))
