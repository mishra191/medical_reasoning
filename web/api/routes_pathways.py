"""Pathway listing and detail endpoints."""

from fastapi import APIRouter, Depends, HTTPException

from pathways.pathway_registry import PathwayRegistry
from web.api.dependencies import get_registry
from web.api.schemas import PathwayDetail, PathwaySummary

router = APIRouter(tags=["pathways"])

PATHWAY_DESCRIPTIONS = {
    "sepsis": "CMS SEP-1 early management bundle for severe sepsis and septic shock.",
    "stroke": "Acute ischemic stroke pathway — rapid triage through thrombolytic therapy.",
    "diabetes": "Type 2 diabetes mellitus initial assessment and management pathway.",
}


@router.get("/pathways", response_model=list[PathwaySummary])
def list_pathways(registry: PathwayRegistry = Depends(get_registry)):
    results = []
    for pid in registry.list_pathways():
        pathway = registry.get(pid)
        if pathway is None:
            continue
        results.append(PathwaySummary(
            pathway_id=pid,
            pathway_name=pathway.pathway_name,
            description=PATHWAY_DESCRIPTIONS.get(pid, ""),
            event_count=pathway.node_count(),
            edge_count=pathway.edge_count(),
        ))
    return results


@router.get("/pathways/{pathway_id}", response_model=PathwayDetail)
def get_pathway(
    pathway_id: str,
    registry: PathwayRegistry = Depends(get_registry),
):
    pathway = registry.get(pathway_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail=f"Pathway '{pathway_id}' not found")

    data = pathway.to_dict()
    return PathwayDetail(
        pathway_id=pathway_id,
        pathway_name=pathway.pathway_name,
        description=PATHWAY_DESCRIPTIONS.get(pathway_id, ""),
        event_count=pathway.node_count(),
        edge_count=pathway.edge_count(),
        events=data.get("events", []),
        edges=data.get("edges", []),
    )
