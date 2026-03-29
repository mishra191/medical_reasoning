"""Tests for Allen's Interval Algebra - all 13 relations + composition."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

from knowledge_graph.graph_models import TemporalRelation
from reasoning.temporal.allen_algebra import (
    ALL_RELATIONS,
    COMPOSITION,
    INVERSE,
    Interval,
    TemporalConstraintNetwork,
    compose,
    compute_relation,
    inverse,
)


class TestComputeRelation:
    """Test all 13 Allen relations are correctly computed."""

    def test_before(self):
        a = Interval(0, 5)
        b = Interval(10, 15)
        assert compute_relation(a, b) == TemporalRelation.BEFORE

    def test_meets(self):
        a = Interval(0, 5)
        b = Interval(5, 10)
        assert compute_relation(a, b) == TemporalRelation.MEETS

    def test_overlaps(self):
        a = Interval(0, 7)
        b = Interval(5, 10)
        assert compute_relation(a, b) == TemporalRelation.OVERLAPS

    def test_during(self):
        a = Interval(3, 7)
        b = Interval(0, 10)
        assert compute_relation(a, b) == TemporalRelation.DURING

    def test_starts(self):
        a = Interval(0, 5)
        b = Interval(0, 10)
        assert compute_relation(a, b) == TemporalRelation.STARTS

    def test_finishes(self):
        a = Interval(5, 10)
        b = Interval(0, 10)
        assert compute_relation(a, b) == TemporalRelation.FINISHES

    def test_equals(self):
        a = Interval(0, 10)
        b = Interval(0, 10)
        assert compute_relation(a, b) == TemporalRelation.EQUALS

    def test_after(self):
        a = Interval(10, 15)
        b = Interval(0, 5)
        assert compute_relation(a, b) == TemporalRelation.AFTER

    def test_met_by(self):
        a = Interval(5, 10)
        b = Interval(0, 5)
        assert compute_relation(a, b) == TemporalRelation.MET_BY

    def test_overlapped_by(self):
        a = Interval(5, 12)
        b = Interval(0, 8)
        assert compute_relation(a, b) == TemporalRelation.OVERLAPPED_BY

    def test_contains(self):
        a = Interval(0, 10)
        b = Interval(3, 7)
        assert compute_relation(a, b) == TemporalRelation.CONTAINS

    def test_started_by(self):
        a = Interval(0, 10)
        b = Interval(0, 5)
        assert compute_relation(a, b) == TemporalRelation.STARTED_BY

    def test_finished_by(self):
        a = Interval(0, 10)
        b = Interval(5, 10)
        assert compute_relation(a, b) == TemporalRelation.FINISHED_BY


class TestInverse:
    """Test inverse relations."""

    def test_all_inverses(self):
        assert inverse(TemporalRelation.BEFORE) == TemporalRelation.AFTER
        assert inverse(TemporalRelation.AFTER) == TemporalRelation.BEFORE
        assert inverse(TemporalRelation.MEETS) == TemporalRelation.MET_BY
        assert inverse(TemporalRelation.DURING) == TemporalRelation.CONTAINS
        assert inverse(TemporalRelation.STARTS) == TemporalRelation.STARTED_BY
        assert inverse(TemporalRelation.FINISHES) == TemporalRelation.FINISHED_BY
        assert inverse(TemporalRelation.EQUALS) == TemporalRelation.EQUALS

    def test_double_inverse(self):
        for rel in ALL_RELATIONS:
            assert inverse(inverse(rel)) == rel


class TestComposition:
    """Test composition table entries."""

    def test_before_before_is_before(self):
        result = compose(TemporalRelation.BEFORE, TemporalRelation.BEFORE)
        assert result == frozenset({TemporalRelation.BEFORE})

    def test_equals_preserves(self):
        for rel in ALL_RELATIONS:
            result = compose(TemporalRelation.EQUALS, rel)
            assert result == frozenset({rel})

    def test_composition_table_complete(self):
        """Verify all 169 entries exist in composition table."""
        for r1 in ALL_RELATIONS:
            for r2 in ALL_RELATIONS:
                result = compose(r1, r2)
                assert isinstance(result, frozenset)
                assert len(result) > 0
                assert all(r in ALL_RELATIONS for r in result)


class TestInterval:
    def test_valid_interval(self):
        i = Interval(0, 10)
        assert i.start == 0
        assert i.end == 10
        assert i.duration == 10

    def test_zero_duration(self):
        i = Interval(5, 5)
        assert i.duration == 0

    def test_invalid_interval(self):
        with pytest.raises(ValueError):
            Interval(10, 5)


class TestConstraintNetwork:
    def test_simple_consistent(self):
        network = TemporalConstraintNetwork()
        network.add_constraint("A", "B", {TemporalRelation.BEFORE})
        network.add_constraint("B", "C", {TemporalRelation.BEFORE})
        assert network.is_consistent()

        # Should infer A before C
        constraint = network.get_constraint("A", "C")
        assert TemporalRelation.BEFORE in constraint

    def test_inconsistent(self):
        network = TemporalConstraintNetwork()
        network.add_constraint("A", "B", {TemporalRelation.BEFORE})
        network.add_constraint("B", "A", {TemporalRelation.BEFORE})
        assert not network.is_consistent()

    def test_check_relation(self):
        network = TemporalConstraintNetwork()
        network.add_constraint("A", "B", {TemporalRelation.BEFORE})
        assert network.check_relation("A", "B", TemporalRelation.BEFORE)
        assert not network.check_relation("A", "B", TemporalRelation.AFTER)
