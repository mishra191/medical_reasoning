"""Patient filter — selects MIMIC patients by ICD diagnosis codes for target pathways."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from agents.ingestion.mimic.constants import (
    ICD9_PREFIX_TO_PATHWAY,
    ICD10_PREFIX_TO_PATHWAY,
    PATHWAY_PRIORITY,
)
from agents.ingestion.mimic.loader import MIMICDataLoader


class PatientFilter:
    """Filters MIMIC patients to those matching sepsis/stroke/diabetes ICD codes.

    Builds a lookup: (subject_id, hadm_id) → pathway_id
    """

    def __init__(self, loader: MIMICDataLoader):
        self._loader = loader
        self._filtered: Optional[dict[tuple[int, int], str]] = None

    def get_filtered_admissions(self) -> dict[tuple[int, int], str]:
        """Get admissions matching target ICD codes.

        Returns:
            Dict mapping (subject_id, hadm_id) to pathway_id.
        """
        if self._filtered is not None:
            return self._filtered

        diagnoses = self._loader.load_diagnoses()
        if diagnoses.empty:
            self._filtered = {}
            return self._filtered

        # Build per-admission pathway matches
        admission_pathways: dict[tuple[int, int], set[str]] = {}

        for _, row in diagnoses.iterrows():
            subject_id = int(row["subject_id"])
            hadm_id = int(row["hadm_id"])
            icd_code = str(row.get("icd_code", "")).strip()
            icd_version = str(row.get("icd_version", "10")).strip()

            key = (subject_id, hadm_id)

            # Check ICD-10
            if icd_version == "10":
                for pathway, prefixes in ICD10_PREFIX_TO_PATHWAY.items():
                    if any(icd_code.startswith(p) for p in prefixes):
                        admission_pathways.setdefault(key, set()).add(pathway)

            # Check ICD-9
            elif icd_version == "9":
                for pathway, prefixes in ICD9_PREFIX_TO_PATHWAY.items():
                    if any(icd_code.startswith(p) for p in prefixes):
                        admission_pathways.setdefault(key, set()).add(pathway)

        # Resolve priority: if multiple pathways match, pick highest priority
        self._filtered = {}
        for key, pathways in admission_pathways.items():
            for pathway in PATHWAY_PRIORITY:
                if pathway in pathways:
                    self._filtered[key] = pathway
                    break

        return self._filtered

    def get_filtered_for_pathway(self, pathway_id: str) -> dict[tuple[int, int], str]:
        """Get admissions for a specific pathway only."""
        all_filtered = self.get_filtered_admissions()
        return {k: v for k, v in all_filtered.items() if v == pathway_id}

    def get_stats(self) -> dict[str, int]:
        """Get count of filtered admissions by pathway."""
        filtered = self.get_filtered_admissions()
        stats = {"total": len(filtered)}
        for pathway in PATHWAY_PRIORITY:
            stats[pathway] = sum(1 for v in filtered.values() if v == pathway)
        return stats
