"""Tests for MIMIC-IV data loader."""

import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.mimic.loader import MIMICDataLoader


@pytest.fixture
def mimic_dir(tmp_path):
    """Create a minimal MIMIC-IV directory with test CSV files."""
    # patients.csv
    patients = pd.DataFrame({
        "subject_id": [10001, 10002, 10003],
        "gender": ["M", "F", "M"],
        "anchor_age": [65, 72, 55],
        "anchor_year": [2020, 2020, 2020],
        "anchor_year_group": ["2017 - 2019"] * 3,
    })
    patients.to_csv(tmp_path / "patients.csv", index=False)

    # admissions.csv
    admissions = pd.DataFrame({
        "subject_id": [10001, 10002, 10003],
        "hadm_id": [20001, 20002, 20003],
        "admittime": ["2025-01-15 08:00:00", "2025-01-16 10:00:00", "2025-01-17 06:00:00"],
        "dischtime": ["2025-01-20 14:00:00", "2025-01-18 09:00:00", "2025-01-22 11:00:00"],
        "admission_type": ["EMERGENCY", "EMERGENCY", "ELECTIVE"],
    })
    admissions.to_csv(tmp_path / "admissions.csv", index=False)

    # diagnoses_icd.csv
    diagnoses = pd.DataFrame({
        "subject_id": [10001, 10001, 10002, 10003],
        "hadm_id": [20001, 20001, 20002, 20003],
        "icd_code": ["A4101", "R6521", "I639", "E1165"],
        "icd_version": [10, 10, 10, 10],
        "seq_num": [1, 2, 1, 1],
    })
    diagnoses.to_csv(tmp_path / "diagnoses_icd.csv", index=False)

    # discharge.csv
    discharge = pd.DataFrame({
        "note_id": ["n1", "n2", "n3"],
        "subject_id": [10001, 10002, 10003],
        "hadm_id": [20001, 20002, 20003],
        "charttime": ["2025-01-20 12:00:00", "2025-01-18 08:00:00", "2025-01-22 10:00:00"],
        "text": [
            "Discharge Summary\nHPI: 65yo M with sepsis from UTI source...",
            "Discharge Summary\nHPI: 72yo F with acute ischemic stroke...",
            "Discharge Summary\nHPI: 55yo M with uncontrolled T2DM...",
        ],
    })
    discharge.to_csv(tmp_path / "discharge.csv", index=False)

    return tmp_path


class TestMIMICDataLoader:
    def test_load_patients(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        df = loader.load_patients()
        assert len(df) == 3
        assert "subject_id" in df.columns

    def test_load_admissions(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        df = loader.load_admissions()
        assert len(df) == 3

    def test_load_diagnoses(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        df = loader.load_diagnoses()
        assert len(df) == 4

    def test_stream_discharge_notes(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        all_notes = []
        for chunk in loader.stream_discharge_notes(chunk_size=2):
            all_notes.extend(chunk.to_dict("records"))
        assert len(all_notes) == 3

    def test_load_note_by_id(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        note = loader.load_note_by_id("n1")
        assert note is not None
        assert "sepsis" in note["text"].lower()

    def test_load_notes_by_ids(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        notes = loader.load_notes_by_ids({"n1", "n3"})
        assert len(notes) == 2

    def test_missing_file(self, tmp_path):
        loader = MIMICDataLoader(tmp_path)
        assert not loader.has_file("discharge")
        assert loader.load_patients().empty

    def test_available_files(self, mimic_dir):
        loader = MIMICDataLoader(mimic_dir)
        available = loader.get_available_files()
        assert "discharge" in available
        assert "patients" in available
        assert "admissions" in available
        assert "diagnoses_icd" in available
