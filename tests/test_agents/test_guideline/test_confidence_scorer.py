"""Tests for the confidence scorer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.guideline.confidence_scorer import (
    compute_pathway_confidence,
    evidence_level_to_score,
)
from agents.guideline.validation_agent import ValidationReport


class TestConfidenceScorer:
    def test_perfect_scores(self):
        report = ValidationReport(
            is_valid=True,
            confidence_score=1.0,
            structural_score=1.0,
            code_coverage_score=1.0,
            temporal_completeness_score=1.0,
            completeness_score=1.0,
        )
        score = compute_pathway_confidence(report, source_quality_score=1.0)
        assert score == 1.0

    def test_zero_scores(self):
        report = ValidationReport(
            is_valid=False,
            confidence_score=0.0,
            structural_score=0.0,
            code_coverage_score=0.0,
            temporal_completeness_score=0.0,
            completeness_score=0.0,
        )
        score = compute_pathway_confidence(report, source_quality_score=0.0)
        assert score == 0.0

    def test_mixed_scores(self):
        report = ValidationReport(
            is_valid=True,
            confidence_score=0.8,
            structural_score=1.0,
            code_coverage_score=0.8,
            temporal_completeness_score=0.6,
            completeness_score=0.9,
        )
        score = compute_pathway_confidence(report, source_quality_score=0.8)
        assert 0.5 < score < 1.0

    def test_evidence_level_a(self):
        assert evidence_level_to_score("A") == 1.0
        assert evidence_level_to_score("I") == 1.0

    def test_evidence_level_b(self):
        assert evidence_level_to_score("B") == 0.8

    def test_evidence_level_c(self):
        assert evidence_level_to_score("C") == 0.6

    def test_evidence_level_unknown(self):
        assert evidence_level_to_score(None) == 0.5
        assert evidence_level_to_score("Z") == 0.5
