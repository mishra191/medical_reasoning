"""Evaluation scenario endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException

from agents.coordinator import PipelineCoordinator, PipelineInput
from evaluation.scenarios import load_all_scenarios
from pathways.pathway_registry import PathwayRegistry
from web.api.dependencies import get_coordinator, get_registry, get_store
from web.api.routes_analyze import _build_response
from web.api.schemas import AnalysisResponse, ScenarioSummary
from web.api.store import AnalysisRecord, AnalysisStore

router = APIRouter(tags=["scenarios"])


@router.get("/scenarios", response_model=list[ScenarioSummary])
def list_scenarios():
    """List all evaluation scenarios."""
    scenarios = load_all_scenarios()
    return [
        ScenarioSummary(
            scenario_id=s.scenario_id,
            scenario_name=s.scenario_name,
            pathway=s.pathway,
            patient_id=s.patient_id,
            event_count=len(s.events),
            expected_deviation_count=len(s.expected_deviations),
            is_compliant=s.is_compliant_scenario,
        )
        for s in scenarios
    ]


@router.post("/scenarios/{scenario_id}/run", response_model=AnalysisResponse)
def run_scenario(
    scenario_id: str,
    coordinator: PipelineCoordinator = Depends(get_coordinator),
    registry: PathwayRegistry = Depends(get_registry),
    store: AnalysisStore = Depends(get_store),
):
    """Run a specific evaluation scenario and return the analysis."""
    scenarios = load_all_scenarios()
    scenario = next((s for s in scenarios if s.scenario_id == scenario_id), None)
    if scenario is None:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found")

    pathway = registry.get(scenario.pathway)
    if pathway is None:
        raise HTTPException(status_code=404, detail=f"Pathway '{scenario.pathway}' not found")

    journey = scenario.build_journey()

    pipeline_input = PipelineInput(
        pathway=pathway,
        journey=journey,
        patient_conditions=scenario.patient_conditions or None,
    )
    result = coordinator.run(pipeline_input)

    analysis_id = str(uuid.uuid4())[:12]
    store.save(AnalysisRecord(
        analysis_id=analysis_id,
        pathway_id=scenario.pathway,
        patient_id=scenario.patient_id,
        result=result,
        pathway=pathway,
        journey=journey,
    ))

    return _build_response(analysis_id, result, scenario.pathway, scenario.patient_id)
