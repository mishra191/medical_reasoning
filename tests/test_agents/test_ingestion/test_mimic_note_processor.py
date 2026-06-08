"""Tests for MIMIC note processor."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.ingestion.mimic.enricher import EnrichedNote
from agents.ingestion.mimic.note_processor import NoteProcessor, ProcessedNoteResult
from agents.ingestion.mimic.progress_tracker import ProgressTracker


class TestProgressTracker:
    def test_mark_pending_and_get(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
            {"note_id": "n2", "subject_id": 2, "hadm_id": 102, "pathway_id": "stroke"},
        ])
        pending = tracker.get_pending(limit=10)
        assert len(pending) == 2
        assert "n1" in pending

    def test_mark_completed(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
        ])
        tracker.mark_completed("n1", event_count=5)
        assert tracker.is_processed("n1")
        assert tracker.get_pending(limit=10) == []

    def test_mark_failed(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
        ])
        tracker.mark_failed("n1", "LLM error")
        assert not tracker.is_processed("n1")
        stats = tracker.get_stats()
        assert stats.get("failed", 0) == 1

    def test_stats(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
            {"note_id": "n2", "subject_id": 2, "hadm_id": 102, "pathway_id": "stroke"},
        ])
        tracker.mark_completed("n1", 5)
        stats = tracker.get_stats()
        assert stats["completed"] == 1
        assert stats["pending"] == 1

    def test_duplicate_insert_ignored(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
        ])
        # Insert same note again — should be ignored
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
        ])
        pending = tracker.get_pending(limit=10)
        assert len(pending) == 1

    def test_total_events(self, tmp_path):
        tracker = ProgressTracker(db_path=str(tmp_path / "test.db"))
        tracker.mark_pending([
            {"note_id": "n1", "subject_id": 1, "hadm_id": 101, "pathway_id": "sepsis"},
            {"note_id": "n2", "subject_id": 2, "hadm_id": 102, "pathway_id": "stroke"},
        ])
        tracker.mark_completed("n1", 5)
        tracker.mark_completed("n2", 8)
        assert tracker.get_total_events() == 13


class TestNoteProcessor:
    def test_process_note_without_llm(self):
        """Without LLM, processing should still return a result (with ICD events)."""
        processor = NoteProcessor(llm_client=None, confidence_threshold=0.5)
        note = EnrichedNote(
            note_id="test_n1",
            subject_id=10001,
            hadm_id=20001,
            text="Patient presented with sepsis. Blood cultures drawn. Antibiotics started.",
            pathway_id="sepsis",
            admit_time="2025-01-15T08:00:00",
            icd_codes=["A4101", "R6521"],
        )
        result = processor.process_note(note)
        # Should succeed — at minimum, ICD diagnosis events are added
        assert isinstance(result, ProcessedNoteResult)
        assert result.note_id == "test_n1"
        # ICD events should always be present
        icd_events = [e for e in result.events if "mimic-iv-icd" in e.metadata.get("source", "")]
        assert len(icd_events) == 2
        # Total events >= ICD events (pipeline may extract more from text)
        assert len(result.events) >= 2
