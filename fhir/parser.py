"""FHIR Bundle parser - converts raw FHIR JSON into simplified models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fhir.models import (
    FHIRBundle,
    FHIRCodeableConcept,
    FHIRCoding,
    FHIRPeriod,
    FHIRReference,
    SimplifiedCondition,
    SimplifiedDiagnosticReport,
    SimplifiedEncounter,
    SimplifiedMedicationAdministration,
    SimplifiedObservation,
    SimplifiedProcedure,
)


class FHIRBundleParser:
    """Parses raw FHIR Bundle JSON into simplified domain models."""

    def parse(self, bundle_data: dict) -> FHIRBundle:
        """Parse a FHIR Bundle JSON dictionary into a FHIRBundle model."""
        bundle = FHIRBundle(
            id=bundle_data.get("id", ""),
            type=bundle_data.get("type", "collection"),
        )

        entries = bundle_data.get("entry", [])
        for entry in entries:
            resource = entry.get("resource", entry)
            resource_type = resource.get("resourceType", "")

            if resource_type == "Patient":
                bundle.patient_id = resource.get("id", "")
            elif resource_type == "Encounter":
                bundle.encounter = self._parse_encounter(resource)
            elif resource_type == "Condition":
                bundle.conditions.append(self._parse_condition(resource))
            elif resource_type == "Observation":
                bundle.observations.append(self._parse_observation(resource))
            elif resource_type == "MedicationAdministration":
                bundle.medication_administrations.append(
                    self._parse_medication_administration(resource)
                )
            elif resource_type == "Procedure":
                bundle.procedures.append(self._parse_procedure(resource))
            elif resource_type == "DiagnosticReport":
                bundle.diagnostic_reports.append(
                    self._parse_diagnostic_report(resource)
                )

        return bundle

    def _parse_codeable_concept(self, data: dict | None) -> Optional[FHIRCodeableConcept]:
        if not data:
            return None
        codings = []
        for coding_data in data.get("coding", []):
            codings.append(FHIRCoding(
                system=coding_data.get("system", ""),
                code=coding_data.get("code", ""),
                display=coding_data.get("display", ""),
            ))
        return FHIRCodeableConcept(
            coding=codings,
            text=data.get("text", ""),
        )

    def _parse_reference(self, data: dict | None) -> Optional[FHIRReference]:
        if not data:
            return None
        return FHIRReference(
            reference=data.get("reference", ""),
            display=data.get("display", ""),
        )

    def _parse_period(self, data: dict | None) -> Optional[FHIRPeriod]:
        if not data:
            return None
        return FHIRPeriod(
            start=self._parse_datetime(data.get("start")),
            end=self._parse_datetime(data.get("end")),
        )

    def _parse_datetime(self, value: str | None) -> Optional[datetime]:
        if not value:
            return None
        # Handle common FHIR datetime formats
        for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%SZ",
                     "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%d"]:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        # Try with timezone offset (remove it)
        if "+" in value or value.endswith("Z"):
            clean = value.replace("Z", "").split("+")[0].split("-05:00")[0].split("-04:00")[0]
            return self._parse_datetime(clean)
        return None

    def _parse_encounter(self, data: dict) -> SimplifiedEncounter:
        return SimplifiedEncounter(
            id=data.get("id", ""),
            class_code=data.get("class", {}).get("code", "emergency"),
            subject=self._parse_reference(data.get("subject")),
            period=self._parse_period(data.get("period")),
            reason=[self._parse_codeable_concept(r) for r in data.get("reasonCode", []) if r],
            status=data.get("status", "finished"),
        )

    def _parse_condition(self, data: dict) -> SimplifiedCondition:
        return SimplifiedCondition(
            id=data.get("id", ""),
            code=self._parse_codeable_concept(data.get("code")),
            subject=self._parse_reference(data.get("subject")),
            onset_datetime=self._parse_datetime(data.get("onsetDateTime")),
            clinical_status=data.get("clinicalStatus", {}).get("coding", [{}])[0].get("code", "active") if isinstance(data.get("clinicalStatus"), dict) else "active",
            verification_status=data.get("verificationStatus", {}).get("coding", [{}])[0].get("code", "confirmed") if isinstance(data.get("verificationStatus"), dict) else "confirmed",
        )

    def _parse_observation(self, data: dict) -> SimplifiedObservation:
        value_quantity = None
        if "valueQuantity" in data:
            vq = data["valueQuantity"]
            value_quantity = {"value": vq.get("value"), "unit": vq.get("unit", "")}
        return SimplifiedObservation(
            id=data.get("id", ""),
            code=self._parse_codeable_concept(data.get("code")),
            subject=self._parse_reference(data.get("subject")),
            effective_datetime=self._parse_datetime(data.get("effectiveDateTime")),
            value_quantity=value_quantity,
            value_string=data.get("valueString"),
            status=data.get("status", "final"),
        )

    def _parse_medication_administration(self, data: dict) -> SimplifiedMedicationAdministration:
        med_concept = None
        if "medicationCodeableConcept" in data:
            med_concept = self._parse_codeable_concept(data["medicationCodeableConcept"])
        eff_dt = self._parse_datetime(data.get("effectiveDateTime"))
        eff_period = self._parse_period(data.get("effectivePeriod"))
        return SimplifiedMedicationAdministration(
            id=data.get("id", ""),
            medication=med_concept,
            subject=self._parse_reference(data.get("subject")),
            effective_datetime=eff_dt,
            effective_period=eff_period,
            dosage=data.get("dosage"),
            status=data.get("status", "completed"),
        )

    def _parse_procedure(self, data: dict) -> SimplifiedProcedure:
        return SimplifiedProcedure(
            id=data.get("id", ""),
            code=self._parse_codeable_concept(data.get("code")),
            subject=self._parse_reference(data.get("subject")),
            performed_datetime=self._parse_datetime(data.get("performedDateTime")),
            performed_period=self._parse_period(data.get("performedPeriod")),
            status=data.get("status", "completed"),
        )

    def _parse_diagnostic_report(self, data: dict) -> SimplifiedDiagnosticReport:
        return SimplifiedDiagnosticReport(
            id=data.get("id", ""),
            code=self._parse_codeable_concept(data.get("code")),
            subject=self._parse_reference(data.get("subject")),
            effective_datetime=self._parse_datetime(data.get("effectiveDateTime")),
            conclusion=data.get("conclusion", ""),
            status=data.get("status", "final"),
        )
