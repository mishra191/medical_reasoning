"""Contraindication rule evaluation against patient journeys."""

from __future__ import annotations

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    Deviation,
    DeviationType,
)
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from ontology.contraindications import (
    CONTRAINDICATION_RULES,
    ContraindicationRule,
    check_contraindication,
)


class ContraindicationChecker:
    """Checks for contraindicated medication administrations in a patient journey."""

    def check_journey(
        self,
        journey: PatientJourneyGraph,
        patient_conditions: list[str],
    ) -> list[Deviation]:
        """Check all medication administrations against patient conditions.

        Args:
            journey: The patient journey graph.
            patient_conditions: List of condition names/codes the patient has.

        Returns:
            List of deviations for contraindicated actions.
        """
        deviations = []

        # Get all medication administration events
        med_events = journey.get_events_by_type(
            ClinicalEventType.MEDICATION_ADMINISTRATION
        )

        med_events.extend(
            journey.get_events_by_type(ClinicalEventType.MEDICATION_ORDER)
        )

        for med_event in med_events:
            med_name = self._extract_medication_name(med_event)
            if not med_name:
                continue

            for condition in patient_conditions:
                rule = check_contraindication(med_name, condition)
                if rule is not None:
                    deviations.append(self._create_deviation(
                        med_event, rule, condition
                    ))

        return deviations

    def check_single(
        self,
        medication_name: str,
        patient_conditions: list[str],
    ) -> list[ContraindicationRule]:
        """Check a single medication against a list of conditions."""
        violations = []
        for condition in patient_conditions:
            rule = check_contraindication(medication_name, condition)
            if rule is not None:
                violations.append(rule)
        return violations

    def _extract_medication_name(self, event: ClinicalEvent) -> str:
        """Extract medication name from event description or SNOMED code."""
        # Try description first
        desc = event.description.lower()
        for rule in CONTRAINDICATION_RULES:
            if rule.medication.lower() in desc:
                return rule.medication
        # Try SNOMED code mapping
        code_to_name = {
            "404002": "Metformin",
            "403002": "Alteplase",
            "404015": "Glyburide",
            "404007": "SGLT2Inhibitor",
            "404008": "SGLT2Inhibitor",
            "404009": "SGLT2Inhibitor",
            "403004": "Aspirin",
            "403007": "Heparin",
        }
        if event.snomed_code and event.snomed_code in code_to_name:
            return code_to_name[event.snomed_code]
        return event.description

    def _create_deviation(
        self,
        med_event: ClinicalEvent,
        rule: ContraindicationRule,
        condition: str,
    ) -> Deviation:
        """Create a deviation for a contraindicated medication."""
        severity = 1.0 if rule.severity == "absolute" else 0.7

        explanation = (
            f"{rule.medication} is contraindicated in patients with {condition}. "
            f"Reason: {rule.reason}"
        )
        if rule.alternative:
            explanation += f" Alternative: {rule.alternative}"

        return Deviation(
            deviation_type=DeviationType.CONTRAINDICATED_ACTION,
            severity=severity,
            actual_event=med_event,
            explanation=explanation,
            causal_factors=[f"Patient has {condition}"],
            evidence={
                "medication": rule.medication,
                "condition": condition,
                "contraindication_severity": rule.severity,
                "alternative": rule.alternative,
            },
        )
