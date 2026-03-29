"""Drug contraindication rules encoded in OWL."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ContraindicationRule:
    """A contraindication rule linking a medication to a condition."""

    medication: str
    condition: str
    severity: str  # "absolute" or "relative"
    reason: str
    alternative: str = ""


# Clinical contraindication knowledge base
CONTRAINDICATION_RULES: list[ContraindicationRule] = [
    # Sepsis-related
    ContraindicationRule(
        medication="Aminoglycoside",
        condition="AcuteKidneyFailure",
        severity="relative",
        reason="Nephrotoxic; may worsen renal function",
        alternative="Adjust dose or use alternative antibiotic",
    ),
    # Stroke-related
    ContraindicationRule(
        medication="Alteplase",
        condition="HemorrhagicStroke",
        severity="absolute",
        reason="tPA is contraindicated in hemorrhagic stroke; will worsen bleeding",
        alternative="Neurosurgery consult for hemorrhagic stroke management",
    ),
    ContraindicationRule(
        medication="Alteplase",
        condition="ActiveBleeding",
        severity="absolute",
        reason="Risk of worsening hemorrhage",
    ),
    ContraindicationRule(
        medication="Anticoagulant",
        condition="HemorrhagicStroke",
        severity="absolute",
        reason="Anticoagulation contraindicated in active cerebral hemorrhage",
    ),
    # Diabetes-related
    ContraindicationRule(
        medication="Metformin",
        condition="ChronicKidneyDisease",
        severity="relative",
        reason="Contraindicated when eGFR < 30 mL/min due to lactic acidosis risk",
        alternative="Switch to insulin or DPP-4 inhibitor",
    ),
    ContraindicationRule(
        medication="Metformin",
        condition="AcuteKidneyFailure",
        severity="absolute",
        reason="Risk of lactic acidosis in acute renal failure",
        alternative="Switch to insulin",
    ),
    ContraindicationRule(
        medication="Glyburide",
        condition="ChronicKidneyDisease",
        severity="relative",
        reason="Increased risk of hypoglycemia with impaired renal clearance",
        alternative="Use glipizide or insulin",
    ),
    ContraindicationRule(
        medication="Glyburide",
        condition="HepaticImpairment",
        severity="relative",
        reason="Hepatic metabolism impaired",
        alternative="Use insulin",
    ),
    ContraindicationRule(
        medication="SGLT2Inhibitor",
        condition="Type1Diabetes",
        severity="relative",
        reason="Increased risk of diabetic ketoacidosis",
    ),
    ContraindicationRule(
        medication="SGLT2Inhibitor",
        condition="DiabeticKetoacidosis",
        severity="absolute",
        reason="May worsen ketoacidosis",
        alternative="Use insulin for DKA management",
    ),
    # Cross-pathway
    ContraindicationRule(
        medication="Aspirin",
        condition="ActiveBleeding",
        severity="absolute",
        reason="Antiplatelet therapy contraindicated in active bleeding",
    ),
    ContraindicationRule(
        medication="Heparin",
        condition="HeparinInducedThrombocytopenia",
        severity="absolute",
        reason="Risk of severe thrombotic events",
        alternative="Use argatroban or bivalirudin",
    ),
]


def get_contraindications_for_medication(medication_name: str) -> list[ContraindicationRule]:
    """Get all contraindication rules for a given medication."""
    return [
        rule for rule in CONTRAINDICATION_RULES
        if rule.medication.lower() == medication_name.lower()
        or medication_name.lower() in rule.medication.lower()
    ]


def get_contraindications_for_condition(condition_name: str) -> list[ContraindicationRule]:
    """Get all contraindicated medications for a given condition."""
    return [
        rule for rule in CONTRAINDICATION_RULES
        if rule.condition.lower() == condition_name.lower()
        or condition_name.lower() in rule.condition.lower()
    ]


def check_contraindication(
    medication_name: str, condition_name: str
) -> ContraindicationRule | None:
    """Check if a specific medication-condition pair is contraindicated."""
    for rule in CONTRAINDICATION_RULES:
        med_match = (
            rule.medication.lower() == medication_name.lower()
            or medication_name.lower() in rule.medication.lower()
        )
        cond_match = (
            rule.condition.lower() == condition_name.lower()
            or condition_name.lower() in rule.condition.lower()
        )
        if med_match and cond_match:
            return rule
    return None
