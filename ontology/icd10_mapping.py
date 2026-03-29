"""ICD-10 code mapping for clinical concepts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from config import get_project_root


class ICD10Mapping:
    """Maps ICD-10 codes to SNOMED CT codes and clinical categories."""

    def __init__(self, data_path: Optional[str] = None):
        self._data_path = data_path or str(
            get_project_root() / "ontology" / "data" / "icd10_codes.json"
        )
        self._codes: dict[str, dict] = {}
        self._snomed_to_icd10: dict[str, list[str]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load ICD-10 mappings from JSON file."""
        path = Path(self._data_path)
        if not path.exists():
            return
        with open(path) as f:
            codes = json.load(f)

        for entry in codes:
            icd10 = entry["icd10_code"]
            self._codes[icd10] = entry
            for snomed_code in entry.get("snomed_codes", []):
                self._snomed_to_icd10.setdefault(snomed_code, []).append(icd10)

        self._loaded = True

    def get_display(self, icd10_code: str) -> Optional[str]:
        """Get display name for an ICD-10 code."""
        if not self._loaded:
            self.load()
        entry = self._codes.get(icd10_code)
        return entry["display"] if entry else None

    def get_snomed_codes(self, icd10_code: str) -> list[str]:
        """Get SNOMED codes mapped to an ICD-10 code."""
        if not self._loaded:
            self.load()
        entry = self._codes.get(icd10_code)
        return entry.get("snomed_codes", []) if entry else []

    def get_icd10_for_snomed(self, snomed_code: str) -> list[str]:
        """Get ICD-10 codes mapped to a SNOMED code."""
        if not self._loaded:
            self.load()
        return self._snomed_to_icd10.get(snomed_code, [])

    def get_category(self, icd10_code: str) -> Optional[str]:
        """Get clinical category for an ICD-10 code."""
        if not self._loaded:
            self.load()
        entry = self._codes.get(icd10_code)
        return entry.get("category") if entry else None

    def get_codes_by_category(self, category: str) -> list[dict]:
        """Get all ICD-10 codes in a given category."""
        if not self._loaded:
            self.load()
        return [e for e in self._codes.values() if e.get("category") == category]
