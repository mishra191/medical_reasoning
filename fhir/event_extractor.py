"""Extract ClinicalEvent objects from FHIR Bundle resources."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from fhir.models import (
    FHIRBundle,
    FHIRCodeableConcept,
    SimplifiedCondition,
    SimplifiedDiagnosticReport,
    SimplifiedMedicationAdministration,
    SimplifiedObservation,
    SimplifiedProcedure,
)
from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


class FHIREventExtractor:
    """Extracts ClinicalEvent objects from a FHIR Bundle and builds a PatientJourneyGraph."""

    def extract(self, bundle: FHIRBundle, pathway_id: Optional[str] = None) -> PatientJourneyGraph:
        """Extract all clinical events from a FHIR Bundle into a PatientJourneyGraph."""
        journey = PatientJourneyGraph(
            patient_id=bundle.patient_id,
            pathway_id=pathway_id,
        )

        # Extract events from each resource type
        for condition in bundle.conditions:
            event = self._condition_to_event(condition)
            if event:
                journey.add_event(event)

        for observation in bundle.observations:
            event = self._observation_to_event(observation)
            if event:
                journey.add_event(event)

        for med_admin in bundle.medication_administrations:
            event = self._medication_to_event(med_admin)
            if event:
                journey.add_event(event)

        for procedure in bundle.procedures:
            event = self._procedure_to_event(procedure)
            if event:
                journey.add_event(event)

        for report in bundle.diagnostic_reports:
            event = self._diagnostic_report_to_event(report)
            if event:
                journey.add_event(event)

        # Add encounter/triage event if encounter exists
        if bundle.encounter and bundle.encounter.period and bundle.encounter.period.start:
            triage_event = ClinicalEvent(
                event_id=f"enc_{bundle.encounter.id}",
                event_type=ClinicalEventType.TRIAGE,
                description="ED Arrival/Triage",
                timestamp=bundle.encounter.period.start,
                metadata={"encounter_id": bundle.encounter.id},
            )
            journey.add_event(triage_event)

        # Build temporal edges from timestamps
        journey.build_temporal_edges()
        return journey

    def _get_snomed_code(self, concept: Optional[FHIRCodeableConcept]) -> Optional[str]:
        """Extract SNOMED code from a CodeableConcept."""
        if not concept:
            return None
        for coding in concept.coding:
            if "snomed" in coding.system.lower() or coding.system == "":
                return coding.code
        # Fall back to first code
        return concept.primary_code if concept.coding else None

    def _get_icd10_code(self, concept: Optional[FHIRCodeableConcept]) -> Optional[str]:
        """Extract ICD-10 code from a CodeableConcept."""
        if not concept:
            return None
        for coding in concept.coding:
            if "icd" in coding.system.lower():
                return coding.code
        return None

    def _condition_to_event(self, condition: SimplifiedCondition) -> Optional[ClinicalEvent]:
        if not condition.code:
            return None
        return ClinicalEvent(
            event_id=condition.id or str(uuid.uuid4())[:8],
            event_type=ClinicalEventType.DIAGNOSIS,
            snomed_code=self._get_snomed_code(condition.code),
            icd10_code=self._get_icd10_code(condition.code),
            description=condition.code.primary_display,
            timestamp=condition.onset_datetime,
            metadata={"resource_type": "Condition", "status": condition.clinical_status},
        )

    def _observation_to_event(self, observation: SimplifiedObservation) -> Optional[ClinicalEvent]:
        if not observation.code:
            return None
        # Determine if this is a vital sign or lab result
        event_type = ClinicalEventType.LAB_RESULT
        if observation.code.primary_display and any(
            vs in observation.code.primary_display.lower()
            for vs in ["blood pressure", "heart rate", "temperature", "respiratory", "oxygen", "pulse"]
        ):
            event_type = ClinicalEventType.VITAL_SIGN

        metadata = {"resource_type": "Observation", "status": observation.status}
        if observation.value_quantity:
            metadata["value"] = observation.value_quantity.get("value")
            metadata["unit"] = observation.value_quantity.get("unit", "")
        if observation.value_string:
            metadata["value_string"] = observation.value_string

        return ClinicalEvent(
            event_id=observation.id or str(uuid.uuid4())[:8],
            event_type=event_type,
            snomed_code=self._get_snomed_code(observation.code),
            description=observation.code.primary_display,
            timestamp=observation.effective_datetime,
            metadata=metadata,
        )

    def _medication_to_event(self, med: SimplifiedMedicationAdministration) -> Optional[ClinicalEvent]:
        if not med.medication:
            return None
        timestamp = med.effective_datetime
        if not timestamp and med.effective_period:
            timestamp = med.effective_period.start
        metadata = {"resource_type": "MedicationAdministration", "status": med.status}
        if med.dosage:
            metadata["dosage"] = med.dosage
        return ClinicalEvent(
            event_id=med.id or str(uuid.uuid4())[:8],
            event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
            snomed_code=self._get_snomed_code(med.medication),
            description=med.medication.primary_display,
            timestamp=timestamp,
            metadata=metadata,
        )

    def _procedure_to_event(self, procedure: SimplifiedProcedure) -> Optional[ClinicalEvent]:
        if not procedure.code:
            return None
        timestamp = procedure.performed_datetime
        if not timestamp and procedure.performed_period:
            timestamp = procedure.performed_period.start

        # Determine if imaging or general procedure
        event_type = ClinicalEventType.PROCEDURE
        if procedure.code.primary_display and any(
            img in procedure.code.primary_display.lower()
            for img in ["ct", "mri", "x-ray", "xray", "ultrasound", "imaging"]
        ):
            event_type = ClinicalEventType.IMAGING

        return ClinicalEvent(
            event_id=procedure.id or str(uuid.uuid4())[:8],
            event_type=event_type,
            snomed_code=self._get_snomed_code(procedure.code),
            description=procedure.code.primary_display,
            timestamp=timestamp,
            metadata={"resource_type": "Procedure", "status": procedure.status},
        )

    def _diagnostic_report_to_event(self, report: SimplifiedDiagnosticReport) -> Optional[ClinicalEvent]:
        if not report.code:
            return None
        return ClinicalEvent(
            event_id=report.id or str(uuid.uuid4())[:8],
            event_type=ClinicalEventType.LAB_RESULT,
            snomed_code=self._get_snomed_code(report.code),
            description=report.code.primary_display,
            timestamp=report.effective_datetime,
            metadata={
                "resource_type": "DiagnosticReport",
                "conclusion": report.conclusion,
                "status": report.status,
            },
        )
