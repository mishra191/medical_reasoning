"""Airflow DAG for batch MIMIC-IV discharge note ingestion.

Reads MIMIC-IV discharge summaries, filters by ICD codes (sepsis/stroke/diabetes),
runs each note through the 6-agent ingestion pipeline, and stores patient journeys
in Neo4j.

Schedule: manual trigger (one-time bulk operation)
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator

    AIRFLOW_AVAILABLE = True
except ImportError:
    AIRFLOW_AVAILABLE = False


default_args = {
    "owner": "clinical_pathways",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}


def scan_and_filter(**context):
    """Scan MIMIC data, filter by ICD codes, register pending notes."""
    import os
    from agents.ingestion.mimic.loader import MIMICDataLoader
    from agents.ingestion.mimic.patient_filter import PatientFilter
    from agents.ingestion.mimic.progress_tracker import ProgressTracker

    mimic_dir = os.environ.get("MIMIC_DATA_DIR", "")
    if not mimic_dir:
        raise RuntimeError("MIMIC_DATA_DIR environment variable not set")

    loader = MIMICDataLoader(mimic_dir)
    patient_filter = PatientFilter(loader)
    tracker = ProgressTracker()

    filtered = patient_filter.get_filtered_admissions()
    logger.info(f"Found {len(filtered)} admissions matching target pathways")
    logger.info(f"Stats: {patient_filter.get_stats()}")

    # Scan discharge notes and register matching ones
    registered = 0
    for chunk in loader.stream_discharge_notes(chunk_size=1000):
        notes_to_register = []
        for _, row in chunk.iterrows():
            key = (int(row["subject_id"]), int(row["hadm_id"]))
            if key in filtered:
                note_id = str(row["note_id"])
                if not tracker.is_processed(note_id):
                    notes_to_register.append({
                        "note_id": note_id,
                        "subject_id": key[0],
                        "hadm_id": key[1],
                        "pathway_id": filtered[key],
                    })
        tracker.mark_pending(notes_to_register)
        registered += len(notes_to_register)

    logger.info(f"Registered {registered} new notes for processing")
    context["ti"].xcom_push(key="registered_count", value=registered)
    context["ti"].xcom_push(key="stats", value=tracker.get_stats())


def process_batch(**context):
    """Process a batch of pending notes through the ingestion pipeline."""
    import os
    from agents.llm_client import LLMClient
    from agents.ingestion.mimic.loader import MIMICDataLoader
    from agents.ingestion.mimic.patient_filter import PatientFilter
    from agents.ingestion.mimic.enricher import NoteEnricher
    from agents.ingestion.mimic.progress_tracker import ProgressTracker
    from agents.ingestion.mimic.rate_limiter import SyncRateLimiter
    from agents.ingestion.mimic.note_processor import NoteProcessor

    mimic_dir = os.environ.get("MIMIC_DATA_DIR", "")
    batch_size = int(os.environ.get("MIMIC_BATCH_SIZE", "50"))
    rate_limit = int(os.environ.get("MIMIC_RATE_LIMIT", "30"))

    loader = MIMICDataLoader(mimic_dir)
    patient_filter = PatientFilter(loader)
    enricher = NoteEnricher(loader, patient_filter)
    tracker = ProgressTracker()
    limiter = SyncRateLimiter(rate_per_minute=rate_limit)

    processor = NoteProcessor(
        llm_client=LLMClient(),
        rate_limiter=limiter,
    )

    pending_ids = tracker.get_pending(limit=batch_size)
    if not pending_ids:
        logger.info("No pending notes to process")
        return 0

    # Load the notes
    notes = loader.load_notes_by_ids(set(pending_ids))
    pathway_map = patient_filter.get_filtered_admissions()

    processed = 0
    failed = 0
    total_events = 0

    for note_row in notes:
        note_id = str(note_row["note_id"])
        key = (int(note_row["subject_id"]), int(note_row["hadm_id"]))
        pathway_id = pathway_map.get(key, "")

        tracker.mark_processing(note_id)

        try:
            enriched = enricher.enrich_note(note_row, pathway_id)
            result = processor.process_and_store(enriched)

            if result.success:
                tracker.mark_completed(note_id, len(result.events))
                processed += 1
                total_events += len(result.events)
            else:
                tracker.mark_failed(note_id, result.error or "Unknown error")
                failed += 1
        except Exception as e:
            tracker.mark_failed(note_id, str(e))
            failed += 1
            logger.error(f"Error processing {note_id}: {e}")

    logger.info(f"Batch complete: {processed} processed, {failed} failed, {total_events} events stored")
    context["ti"].xcom_push(key="processed", value=processed)
    context["ti"].xcom_push(key="failed", value=failed)
    context["ti"].xcom_push(key="total_events", value=total_events)
    return processed


def report_progress(**context):
    """Report overall ingestion progress."""
    from agents.ingestion.mimic.progress_tracker import ProgressTracker

    tracker = ProgressTracker()
    stats = tracker.get_stats()
    total_events = tracker.get_total_events()

    logger.info("=== MIMIC Ingestion Progress ===")
    for status, count in sorted(stats.items()):
        logger.info(f"  {status}: {count}")
    logger.info(f"  Total events in Neo4j: {total_events}")
    logger.info("================================")


# --- DAG Definition ---

if AIRFLOW_AVAILABLE:
    with DAG(
        "mimic_ingestion",
        default_args=default_args,
        description="Ingest MIMIC-IV discharge notes into Neo4j patient journeys",
        schedule_interval=None,  # Manual trigger
        start_date=datetime(2025, 1, 1),
        catchup=False,
        max_active_tasks=3,
        tags=["clinical", "mimic", "ingestion"],
    ) as dag:
        t_scan = PythonOperator(task_id="scan_and_filter", python_callable=scan_and_filter)
        t_process = PythonOperator(task_id="process_batch", python_callable=process_batch)
        t_report = PythonOperator(task_id="report_progress", python_callable=report_progress)

        t_scan >> t_process >> t_report
