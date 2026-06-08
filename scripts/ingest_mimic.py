#!/usr/bin/env python3
"""CLI script for ingesting MIMIC-IV discharge notes into Neo4j.

Reads MIMIC-IV discharge summaries, filters by ICD diagnosis codes,
runs each note through the 6-agent ingestion pipeline, and stores
patient journey graphs in Neo4j.

Usage:
    python scripts/ingest_mimic.py --mimic-dir /path/to/mimic-iv
    python scripts/ingest_mimic.py --mimic-dir /data/mimic --pathway sepsis --max-notes 100
    python scripts/ingest_mimic.py --mimic-dir /data/mimic --resume --batch-size 25
    python scripts/ingest_mimic.py --mimic-dir /data/mimic --dry-run
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mimic_ingestion")


def main():
    parser = argparse.ArgumentParser(description="Ingest MIMIC-IV clinical notes into Neo4j")
    parser.add_argument("--mimic-dir", required=True, help="Path to MIMIC-IV data directory")
    parser.add_argument("--pathway", choices=["sepsis", "stroke", "diabetes"], help="Filter to specific pathway")
    parser.add_argument("--batch-size", type=int, default=50, help="Notes per batch (default 50)")
    parser.add_argument("--max-notes", type=int, help="Maximum notes to process (for testing)")
    parser.add_argument("--rate-limit", type=int, default=30, help="LLM calls per minute (default 30)")
    parser.add_argument("--resume", action="store_true", help="Resume from previous run")
    parser.add_argument("--dry-run", action="store_true", help="Scan and filter only, don't process")
    parser.add_argument("--confidence", type=float, default=0.7, help="Confidence threshold (default 0.7)")
    args = parser.parse_args()

    mimic_dir = Path(args.mimic_dir)
    if not mimic_dir.exists():
        logger.error(f"MIMIC directory not found: {mimic_dir}")
        sys.exit(1)

    # Step 1: Load and scan
    logger.info(f"Loading MIMIC-IV data from {mimic_dir}")
    from agents.ingestion.mimic.loader import MIMICDataLoader

    loader = MIMICDataLoader(mimic_dir)
    available = loader.get_available_files()
    logger.info(f"Available files: {available}")

    if "discharge" not in available:
        logger.error("discharge.csv not found in MIMIC directory")
        sys.exit(1)

    # Step 2: Filter patients
    from agents.ingestion.mimic.patient_filter import PatientFilter

    patient_filter = PatientFilter(loader)
    filtered = patient_filter.get_filtered_admissions()

    if args.pathway:
        filtered = {k: v for k, v in filtered.items() if v == args.pathway}

    stats = {}
    for v in filtered.values():
        stats[v] = stats.get(v, 0) + 1

    logger.info(f"Filtered admissions: {len(filtered)} total")
    for pathway, count in sorted(stats.items()):
        logger.info(f"  {pathway}: {count}")

    # Step 3: Scan discharge notes
    from agents.ingestion.mimic.progress_tracker import ProgressTracker

    tracker = ProgressTracker()

    logger.info("Scanning discharge notes...")
    notes_to_process = []
    for chunk in loader.stream_discharge_notes(chunk_size=1000):
        for _, row in chunk.iterrows():
            key = (int(row["subject_id"]), int(row["hadm_id"]))
            if key in filtered:
                note_id = str(row["note_id"])
                if args.resume and tracker.is_processed(note_id):
                    continue
                notes_to_process.append({
                    "note_id": note_id,
                    "subject_id": key[0],
                    "hadm_id": key[1],
                    "pathway_id": filtered[key],
                })

    if args.max_notes:
        notes_to_process = notes_to_process[:args.max_notes]

    logger.info(f"Notes to process: {len(notes_to_process)}")

    if args.dry_run:
        logger.info("DRY RUN — no processing performed")
        per_pathway = {}
        for n in notes_to_process:
            per_pathway[n["pathway_id"]] = per_pathway.get(n["pathway_id"], 0) + 1
        for pw, cnt in sorted(per_pathway.items()):
            logger.info(f"  {pw}: {cnt} notes")
        return

    if not notes_to_process:
        logger.info("Nothing to process!")
        return

    # Step 4: Register pending
    tracker.mark_pending(notes_to_process)

    # Step 5: Process in batches
    from agents.llm_client import LLMClient
    from agents.ingestion.mimic.enricher import NoteEnricher
    from agents.ingestion.mimic.rate_limiter import SyncRateLimiter
    from agents.ingestion.mimic.note_processor import NoteProcessor

    enricher = NoteEnricher(loader, patient_filter)
    limiter = SyncRateLimiter(rate_per_minute=args.rate_limit)
    processor = NoteProcessor(
        llm_client=LLMClient(),
        confidence_threshold=args.confidence,
        rate_limiter=limiter,
    )

    total_processed = 0
    total_failed = 0
    total_events = 0

    note_ids = [n["note_id"] for n in notes_to_process]

    for batch_start in range(0, len(note_ids), args.batch_size):
        batch_ids = note_ids[batch_start:batch_start + args.batch_size]
        batch_num = (batch_start // args.batch_size) + 1
        total_batches = (len(note_ids) + args.batch_size - 1) // args.batch_size

        logger.info(f"=== Batch {batch_num}/{total_batches} ({len(batch_ids)} notes) ===")

        # Load notes for this batch
        note_rows = loader.load_notes_by_ids(set(batch_ids))
        pathway_map = patient_filter.get_filtered_admissions()

        for note_row in note_rows:
            note_id = str(note_row["note_id"])
            key = (int(note_row["subject_id"]), int(note_row["hadm_id"]))
            pathway_id = pathway_map.get(key, "")

            tracker.mark_processing(note_id)

            try:
                enriched = enricher.enrich_note(note_row, pathway_id)
                result = processor.process_and_store(enriched)

                if result.success:
                    tracker.mark_completed(note_id, len(result.events))
                    total_processed += 1
                    total_events += len(result.events)
                else:
                    tracker.mark_failed(note_id, result.error or "Unknown")
                    total_failed += 1
            except Exception as e:
                tracker.mark_failed(note_id, str(e))
                total_failed += 1
                logger.error(f"Error processing {note_id}: {e}")

        logger.info(
            f"Batch {batch_num} complete. "
            f"Running total: {total_processed} processed, {total_failed} failed, {total_events} events"
        )

    # Final report
    logger.info("=" * 50)
    logger.info("MIMIC-IV Ingestion Complete")
    logger.info(f"  Processed: {total_processed}")
    logger.info(f"  Failed: {total_failed}")
    logger.info(f"  Total events stored: {total_events}")
    logger.info(f"  Progress: {tracker.get_stats()}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
