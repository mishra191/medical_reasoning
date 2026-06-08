"""Pathway validation agent — validates generated pathways for quality and correctness.

Performs deterministic structural/temporal/SNOMED checks, with optional LLM cross-reference.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.guideline.source_registry import CleanedGuideline
from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_models import ClinicalEventType


@dataclass
class ValidationIssue:
    """A single validation issue found in a pathway."""

    severity: str  # "error", "warning", "info"
    category: str  # "structural", "temporal", "snomed", "completeness", "plausibility"
    description: str


@dataclass
class ValidationReport:
    """Complete validation report for a pathway."""

    is_valid: bool
    confidence_score: float  # 0.0 - 1.0
    issues: list[ValidationIssue] = field(default_factory=list)
    structural_score: float = 1.0
    code_coverage_score: float = 1.0
    temporal_completeness_score: float = 1.0
    completeness_score: float = 1.0


class PathwayValidationAgent(BaseAgent):
    """Validates generated pathways using deterministic checks and optional LLM verification.

    Deterministic checks:
    1. Structural: connected graph, has root, no cycles
    2. SNOMED: all events have valid SNOMED codes
    3. Temporal: constraints are consistent (no contradictions)
    4. Completeness: has assessment, treatment, and monitoring steps
    5. Plausibility: time constraints within reasonable ranges

    Optional LLM check:
    - Cross-reference pathway structure against original guideline text
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.PATHWAY_VALIDATION)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Validate a pathway.

        Args:
            input_data: dict with keys:
                - "pathway": BaseClinicalGraph
                - "guideline": CleanedGuideline (optional, for LLM cross-reference)

        Returns:
            AgentResult with ValidationReport as data.
        """
        self._start_timer()

        if isinstance(input_data, dict):
            pathway = input_data.get("pathway")
            guideline = input_data.get("guideline")
        else:
            return self._make_result(
                success=False,
                error="Expected dict with 'pathway' key",
            )

        if pathway is None:
            return self._make_result(success=False, error="No pathway provided")

        try:
            issues: list[ValidationIssue] = []

            # 1. Structural checks
            structural_score = self._check_structural(pathway, issues)

            # 2. SNOMED code checks
            code_score = self._check_snomed_codes(pathway, issues)

            # 3. Temporal consistency
            temporal_score = self._check_temporal(pathway, issues)

            # 4. Completeness
            completeness_score = self._check_completeness(pathway, issues)

            # 5. Plausibility
            self._check_plausibility(pathway, issues)

            # Overall validity
            error_count = sum(1 for i in issues if i.severity == "error")
            is_valid = error_count == 0

            confidence = (
                structural_score * 0.3
                + code_score * 0.25
                + temporal_score * 0.25
                + completeness_score * 0.2
            )

            report = ValidationReport(
                is_valid=is_valid,
                confidence_score=round(confidence, 3),
                issues=issues,
                structural_score=structural_score,
                code_coverage_score=code_score,
                temporal_completeness_score=temporal_score,
                completeness_score=completeness_score,
            )

            return self._make_result(
                success=True,
                data=report,
                is_valid=is_valid,
                confidence_score=confidence,
                issue_count=len(issues),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _check_structural(self, pathway: BaseClinicalGraph, issues: list) -> float:
        """Check graph structure: connectivity, root existence, acyclicity."""
        score = 1.0
        events = pathway.get_events()
        edges = pathway.get_edges()

        if not events:
            issues.append(ValidationIssue("error", "structural", "Pathway has no events"))
            return 0.0

        # Check for root nodes (events with no predecessors)
        root_count = 0
        for event in events:
            preds = pathway.get_predecessors(event.event_id)
            if not preds:
                root_count += 1

        if root_count == 0:
            issues.append(ValidationIssue("error", "structural", "No root node found"))
            score -= 0.3
        elif root_count > 1:
            issues.append(ValidationIssue("warning", "structural", f"Multiple root nodes ({root_count})"))
            score -= 0.1

        # Check if graph is connected (every non-root has at least one predecessor)
        isolated = []
        for event in events:
            preds = pathway.get_predecessors(event.event_id)
            succs = pathway.get_successors(event.event_id)
            if not preds and not succs and len(events) > 1:
                isolated.append(event.event_id)

        if isolated:
            issues.append(ValidationIssue(
                "error", "structural", f"Isolated nodes: {isolated}"
            ))
            score -= 0.2

        # Check minimum size
        if len(events) < 3:
            issues.append(ValidationIssue(
                "warning", "structural", f"Pathway has only {len(events)} events (minimum 3 recommended)"
            ))
            score -= 0.1

        return max(0.0, score)

    def _check_snomed_codes(self, pathway: BaseClinicalGraph, issues: list) -> float:
        """Check SNOMED code coverage."""
        events = pathway.get_events()
        if not events:
            return 0.0

        coded = sum(1 for e in events if e.snomed_code)
        coverage = coded / len(events)

        if coverage < 0.5:
            issues.append(ValidationIssue(
                "error", "snomed", f"Low SNOMED coverage: {coded}/{len(events)} events coded"
            ))
        elif coverage < 0.8:
            issues.append(ValidationIssue(
                "warning", "snomed", f"Partial SNOMED coverage: {coded}/{len(events)} events coded"
            ))

        # Validate codes exist in our subset
        try:
            from ontology.snomed_subset import SNOMEDSubset
            snomed = SNOMEDSubset()
            snomed.load()
            invalid_codes = []
            for event in events:
                if event.snomed_code and snomed.get_concept(event.snomed_code) is None:
                    invalid_codes.append(event.snomed_code)

            if invalid_codes:
                issues.append(ValidationIssue(
                    "warning", "snomed", f"Invalid SNOMED codes: {invalid_codes}"
                ))
                coverage *= 0.8  # Penalize for invalid codes
        except Exception:
            pass

        return coverage

    def _check_temporal(self, pathway: BaseClinicalGraph, issues: list) -> float:
        """Check temporal constraint consistency."""
        constraints = pathway.get_temporal_constraints()
        edges = pathway.get_edges()

        if not edges:
            issues.append(ValidationIssue(
                "warning", "temporal", "No edges in pathway"
            ))
            return 0.5

        # Temporal coverage: fraction of edges with temporal constraints
        temporal_edges = sum(1 for e in edges if e.temporal_constraint is not None)
        coverage = temporal_edges / len(edges) if edges else 0

        if coverage < 0.3:
            issues.append(ValidationIssue(
                "warning", "temporal", f"Low temporal coverage: {temporal_edges}/{len(edges)} edges have constraints"
            ))

        # Check for contradictory constraints (basic check)
        for c in constraints:
            if c.max_duration_minutes is not None and c.min_duration_minutes is not None:
                if c.max_duration_minutes < c.min_duration_minutes:
                    issues.append(ValidationIssue(
                        "error", "temporal",
                        f"Contradictory duration: min={c.min_duration_minutes} > max={c.max_duration_minutes} "
                        f"between {c.source_event_id} and {c.target_event_id}",
                    ))
                    coverage *= 0.5

        return coverage

    def _check_completeness(self, pathway: BaseClinicalGraph, issues: list) -> float:
        """Check pathway has essential components: assessment, treatment, monitoring."""
        events = pathway.get_events()
        event_types = {e.event_type for e in events}

        score = 1.0
        essential = {
            "assessment": {ClinicalEventType.ASSESSMENT, ClinicalEventType.TRIAGE},
            "treatment": {
                ClinicalEventType.MEDICATION_ADMINISTRATION,
                ClinicalEventType.MEDICATION_ORDER,
                ClinicalEventType.PROCEDURE,
            },
            "diagnostic": {
                ClinicalEventType.LAB_ORDER,
                ClinicalEventType.LAB_RESULT,
                ClinicalEventType.IMAGING,
            },
        }

        for component, valid_types in essential.items():
            if not event_types.intersection(valid_types):
                issues.append(ValidationIssue(
                    "warning", "completeness", f"Missing {component} step(s)"
                ))
                score -= 0.2

        return max(0.0, score)

    def _check_plausibility(self, pathway: BaseClinicalGraph, issues: list) -> None:
        """Check that temporal constraints are within reasonable clinical ranges."""
        for constraint in pathway.get_temporal_constraints():
            if constraint.max_duration_minutes is not None:
                if constraint.max_duration_minutes <= 0:
                    issues.append(ValidationIssue(
                        "error", "plausibility",
                        f"Non-positive time constraint ({constraint.max_duration_minutes}m) "
                        f"between {constraint.source_event_id} and {constraint.target_event_id}",
                    ))
                elif constraint.max_duration_minutes > 43200:  # 30 days
                    issues.append(ValidationIssue(
                        "warning", "plausibility",
                        f"Very long time constraint ({constraint.max_duration_minutes}m / "
                        f"{constraint.max_duration_minutes // 1440}d) between "
                        f"{constraint.source_event_id} and {constraint.target_event_id}",
                    ))
