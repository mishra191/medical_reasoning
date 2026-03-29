"""Causal analysis for detected deviations - explains WHY deviations occurred."""

from __future__ import annotations

from knowledge_graph.graph_models import Deviation, DeviationType
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.deviation.graph_alignment import AlignmentResult


class CausalAnalyzer:
    """Analyzes causal factors for detected deviations."""

    def analyze(
        self,
        deviations: list[Deviation],
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        alignment: AlignmentResult,
    ) -> list[Deviation]:
        """Add causal analysis to each deviation."""
        for deviation in deviations:
            factors = []

            # Check upstream dependencies
            upstream = self._check_upstream_dependencies(
                deviation, pathway, alignment
            )
            factors.extend(upstream)

            # Check temporal cascade
            cascade = self._check_temporal_cascade(
                deviation, deviations
            )
            factors.extend(cascade)

            # Check resource/staffing patterns (from metadata)
            resource = self._check_resource_factors(deviation, journey)
            factors.extend(resource)

            deviation.causal_factors = factors

        return deviations

    def _check_upstream_dependencies(
        self,
        deviation: Deviation,
        pathway: PathwayGraph,
        alignment: AlignmentResult,
    ) -> list[str]:
        """Check if an upstream step being missing/delayed caused this deviation."""
        factors = []

        if deviation.expected_event is None:
            return factors

        # Find predecessors in the pathway
        predecessors = pathway.get_predecessors(deviation.expected_event.event_id)

        for pred in predecessors:
            # Check if this predecessor is unmatched (missing)
            if pred.event_id in [
                e.event_id for e in alignment.unmatched_pathway_events
            ]:
                factors.append(
                    f"Upstream step '{pred.description}' was missing, "
                    f"which may have prevented or delayed '{deviation.expected_event.description}'"
                )

        return factors

    def _check_temporal_cascade(
        self,
        deviation: Deviation,
        all_deviations: list[Deviation],
    ) -> list[str]:
        """Check if other deviations caused a temporal cascade."""
        factors = []

        if deviation.deviation_type not in (
            DeviationType.DELAYED_STEP,
            DeviationType.TEMPORAL_VIOLATION,
        ):
            return factors

        # Look for earlier deviations that could cascade
        for other in all_deviations:
            if other.deviation_id == deviation.deviation_id:
                continue
            if other.deviation_type == DeviationType.DELAYED_STEP:
                if other.actual_event and deviation.expected_event:
                    if (
                        other.actual_event.timestamp
                        and deviation.expected_event.timestamp is None
                    ):
                        factors.append(
                            f"Delay in '{other.actual_event.description}' may have "
                            f"caused cascading delay"
                        )

        return factors

    def _check_resource_factors(
        self,
        deviation: Deviation,
        journey: PatientJourneyGraph,
    ) -> list[str]:
        """Check for resource-related causal factors from event metadata."""
        factors = []

        if deviation.actual_event and deviation.actual_event.metadata:
            meta = deviation.actual_event.metadata
            if meta.get("staffing_issue"):
                factors.append("Staffing constraints may have contributed to this deviation")
            if meta.get("equipment_delay"):
                factors.append("Equipment availability delay noted")

        return factors
