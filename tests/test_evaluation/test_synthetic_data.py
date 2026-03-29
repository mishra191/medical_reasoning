"""Tests for synthetic data generation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from evaluation.synthetic_data import (
    generate_compliant_diabetes_journey,
    generate_compliant_sepsis_journey,
    generate_compliant_stroke_journey,
    generate_delayed_abx_sepsis_journey,
    generate_random_variations,
)


class TestSyntheticData:
    def test_sepsis_compliant(self):
        journey = generate_compliant_sepsis_journey()
        assert journey.node_count() >= 6
        assert journey.patient_id == "synth_sepsis_001"
        # Events should be time-ordered
        events = journey.get_events_sorted_by_time()
        for i in range(len(events) - 1):
            assert events[i].timestamp <= events[i + 1].timestamp

    def test_sepsis_delayed_abx(self):
        journey = generate_delayed_abx_sepsis_journey(delay_minutes=120)
        events = journey.get_events_sorted_by_time()
        assert len(events) >= 4

    def test_stroke_compliant(self):
        journey = generate_compliant_stroke_journey()
        assert journey.node_count() >= 7
        events = journey.get_events_sorted_by_time()
        for i in range(len(events) - 1):
            assert events[i].timestamp <= events[i + 1].timestamp

    def test_diabetes_compliant(self):
        journey = generate_compliant_diabetes_journey()
        assert journey.node_count() >= 8

    def test_random_variations(self):
        journeys = generate_random_variations(
            generate_compliant_sepsis_journey,
            n_variations=3,
            delay_range=(-5, 10),
        )
        assert len(journeys) == 3
        for j in journeys:
            assert j.node_count() >= 1
