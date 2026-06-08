"""Code mapping agent — maps clinical entities to SNOMED/ICD-10 codes.

Hybrid approach: deterministic lookup first, LLM fallback for unmapped entities.
"""

from __future__ import annotations

from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalEntity, CodedEntity


class CodeMappingAgent(BaseAgent):
    """Maps clinical entities to SNOMED CT and ICD-10 codes.

    Strategy:
    1. Exact match against SNOMEDSubset display names
    2. Fuzzy match (normalized substring matching)
    3. LLM fallback for entities that couldn't be mapped deterministically

    Confidence: 1.0 exact, 0.9 fuzzy, 0.7 LLM-suggested
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.CODE_MAPPING)
        self.llm = llm_client or LLMClient()
        self._snomed = None
        self._icd10 = None

    def _get_snomed(self):
        if self._snomed is None:
            from ontology.snomed_subset import SNOMEDSubset
            self._snomed = SNOMEDSubset()
            self._snomed.load()
        return self._snomed

    def _get_icd10(self):
        if self._icd10 is None:
            try:
                from ontology.icd10_mapping import ICD10Mapping
                self._icd10 = ICD10Mapping()
                self._icd10.load()
            except (ImportError, Exception):
                self._icd10 = None
        return self._icd10

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Map entities to clinical codes.

        Args:
            input_data: list[ClinicalEntity]

        Returns:
            AgentResult with list[CodedEntity] as data.
        """
        self._start_timer()

        if not isinstance(input_data, list):
            return self._make_result(
                success=False,
                error=f"Expected list[ClinicalEntity], got {type(input_data).__name__}",
            )

        try:
            coded: list[CodedEntity] = []
            unmapped: list[ClinicalEntity] = []

            for entity in input_data:
                result = self._deterministic_lookup(entity)
                if result is not None:
                    coded.append(result)
                else:
                    unmapped.append(entity)

            # LLM fallback for unmapped entities
            if unmapped and self.llm.available:
                llm_coded = self._llm_mapping(unmapped)
                coded.extend(llm_coded)
            else:
                # If no LLM, create CodedEntity without codes
                for entity in unmapped:
                    coded.append(CodedEntity(
                        **entity.model_dump(),
                        code_confidence=0.0,
                    ))

            exact = sum(1 for c in coded if c.code_confidence >= 1.0)
            fuzzy = sum(1 for c in coded if 0.8 <= c.code_confidence < 1.0)
            llm_mapped = sum(1 for c in coded if 0.5 <= c.code_confidence < 0.8)

            return self._make_result(
                success=True,
                data=coded,
                exact_matches=exact,
                fuzzy_matches=fuzzy,
                llm_matches=llm_mapped,
                unmapped=sum(1 for c in coded if c.code_confidence == 0.0),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _deterministic_lookup(self, entity: ClinicalEntity) -> Optional[CodedEntity]:
        """Try exact and fuzzy SNOMED lookup."""
        snomed = self._get_snomed()

        # Exact match
        code = snomed.find_code(entity.text)
        if code:
            return CodedEntity(
                **entity.model_dump(),
                snomed_code=code,
                code_confidence=1.0,
            )

        # Fuzzy: search for substring matches
        results = snomed.search(entity.text)
        if results:
            # Take the best match (shortest display name that contains the entity text)
            best = min(results, key=lambda r: len(r["display"]))
            return CodedEntity(
                **entity.model_dump(),
                snomed_code=best["code"],
                code_confidence=0.9,
            )

        # Try with individual words for multi-word entities
        words = entity.text.lower().split()
        if len(words) > 1:
            for word in words:
                if len(word) >= 4:  # Skip short words
                    results = snomed.search(word)
                    if results:
                        best = min(results, key=lambda r: len(r["display"]))
                        return CodedEntity(
                            **entity.model_dump(),
                            snomed_code=best["code"],
                            code_confidence=0.85,
                        )

        return None

    def _llm_mapping(self, entities: list[ClinicalEntity]) -> list[CodedEntity]:
        """Use LLM to suggest SNOMED codes for unmapped entities."""
        snomed = self._get_snomed()

        # Include a sample of SNOMED codes in the prompt for context
        sample_codes = []
        for tag in ["disorder", "procedure", "substance", "finding"]:
            concepts = snomed.get_concepts_by_tag(tag)[:10]
            for c in concepts:
                sample_codes.append(f"{c['code']}: {c['display']}")

        entity_list = [{"text": e.text, "type": e.entity_type.value} for e in entities]

        prompt = (
            f"Map these clinical entities to SNOMED CT codes.\n\n"
            f"Available SNOMED codes (subset):\n{chr(10).join(sample_codes[:40])}\n\n"
            f"Entities to map:\n{entity_list}\n\n"
            f'Output JSON: {{"mappings": [{{"text": "...", "snomed_code": "code or null", '
            f'"icd10_code": "code or null"}}]}}'
        )

        parsed = self.llm.send_for_json(
            user_message=prompt,
            system_prompt="You are a clinical coding specialist.",
            max_tokens=4096,
        )

        entity_map = {e.text: e for e in entities}
        coded = []
        for m in parsed.get("mappings", []):
            entity = entity_map.get(m["text"])
            if entity:
                snomed_code = m.get("snomed_code")
                # Validate the code exists in our subset
                if snomed_code and snomed.get_concept(snomed_code) is None:
                    snomed_code = None

                coded.append(CodedEntity(
                    **entity.model_dump(),
                    snomed_code=snomed_code,
                    icd10_code=m.get("icd10_code"),
                    code_confidence=0.7 if snomed_code else 0.0,
                ))
                del entity_map[m["text"]]

        # Add any remaining unmapped entities
        for entity in entity_map.values():
            coded.append(CodedEntity(**entity.model_dump(), code_confidence=0.0))

        return coded
