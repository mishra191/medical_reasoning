"""Data models shared across the ingestion agent chain."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from knowledge_graph.graph_models import ClinicalEventType


class SectionType(str, Enum):
    """Standard clinical note section types."""

    HPI = "hpi"
    ASSESSMENT = "assessment"
    PLAN = "plan"
    MEDICATIONS = "medications"
    LABS = "labs"
    VITALS = "vitals"
    PROCEDURES = "procedures"
    IMAGING = "imaging"
    DISCHARGE_SUMMARY = "discharge_summary"
    HISTORY = "history"
    PHYSICAL_EXAM = "physical_exam"
    ROS = "review_of_systems"
    ALLERGIES = "allergies"
    SOCIAL_HISTORY = "social_history"
    FAMILY_HISTORY = "family_history"
    UNKNOWN = "unknown"


class EntityType(str, Enum):
    """Types of clinical entities that can be extracted."""

    MEDICATION = "medication"
    PROCEDURE = "procedure"
    CONDITION = "condition"
    LAB_TEST = "lab_test"
    VITAL_SIGN = "vital_sign"
    SYMPTOM = "symptom"
    ANATOMY = "anatomy"
    DEVICE = "device"


class ClinicalSection(BaseModel):
    """A parsed section from a clinical note."""

    section_type: SectionType
    text: str
    line_start: int = 0
    line_end: int = 0


class ClinicalEntity(BaseModel):
    """An extracted clinical entity from text."""

    text: str
    entity_type: EntityType
    section: SectionType = SectionType.UNKNOWN
    span_start: int = 0
    span_end: int = 0
    negated: bool = False
    confidence: float = 1.0


class TemporalAnchor(BaseModel):
    """A temporal anchor linking an entity to a time point."""

    entity_ref: str
    absolute_time: Optional[datetime] = None
    relative_expression: Optional[str] = None
    reference_point: Optional[str] = None
    confidence: float = 1.0


class CodedEntity(ClinicalEntity):
    """A clinical entity with SNOMED/ICD-10 code mappings."""

    snomed_code: Optional[str] = None
    icd10_code: Optional[str] = None
    code_confidence: float = 0.0


class ExtractedEvent(BaseModel):
    """A clinical event extracted from unstructured text."""

    event_id: str = Field(default_factory=lambda: f"ext_{uuid.uuid4().hex[:8]}")
    event_type: ClinicalEventType
    description: str
    entities: list[CodedEntity] = Field(default_factory=list)
    timestamp: Optional[datetime] = None
    confidence: float = 1.0
    source_section: SectionType = SectionType.UNKNOWN
    negated: bool = False
    metadata: dict = Field(default_factory=dict)


class IngestionResult(BaseModel):
    """Complete result from the ingestion pipeline."""

    patient_id: str
    events: list[ExtractedEvent] = Field(default_factory=list)
    low_confidence_events: list[ExtractedEvent] = Field(default_factory=list)
    sections: list[ClinicalSection] = Field(default_factory=list)
    confidence_threshold: float = 0.7
