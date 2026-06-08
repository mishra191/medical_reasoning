"""API routes for the guideline pathway human approval gate."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["guidelines"])


# --- In-memory store for pending pathways ---


@dataclass
class PendingPathway:
    """A pathway awaiting human review."""

    pending_id: str
    source_id: str
    pathway_data: dict
    validation_issues: list[dict] = field(default_factory=list)
    confidence_score: float = 0.0
    created_at: datetime = field(default_factory=datetime.now)
    status: str = "pending"  # "pending", "approved", "rejected"
    reviewer_notes: str = ""


class PendingPathwayStore:
    """Thread-safe store for pending pathways."""

    def __init__(self):
        self._store: dict[str, PendingPathway] = {}
        self._lock = threading.Lock()

    def save(self, pathway: PendingPathway) -> str:
        with self._lock:
            self._store[pathway.pending_id] = pathway
        return pathway.pending_id

    def get(self, pending_id: str) -> Optional[PendingPathway]:
        with self._lock:
            return self._store.get(pending_id)

    def list_pending(self) -> list[PendingPathway]:
        with self._lock:
            return [p for p in self._store.values() if p.status == "pending"]

    def list_all(self) -> list[PendingPathway]:
        with self._lock:
            return list(self._store.values())


_pending_store = PendingPathwayStore()


# --- Request/Response models ---


class ApproveRequest(BaseModel):
    notes: str = ""


class RejectRequest(BaseModel):
    reason: str


class PendingPathwayResponse(BaseModel):
    pending_id: str
    source_id: str
    confidence_score: float
    issue_count: int
    status: str
    created_at: str
    event_count: int = 0
    edge_count: int = 0


# --- Endpoints ---


@router.get("/guidelines/pending", response_model=list[PendingPathwayResponse])
def list_pending_pathways():
    """List all pathways pending human review."""
    pending = _pending_store.list_pending()
    return [
        PendingPathwayResponse(
            pending_id=p.pending_id,
            source_id=p.source_id,
            confidence_score=p.confidence_score,
            issue_count=len(p.validation_issues),
            status=p.status,
            created_at=p.created_at.isoformat(),
            event_count=len(p.pathway_data.get("events", [])),
            edge_count=len(p.pathway_data.get("edges", [])),
        )
        for p in pending
    ]


@router.get("/guidelines/pending/{pending_id}")
def get_pending_pathway(pending_id: str):
    """Get a pending pathway with its validation report."""
    pathway = _pending_store.get(pending_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail="Pending pathway not found")

    return {
        "pending_id": pathway.pending_id,
        "source_id": pathway.source_id,
        "confidence_score": pathway.confidence_score,
        "status": pathway.status,
        "pathway_data": pathway.pathway_data,
        "validation_issues": pathway.validation_issues,
        "created_at": pathway.created_at.isoformat(),
    }


@router.post("/guidelines/pending/{pending_id}/approve")
def approve_pathway(pending_id: str, request: ApproveRequest):
    """Approve a pathway — stores in Neo4j and registers it."""
    pathway = _pending_store.get(pending_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail="Pending pathway not found")
    if pathway.status != "pending":
        raise HTTPException(status_code=400, detail=f"Pathway already {pathway.status}")

    from knowledge_graph.graph_factory import _get_backend
    from knowledge_graph.pathway_graph import PathwayGraph

    pg = PathwayGraph("", "")
    pg.from_dict(pathway.pathway_data)

    if _get_backend() == "neo4j":
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph
        neo4j_graph = Neo4jPathwayGraph(
            pathway_id=pg.pathway_id,
            pathway_name=pg.pathway_name,
        )
        neo4j_graph.save_from_memory(pg)

    pathway.status = "approved"
    pathway.reviewer_notes = request.notes

    return {"status": "approved", "pending_id": pending_id, "pathway_id": pg.pathway_id}


@router.post("/guidelines/pending/{pending_id}/reject")
def reject_pathway(pending_id: str, request: RejectRequest):
    """Reject a pathway with reason."""
    pathway = _pending_store.get(pending_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail="Pending pathway not found")
    if pathway.status != "pending":
        raise HTTPException(status_code=400, detail=f"Pathway already {pathway.status}")

    pathway.status = "rejected"
    pathway.reviewer_notes = request.reason

    return {"status": "rejected", "pending_id": pending_id, "reason": request.reason}


# --- Helper to submit pathways from the Airflow DAG ---


def submit_pathway_for_review(
    source_id: str,
    pathway_data: dict,
    validation_issues: list[dict],
    confidence_score: float,
) -> str:
    """Submit a pathway for human review (called from Airflow tasks)."""
    pending_id = f"pending_{uuid.uuid4().hex[:12]}"
    pending = PendingPathway(
        pending_id=pending_id,
        source_id=source_id,
        pathway_data=pathway_data,
        validation_issues=validation_issues,
        confidence_score=confidence_score,
    )
    _pending_store.save(pending)
    return pending_id
