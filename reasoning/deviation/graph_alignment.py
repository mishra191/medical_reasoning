"""Graph alignment algorithm - matches expected pathway nodes to actual journey nodes.

Uses ontological subsumption (SNOMED IS-A hierarchy) for flexible matching:
an actual event code C matches an expected code P if C IS-A P.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from knowledge_graph.graph_models import ClinicalEvent, DeviationType
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from ontology.snomed_subset import SNOMEDSubset


@dataclass
class NodeMatch:
    """A match between a pathway node and a journey node."""

    pathway_event: ClinicalEvent
    journey_event: ClinicalEvent
    match_type: str  # "exact", "subsumption", "type_match"
    confidence: float = 1.0


@dataclass
class AlignmentResult:
    """Result of graph alignment between pathway and journey."""

    matches: list[NodeMatch] = field(default_factory=list)
    unmatched_pathway_events: list[ClinicalEvent] = field(default_factory=list)
    unmatched_journey_events: list[ClinicalEvent] = field(default_factory=list)

    @property
    def event_mapping(self) -> dict[str, str]:
        """Maps pathway event IDs to journey event IDs."""
        return {m.pathway_event.event_id: m.journey_event.event_id for m in self.matches}

    @property
    def reverse_mapping(self) -> dict[str, str]:
        """Maps journey event IDs to pathway event IDs."""
        return {m.journey_event.event_id: m.pathway_event.event_id for m in self.matches}

    @property
    def match_rate(self) -> float:
        total = len(self.matches) + len(self.unmatched_pathway_events)
        return len(self.matches) / total if total > 0 else 1.0


class GraphAligner:
    """Aligns expected pathway graph nodes to actual patient journey nodes."""

    def __init__(self, snomed: Optional[SNOMEDSubset] = None):
        self.snomed = snomed or SNOMEDSubset()
        try:
            self.snomed.load()
        except Exception:
            pass

    def align(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
    ) -> AlignmentResult:
        """Align pathway events to journey events.

        Strategy:
        1. Try exact SNOMED code match
        2. Try ontological subsumption (journey code IS-A pathway code)
        3. Try event type + description similarity match
        """
        result = AlignmentResult()

        # get events from both pathway_events and journey_events
        pathway_events = pathway.get_events()
        journey_events = journey.get_events_sorted_by_time()

        matched_journey_ids: set[str] = set()
        matched_pathway_ids: set[str] = set()

        # Pass 1: Exact SNOMED code match and type match first for
        #
        for p_event in pathway_events:
            if p_event.event_id in matched_pathway_ids:
                continue
            if not p_event.snomed_code:
                continue

            best_match = None
            best_confidence = 0.0


            # i believe the event id is nothing but the snomed code.

            for j_event in journey_events:
                if j_event.event_id in matched_journey_ids:
                    continue

                # mattch sonmed code and the description and then tell the
                # confidence score
                confidence = self._compute_match_score(p_event, j_event)

                if confidence > best_confidence:
                    best_confidence = confidence
                    best_match = j_event

            if best_match and best_confidence >= 0.5:
                match_type = "exact" if best_confidence >= 0.9 else (
                    "subsumption" if best_confidence >= 0.7 else "type_match"
                )
                result.matches.append(NodeMatch(
                    pathway_event=p_event,
                    journey_event=best_match,
                    match_type=match_type,
                    confidence=best_confidence,
                ))
                matched_pathway_ids.add(p_event.event_id)
                matched_journey_ids.add(best_match.event_id)

        # Pass 2: Type-based matching for remaining
        for p_event in pathway_events:
            if p_event.event_id in matched_pathway_ids:
                continue

            # iterate on all the journey events

            for j_event in journey_events:
                if j_event.event_id in matched_journey_ids:
                    continue

                # if the type of the event is matching
                # then check the similarity of the event

                if p_event.event_type == j_event.event_type:

                    desc_sim = self._description_similarity(
                        p_event.description, j_event.description
                    )

                    if desc_sim >= 0.3:
                        result.matches.append(NodeMatch(
                            pathway_event=p_event,
                            journey_event=j_event,
                            match_type="type_match",
                            confidence=0.3 + 0.2 * desc_sim,
                        ))
                        matched_pathway_ids.add(p_event.event_id)
                        matched_journey_ids.add(j_event.event_id)
                        break

        # Collect unmatched events
        for p_event in pathway_events:
            if p_event.event_id not in matched_pathway_ids:
                result.unmatched_pathway_events.append(p_event)

        for j_event in journey_events:
            if j_event.event_id not in matched_journey_ids:
                result.unmatched_journey_events.append(j_event)

        return result

    def _compute_match_score(
        self, pathway_event: ClinicalEvent, journey_event: ClinicalEvent
    ) -> float:
        """Compute match score between a pathway event and a journey event."""
        score = 0.0

        # SNOMED code matching
        if pathway_event.snomed_code and journey_event.snomed_code:
            if pathway_event.snomed_code == journey_event.snomed_code:
                score += 0.6  # Exact code match
            elif self.snomed.is_a(journey_event.snomed_code, pathway_event.snomed_code):
                score += 0.4  # Subsumption match (journey IS-A pathway)
            else:
                return 0.0  # Different codes, no match

        # Event type matching
        if pathway_event.event_type == journey_event.event_type:
            score += 0.25

        # Description similarity
        desc_sim = self._description_similarity(
            pathway_event.description, journey_event.description
        )
        score += 0.15 * desc_sim

        return min(1.0, score)

    def _description_similarity(self, desc1: str, desc2: str) -> float:
        """Simple word-overlap similarity between two descriptions."""
        if not desc1 or not desc2:
            return 0.0
        words1 = set(desc1.lower().split())
        words2 = set(desc2.lower().split())
        if not words1 or not words2:
            return 0.0
        intersection = words1 & words2
        union = words1 | words2
        return len(intersection) / len(union) if union else 0.0
