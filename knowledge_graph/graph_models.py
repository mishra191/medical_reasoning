"""Core data models for the clinical pathway deviation detection engine."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ClinicalEventType(str, Enum):
    """Types of clinical events in a care pathway."""

    ASSESSMENT = "assessment"
    LAB_ORDER = "lab_order"
    LAB_RESULT = "lab_result"
    MEDICATION_ORDER = "medication_order"
    MEDICATION_ADMINISTRATION = "medication_administration"
    PROCEDURE = "procedure"
    DIAGNOSIS = "diagnosis"
    VITAL_SIGN = "vital_sign"
    IMAGING = "imaging"
    DISCHARGE = "discharge"
    TRIAGE = "triage"
    CONSULT = "consult"
    REFERRAL = "referral"
    COUNSELING = "counseling"


class ClinicalEvent(BaseModel):
    """A single clinical event (either in a pathway template or patient journey)."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    event_type: ClinicalEventType
    snomed_code: Optional[str] = None
    icd10_code: Optional[str] = None
    description: str
    timestamp: Optional[datetime] = None  # None for pathway templates
    duration_minutes: Optional[float] = None
    metadata: dict = Field(default_factory=dict)

    def __hash__(self):
        return hash(self.event_id)

    def __eq__(self, other):
        if isinstance(other, ClinicalEvent):
            return self.event_id == other.event_id
        return NotImplemented


class TemporalRelation(str, Enum):
    """Allen's 13 temporal interval relations."""

    BEFORE = "before"
    MEETS = "meets"
    OVERLAPS = "overlaps"
    DURING = "during"
    STARTS = "starts"
    FINISHES = "finishes"
    EQUALS = "equals"
    AFTER = "after"
    MET_BY = "met_by"
    OVERLAPPED_BY = "overlapped_by"
    CONTAINS = "contains"
    STARTED_BY = "started_by"
    FINISHED_BY = "finished_by"


class TemporalConstraint(BaseModel):
    """A temporal constraint between two events in a care pathway."""

    source_event_id: str
    target_event_id: str
    relation: TemporalRelation
    min_duration_minutes: Optional[int] = None
    max_duration_minutes: Optional[int] = None
    is_mandatory: bool = True

    def __hash__(self):
        return hash((self.source_event_id, self.target_event_id, self.relation))


class ConditionalBranch(BaseModel):
    """A conditional branch in a care pathway."""

    condition_field: str  # e.g., "lactate_level", "hemorrhage_present"
    condition_operator: str  # ">=", "<=", "==", "!=", ">", "<"
    condition_value: float | str | bool
    target_event_id: str
    description: str = ""


class PathwayEdge(BaseModel):
    """An edge in a care pathway graph."""

    source_event_id: str
    target_event_id: str
    temporal_constraint: Optional[TemporalConstraint] = None
    condition: Optional[ConditionalBranch] = None
    is_mandatory: bool = True


class DeviationType(str, Enum):
    """Types of deviations from a care pathway."""

    MISSING_STEP = "missing_step"
    DELAYED_STEP = "delayed_step"
    WRONG_ORDER = "wrong_order"
    EXTRA_STEP = "extra_step"
    CONTRAINDICATED_ACTION = "contraindicated_action"
    WRONG_MEDICATION = "wrong_medication"
    WRONG_DOSAGE = "wrong_dosage"
    TEMPORAL_VIOLATION = "temporal_violation"
    PREMATURE_DISCHARGE = "premature_discharge"


class Deviation(BaseModel):
    """A detected deviation from the expected care pathway."""

    deviation_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    deviation_type: DeviationType
    severity: float = Field(ge=0.0, le=1.0)
    expected_event: Optional[ClinicalEvent] = None
    actual_event: Optional[ClinicalEvent] = None
    temporal_constraint_violated: Optional[TemporalConstraint] = None
    explanation: str = ""
    causal_factors: list[str] = Field(default_factory=list)
    evidence: dict = Field(default_factory=dict)


class DeviationReport(BaseModel):
    """Complete deviation analysis report for a patient journey."""

    patient_id: str
    pathway_id: str
    pathway_name: str
    analysis_timestamp: datetime = Field(default_factory=datetime.now)
    deviations: list[Deviation] = Field(default_factory=list)
    overall_compliance_score: float = Field(ge=0.0, le=1.0, default=1.0)
    summary: str = ""
    metadata: dict = Field(default_factory=dict)

    @property
    def is_compliant(self) -> bool:
        return len(self.deviations) == 0

    @property
    def critical_deviations(self) -> list[Deviation]:
        return [d for d in self.deviations if d.severity >= 0.8]
