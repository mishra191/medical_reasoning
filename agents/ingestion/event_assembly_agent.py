"""Event assembly agent — assembles ClinicalEvents from coded entities and temporal anchors.

This is a fully deterministic agent (no LLM required).
"""

from __future__ import annotations

import math
from typing import Any

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.ingestion.models import (
    CodedEntity,
    EntityType,
    ExtractedEvent,
    IngestionResult,
    SectionType,
    TemporalAnchor,
)
from knowledge_graph.graph_models import ClinicalEventType

# Map entity types to clinical event types
ENTITY_TO_EVENT_TYPE: dict[EntityType, ClinicalEventType] = {
    EntityType.MEDICATION: ClinicalEventType.MEDICATION_ADMINISTRATION,
    EntityType.PROCEDURE: ClinicalEventType.PROCEDURE,
    EntityType.CONDITION: ClinicalEventType.DIAGNOSIS,
    EntityType.LAB_TEST: ClinicalEventType.LAB_RESULT,
    EntityType.VITAL_SIGN: ClinicalEventType.VITAL_SIGN,
    EntityType.SYMPTOM: ClinicalEventType.ASSESSMENT,
    EntityType.DEVICE: ClinicalEventType.PROCEDURE,
}

# Section context can override entity-based type assignment
SECTION_EVENT_OVERRIDES: dict[SectionType, dict[EntityType, ClinicalEventType]] = {
    SectionType.MEDICATIONS: {
        EntityType.MEDICATION: ClinicalEventType.MEDICATION_ADMINISTRATION,
    },
    SectionType.LABS: {
        EntityType.LAB_TEST: ClinicalEventType.LAB_RESULT,
    },
    SectionType.VITALS: {
        EntityType.VITAL_SIGN: ClinicalEventType.VITAL_SIGN,
    },
    SectionType.IMAGING: {
        EntityType.PROCEDURE: ClinicalEventType.IMAGING,
    },
    SectionType.PLAN: {
        EntityType.MEDICATION: ClinicalEventType.MEDICATION_ORDER,
        EntityType.LAB_TEST: ClinicalEventType.LAB_ORDER,
        EntityType.PROCEDURE: ClinicalEventType.PROCEDURE,
    },
    SectionType.ASSESSMENT: {
        EntityType.CONDITION: ClinicalEventType.DIAGNOSIS,
    },
    SectionType.DISCHARGE_SUMMARY: {
        EntityType.CONDITION: ClinicalEventType.DISCHARGE,
    },
}


class EventAssemblyAgent(BaseAgent):
    """Assembles structured clinical events from coded entities and temporal anchors.

    This is a deterministic agent — no LLM calls.
    """

    def __init__(self, confidence_threshold: float = 0.7):
        super().__init__(role=AgentRole.EVENT_ASSEMBLY)
        self.confidence_threshold = confidence_threshold

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Assemble events from coded entities and temporal anchors.

        Args:
            input_data: dict with keys:
                - "entities": list[CodedEntity]
                - "anchors": list[TemporalAnchor]
                - "patient_id": str

        Returns:
            AgentResult with IngestionResult as data.
        """
        self._start_timer()

        if not isinstance(input_data, dict) or "entities" not in input_data:
            return self._make_result(
                success=False,
                error="Expected dict with 'entities', 'anchors', and 'patient_id'",
            )

        try:
            entities: list[CodedEntity] = input_data["entities"]
            anchors: list[TemporalAnchor] = input_data.get("anchors", [])
            patient_id: str = input_data.get("patient_id", "unknown")

            # Build anchor lookup by entity reference text
            anchor_map: dict[str, TemporalAnchor] = {}
            for anchor in anchors:
                anchor_map[anchor.entity_ref] = anchor

            events: list[ExtractedEvent] = []
            low_confidence: list[ExtractedEvent] = []

            for entity in entities:
                # Skip negated entities (but store in metadata for audit)
                if entity.negated:
                    continue

                event = self._build_event(entity, anchor_map)

                if event.confidence >= self.confidence_threshold:
                    events.append(event)
                else:
                    low_confidence.append(event)

            result = IngestionResult(
                patient_id=patient_id,
                events=events,
                low_confidence_events=low_confidence,
                confidence_threshold=self.confidence_threshold,
            )

            return self._make_result(
                success=True,
                data=result,
                event_count=len(events),
                low_confidence_count=len(low_confidence),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _build_event(
        self, entity: CodedEntity, anchor_map: dict[str, TemporalAnchor]
    ) -> ExtractedEvent:
        """Build a single ExtractedEvent from a coded entity."""
        # Determine event type from entity type + section context
        event_type = self._resolve_event_type(entity)

        # Look up temporal anchor
        anchor = anchor_map.get(entity.text)
        timestamp = anchor.absolute_time if anchor else None
        temporal_confidence = anchor.confidence if anchor else 0.5

        # Compute overall confidence as geometric mean
        confidence = self._compute_confidence(
            entity_confidence=entity.confidence,
            code_confidence=entity.code_confidence,
            temporal_confidence=temporal_confidence,
        )

        metadata = {}
        if entity.snomed_code:
            metadata["snomed_code_source"] = (
                "exact" if entity.code_confidence >= 1.0
                else "fuzzy" if entity.code_confidence >= 0.85
                else "llm" if entity.code_confidence >= 0.7
                else "unmapped"
            )

        return ExtractedEvent(
            event_type=event_type,
            description=entity.text,
            entities=[entity],
            timestamp=timestamp,
            confidence=confidence,
            source_section=entity.section,
            negated=entity.negated,
            metadata=metadata,
        )

    @staticmethod
    def _resolve_event_type(entity: CodedEntity) -> ClinicalEventType:
        """Determine event type from entity type and section context."""
        # Check section-specific overrides first
        section_overrides = SECTION_EVENT_OVERRIDES.get(entity.section, {})
        if entity.entity_type in section_overrides:
            return section_overrides[entity.entity_type]

        # Fall back to entity type mapping
        return ENTITY_TO_EVENT_TYPE.get(entity.entity_type, ClinicalEventType.ASSESSMENT)

    @staticmethod
    def _compute_confidence(
        entity_confidence: float,
        code_confidence: float,
        temporal_confidence: float,
    ) -> float:
        """Compute overall confidence as geometric mean of component confidences."""
        # Avoid zero (would zero out the whole score)
        values = [max(v, 0.01) for v in [entity_confidence, code_confidence, temporal_confidence]]
        return round(math.prod(values) ** (1 / len(values)), 3)
