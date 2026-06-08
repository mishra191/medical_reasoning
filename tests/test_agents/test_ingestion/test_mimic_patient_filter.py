"""Tests for MIMIC patient filter."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.mimic.loader import MIMICDataLoader
from agents.ingestion.mimic.patient_filter import PatientFilter


@pytest.fixture
def mimic_dir(tmp_path):
    """Create test MIMIC data with known ICD codes."""
    pd.DataFrame({
        "subject_id": [1, 1, 2, 3, 4],
        "hadm_id": [101, 101, 102, 103, 104],
        "icd_code": ["A4101", "R6521", "I639", "E1165", "J189"],
        "icd_version": [10, 10, 10, 10, 10],
        "seq_num": [1, 2, 1, 1, 1],
    }).to_csv(tmp_path / "diagnoses_icd.csv", index=False)

    # Minimal files needed by loader
    pd.DataFrame(columns=["subject_id", "gender", "anchor_age"]).to_csv(
        tmp_path / "patients.csv", index=False
    )
    pd.DataFrame(columns=["subject_id", "hadm_id", "admittime"]).to_csv(
        tmp_path / "admissions.csv", index=False
    )
    pd.DataFrame(columns=["note_id", "subject_id", "hadm_id", "text"]).to_csv(
        tmp_path / "discharge.csv", index=False
    )
    return tmp_path


class TestPatientFilter:
    def test_filters_sepsis(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        filtered = pf.get_filtered_admissions()
        assert (1, 101) in filtered
        assert filtered[(1, 101)] == "sepsis"

    def test_filters_stroke(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        filtered = pf.get_filtered_admissions()
        assert (2, 102) in filtered
        assert filtered[(2, 102)] == "stroke"

    def test_filters_diabetes(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        filtered = pf.get_filtered_admissions()
        assert (3, 103) in filtered
        assert filtered[(3, 103)] == "diabetes"

    def test_excludes_non_matching(self, mimic_dir):
        """Pneumonia (J189) should not match any pathway."""
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        filtered = pf.get_filtered_admissions()
        assert (4, 104) not in filtered

    def test_stats(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        stats = pf.get_stats()
        assert stats["total"] == 3
        assert stats["sepsis"] == 1
        assert stats["stroke"] == 1
        assert stats["diabetes"] == 1

    def test_filter_by_pathway(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        pf = PatientFilter(loader)
        sepsis_only = pf.get_filtered_for_pathway("sepsis")
        assert len(sepsis_only) == 1
        assert all(v == "sepsis" for v in sepsis_only.values())
