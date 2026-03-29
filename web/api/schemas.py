"""Pydantic request/response models for the REST API."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Request Models ──────────────────────────────────────────────────

class EventInput(BaseModel):
    """A single clinical event in the analyze request."""

    event_id: str
    event_type: str
    snomed_code: str | None = None
    description: str
    timestamp: str  # ISO 8601
    metadata: dict = Field(default_factory=dict)


class AnalyzeRequest(BaseModel):
    """Structured analysis request."""

    pathway_id: str
    patient_id: str
    events: list[EventInput]
    patient_conditions: list[str] = Field(default_factory=list)


class AnalyzeTextRequest(BaseModel):
    """Free-text analysis request (LLM-parsed)."""

    pathway_id: str
    clinical_notes: str
    patient_conditions: list[str] = Field(default_factory=list)


# ── Response Models ─────────────────────────────────────────────────

class DeviationResponse(BaseModel):
    """A single detected deviation."""

    deviation_id: str
    deviation_type: str
    severity: float
    explanation: str
    expected_event: dict | None = None
    actual_event: dict | None = None
    causal_factors: list[str] = Field(default_factory=list)
    evidence: dict = Field(default_factory=dict)


class AnalysisResponse(BaseModel):
    """Full analysis result."""

    analysis_id: str
    success: bool
    compliance_score: float
    pathway_id: str
    pathway_name: str
    patient_id: str
    deviations: list[DeviationResponse]
    summary: str = ""
    explanation: str | None = None
    error: str | None = None


class PathwaySummary(BaseModel):
    """Brief pathway listing item."""

    pathway_id: str
    pathway_name: str
    description: str
    event_count: int
    edge_count: int


class PathwayDetail(PathwaySummary):
    """Full pathway detail including events and edges."""

    events: list[dict]
    edges: list[dict]


class ScenarioSummary(BaseModel):
    """Brief evaluation scenario listing."""

    scenario_id: str
    scenario_name: str
    pathway: str
    patient_id: str
    event_count: int
    expected_deviation_count: int
    is_compliant: bool


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    llm_available: bool
    pathway_count: int
    scenario_count: int
