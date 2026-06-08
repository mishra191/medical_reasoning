"""Note enricher — joins discharge notes with admissions metadata and ICD codes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from agents.ingestion.mimic.loader import MIMICDataLoader
from agents.ingestion.mimic.patient_filter import PatientFilter


@dataclass
class EnrichedNote:
    """A MIMIC discharge note enriched with structured metadata."""

    note_id: str
    subject_id: int
    hadm_id: int
    text: str
    charttime: Optional[str] = None
    pathway_id: str = ""
    admit_time: Optional[str] = None
    discharge_time: Optional[str] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    icd_codes: list[str] = field(default_factory=list)


class NoteEnricher:
    """Enriches discharge notes with patient demographics, admission times, and ICD codes."""

    def __init__(self, loader: MIMICDataLoader, patient_filter: PatientFilter):
        self._loader = loader
        self._filter = patient_filter
        self._admissions: Optional[pd.DataFrame] = None
        self._patients: Optional[pd.DataFrame] = None
        self._diagnoses: Optional[pd.DataFrame] = None

    def _ensure_loaded(self) -> None:
        if self._admissions is None:
            self._admissions = self._loader.load_admissions()
            self._patients = self._loader.load_patients()
            self._diagnoses = self._loader.load_diagnoses()

    def enrich_note(self, note_row: dict, pathway_id: str) -> EnrichedNote:
        """Enrich a single note row (from discharge.csv) with metadata.

        Args:
            note_row: Dict with keys from discharge.csv (note_id, subject_id, hadm_id, text, charttime)
            pathway_id: The pathway this admission matches.

        Returns:
            EnrichedNote with all available metadata.
        """
        self._ensure_loaded()

        subject_id = int(note_row["subject_id"])
        hadm_id = int(note_row["hadm_id"])

        # Admission metadata
        admit_time = None
        discharge_time = None
        if self._admissions is not None and not self._admissions.empty:
            adm = self._admissions[self._admissions["hadm_id"] == hadm_id]
            if not adm.empty:
                admit_time = str(adm.iloc[0].get("admittime", ""))
                discharge_time = str(adm.iloc[0].get("dischtime", ""))

        # Patient demographics
        gender = None
        age = None
        if self._patients is not None and not self._patients.empty:
            pat = self._patients[self._patients["subject_id"] == subject_id]
            if not pat.empty:
                gender = str(pat.iloc[0].get("gender", ""))
                age = int(pat.iloc[0].get("anchor_age", 0)) or None

        # ICD codes for this admission
        icd_codes = []
        if self._diagnoses is not None and not self._diagnoses.empty:
            diag = self._diagnoses[self._diagnoses["hadm_id"] == hadm_id]
            icd_codes = diag["icd_code"].astype(str).tolist()

        return EnrichedNote(
            note_id=str(note_row.get("note_id", "")),
            subject_id=subject_id,
            hadm_id=hadm_id,
            text=str(note_row.get("text", "")),
            charttime=str(note_row.get("charttime", "")) or None,
            pathway_id=pathway_id,
            admit_time=admit_time if admit_time and admit_time != "nan" else None,
            discharge_time=discharge_time if discharge_time and discharge_time != "nan" else None,
            gender=gender if gender and gender != "nan" else None,
            age=age,
            icd_codes=icd_codes,
        )

    def enrich_notes(self, note_rows: list[dict], pathway_map: dict[tuple[int, int], str]) -> list[EnrichedNote]:
        """Enrich a batch of notes."""
        enriched = []
        for row in note_rows:
            key = (int(row["subject_id"]), int(row["hadm_id"]))
            pathway_id = pathway_map.get(key, "")
            if pathway_id:
                enriched.append(self.enrich_note(row, pathway_id))
        return enriched
