"""Medication and procedure classification using ontological reasoning."""

from __future__ import annotations

from ontology.snomed_subset import SNOMEDSubset

# SNOMED code ranges for classification
ANTIBIOTIC_CODES = {"401001", "401002", "401003", "401004", "401005", "401006", "401007", "401008", "401009"}
BROAD_SPECTRUM_CODES = {"401002", "401003", "401004", "401005", "401006"}
NARROW_SPECTRUM_CODES = {"401007", "401008", "401009"}
VASOPRESSOR_CODES = {"402001", "402002", "402003", "402004", "402005", "402006"}
THROMBOLYTIC_CODES = {"403001", "403002"}
ANTIDIABETIC_CODES = {"404001", "404002", "404003", "404004", "404005", "404006",
                       "404007", "404008", "404009", "404010", "404011", "404012",
                       "404013", "404014", "404015", "404016", "404017"}
INSULIN_CODES = {"404003", "404004", "404005", "404006"}
SGLT2I_CODES = {"404007", "404008", "404009"}
METFORMIN_CODE = "404002"


class ClinicalClassifier:
    """Classifies clinical events using SNOMED code hierarchy."""

    def __init__(self, snomed: SNOMEDSubset | None = None):
        self.snomed = snomed or SNOMEDSubset()
        try:
            self.snomed.load()
        except Exception:
            pass

    def is_antibiotic(self, snomed_code: str) -> bool:
        if snomed_code in ANTIBIOTIC_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, ANTIBIOTIC_CODES)

    def is_broad_spectrum_antibiotic(self, snomed_code: str) -> bool:
        if snomed_code in BROAD_SPECTRUM_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, BROAD_SPECTRUM_CODES)

    def is_narrow_spectrum_antibiotic(self, snomed_code: str) -> bool:
        if snomed_code in NARROW_SPECTRUM_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, NARROW_SPECTRUM_CODES)

    def is_vasopressor(self, snomed_code: str) -> bool:
        if snomed_code in VASOPRESSOR_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, VASOPRESSOR_CODES)

    def is_thrombolytic(self, snomed_code: str) -> bool:
        if snomed_code in THROMBOLYTIC_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, THROMBOLYTIC_CODES)

    def is_antidiabetic(self, snomed_code: str) -> bool:
        if snomed_code in ANTIDIABETIC_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, ANTIDIABETIC_CODES)

    def is_insulin(self, snomed_code: str) -> bool:
        if snomed_code in INSULIN_CODES:
            return True
        return self._is_descendant_of_any(snomed_code, INSULIN_CODES)

    def is_metformin(self, snomed_code: str) -> bool:
        return snomed_code == METFORMIN_CODE

    def _is_descendant_of_any(self, code: str, parent_codes: set[str]) -> bool:
        for parent in parent_codes:
            if self.snomed.is_a(code, parent):
                return True
        return False
