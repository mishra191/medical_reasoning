"""Health check endpoint."""

from fastapi import APIRouter, Depends

from evaluation.scenarios import load_all_scenarios
from pathways.pathway_registry import PathwayRegistry
from web.api.dependencies import get_coordinator, get_registry
from web.api.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    registry: PathwayRegistry = Depends(get_registry),
):
    coordinator = get_coordinator()
    scenarios = load_all_scenarios()
    return HealthResponse(
        status="ok",
        version="0.1.0",
        llm_available=coordinator.llm.available,
        pathway_count=len(registry.list_pathways()),
        scenario_count=len(scenarios),
    )
