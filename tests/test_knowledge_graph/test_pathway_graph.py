"""Tests for pathway graph implementation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.pathway_graph import PathwayGraph


class TestPathwayGraph:
    def test_create_graph(self):
        pg = PathwayGraph("sepsis_v1", "Sepsis SEP-1 Bundle")
        assert pg.pathway_id == "sepsis_v1"
        assert pg.node_count() == 0
        assert pg.edge_count() == 0

    def test_add_events(self, simple_pathway):
        assert simple_pathway.node_count() == 3
        assert simple_pathway.edge_count() == 2

    def test_get_event(self, simple_pathway):
        event = simple_pathway.get_event("step1")
        assert event is not None
        assert event.description == "Initial Assessment"

    def test_get_nonexistent_event(self, simple_pathway):
        assert simple_pathway.get_event("nonexistent") is None

    def test_get_successors(self, simple_pathway):
        succs = simple_pathway.get_successors("step1")
        assert len(succs) == 1
        assert succs[0].event_id == "step2"

    def test_get_predecessors(self, simple_pathway):
        preds = simple_pathway.get_predecessors("step3")
        assert len(preds) == 1
        assert preds[0].event_id == "step2"

    def test_topological_sort(self, simple_pathway):
        sorted_events = simple_pathway.topological_sort()
        ids = [e.event_id for e in sorted_events]
        assert ids.index("step1") < ids.index("step2")
        assert ids.index("step2") < ids.index("step3")

    def test_get_temporal_constraints(self, simple_pathway):
        constraints = simple_pathway.get_temporal_constraints()
        assert len(constraints) == 2
        assert all(c.relation == TemporalRelation.BEFORE for c in constraints)

    def test_get_mandatory_events(self, simple_pathway):
        mandatory = simple_pathway.get_mandatory_events()
        assert len(mandatory) == 3  # all events are mandatory in this simple pathway

    def test_serialization(self, simple_pathway):
        data = simple_pathway.to_dict()
        assert data["pathway_id"] == "test_pathway"
        assert len(data["events"]) == 3
        assert len(data["edges"]) == 2

        # Deserialize
        pg2 = PathwayGraph("", "")
        pg2.from_dict(data)
        assert pg2.node_count() == 3
        assert pg2.edge_count() == 2
        assert pg2.get_event("step1") is not None

    def test_get_edge(self, simple_pathway):
        edge = simple_pathway.get_edge("step1", "step2")
        assert edge is not None
        assert edge.temporal_constraint is not None
        assert edge.temporal_constraint.max_duration_minutes == 30

    def test_nonexistent_edge(self, simple_pathway):
        assert simple_pathway.get_edge("step1", "step3") is None
