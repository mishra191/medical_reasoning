"""Core analysis endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException

from agents.coordinator import PipelineCoordinator, PipelineInput
from knowledge_graph.graph_models import DeviationReport
from pathways.pathway_registry import PathwayRegistry
from web.api.dependencies import get_coordinator, get_registry, get_store
from web.api.schemas import AnalysisResponse, AnalyzeRequest, AnalyzeTextRequest, DeviationResponse
from web.api.store import AnalysisRecord, AnalysisStore

router = APIRouter(tags=["analysis"])


def _build_response(
    analysis_id: str,
    result,
    pathway_id: str,
    patient_id: str,
) -> AnalysisResponse:
    """Convert PipelineResult to AnalysisResponse."""
    if not result.success or result.report is None:
        return AnalysisResponse(
            analysis_id=analysis_id,
            success=False,
            compliance_score=0.0,
            pathway_id=pathway_id,
            pathway_name="",
            patient_id=patient_id,
            deviations=[],
            error=result.error or "Analysis failed",
        )

    report: DeviationReport = result.report
    deviations = []
    for d in report.deviations:
        deviations.append(DeviationResponse(
            deviation_id=d.deviation_id,
            deviation_type=d.deviation_type.value,
            severity=d.severity,
            explanation=d.explanation,
            expected_event=d.expected_event.model_dump(mode="json") if d.expected_event else None,
            actual_event=d.actual_event.model_dump(mode="json") if d.actual_event else None,
            causal_factors=d.causal_factors,
            evidence=d.evidence,
        ))

    return AnalysisResponse(
        analysis_id=analysis_id,
        success=True,
        compliance_score=report.overall_compliance_score,
        pathway_id=report.pathway_id,
        pathway_name=report.pathway_name,
        patient_id=report.patient_id,
        deviations=deviations,
        summary=report.summary,
        explanation=result.explanation,
    )


@router.post("/analyze", response_model=AnalysisResponse)
def analyze_structured(
    request: AnalyzeRequest,
    coordinator: PipelineCoordinator = Depends(get_coordinator),
        # all the pathway graph is getting created with
        # temporal constrains with first different events getting added
        # and then adding the temporal constrains of Before, After etc.
        # registry is dictionary which gets initialised with its own key
    registry: PathwayRegistry = Depends(get_registry),
    store: AnalysisStore = Depends(get_store),
):
    """Analyze structured patient events against a clinical pathway."""
    pathway = registry.get(request.pathway_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail=f"Pathway '{request.pathway_id}' not found")

    ehr_dict = {
        "patient_id": request.patient_id,
        "pathway_id": request.pathway_id,
        # events is getting dumped here
        "events": [ev.model_dump() for ev in request.events],
    }

    pipeline_input = PipelineInput(
        pathway=pathway,
        journey=ehr_dict,
        patient_conditions=request.patient_conditions or None,
    )
    result = coordinator.run(pipeline_input)

    analysis_id = str(uuid.uuid4())[:12]

    # Resolve journey for storage (for later visualization)
    journey = None
    ehr_result = result.agent_results.get("ehr_ingestion")
    if ehr_result and ehr_result.success:
        journey = ehr_result.data

    store.save(AnalysisRecord(
        analysis_id=analysis_id,
        pathway_id=request.pathway_id,
        patient_id=request.patient_id,
        result=result,
        pathway=pathway,
        journey=journey,
    ))

    return _build_response(analysis_id, result, request.pathway_id, request.patient_id)


@router.post("/analyze/text", response_model=AnalysisResponse)
def analyze_text(
    request: AnalyzeTextRequest,
    coordinator: PipelineCoordinator = Depends(get_coordinator),
    registry: PathwayRegistry = Depends(get_registry),
    store: AnalysisStore = Depends(get_store),
):
    """Analyze free-text clinical notes (requires LLM)."""
    if not coordinator.llm.available:
        raise HTTPException(
            status_code=503,
            detail="LLM not configured. Set ANTHROPIC_API_KEY to use text analysis.",
        )

    pathway = registry.get(request.pathway_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail=f"Pathway '{request.pathway_id}' not found")

    pipeline_input = PipelineInput(
        pathway=pathway,
        journey=request.clinical_notes,
        patient_conditions=request.patient_conditions or None,
    )
    result = coordinator.run(pipeline_input)

    analysis_id = str(uuid.uuid4())[:12]

    journey = None
    ehr_result = result.agent_results.get("ehr_ingestion")
    if ehr_result and ehr_result.success:
        journey = ehr_result.data

    store.save(AnalysisRecord(
        analysis_id=analysis_id,
        pathway_id=request.pathway_id,
        patient_id="text_input",
        result=result,
        pathway=pathway,
        journey=journey,
    ))

    return _build_response(analysis_id, result, request.pathway_id, "text_input")
