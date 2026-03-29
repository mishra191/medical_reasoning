"""Deviation taxonomy and classification utilities."""

from __future__ import annotations

from knowledge_graph.graph_models import DeviationType

# Severity weights by deviation type (defaults, configurable)
DEFAULT_SEVERITY_WEIGHTS: dict[DeviationType, float] = {
    DeviationType.MISSING_STEP: 0.9,
    DeviationType.DELAYED_STEP: 0.6,
    DeviationType.WRONG_ORDER: 0.8,
    DeviationType.EXTRA_STEP: 0.2,
    DeviationType.CONTRAINDICATED_ACTION: 1.0,
    DeviationType.WRONG_MEDICATION: 0.9,
    DeviationType.WRONG_DOSAGE: 0.7,
    DeviationType.TEMPORAL_VIOLATION: 0.5,
    DeviationType.PREMATURE_DISCHARGE: 0.85,
}

# Human-readable descriptions
DEVIATION_DESCRIPTIONS: dict[DeviationType, str] = {
    DeviationType.MISSING_STEP: "A required step in the care pathway was not performed",
    DeviationType.DELAYED_STEP: "A required step was performed but beyond the allowed time window",
    DeviationType.WRONG_ORDER: "Steps were performed in the wrong order relative to the protocol",
    DeviationType.EXTRA_STEP: "An unexpected step was performed that is not part of the pathway",
    DeviationType.CONTRAINDICATED_ACTION: "An action was performed that is contraindicated given the patient's condition",
    DeviationType.WRONG_MEDICATION: "An incorrect medication was administered",
    DeviationType.WRONG_DOSAGE: "The correct medication was given but at an incorrect dosage",
    DeviationType.TEMPORAL_VIOLATION: "A temporal constraint between steps was violated",
    DeviationType.PREMATURE_DISCHARGE: "Patient was discharged before completing required pathway steps",
}

# Severity tiers for reporting
CRITICAL_THRESHOLD = 0.8
WARNING_THRESHOLD = 0.5


def classify_severity(severity: float) -> str:
    """Classify a severity score into a tier."""
    if severity >= CRITICAL_THRESHOLD:
        return "critical"
    elif severity >= WARNING_THRESHOLD:
        return "warning"
    else:
        return "info"


def deviation_type_from_string(type_str: str) -> DeviationType:
    """Convert a string to a DeviationType enum value."""
    return DeviationType(type_str)
