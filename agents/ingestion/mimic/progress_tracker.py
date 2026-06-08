"""SQLite-based progress tracker for resumable MIMIC ingestion."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional


class ProgressTracker:
    """Tracks which MIMIC notes have been processed for resumability.

    Uses a SQLite database to persist state across runs.
    """

    def __init__(self, db_path: str = "airflow/data/mimic_progress.db"):
        self._db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS mimic_ingestion_progress (
                    note_id TEXT PRIMARY KEY,
                    subject_id INTEGER,
                    hadm_id INTEGER,
                    status TEXT DEFAULT 'pending',
                    pathway_id TEXT,
                    event_count INTEGER DEFAULT 0,
                    error_message TEXT,
                    started_at TEXT,
                    completed_at TEXT
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def mark_pending(self, notes: list[dict]) -> int:
        """Bulk insert notes as pending. Skips already-existing note_ids.

        Args:
            notes: List of dicts with keys: note_id, subject_id, hadm_id, pathway_id

        Returns:
            Number of newly inserted rows.
        """
        inserted = 0
        with self._connect() as conn:
            for note in notes:
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO mimic_ingestion_progress
                           (note_id, subject_id, hadm_id, pathway_id, status)
                           VALUES (?, ?, ?, ?, 'pending')""",
                        (note["note_id"], note["subject_id"], note["hadm_id"], note["pathway_id"]),
                    )
                    inserted += conn.total_changes  # Only counts if INSERT happened
                except sqlite3.IntegrityError:
                    pass
        return inserted

    def mark_processing(self, note_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE mimic_ingestion_progress
                   SET status = 'processing', started_at = ?
                   WHERE note_id = ?""",
                (datetime.now().isoformat(), note_id),
            )

    def mark_completed(self, note_id: str, event_count: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE mimic_ingestion_progress
                   SET status = 'completed', event_count = ?, completed_at = ?
                   WHERE note_id = ?""",
                (event_count, datetime.now().isoformat(), note_id),
            )

    def mark_failed(self, note_id: str, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE mimic_ingestion_progress
                   SET status = 'failed', error_message = ?, completed_at = ?
                   WHERE note_id = ?""",
                (error, datetime.now().isoformat(), note_id),
            )

    def get_pending(self, limit: int = 50) -> list[str]:
        """Get note_ids with status='pending'."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT note_id FROM mimic_ingestion_progress WHERE status = 'pending' LIMIT ?",
                (limit,),
            )
            return [row[0] for row in cursor.fetchall()]

    def is_processed(self, note_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT status FROM mimic_ingestion_progress WHERE note_id = ?",
                (note_id,),
            )
            row = cursor.fetchone()
            return row is not None and row[0] == "completed"

    def get_stats(self) -> dict[str, int]:
        """Get counts by status."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT status, COUNT(*) FROM mimic_ingestion_progress GROUP BY status"
            )
            stats = dict(cursor.fetchall())
            stats["total"] = sum(stats.values())
            return stats

    def get_total_events(self) -> int:
        """Get total events across all completed notes."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT COALESCE(SUM(event_count), 0) FROM mimic_ingestion_progress WHERE status = 'completed'"
            )
            return cursor.fetchone()[0]
