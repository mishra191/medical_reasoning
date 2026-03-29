"""In-memory analysis store — no database required."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from agents.coordinator import PipelineResult
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


@dataclass
class AnalysisRecord:
    """A stored analysis result."""

    analysis_id: str
    pathway_id: str
    patient_id: str
    result: PipelineResult
    pathway: PathwayGraph
    journey: Optional[PatientJourneyGraph] = None
    created_at: datetime = field(default_factory=datetime.now)


class AnalysisStore:
    """Thread-safe in-memory dict store for analysis results."""

    def __init__(self) -> None:
        self._store: dict[str, AnalysisRecord] = {}
        self._lock = threading.Lock()

    def save(self, record: AnalysisRecord) -> str:
        with self._lock:
            self._store[record.analysis_id] = record
        return record.analysis_id

    def get(self, analysis_id: str) -> AnalysisRecord | None:
        with self._lock:
            return self._store.get(analysis_id)

    def list_all(self) -> list[AnalysisRecord]:
        with self._lock:
            return list(self._store.values())
