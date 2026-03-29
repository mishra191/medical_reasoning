"""FastAPI dependency injection — shared singletons."""

from __future__ import annotations

from functools import lru_cache

from agents.coordinator import PipelineCoordinator
from pathways.pathway_registry import PathwayRegistry
from web.api.store import AnalysisStore


@lru_cache
def get_store() -> AnalysisStore:
    return AnalysisStore()


@lru_cache
def get_registry() -> PathwayRegistry:
    return PathwayRegistry.get_instance()


@lru_cache
def get_coordinator() -> PipelineCoordinator:
    return PipelineCoordinator(skip_explanation=False)
