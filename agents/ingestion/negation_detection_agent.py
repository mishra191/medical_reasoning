"""Negation detection agent — flags negated clinical entities.

Uses a hybrid approach: NegEx-style rules first, LLM for ambiguous cases only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalEntity


class NegationDetectionAgent(BaseAgent):
    """Detects negation on clinical entities using rule-based NegEx patterns.

    For ambiguous cases (entity near a negation cue but with complex syntax),
    optionally falls back to LLM.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.NEGATION_DETECTION)
        self.llm = llm_client or LLMClient()
        self._patterns = self._load_patterns()

    @staticmethod
    def _load_patterns() -> dict:
        data_path = Path(__file__).parent / "data" / "negation_patterns.json"
        try:
            with open(data_path) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {"pre_negation_triggers": [], "post_negation_triggers": [], "termination_triggers": []}

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Detect negation on entities.

        Args:
            input_data: dict with keys:
                - "entities": list[ClinicalEntity]
                - "text": the original clinical text

        Returns:
            AgentResult with list[ClinicalEntity] (negated field updated).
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
            text_lower = text.lower()

            updated_entities = []
            ambiguous: list[ClinicalEntity] = []

            for entity in entities:
                result = self._check_negation_rules(entity, text_lower)
                if result == "negated":
                    entity_copy = entity.model_copy(update={"negated": True})
                    updated_entities.append(entity_copy)
                elif result == "ambiguous":
                    ambiguous.append(entity)
                    updated_entities.append(entity)  # placeholder
                else:
                    updated_entities.append(entity)

            # LLM fallback for ambiguous cases
            if ambiguous and self.llm.available:
                resolved = self._resolve_ambiguous(ambiguous, text)
                ambiguous_map = {e.text: e for e in resolved}
                for i, entity in enumerate(updated_entities):
                    if entity.text in ambiguous_map:
                        updated_entities[i] = ambiguous_map[entity.text]

            negated_count = sum(1 for e in updated_entities if e.negated)
            return self._make_result(
                success=True,
                data=updated_entities,
                negated_count=negated_count,
                total_count=len(updated_entities),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _check_negation_rules(self, entity: ClinicalEntity, text_lower: str) -> str:
        """Apply NegEx-style rules. Returns 'negated', 'affirmed', or 'ambiguous'."""
        entity_lower = entity.text.lower()
        entity_pos = text_lower.find(entity_lower)
        if entity_pos == -1:
            return "affirmed"

        # Check pre-negation triggers (before the entity)
        pre_text = text_lower[:entity_pos].strip()
        for trigger in self._patterns.get("pre_negation_triggers", []):
            phrase = trigger["phrase"]
            max_window = trigger.get("max_window", 5)

            if pre_text.endswith(phrase) or phrase + " " in pre_text[-(len(phrase) + max_window * 8):]:
                # Check for termination triggers between negation cue and entity
                between = pre_text[pre_text.rfind(phrase) + len(phrase):]
                terminated = any(
                    t in between for t in self._patterns.get("termination_triggers", [])
                )
                if not terminated:
                    return "negated"

        # Check post-negation triggers (after the entity)
        post_text = text_lower[entity_pos + len(entity_lower):].strip()
        for trigger in self._patterns.get("post_negation_triggers", []):
            phrase = trigger["phrase"]
            max_window = trigger.get("max_window", 5)

            if post_text.startswith(phrase) or phrase in post_text[:len(phrase) + max_window * 8]:
                return "negated"

        return "affirmed"

    def _resolve_ambiguous(
        self, entities: list[ClinicalEntity], text: str
    ) -> list[ClinicalEntity]:
        """Use LLM to resolve ambiguous negation cases."""
        entity_texts = [e.text for e in entities]
        prompt = (
            f"For each of the following clinical entities, determine if it is NEGATED "
            f"(denied, absent, ruled out) or AFFIRMED (present, confirmed) in this text:\n\n"
            f"Text: {text}\n\n"
            f"Entities: {entity_texts}\n\n"
            f'Output JSON: {{"results": [{{"entity": "...", "negated": true/false}}]}}'
        )
        parsed = self.llm.send_for_json(
            user_message=prompt,
            system_prompt="You are a clinical text negation specialist.",
            max_tokens=2048,
        )

        entity_map = {e.text: e for e in entities}
        results = []
        for r in parsed.get("results", []):
            entity = entity_map.get(r["entity"])
            if entity:
                results.append(entity.model_copy(update={"negated": r.get("negated", False)}))

        return results
