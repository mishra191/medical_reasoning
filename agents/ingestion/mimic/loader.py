"""MIMIC-IV CSV data loader with chunked reading for large files."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator, Optional

import pandas as pd

from agents.ingestion.mimic.constants import MIMIC_FILES, MIMIC_FILES_GZ


class MIMICDataLoader:
    """Loads MIMIC-IV CSV files with chunked iteration for large datasets.

    Supports both .csv and .csv.gz formats. Automatically detects which is available.
    """

    def __init__(self, mimic_dir: str | Path) -> None:
        self.mimic_dir = Path(mimic_dir)
        self._file_paths: dict[str, Path] = {}
        self._resolve_files()

    def _resolve_files(self) -> None:
        """Locate MIMIC CSV files (plain or gzipped)."""
        for key, filename in MIMIC_FILES.items():
            plain = self.mimic_dir / filename
            gz = self.mimic_dir / MIMIC_FILES_GZ[key]
            # Also check in subdirectories (hosp/, note/)
            subdirs = [self.mimic_dir, self.mimic_dir / "hosp", self.mimic_dir / "note"]

            for d in subdirs:
                if (d / filename).exists():
                    self._file_paths[key] = d / filename
                    break
                elif (d / (filename + ".gz")).exists():
                    self._file_paths[key] = d / (filename + ".gz")
                    break

    def has_file(self, key: str) -> bool:
        """Check if a MIMIC file is available."""
        return key in self._file_paths

    def get_available_files(self) -> list[str]:
        """List available MIMIC file keys."""
        return list(self._file_paths.keys())

    def load_patients(self) -> pd.DataFrame:
        """Load patients.csv fully into memory (~60K rows)."""
        if not self.has_file("patients"):
            return pd.DataFrame()
        return pd.read_csv(self._file_paths["patients"])

    def load_admissions(self) -> pd.DataFrame:
        """Load admissions.csv fully into memory (~500K rows)."""
        if not self.has_file("admissions"):
            return pd.DataFrame()
        return pd.read_csv(self._file_paths["admissions"])

    def load_diagnoses(self) -> pd.DataFrame:
        """Load diagnoses_icd.csv fully into memory (~600K rows)."""
        if not self.has_file("diagnoses_icd"):
            return pd.DataFrame()
        return pd.read_csv(self._file_paths["diagnoses_icd"])

    def stream_discharge_notes(
        self, chunk_size: int = 500
    ) -> Iterator[pd.DataFrame]:
        """Stream discharge notes in chunks to avoid memory issues.

        Yields DataFrames with columns: note_id, subject_id, hadm_id, charttime, text
        """
        if not self.has_file("discharge"):
            return
        yield from pd.read_csv(
            self._file_paths["discharge"],
            chunksize=chunk_size,
        )

    def load_note_by_id(self, note_id: str) -> Optional[dict]:
        """Load a single note by note_id (scans file — use sparingly)."""
        for chunk in self.stream_discharge_notes(chunk_size=1000):
            match = chunk[chunk["note_id"].astype(str) == str(note_id)]
            if not match.empty:
                return match.iloc[0].to_dict()
        return None

    def load_notes_by_ids(self, note_ids: set[str]) -> list[dict]:
        """Load multiple notes by ID in a single pass."""
        results = []
        remaining = set(note_ids)
        for chunk in self.stream_discharge_notes(chunk_size=1000):
            chunk["note_id"] = chunk["note_id"].astype(str)
            matches = chunk[chunk["note_id"].isin(remaining)]
            for _, row in matches.iterrows():
                results.append(row.to_dict())
                remaining.discard(str(row["note_id"]))
            if not remaining:
                break
        return results

    def count_discharge_notes(self) -> int:
        """Count total discharge notes (reads full file)."""
        if not self.has_file("discharge"):
            return 0
        count = 0
        for chunk in self.stream_discharge_notes(chunk_size=5000):
            count += len(chunk)
        return count
