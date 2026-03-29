"""Synthetic data generator for evaluation scenarios."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
import random

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
)
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


def generate_compliant_sepsis_journey(
    patient_id: str = "synth_sepsis_001",
    base_time: Optional[datetime] = None,
) -> PatientJourneyGraph:
    """Generate a fully compliant sepsis journey."""
    t = base_time or datetime(2025, 1, 15, 8, 0)
    journey = PatientJourneyGraph(patient_id=patient_id, pathway_id="sepsis")

    events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis recognition", t),
        ("e2", ClinicalEventType.LAB_ORDER, "301001", "Blood cultures ordered", t + timedelta(minutes=5)),
        ("e3", ClinicalEventType.LAB_ORDER, "301002", "Serum lactate ordered", t + timedelta(minutes=10)),
        ("e4", ClinicalEventType.MEDICATION_ADMINISTRATION, "401001", "Broad-spectrum antibiotic (Ceftriaxone)", t + timedelta(minutes=30)),
        ("e5", ClinicalEventType.LAB_RESULT, "301002", "Lactate result: 2.5 mmol/L", t + timedelta(minutes=45)),
        ("e6", ClinicalEventType.PROCEDURE, "303001", "IV Fluid Bolus 30ml/kg", t + timedelta(minutes=50)),
        ("e7", ClinicalEventType.ASSESSMENT, "304002", "Vasopressor assessment", t + timedelta(minutes=90)),
        ("e8", ClinicalEventType.LAB_ORDER, "301002", "Repeat lactate ordered", t + timedelta(hours=4)),
    ]

    for eid, etype, code, desc, ts in events:
        journey.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=code,
            description=desc, timestamp=ts,
        ))

    journey.build_temporal_edges()
    return journey


def generate_delayed_abx_sepsis_journey(
    patient_id: str = "synth_sepsis_delayed_abx",
    delay_minutes: int = 90,
    base_time: Optional[datetime] = None,
) -> PatientJourneyGraph:
    """Generate a sepsis journey with delayed antibiotics."""
    t = base_time or datetime(2025, 1, 15, 8, 0)
    journey = PatientJourneyGraph(patient_id=patient_id, pathway_id="sepsis")

    events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis recognition", t),
        ("e2", ClinicalEventType.LAB_ORDER, "301001", "Blood cultures ordered", t + timedelta(minutes=5)),
        ("e3", ClinicalEventType.LAB_ORDER, "301002", "Serum lactate ordered", t + timedelta(minutes=10)),
        ("e4", ClinicalEventType.MEDICATION_ADMINISTRATION, "401001", "Broad-spectrum antibiotic (delayed)", t + timedelta(minutes=delay_minutes)),
        ("e5", ClinicalEventType.LAB_RESULT, "301002", "Lactate result: 3.0 mmol/L", t + timedelta(minutes=45)),
    ]

    for eid, etype, code, desc, ts in events:
        journey.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=code,
            description=desc, timestamp=ts,
        ))

    journey.build_temporal_edges()
    return journey


def generate_compliant_stroke_journey(
    patient_id: str = "synth_stroke_001",
    base_time: Optional[datetime] = None,
) -> PatientJourneyGraph:
    """Generate a fully compliant acute ischemic stroke journey."""
    t = base_time or datetime(2025, 1, 15, 10, 0)
    journey = PatientJourneyGraph(patient_id=patient_id, pathway_id="stroke")

    events = [
        ("e1", ClinicalEventType.TRIAGE, "304003", "ED arrival / triage", t),
        ("e2", ClinicalEventType.ASSESSMENT, "304004", "NIHSS assessment (score: 12)", t + timedelta(minutes=8)),
        ("e3", ClinicalEventType.IMAGING, "302001", "CT Head non-contrast", t + timedelta(minutes=20)),
        ("e4", ClinicalEventType.LAB_ORDER, "301003", "Lab panel (CBC, BMP, Coags)", t + timedelta(minutes=15)),
        ("e5", ClinicalEventType.ASSESSMENT, "304005", "CT interpretation: no hemorrhage", t + timedelta(minutes=28)),
        ("e6", ClinicalEventType.ASSESSMENT, "304006", "tPA eligibility: eligible", t + timedelta(minutes=35)),
        ("e7", ClinicalEventType.MEDICATION_ADMINISTRATION, "403001", "tPA administration", t + timedelta(minutes=45)),
        ("e8", ClinicalEventType.ASSESSMENT, "304004", "Post-tPA neuro check", t + timedelta(minutes=55)),
        ("e9", ClinicalEventType.VITAL_SIGN, "501001", "BP monitoring q15min", t + timedelta(minutes=50)),
    ]

    for eid, etype, code, desc, ts in events:
        journey.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=code,
            description=desc, timestamp=ts,
        ))

    journey.build_temporal_edges()
    return journey


def generate_compliant_diabetes_journey(
    patient_id: str = "synth_diabetes_001",
    base_time: Optional[datetime] = None,
) -> PatientJourneyGraph:
    """Generate a fully compliant type 2 diabetes management journey."""
    t = base_time or datetime(2025, 1, 15, 9, 0)
    journey = PatientJourneyGraph(patient_id=patient_id, pathway_id="diabetes")

    events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304001", "Initial assessment", t),
        ("e2", ClinicalEventType.LAB_ORDER, "301004", "HbA1c measurement", t + timedelta(hours=2)),
        ("e3", ClinicalEventType.LAB_ORDER, "301005", "Fasting glucose", t + timedelta(hours=2, minutes=30)),
        ("e4", ClinicalEventType.LAB_ORDER, "301006", "Renal function panel", t + timedelta(hours=3)),
        ("e5", ClinicalEventType.LAB_RESULT, "301004", "HbA1c: 7.8%", t + timedelta(days=1)),
        ("e6", ClinicalEventType.DIAGNOSIS, "203001", "Type 2 diabetes confirmed", t + timedelta(days=1, hours=2)),
        ("e7", ClinicalEventType.MEDICATION_ORDER, "404001", "Metformin 500mg initiation", t + timedelta(days=2)),
        ("e8", ClinicalEventType.COUNSELING, "304001", "Lifestyle counseling", t + timedelta(days=2, hours=1)),
        ("e9", ClinicalEventType.ASSESSMENT, "304001", "Diabetic foot exam", t + timedelta(days=2, hours=2)),
        ("e10", ClinicalEventType.REFERRAL, "305001", "Ophthalmology referral", t + timedelta(days=2, hours=3)),
    ]

    for eid, etype, code, desc, ts in events:
        journey.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=code,
            description=desc, timestamp=ts,
        ))

    journey.build_temporal_edges()
    return journey


def generate_random_variations(
    base_journey_fn,
    n_variations: int = 5,
    delay_range: tuple[int, int] = (-15, 30),
    drop_probability: float = 0.0,
    seed: int = 42,
) -> list[PatientJourneyGraph]:
    """Generate random variations of a base journey for robustness testing."""
    rng = random.Random(seed)
    journeys = []

    for i in range(n_variations):
        base = base_journey_fn(patient_id=f"variation_{i:03d}")
        events = base.get_events_sorted_by_time()

        new_journey = PatientJourneyGraph(
            patient_id=f"variation_{i:03d}",
            pathway_id=base.pathway_id,
        )

        for event in events:
            # Randomly drop events
            if rng.random() < drop_probability:
                continue

            # Add random timing jitter
            jitter = timedelta(minutes=rng.randint(*delay_range))
            new_ts = event.timestamp + jitter if event.timestamp else None

            new_event = ClinicalEvent(
                event_id=event.event_id,
                event_type=event.event_type,
                snomed_code=event.snomed_code,
                description=event.description,
                timestamp=new_ts,
                metadata=event.metadata,
            )
            new_journey.add_event(new_event)

        new_journey.build_temporal_edges()
        journeys.append(new_journey)

    return journeys
