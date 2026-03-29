"""FHIR resource wrapper models for clinical events."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class FHIRCoding(BaseModel):
    """FHIR Coding element."""
    system: str = ""
    code: str = ""
    display: str = ""


class FHIRCodeableConcept(BaseModel):
    """FHIR CodeableConcept element."""
    coding: list[FHIRCoding] = Field(default_factory=list)
    text: str = ""

    @property
    def primary_code(self) -> str:
        return self.coding[0].code if self.coding else ""

    @property
    def primary_display(self) -> str:
        return self.text or (self.coding[0].display if self.coding else "")


class FHIRReference(BaseModel):
    """FHIR Reference element."""
    reference: str = ""
    display: str = ""


class FHIRPeriod(BaseModel):
    """FHIR Period element."""
    start: Optional[datetime] = None
    end: Optional[datetime] = None


class SimplifiedCondition(BaseModel):
    """Simplified FHIR Condition resource."""
    resource_type: str = "Condition"
    id: str = ""
    code: Optional[FHIRCodeableConcept] = None
    subject: Optional[FHIRReference] = None
    onset_datetime: Optional[datetime] = None
    clinical_status: str = "active"
    verification_status: str = "confirmed"


class SimplifiedObservation(BaseModel):
    """Simplified FHIR Observation resource."""
    resource_type: str = "Observation"
    id: str = ""
    code: Optional[FHIRCodeableConcept] = None
    subject: Optional[FHIRReference] = None
    effective_datetime: Optional[datetime] = None
    value_quantity: Optional[dict] = None
    value_string: Optional[str] = None
    status: str = "final"


class SimplifiedMedicationAdministration(BaseModel):
    """Simplified FHIR MedicationAdministration resource."""
    resource_type: str = "MedicationAdministration"
    id: str = ""
    medication: Optional[FHIRCodeableConcept] = None
    subject: Optional[FHIRReference] = None
    effective_datetime: Optional[datetime] = None
    effective_period: Optional[FHIRPeriod] = None
    dosage: Optional[dict] = None
    status: str = "completed"


class SimplifiedProcedure(BaseModel):
    """Simplified FHIR Procedure resource."""
    resource_type: str = "Procedure"
    id: str = ""
    code: Optional[FHIRCodeableConcept] = None
    subject: Optional[FHIRReference] = None
    performed_datetime: Optional[datetime] = None
    performed_period: Optional[FHIRPeriod] = None
    status: str = "completed"


class SimplifiedDiagnosticReport(BaseModel):
    """Simplified FHIR DiagnosticReport resource."""
    resource_type: str = "DiagnosticReport"
    id: str = ""
    code: Optional[FHIRCodeableConcept] = None
    subject: Optional[FHIRReference] = None
    effective_datetime: Optional[datetime] = None
    conclusion: str = ""
    status: str = "final"


class SimplifiedEncounter(BaseModel):
    """Simplified FHIR Encounter resource."""
    resource_type: str = "Encounter"
    id: str = ""
    class_code: str = "emergency"
    subject: Optional[FHIRReference] = None
    period: Optional[FHIRPeriod] = None
    reason: list[FHIRCodeableConcept] = Field(default_factory=list)
    status: str = "finished"


class FHIRBundle(BaseModel):
    """Simplified FHIR Bundle containing various resources."""
    resource_type: str = "Bundle"
    id: str = ""
    type: str = "collection"
    patient_id: str = ""
    encounter: Optional[SimplifiedEncounter] = None
    conditions: list[SimplifiedCondition] = Field(default_factory=list)
    observations: list[SimplifiedObservation] = Field(default_factory=list)
    medication_administrations: list[SimplifiedMedicationAdministration] = Field(default_factory=list)
    procedures: list[SimplifiedProcedure] = Field(default_factory=list)
    diagnostic_reports: list[SimplifiedDiagnosticReport] = Field(default_factory=list)
