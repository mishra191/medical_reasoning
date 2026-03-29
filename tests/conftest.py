"""Shared test fixtures for the clinical pathway deviation detection engine."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

# Ensure project root is on Python path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    Deviation,
    DeviationType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


@pytest.fixture
def base_time():
    """Base timestamp for test scenarios."""
    return datetime(2025, 1, 15, 8, 0, 0)


@pytest.fixture
def simple_pathway():
    """A simple 3-node pathway for testing."""
    pg = PathwayGraph("test_pathway", "Simple Test Pathway")

    e1 = ClinicalEvent(
        event_id="step1",
        event_type=ClinicalEventType.ASSESSMENT,
        snomed_code="100001",
        description="Initial Assessment",
    )
    e2 = ClinicalEvent(
        event_id="step2",
        event_type=ClinicalEventType.LAB_ORDER,
        snomed_code="100002",
        description="Lab Order",
    )
    e3 = ClinicalEvent(
        event_id="step3",
        event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
        snomed_code="100003",
        description="Medication Administration",
    )

    pg.add_event(e1)
    pg.add_event(e2)
    pg.add_event(e3)

    pg.add_edge(PathwayEdge(
        source_event_id="step1",
        target_event_id="step2",
        temporal_constraint=TemporalConstraint(
            source_event_id="step1",
            target_event_id="step2",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=30,
            is_mandatory=True,
        ),
        is_mandatory=True,
    ))
    pg.add_edge(PathwayEdge(
        source_event_id="step2",
        target_event_id="step3",
        temporal_constraint=TemporalConstraint(
            source_event_id="step2",
            target_event_id="step3",
            relation=TemporalRelation.BEFORE,
            max_duration_minutes=60,
            is_mandatory=True,
        ),
        is_mandatory=True,
    ))

    return pg


@pytest.fixture
def compliant_journey(base_time):
    """A patient journey that is compliant with the simple pathway."""
    pj = PatientJourneyGraph("patient_001", "test_pathway")

    pj.add_event(ClinicalEvent(
        event_id="j1",
        event_type=ClinicalEventType.ASSESSMENT,
        snomed_code="100001",
        description="Initial Assessment",
        timestamp=base_time,
    ))
    pj.add_event(ClinicalEvent(
        event_id="j2",
        event_type=ClinicalEventType.LAB_ORDER,
        snomed_code="100002",
        description="Lab Order",
        timestamp=base_time + timedelta(minutes=15),
    ))
    pj.add_event(ClinicalEvent(
        event_id="j3",
        event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
        snomed_code="100003",
        description="Medication Administration",
        timestamp=base_time + timedelta(minutes=45),
    ))

    pj.build_temporal_edges()
    return pj


@pytest.fixture
def delayed_journey(base_time):
    """A patient journey with a delayed step."""
    pj = PatientJourneyGraph("patient_002", "test_pathway")

    pj.add_event(ClinicalEvent(
        event_id="j1",
        event_type=ClinicalEventType.ASSESSMENT,
        snomed_code="100001",
        description="Initial Assessment",
        timestamp=base_time,
    ))
    pj.add_event(ClinicalEvent(
        event_id="j2",
        event_type=ClinicalEventType.LAB_ORDER,
        snomed_code="100002",
        description="Lab Order",
        timestamp=base_time + timedelta(minutes=45),  # >30 min, delayed
    ))
    pj.add_event(ClinicalEvent(
        event_id="j3",
        event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
        snomed_code="100003",
        description="Medication Administration",
        timestamp=base_time + timedelta(minutes=120),  # >60 min from step2, delayed
    ))

    pj.build_temporal_edges()
    return pj


@pytest.fixture
def missing_step_journey(base_time):
    """A patient journey missing a step."""
    pj = PatientJourneyGraph("patient_003", "test_pathway")

    pj.add_event(ClinicalEvent(
        event_id="j1",
        event_type=ClinicalEventType.ASSESSMENT,
        snomed_code="100001",
        description="Initial Assessment",
        timestamp=base_time,
    ))
    # Missing step2 (lab order)
    pj.add_event(ClinicalEvent(
        event_id="j3",
        event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
        snomed_code="100003",
        description="Medication Administration",
        timestamp=base_time + timedelta(minutes=45),
    ))

    pj.build_temporal_edges()
    return pj


@pytest.fixture
def sepsis_pathway():
    """SEP-1 bundle pathway for testing."""
    from pathways.sepsis_pathway import build_sepsis_pathway
    return build_sepsis_pathway()


@pytest.fixture
def stroke_pathway():
    """Acute ischemic stroke pathway for testing."""
    from pathways.stroke_pathway import build_stroke_pathway
    return build_stroke_pathway()


@pytest.fixture
def diabetes_pathway():
    """Type 2 diabetes management pathway for testing."""
    from pathways.diabetes_pathway import build_diabetes_pathway
    return build_diabetes_pathway()
