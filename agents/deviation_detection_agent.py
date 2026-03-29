"""Deviation detection agent — invokes formal reasoning, no LLM required."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from knowledge_graph.graph_models import DeviationReport
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.deviation.detector import DeviationDetector


@dataclass
class DeviationDetectionInput:
    """Input for the deviation detection agent."""

    pathway: PathwayGraph
    journey: PatientJourneyGraph
    patient_conditions: list[str] | None = None


class DeviationDetectionAgent(BaseAgent):
    """Agent that runs formal deviation detection — entirely deterministic, no LLM.

    This is the core reasoning agent. It:
    1. Aligns expected pathway graph with actual patient journey graph
    2. Checks temporal constraints (Allen's Interval Algebra)
    3. Checks ontological constraints (medication classification, contraindications)
    4. Runs forward-chaining clinical rules
    5. Scores deviations and performs causal analysis
    """

    def __init__(self, temporal_tolerance_minutes: float = 5.0):
        super().__init__(role=AgentRole.DEVIATION_DETECTION)
        self.detector = DeviationDetector(
            temporal_tolerance_minutes=temporal_tolerance_minutes,
        )

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Execute deviation detection.

        Args:
            input_data: DeviationDetectionInput with pathway and journey.

        Returns:
            AgentResult with DeviationReport as data.
        """
        self._start_timer()

        if not isinstance(input_data, DeviationDetectionInput):
            return self._make_result(
                success=False,
                error=f"Expected DeviationDetectionInput, got {type(input_data).__name__}",
            )

        try:
            report = self.detector.detect(
                pathway=input_data.pathway,
                journey=input_data.journey,
                patient_conditions=input_data.patient_conditions,
            )
            return self._make_result(
                success=True,
                data=report,
                deviation_count=len(report.deviations),
                compliance_score=report.overall_compliance_score,
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))
