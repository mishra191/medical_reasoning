"""Confidence scoring for generated clinical pathways."""

from __future__ import annotations

from agents.guideline.validation_agent import ValidationReport


def compute_pathway_confidence(
    validation_report: ValidationReport,
    source_quality_score: float = 0.8,
) -> float:
    """Compute a composite confidence score for a generated pathway.

    Components (weighted average):
    - Structural score (30%): graph connectivity, root existence, no cycles
    - Code coverage score (25%): fraction of events with valid SNOMED codes
    - Temporal completeness score (25%): fraction of edges with temporal constraints
    - Source quality score (20%): based on evidence level from the guideline

    Args:
        validation_report: The ValidationReport from PathwayValidationAgent.
        source_quality_score: Quality score based on the guideline source (0-1).

    Returns:
        Composite confidence score between 0.0 and 1.0.
    """
    score = (
        validation_report.structural_score * 0.30
        + validation_report.code_coverage_score * 0.25
        + validation_report.temporal_completeness_score * 0.25
        + source_quality_score * 0.20
    )
    return round(min(1.0, max(0.0, score)), 3)


def evidence_level_to_score(evidence_level: str | None) -> float:
    """Convert clinical evidence grading to a quality score.

    Args:
        evidence_level: Evidence grade (A, B, C, I, II, III) or None.

    Returns:
        Quality score between 0.0 and 1.0.
    """
    if evidence_level is None:
        return 0.5  # Unknown → moderate

    level = evidence_level.strip().upper()
    mapping = {
        "A": 1.0,
        "I": 1.0,
        "1": 1.0,
        "B": 0.8,
        "II": 0.8,
        "2": 0.8,
        "C": 0.6,
        "III": 0.6,
        "3": 0.6,
        "D": 0.4,
        "IV": 0.4,
        "4": 0.4,
    }
    return mapping.get(level, 0.5)
