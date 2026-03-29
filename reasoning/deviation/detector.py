"""Core deviation detection pipeline.

Orchestrates all reasoning components:
1. Graph alignment (structural matching)
2. Temporal constraint checking (Allen's algebra)
3. Ontological constraint checking (OWL DL)
4. Rule-based sequential checking (forward chaining)
5. Severity scoring
6. Causal analysis
"""

from __future__ import annotations

from typing import Optional

from knowledge_graph.graph_models import (
    ClinicalEvent,
    Deviation,
    DeviationReport,
    DeviationType,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.deviation.causal_analysis import CausalAnalyzer
from reasoning.deviation.graph_alignment import AlignmentResult, GraphAligner
from reasoning.deviation.scoring import DeviationScorer
from reasoning.ontological.contraindication_check import ContraindicationChecker
from reasoning.rules.rule_engine import Fact, ForwardChainingEngine, WorkingMemory
from reasoning.temporal.constraint_checker import TemporalConstraintChecker


class DeviationDetector:
    """Main deviation detection pipeline.

    This is the core engine that detects deviations between an expected
    care pathway and an actual patient journey. All reasoning is formal
    and deterministic - no LLM is used here.
    """

    def __init__(
        self,
        temporal_tolerance_minutes: float = 5.0,
        rule_engine: Optional[ForwardChainingEngine] = None,
    ):
        self.graph_aligner = GraphAligner()
        self.temporal_checker = TemporalConstraintChecker(
            tolerance_minutes=temporal_tolerance_minutes
        )
        self.contraindication_checker = ContraindicationChecker()
        self.scorer = DeviationScorer()
        self.causal_analyzer = CausalAnalyzer()
        self.rule_engine = rule_engine or ForwardChainingEngine()

    def detect(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        patient_conditions: list[str] | None = None,
    ) -> DeviationReport:
        """Run the full deviation detection pipeline.

        Args:
            pathway: Expected care pathway graph.
            journey: Actual patient journey graph.
            patient_conditions: List of patient condition names for contraindication checking.

        Returns:
            DeviationReport with all detected deviations.
        """
        deviations: list[Deviation] = []

        # Step 1: Graph alignment
        # able to match and unmatch events in both graph
        alignment = self.graph_aligner.align(pathway, journey)

        # Step 2: Detect missing steps
        # compare this with mandatory events
        missing = self._detect_missing_steps(pathway, alignment)
        deviations.extend(missing)

        # Step 3: Detect extra steps
        extra = self._detect_extra_steps(alignment)
        deviations.extend(extra)

        # Step 4: Temporal constraint checking
        temporal = self._check_temporal_constraints(pathway, journey, alignment)
        deviations.extend(temporal)

        # Step 5: Ontological constraint checking (contraindications)
        if patient_conditions:
            contraindicated = self._check_contraindications(
                journey, patient_conditions
            )
            deviations.extend(contraindicated)

        # Step 6: Rule-based checking
        rule_deviations = self._run_rule_engine(pathway, journey, alignment)
        deviations.extend(rule_deviations)

        # Step 7: Deduplicate deviations
        deviations = self._deduplicate(deviations)

        # Step 8: Score all deviations
        for d in deviations:
            self.scorer.score_and_update(d)

        # Step 9: Causal analysis
        deviations = self.causal_analyzer.analyze(
            deviations, pathway, journey, alignment
        )

        # Build report
        compliance_score = self.scorer.compute_overall_compliance(deviations)

        return DeviationReport(
            patient_id=journey.patient_id,
            pathway_id=pathway.pathway_id,
            pathway_name=pathway.pathway_name,
            deviations=deviations,
            overall_compliance_score=compliance_score,
            summary=self._generate_summary(deviations, compliance_score),
            metadata={
                "alignment_match_rate": alignment.match_rate,
                "total_pathway_events": pathway.node_count(),
                "total_journey_events": journey.node_count(),
                "matched_events": len(alignment.matches),
            },
        )

    def _detect_missing_steps(
        self,
        pathway: PathwayGraph,
        alignment: AlignmentResult,
    ) -> list[Deviation]:
        """Detect missing steps (pathway events not found in journey)."""
        deviations = []
        mandatory_events = pathway.get_mandatory_events()
        mandatory_ids = {e.event_id for e in mandatory_events}

        for p_event in alignment.unmatched_pathway_events:
            is_mandatory = p_event.event_id in mandatory_ids
            if not is_mandatory:
                # Check if conditional edge conditions were met
                continue

            deviations.append(Deviation(
                deviation_type=DeviationType.MISSING_STEP,
                severity=0.9,
                expected_event=p_event,
                explanation=f"Required pathway step '{p_event.description}' was not performed",
            ))

        return deviations

    def _detect_extra_steps(
        self, alignment: AlignmentResult
    ) -> list[Deviation]:
        """Detect extra steps (journey events not in pathway)."""
        deviations = []
        for j_event in alignment.unmatched_journey_events:
            # Skip triage/encounter events - these are infrastructure
            if j_event.event_type.value in ("triage",):
                continue
            deviations.append(Deviation(
                deviation_type=DeviationType.EXTRA_STEP,
                severity=0.2,
                actual_event=j_event,
                explanation=f"Event '{j_event.description}' is not part of the expected pathway",
            ))

        return deviations

    def _check_temporal_constraints(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        alignment: AlignmentResult,
    ) -> list[Deviation]:
        """Check all temporal constraints and return deviations for violations."""
        result = self.temporal_checker.check_constraints(
            pathway, journey, alignment.event_mapping
        )

        deviations = []
        for violation in result.violations:
            if not violation.is_mandatory:
                continue

            # Determine deviation type from violation
            if violation.is_ordering_violation:
                dev_type = DeviationType.WRONG_ORDER
            elif violation.violation_magnitude_minutes > 0:
                dev_type = DeviationType.DELAYED_STEP
            else:
                dev_type = DeviationType.TEMPORAL_VIOLATION

            # Find the pathway events
            p_source = pathway.get_event(violation.source_event_id)
            p_target = pathway.get_event(violation.target_event_id)
            j_target_id = alignment.event_mapping.get(violation.target_event_id)
            j_target = journey.get_event(j_target_id) if j_target_id else None

            # Find the temporal constraint from the pathway edge
            edge = pathway.get_edge(violation.source_event_id, violation.target_event_id)
            tc = edge.temporal_constraint if edge else None

            deviations.append(Deviation(
                deviation_type=dev_type,
                severity=violation.severity,
                expected_event=p_target,
                actual_event=j_target,
                temporal_constraint_violated=tc,
                explanation=violation.description,
                evidence={
                    "actual_minutes": violation.actual_minutes,
                    "expected_max_minutes": violation.expected_max_minutes,
                    "violation_magnitude": violation.violation_magnitude_minutes,
                },
            ))

        return deviations

    def _check_contraindications(
        self,
        journey: PatientJourneyGraph,
        patient_conditions: list[str],
    ) -> list[Deviation]:
        """Check for contraindicated medications given patient conditions."""
        return self.contraindication_checker.check_journey(
            journey, patient_conditions
        )

    def _run_rule_engine(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        alignment: AlignmentResult,
    ) -> list[Deviation]:
        """Run the forward-chaining rule engine to detect additional deviations."""
        if self.rule_engine.rule_count == 0:
            return []

        # Build working memory from the alignment and journey
        memory = self._build_working_memory(pathway, journey, alignment)

        # Run the rule engine
        firings = self.rule_engine.run(memory)

        # Extract deviation facts
        deviations = []
        for fact in memory.get_facts("deviation"):
            dev_type_str = fact.get("deviation_type", "temporal_violation")
            try:
                dev_type = DeviationType(dev_type_str)
            except ValueError:
                dev_type = DeviationType.TEMPORAL_VIOLATION

            deviations.append(Deviation(
                deviation_type=dev_type,
                severity=fact.get("severity", 0.5),
                explanation=fact.get("explanation", ""),
                evidence={"rule_name": fact.get("rule_name", "")},
            ))

        return deviations

    def _build_working_memory(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        alignment: AlignmentResult,
    ) -> WorkingMemory:
        """Build working memory facts from pathway, journey, and alignment."""
        memory = WorkingMemory()

        # Add facts for matched events
        for match in alignment.matches:
            memory.add_fact(Fact(
                fact_type="event_present",
                attributes={
                    "pathway_event_id": match.pathway_event.event_id,
                    "journey_event_id": match.journey_event.event_id,
                    "event_type": match.journey_event.event_type.value,
                    "snomed_code": match.journey_event.snomed_code or "",
                    "description": match.journey_event.description,
                },
            ))

        # Add facts for missing events
        for p_event in alignment.unmatched_pathway_events:
            memory.add_fact(Fact(
                fact_type="event_missing",
                attributes={
                    "pathway_event_id": p_event.event_id,
                    "event_type": p_event.event_type.value,
                    "snomed_code": p_event.snomed_code or "",
                    "description": p_event.description,
                },
            ))

        # Add facts for lab values from journey
        for event in journey.get_events():
            if event.metadata.get("value") is not None:
                memory.add_fact(Fact(
                    fact_type="lab_value",
                    attributes={
                        "event_id": event.event_id,
                        "snomed_code": event.snomed_code or "",
                        "test": event.description,
                        "value": event.metadata["value"],
                        "unit": event.metadata.get("unit", ""),
                    },
                ))

            # Add facts for conditions
            if event.metadata.get("resource_type") == "Condition":
                memory.add_fact(Fact(
                    fact_type="condition_present",
                    attributes={
                        "event_id": event.event_id,
                        "snomed_code": event.snomed_code or "",
                        "description": event.description,
                    },
                ))

        return memory

    def _deduplicate(self, deviations: list[Deviation]) -> list[Deviation]:
        """Remove duplicate deviations based on type and event IDs."""
        seen = set()
        unique = []
        for d in deviations:
            key = (
                d.deviation_type,
                d.expected_event.event_id if d.expected_event else "",
                d.actual_event.event_id if d.actual_event else "",
            )
            if key not in seen:
                seen.add(key)
                unique.append(d)
        return unique

    def _generate_summary(
        self, deviations: list[Deviation], compliance_score: float
    ) -> str:
        """Generate a summary string for the deviation report."""
        if not deviations:
            return "Patient journey is fully compliant with the expected care pathway."

        n = len(deviations)
        critical = sum(1 for d in deviations if d.severity >= 0.8)
        type_counts = {}
        for d in deviations:
            type_counts[d.deviation_type.value] = (
                type_counts.get(d.deviation_type.value, 0) + 1
            )

        parts = [f"Detected {n} deviation(s) from the expected care pathway."]
        if critical > 0:
            parts.append(f"{critical} critical deviation(s) requiring immediate review.")
        parts.append(f"Overall compliance score: {compliance_score:.0%}.")
        type_str = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in type_counts.items())
        parts.append(f"Breakdown: {type_str}.")

        return " ".join(parts)
