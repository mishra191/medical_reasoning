"""Pipeline coordinator — orchestrates the 4-agent linear pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole
from agents.deviation_detection_agent import DeviationDetectionAgent, DeviationDetectionInput
from agents.ehr_ingestion_agent import EHRIngestionAgent
from agents.explanation_agent import ExplanationAgent
from agents.llm_client import LLMClient
from agents.pathway_parser_agent import PathwayParserAgent
from knowledge_graph.graph_models import DeviationReport
from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


@dataclass
class PipelineInput:
    """Input for the full pipeline."""

    # Pathway can be provided as a PathwayGraph or guideline text (requires LLM)
    pathway: PathwayGraph | str
    # Journey can be provided as PatientJourneyGraph, structured dict, or text (requires LLM)
    journey: PatientJourneyGraph | dict | str
    # Optional patient conditions for contraindication checking
    patient_conditions: list[str] | None = None


@dataclass
class PipelineResult:
    """Full pipeline result with all intermediate outputs."""

    success: bool
    report: Optional[DeviationReport] = None
    explanation: Optional[str] = None
    agent_results: dict[str, AgentResult] = field(default_factory=dict)
    error: Optional[str] = None

    @property
    def compliance_score(self) -> float:
        if self.report:
            return self.report.overall_compliance_score
        return 0.0


class PipelineCoordinator:
    """Coordinates the 4-agent pipeline: Parse → Ingest → Detect → Explain.

    The pipeline is linear — each stage feeds into the next:
    1. PathwayParserAgent: guideline text → PathwayGraph (LLM, only if needed)
    2. EHRIngestionAgent: raw EHR data → PatientJourneyGraph (LLM for text, else structured)
    3. DeviationDetectionAgent: (pathway, journey) → DeviationReport (NO LLM)
    4. ExplanationAgent: DeviationReport → natural language report (LLM, fallback to template)
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        temporal_tolerance_minutes: float = 5.0,
        skip_explanation: bool = False,
    ):
        self.llm = llm_client or LLMClient()
        self.skip_explanation = skip_explanation

        self.pathway_parser = PathwayParserAgent(llm_client=self.llm)
        self.ehr_ingestion = EHRIngestionAgent(llm_client=self.llm)
        self.deviation_detector = DeviationDetectionAgent(
            temporal_tolerance_minutes=temporal_tolerance_minutes,
        )
        self.explanation = ExplanationAgent(llm_client=self.llm)

    def run(self, pipeline_input: PipelineInput) -> PipelineResult:
        """Run the full pipeline.

        Args:
            pipeline_input: PipelineInput with pathway, journey, and optional conditions.

        Returns:
            PipelineResult with all outputs.
        """
        results: dict[str, AgentResult] = {}

        # Step 1: Resolve pathway
        pathway = self._resolve_pathway(pipeline_input.pathway, results)
        if pathway is None:
            return PipelineResult(
                success=False,
                agent_results=results,
                error=results.get("pathway_parser", AgentResult(
                    agent_role=AgentRole.PATHWAY_PARSER, success=False, error="Unknown"
                )).error,
            )

        # Step 2: Resolve journey
        journey = self._resolve_journey(pipeline_input.journey, results)
        if journey is None:
            return PipelineResult(
                success=False,
                agent_results=results,
                error=results.get("ehr_ingestion", AgentResult(
                    agent_role=AgentRole.EHR_INGESTION, success=False, error="Unknown"
                )).error,
            )

        # journey is also now become graph with edges and temporal constainst with SENOM CODE
        # Step 3: Detect deviations
        detection_input = DeviationDetectionInput(
            pathway=pathway,
            journey=journey,
            patient_conditions=pipeline_input.patient_conditions,
        )
        detection_result = self.deviation_detector.execute(detection_input)
        results["deviation_detection"] = detection_result

        if detection_result.failed:
            return PipelineResult(
                success=False,
                agent_results=results,
                error=detection_result.error,
            )

        report: DeviationReport = detection_result.data

        # Step 4: Generate explanation
        explanation_text = None
        if not self.skip_explanation:
            explain_result = self.explanation.execute(report)
            results["explanation"] = explain_result
            if explain_result.success:
                explanation_text = explain_result.data

        return PipelineResult(
            success=True,
            report=report,
            explanation=explanation_text,
            agent_results=results,
        )

    def _resolve_pathway(
        self, pathway: PathwayGraph | str, results: dict
    ) -> Optional[PathwayGraph]:
        """Resolve pathway input — either use directly or parse with LLM."""
        if isinstance(pathway, (PathwayGraph, BaseClinicalGraph)):
            return pathway
        # Duck-type check for Streamlit class-reload edge case
        if hasattr(pathway, "get_events") and hasattr(pathway, "topological_sort"):
            return pathway

        # Need LLM to parse guideline text
        result = self.pathway_parser.execute(pathway)
        results["pathway_parser"] = result
        return result.data if result.success else None

    def _resolve_journey(
        self, journey: PatientJourneyGraph | dict | str, results: dict
    ) -> Optional[PatientJourneyGraph]:
        """Resolve journey input — use directly, parse structured, or LLM extract."""
        if isinstance(journey, (PatientJourneyGraph, BaseClinicalGraph)):
            return journey
        # Duck-type check for Streamlit class-reload edge case
        if hasattr(journey, "get_events") and hasattr(journey, "add_event"):
            return journey

        result = self.ehr_ingestion.execute(journey)
        results["ehr_ingestion"] = result
        return result.data if result.success else None
