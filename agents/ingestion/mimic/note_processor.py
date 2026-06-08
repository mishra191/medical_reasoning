"""Note processor — processes a single MIMIC discharge note through the ingestion pipeline into Neo4j."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from agents.llm_client import LLMClient
from agents.ingestion.ingestion_coordinator import IngestionPipelineCoordinator
from agents.ingestion.mimic.enricher import EnrichedNote
from agents.ingestion.mimic.rate_limiter import SyncRateLimiter
from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType

logger = logging.getLogger(__name__)


@dataclass
class ProcessedNoteResult:
    """Result of processing a single MIMIC note."""

    note_id: str
    subject_id: int
    hadm_id: int
    pathway_id: str
    events: list[ClinicalEvent] = field(default_factory=list)
    low_confidence_count: int = 0
    success: bool = True
    error: Optional[str] = None


class NoteProcessor:
    """Processes a single MIMIC discharge note through the 6-agent ingestion pipeline.

    Flow:
    1. Rate limiter wait
    2. IngestionPipelineCoordinator.run() → IngestionResult
    3. Convert ExtractedEvent → ClinicalEvent
    4. Add ICD diagnosis events from enrichment
    5. Store in Neo4j via PatientJourneyGraph
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        confidence_threshold: float = 0.7,
        rate_limiter: Optional[SyncRateLimiter] = None,
    ):
        self.llm = llm_client or LLMClient()
        self.confidence_threshold = confidence_threshold
        self.rate_limiter = rate_limiter
        self.coordinator = IngestionPipelineCoordinator(
            llm_client=self.llm,
            confidence_threshold=confidence_threshold,
        )

    def process_note(self, note: EnrichedNote) -> ProcessedNoteResult:
        """Process a single enriched MIMIC note end-to-end.

        Args:
            note: An EnrichedNote with text, metadata, and ICD codes.

        Returns:
            ProcessedNoteResult with extracted events.
        """
        if self.rate_limiter:
            self.rate_limiter.acquire()

        try:
            # Run the 6-agent ingestion pipeline
            ingestion_result = self.coordinator.run(
                text=note.text,
                patient_id=f"mimic_{note.subject_id}_{note.hadm_id}",
                reference_time=note.admit_time,
            )

            # Convert ExtractedEvents to ClinicalEvents
            events = []
            for extracted in ingestion_result.events:
                snomed_code = None
                icd10_code = None
                if extracted.entities:
                    snomed_code = extracted.entities[0].snomed_code
                    icd10_code = extracted.entities[0].icd10_code

                events.append(ClinicalEvent(
                    event_id=extracted.event_id,
                    event_type=extracted.event_type,
                    snomed_code=snomed_code,
                    icd10_code=icd10_code,
                    description=extracted.description,
                    timestamp=extracted.timestamp,
                    metadata={
                        "source": "mimic-iv",
                        "note_id": note.note_id,
                        "hadm_id": note.hadm_id,
                        "confidence": extracted.confidence,
                        "source_section": extracted.source_section.value,
                        **extracted.metadata,
                    },
                ))

            # Add ICD diagnosis events from enrichment
            for i, icd_code in enumerate(note.icd_codes[:10]):  # Cap at 10
                events.append(ClinicalEvent(
                    event_id=f"icd_{i}",
                    event_type=ClinicalEventType.DIAGNOSIS,
                    icd10_code=icd_code,
                    description=f"ICD diagnosis: {icd_code}",
                    metadata={
                        "source": "mimic-iv-icd",
                        "hadm_id": note.hadm_id,
                    },
                ))

            return ProcessedNoteResult(
                note_id=note.note_id,
                subject_id=note.subject_id,
                hadm_id=note.hadm_id,
                pathway_id=note.pathway_id,
                events=events,
                low_confidence_count=len(ingestion_result.low_confidence_events),
            )

        except Exception as e:
            logger.error(f"Failed to process note {note.note_id}: {e}")
            return ProcessedNoteResult(
                note_id=note.note_id,
                subject_id=note.subject_id,
                hadm_id=note.hadm_id,
                pathway_id=note.pathway_id,
                success=False,
                error=str(e),
            )

    def store_result(self, result: ProcessedNoteResult) -> int:
        """Store a processed note's events in Neo4j.

        Args:
            result: ProcessedNoteResult from process_note().

        Returns:
            Number of events stored.
        """
        if not result.success or not result.events:
            return 0

        from knowledge_graph.graph_factory import create_patient_journey_graph

        patient_id = f"mimic_{result.subject_id}_{result.hadm_id}"
        journey = create_patient_journey_graph(
            patient_id=patient_id,
            pathway_id=result.pathway_id,
        )

        for event in result.events:
            journey.add_event(event)

        # Build temporal edges from timestamps
        if hasattr(journey, "build_temporal_edges"):
            journey.build_temporal_edges()

        return len(result.events)

    def process_and_store(self, note: EnrichedNote) -> ProcessedNoteResult:
        """Process a note and store results in one call."""
        result = self.process_note(note)
        if result.success:
            stored = self.store_result(result)
            logger.info(
                f"Processed note {note.note_id}: {stored} events stored "
                f"({result.low_confidence_count} low-confidence skipped)"
            )
        else:
            logger.warning(f"Note {note.note_id} failed: {result.error}")
        return result
