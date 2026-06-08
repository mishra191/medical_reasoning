"""API routes for the ingestion review interface."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agents.ingestion.models import ExtractedEvent, IngestionResult

router = APIRouter(tags=["review"])


# --- In-memory store for review sessions ---


@dataclass
class ReviewSession:
    """An in-progress ingestion review."""

    session_id: str
    ingestion_result: IngestionResult
    created_at: datetime = field(default_factory=datetime.now)
    finalized: bool = False


class ReviewStore:
    """Thread-safe store for review sessions."""

    def __init__(self):
        self._store: dict[str, ReviewSession] = {}
        self._lock = threading.Lock()

    def save(self, session: ReviewSession) -> str:
        with self._lock:
            self._store[session.session_id] = session
        return session.session_id

    def get(self, session_id: str) -> Optional[ReviewSession]:
        with self._lock:
            return self._store.get(session_id)

    def list_pending(self) -> list[ReviewSession]:
        with self._lock:
            return [s for s in self._store.values() if not s.finalized]


_review_store = ReviewStore()


# --- Request/Response models ---


class IngestionReviewRequest(BaseModel):
    clinical_text: str
    patient_id: str = "unknown"
    pathway_id: Optional[str] = None
    reference_time: Optional[str] = None


class EventUpdateRequest(BaseModel):
    snomed_code: Optional[str] = None
    icd10_code: Optional[str] = None
    event_type: Optional[str] = None
    description: Optional[str] = None
    timestamp: Optional[str] = None
    approved: bool = True


class ReviewResponse(BaseModel):
    session_id: str
    patient_id: str
    event_count: int
    low_confidence_count: int
    events: list[dict] = Field(default_factory=list)
    low_confidence_events: list[dict] = Field(default_factory=list)


class FinalizeResponse(BaseModel):
    session_id: str
    patient_id: str
    journey_event_count: int
    success: bool


# --- Endpoints ---


@router.post("/ingestion/review", response_model=ReviewResponse)
def submit_for_review(request: IngestionReviewRequest):
    """Submit clinical text for ingestion and review."""
    from agents.ingestion.ingestion_coordinator import IngestionPipelineCoordinator
    from agents.llm_client import LLMClient

    coordinator = IngestionPipelineCoordinator(llm_client=LLMClient())
    result = coordinator.run(
        text=request.clinical_text,
        patient_id=request.patient_id,
        reference_time=request.reference_time,
    )

    session_id = f"review_{uuid.uuid4().hex[:12]}"
    session = ReviewSession(session_id=session_id, ingestion_result=result)
    _review_store.save(session)

    return ReviewResponse(
        session_id=session_id,
        patient_id=result.patient_id,
        event_count=len(result.events),
        low_confidence_count=len(result.low_confidence_events),
        events=[e.model_dump(mode="json") for e in result.events],
        low_confidence_events=[e.model_dump(mode="json") for e in result.low_confidence_events],
    )


@router.get("/ingestion/review/{session_id}/low-confidence")
def get_low_confidence_events(session_id: str):
    """Get low-confidence events for a review session."""
    session = _review_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Review session not found")

    return {
        "session_id": session_id,
        "events": [e.model_dump(mode="json") for e in session.ingestion_result.low_confidence_events],
    }


@router.put("/ingestion/review/{session_id}/events/{event_id}")
def update_event(session_id: str, event_id: str, update: EventUpdateRequest):
    """Update an event in a review session (human correction)."""
    session = _review_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Review session not found")
    if session.finalized:
        raise HTTPException(status_code=400, detail="Session already finalized")

    result = session.ingestion_result
    all_events = result.events + result.low_confidence_events

    target = None
    for event in all_events:
        if event.event_id == event_id:
            target = event
            break

    if target is None:
        raise HTTPException(status_code=404, detail="Event not found")

    if update.snomed_code is not None:
        if target.entities:
            target.entities[0].snomed_code = update.snomed_code
            target.entities[0].code_confidence = 1.0
    if update.description is not None:
        target.description = update.description
    if update.timestamp is not None:
        target.timestamp = datetime.fromisoformat(update.timestamp)
    if update.event_type is not None:
        from knowledge_graph.graph_models import ClinicalEventType
        target.event_type = ClinicalEventType(update.event_type)

    # If approved and was low-confidence, move to main events
    if update.approved and target in result.low_confidence_events:
        result.low_confidence_events.remove(target)
        target.confidence = 1.0
        result.events.append(target)

    # If rejected and was in main events, remove it
    if not update.approved and target in result.events:
        result.events.remove(target)

    return {"status": "updated", "event_id": event_id}


@router.post("/ingestion/review/{session_id}/finalize", response_model=FinalizeResponse)
def finalize_review(session_id: str):
    """Finalize the reviewed events into a PatientJourneyGraph."""
    session = _review_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Review session not found")
    if session.finalized:
        raise HTTPException(status_code=400, detail="Session already finalized")

    from knowledge_graph.graph_factory import create_patient_journey_graph
    from knowledge_graph.graph_models import ClinicalEvent

    result = session.ingestion_result
    journey = create_patient_journey_graph(
        patient_id=result.patient_id,
    )

    for event in result.events:
        snomed_code = None
        if event.entities:
            snomed_code = event.entities[0].snomed_code

        clinical_event = ClinicalEvent(
            event_id=event.event_id,
            event_type=event.event_type,
            snomed_code=snomed_code,
            description=event.description,
            timestamp=event.timestamp,
            metadata=event.metadata,
        )
        journey.add_event(clinical_event)

    journey.build_temporal_edges()
    session.finalized = True

    return FinalizeResponse(
        session_id=session_id,
        patient_id=result.patient_id,
        journey_event_count=journey.node_count(),
        success=True,
    )
