"""Generate synthetic FHIR patient bundles for testing."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Optional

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


class SyntheticFHIRGenerator:
    """Generates synthetic FHIR Bundles for clinical pathway scenarios."""

    def __init__(self, base_time: Optional[datetime] = None):
        self.base_time = base_time or datetime(2025, 1, 15, 8, 0, 0)

    def _make_id(self) -> str:
        return str(uuid.uuid4())[:8]

    def _make_coding(self, code: str, display: str, system: str = "") -> FHIRCodeableConcept:
        return FHIRCodeableConcept(
            coding=[FHIRCoding(system=system, code=code, display=display)],
            text=display,
        )

    def _make_ref(self, patient_id: str) -> FHIRReference:
        return FHIRReference(reference=f"Patient/{patient_id}")

    def generate_sepsis_compliant(self, patient_id: str = "sepsis_compliant_001") -> FHIRBundle:
        """Generate a compliant sepsis (SEP-1) bundle."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(),
            class_code="emergency",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(hours=12)),
        )

        # Sepsis diagnosis at t0
        bundle.conditions.append(SimplifiedCondition(
            id="cond_sepsis",
            code=self._make_coding("201003", "Sepsis"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        # Blood culture collection at t0+5min (within 0 min of recognition)
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_blood_culture",
            code=self._make_coding("301002", "Blood Culture Collection"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=5),
        ))

        # Broad-spectrum antibiotic at t0+30min (within 60 min)
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_abx",
            medication=self._make_coding("401002", "Broad-Spectrum Antibiotic (Ceftriaxone)"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=30),
        ))

        # Serum lactate at t0+20min (within 180 min)
        bundle.observations.append(SimplifiedObservation(
            id="obs_lactate",
            code=self._make_coding("502002", "Serum Lactate Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=20),
            value_quantity={"value": 2.5, "unit": "mmol/L"},
        ))

        return bundle

    def generate_sepsis_delayed_abx(self, patient_id: str = "sepsis_delayed_001") -> FHIRBundle:
        """Generate a sepsis bundle with delayed antibiotics (>60 min)."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="emergency",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(hours=12)),
        )

        bundle.conditions.append(SimplifiedCondition(
            id="cond_sepsis",
            code=self._make_coding("201003", "Sepsis"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        bundle.procedures.append(SimplifiedProcedure(
            id="proc_blood_culture",
            code=self._make_coding("301002", "Blood Culture Collection"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=5),
        ))

        # Delayed: antibiotics at t0+90min (>60 min threshold)
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_abx",
            medication=self._make_coding("401002", "Broad-Spectrum Antibiotic (Ceftriaxone)"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=90),
        ))

        bundle.observations.append(SimplifiedObservation(
            id="obs_lactate",
            code=self._make_coding("502002", "Serum Lactate Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=20),
            value_quantity={"value": 2.1, "unit": "mmol/L"},
        ))

        return bundle

    def generate_sepsis_missing_cultures(self, patient_id: str = "sepsis_missing_001") -> FHIRBundle:
        """Generate a sepsis bundle missing blood cultures."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="emergency",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(hours=12)),
        )

        bundle.conditions.append(SimplifiedCondition(
            id="cond_sepsis",
            code=self._make_coding("201003", "Sepsis"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        # No blood culture! Just antibiotics
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_abx",
            medication=self._make_coding("401002", "Broad-Spectrum Antibiotic"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=30),
        ))

        bundle.observations.append(SimplifiedObservation(
            id="obs_lactate",
            code=self._make_coding("502002", "Serum Lactate Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=25),
            value_quantity={"value": 3.0, "unit": "mmol/L"},
        ))

        return bundle

    def generate_stroke_compliant(self, patient_id: str = "stroke_compliant_001") -> FHIRBundle:
        """Generate a compliant acute ischemic stroke bundle."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="emergency",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(hours=24)),
        )

        bundle.conditions.append(SimplifiedCondition(
            id="cond_stroke",
            code=self._make_coding("202002", "Ischemic Stroke"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        # NIHSS at t0+8min (within 10 min)
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_nihss",
            code=self._make_coding("304004", "NIH Stroke Scale Assessment"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=8),
        ))

        # CT Head at t0+20min (within 25 min)
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_ct",
            code=self._make_coding("302002", "CT Head (non-contrast)"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=20),
        ))

        # CT interpretation at t0+28min
        bundle.diagnostic_reports.append(SimplifiedDiagnosticReport(
            id="diag_ct",
            code=self._make_coding("302002", "CT Head Interpretation"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=28),
            conclusion="No hemorrhage. Findings consistent with acute ischemic stroke.",
        ))

        # tPA at t0+45min (within 60 min door-to-needle)
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_tpa",
            medication=self._make_coding("403002", "Alteplase (tPA)"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=45),
        ))

        # Lab panel at t0+15min
        bundle.observations.append(SimplifiedObservation(
            id="obs_labs",
            code=self._make_coding("301004", "Lab Panel (CBC, BMP, Coags)"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=15),
        ))

        return bundle

    def generate_stroke_missed_window(self, patient_id: str = "stroke_missed_001") -> FHIRBundle:
        """Generate a stroke bundle where tPA window is missed (>60 min door-to-needle)."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="emergency",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(hours=24)),
        )

        bundle.conditions.append(SimplifiedCondition(
            id="cond_stroke",
            code=self._make_coding("202002", "Ischemic Stroke"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        bundle.procedures.append(SimplifiedProcedure(
            id="proc_nihss",
            code=self._make_coding("304004", "NIH Stroke Scale Assessment"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=8),
        ))

        # CT delayed to 35 min
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_ct",
            code=self._make_coding("302002", "CT Head (non-contrast)"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(minutes=35),
        ))

        bundle.diagnostic_reports.append(SimplifiedDiagnosticReport(
            id="diag_ct",
            code=self._make_coding("302002", "CT Head Interpretation"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=50),
            conclusion="No hemorrhage.",
        ))

        # tPA at t0+75min (>60 min = missed window)
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_tpa",
            medication=self._make_coding("403002", "Alteplase (tPA)"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(minutes=75),
        ))

        return bundle

    def generate_diabetes_compliant(self, patient_id: str = "diabetes_compliant_001") -> FHIRBundle:
        """Generate a compliant type 2 diabetes management bundle."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="ambulatory",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(days=90)),
        )

        # HbA1c at t0+2h
        bundle.observations.append(SimplifiedObservation(
            id="obs_hba1c",
            code=self._make_coding("502004", "Hemoglobin A1c Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(hours=2),
            value_quantity={"value": 8.2, "unit": "%"},
        ))

        # Fasting glucose at t0+2h
        bundle.observations.append(SimplifiedObservation(
            id="obs_glucose",
            code=self._make_coding("502003", "Fasting Blood Glucose Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(hours=2),
            value_quantity={"value": 185, "unit": "mg/dL"},
        ))

        # Renal function at t0+2h
        bundle.observations.append(SimplifiedObservation(
            id="obs_renal",
            code=self._make_coding("502006", "Estimated GFR"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(hours=2),
            value_quantity={"value": 72, "unit": "mL/min"},
        ))

        # Diabetes diagnosis at t0+1 day
        bundle.conditions.append(SimplifiedCondition(
            id="cond_diabetes",
            code=self._make_coding("203002", "Type 2 Diabetes"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0 + timedelta(days=1),
        ))

        # Metformin at t0+2 days
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_metformin",
            medication=self._make_coding("404002", "Metformin"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(days=2),
        ))

        # Foot exam at t0+1 day
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_foot",
            code=self._make_coding("304007", "Diabetic Foot Exam"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(days=1, hours=2),
        ))

        # Ophthalmology referral at t0+1 day
        bundle.procedures.append(SimplifiedProcedure(
            id="proc_ophtho",
            code=self._make_coding("305003", "Ophthalmology Referral"),
            subject=self._make_ref(patient_id),
            performed_datetime=t0 + timedelta(days=1, hours=3),
        ))

        return bundle

    def generate_diabetes_wrong_insulin(self, patient_id: str = "diabetes_wrong_001") -> FHIRBundle:
        """Generate a diabetes bundle with metformin given despite low eGFR (contraindicated)."""
        t0 = self.base_time
        bundle = FHIRBundle(id=self._make_id(), patient_id=patient_id)

        bundle.encounter = SimplifiedEncounter(
            id=self._make_id(), class_code="ambulatory",
            subject=self._make_ref(patient_id),
            period=FHIRPeriod(start=t0, end=t0 + timedelta(days=90)),
        )

        # eGFR < 30 indicating severe renal impairment
        bundle.observations.append(SimplifiedObservation(
            id="obs_egfr",
            code=self._make_coding("502006", "Estimated GFR"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(hours=2),
            value_quantity={"value": 22, "unit": "mL/min"},
        ))

        bundle.observations.append(SimplifiedObservation(
            id="obs_hba1c",
            code=self._make_coding("502004", "Hemoglobin A1c Level"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(hours=2),
            value_quantity={"value": 9.1, "unit": "%"},
        ))

        bundle.conditions.append(SimplifiedCondition(
            id="cond_diabetes",
            code=self._make_coding("203002", "Type 2 Diabetes"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0 + timedelta(days=1),
        ))

        bundle.conditions.append(SimplifiedCondition(
            id="cond_ckd",
            code=self._make_coding("204002", "Chronic Kidney Disease"),
            subject=self._make_ref(patient_id),
            onset_datetime=t0,
        ))

        # CONTRAINDICATED: Metformin given despite eGFR < 30
        bundle.medication_administrations.append(SimplifiedMedicationAdministration(
            id="med_metformin",
            medication=self._make_coding("404002", "Metformin"),
            subject=self._make_ref(patient_id),
            effective_datetime=t0 + timedelta(days=2),
        ))

        return bundle
