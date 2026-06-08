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

        # Auto-load all 48 clinical rules into the rule engine
        if rule_engine is None:
            rule_engine = ForwardChainingEngine()
            from reasoning.rules.clinical_rules import get_all_rules
            for rule in get_all_rules():
                rule_engine.add_rule(rule)
        self.rule_engine = rule_engine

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
        # able to match and unmatch events in both graph from
        # snomed code and description
        alignment = self.graph_aligner.align(pathway, journey)

        # Step 2: Detect missing steps
        # compare the missing step with the unmatched events
        missing = self._detect_missing_steps(pathway, alignment)

        deviations.extend(missing)

        # Step 3: Detect extra steps
        # actionable extra steps
        extra = self._detect_extra_steps(alignment)

        deviations.extend(extra)

        # Step 4: Temporal constraint checking
        temporal = self._check_temporal_constraints(pathway, journey, alignment)
        deviations.extend(temporal)

        # Step 5: Ontological constraint checking (contraindications)
        # Auto-extract conditions from diagnosis events in the journey

        all_conditions = list(patient_conditions) if patient_conditions else []

        # extract all conditions from event type
        auto_conditions = self._extract_conditions_from_journey(journey)
        for c in auto_conditions:
            if c not in all_conditions:
                all_conditions.append(c)

        if all_conditions:
            contraindicated = self._check_contraindications(
                journey, all_conditions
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

        # Extract rule firing telemetry for visibility
        rule_firings_meta = []
        for f in getattr(self, "_last_firings", []):
            rule_firings_meta.append({
                "rule_name": f.rule_name,
                "matched_facts": [
                    {"type": mf.fact_type, "attributes": dict(mf.attributes)}
                    for mf in f.matched_facts
                ],
                "produced_facts": [
                    {"type": pf.fact_type, "attributes": dict(pf.attributes)}
                    for pf in f.produced_facts
                ],
            })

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
                "rules_loaded": self.rule_engine.rule_count,
                "rules_fired": len(rule_firings_meta),
                "rule_firings": rule_firings_meta,
            },
        )

    @staticmethod
    def _extract_conditions_from_journey(journey) -> list[str]:
        """Auto-extract patient conditions from diagnosis events in the journey.

        Looks at DIAGNOSIS events and maps their descriptions/ICD codes
        to known condition names used by the contraindication rules.
        """
        from knowledge_graph.graph_models import ClinicalEventType
        from ontology.contraindications import CONTRAINDICATION_RULES

        # Known condition names from the contraindication rules
        known_conditions = set()
        for rule in CONTRAINDICATION_RULES:
            known_conditions.add(rule.condition)

        # Map common terms to ontology condition names
        term_to_condition = {
            "sepsis": "Sepsis", "septic shock": "SepticShock",
            "severe sepsis": "SevereSepsis",
            "stroke": "Stroke", "ischemic stroke": "IschemicStroke",
            "hemorrhagic stroke": "HemorrhagicStroke",
            "diabetes": "Diabetes", "type 2 diabetes": "Type2Diabetes",
            "type 1 diabetes": "Type1Diabetes",
            "ckd": "ChronicKidneyDisease", "chronic kidney disease": "ChronicKidneyDisease",
            "kidney disease": "ChronicKidneyDisease", "renal failure": "AcuteKidneyFailure",
            "acute kidney": "AcuteKidneyFailure",
            "bleeding": "ActiveBleeding", "hemorrhage": "ActiveBleeding",
            "ketoacidosis": "DiabeticKetoacidosis", "dka": "DiabeticKetoacidosis",
            "hepatic": "HepaticImpairment", "liver failure": "HepaticImpairment",
            "hit": "HeparinInducedThrombocytopenia",
            "heparin-induced thrombocytopenia": "HeparinInducedThrombocytopenia",
        }

        conditions = []
        diagnosis_events = []

        for event in journey.get_events():
            if event.event_type == ClinicalEventType.DIAGNOSIS:
                diagnosis_events.append(event)

        for event in diagnosis_events:
            desc_lower = event.description.lower()

            # Check against known term mappings
            for term, condition_name in term_to_condition.items():

                # if the keyword matches in the description

                # map the synonym of the key word with the condition

                if term in desc_lower:
                    if condition_name not in conditions:
                        conditions.append(condition_name)

            # Check ICD codes
            if event.icd10_code:
                icd = event.icd10_code.upper()
                # Map common ICD prefixes
                icd_map = {
                    "A41": "Sepsis", "R652": "Sepsis",
                    "I63": "IschemicStroke", "I61": "HemorrhagicStroke",
                    "E11": "Type2Diabetes", "E10": "Type1Diabetes",
                    "N18": "ChronicKidneyDisease", "N17": "AcuteKidneyFailure",
                }
                for prefix, cond in icd_map.items():
                    if icd.startswith(prefix) and cond not in conditions:
                        conditions.append(cond)
        # add all the conditions
        return conditions

    def _detect_missing_steps(
        self,
        pathway: PathwayGraph,
        alignment: AlignmentResult,
    ) -> list[Deviation]:
        """Detect missing steps (pathway events not found in journey)."""
        deviations = []
        mandatory_events = pathway.get_mandatory_events()
        mandatory_ids = {e.event_id for e in mandatory_events}

        # if the pathway which missed was from unmatched pathway events.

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

    # Only these event types are actionable clinical steps worth comparing
    # against the pathway. Everything else is context/findings.
    _ACTIONABLE_TYPES = {
        "medication_administration", "medication_order",
        "lab_order",
        "procedure", "imaging",
    }

    # Source sections that are history/context — events from these sections
    # should never be flagged as extra steps
    _HISTORY_SECTIONS = {
        "history", "social_history", "family_history", "allergies",
        "review_of_systems", "physical_exam", "unknown",
    }

    # Keywords in event descriptions that indicate context, not current actions
    _CONTEXT_KEYWORDS = {
        "history of", "denies", "no evidence", "ruled out", "negative for",
        "previous", "prior", "family history", "social history",
        "past medical", "past surgical", "used to", "years ago",
        "examination", "general physical", "oriented", "alert",
        "no acute distress", "well nourished", "normal bowel",
        "atraumatic", "normocephalic", "supple", "nontender",
        "confused", "somnolent", "problems with", "complains of",
        "weakness", "numbness", "pain", "tenderness",
        "placement of", "placed", "unit", "facility",
    }

    def _detect_extra_steps(
        self, alignment: AlignmentResult
    ) -> list[Deviation]:
        """Detect extra steps (journey events not in pathway).

        Only flags actionable clinical events (procedures, medications, labs)
        as extra steps. Skips diagnoses, symptoms, vitals, physical exam
        findings, and history items — those are context, not pathway deviations.
        """
        deviations = []
        seen_descriptions: set[str] = set()

        for j_event in alignment.unmatched_journey_events:
            # Only flag actionable event types
            if j_event.event_type.value not in self._ACTIONABLE_TYPES:
                continue

            # Skip events from history/context sections
            source_section = j_event.metadata.get("source_section", "")
            if source_section in self._HISTORY_SECTIONS:
                continue

            # Skip context/history items based on keywords
            desc_lower = j_event.description.lower()
            if any(kw in desc_lower for kw in self._CONTEXT_KEYWORDS):
                continue

            # Skip very short descriptions (likely fragments, not real events)
            if len(j_event.description.strip()) < 4:
                continue

            # Skip duplicates (same description already flagged)
            desc_normalized = j_event.description.strip().lower()
            if desc_normalized in seen_descriptions:
                continue
            seen_descriptions.add(desc_normalized)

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
        self._last_firings = []  # Store for telemetry

        if self.rule_engine.rule_count == 0:
            return []

        # Build working memory from the alignment and journey
        memory = self._build_working_memory(pathway, journey, alignment)

        # Run the rule engine
        firings = self.rule_engine.run(memory)
        self._last_firings = firings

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
                evidence={
                    "rule_name": fact.get("rule_name", ""),
                    "source": "forward_chaining_rule",
                },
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
