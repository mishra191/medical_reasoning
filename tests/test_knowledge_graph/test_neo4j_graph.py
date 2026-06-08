"""Tests for Neo4j graph implementations.

These tests require a running Neo4j instance. They are skipped automatically
if Neo4j is not available (no driver installed or service not running).
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)

# Check if Neo4j is available
try:
    from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE

    if NEO4J_AVAILABLE:
        conn = Neo4jConnection()
        health = conn.health_check()
        NEO4J_RUNNING = health["status"] == "healthy"
        Neo4jConnection.reset()
    else:
        NEO4J_RUNNING = False
except Exception:
    NEO4J_AVAILABLE = False
    NEO4J_RUNNING = False

pytestmark = pytest.mark.skipif(
    not NEO4J_RUNNING,
    reason="Neo4j not available or not running",
)


@pytest.fixture(autouse=True)
def cleanup_neo4j():
    """Clean up Neo4j test data after each test."""
    yield
    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection

        conn = Neo4jConnection()
        with conn.get_session() as session:
            # Clean up all test graph data
            session.run("MATCH (n:ClinicalEvent) WHERE n.graph_id STARTS WITH 'test_' DETACH DELETE n")
            session.run("MATCH (n:PathwayMeta) WHERE n.graph_id STARTS WITH 'test_' DETACH DELETE n")
            session.run("MATCH (n:PatientJourneyMeta) WHERE n.graph_id STARTS WITH 'test_' DETACH DELETE n")
    except Exception:
        pass


class TestNeo4jClinicalGraph:
    def test_add_and_get_event(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_basic")
        event = ClinicalEvent(
            event_id="e1",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="100001",
            description="Test assessment",
            timestamp=datetime(2025, 1, 15, 8, 0),
        )
        graph.add_event(event)

        retrieved = graph.get_event("e1")
        assert retrieved is not None
        assert retrieved.event_id == "e1"
        assert retrieved.event_type == ClinicalEventType.ASSESSMENT
        assert retrieved.snomed_code == "100001"
        assert retrieved.description == "Test assessment"

    def test_add_and_get_edge(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_edges")
        e1 = ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A")
        e2 = ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B")
        graph.add_event(e1)
        graph.add_event(e2)

        edge = PathwayEdge(
            source_event_id="e1",
            target_event_id="e2",
            temporal_constraint=TemporalConstraint(
                source_event_id="e1",
                target_event_id="e2",
                relation=TemporalRelation.BEFORE,
                max_duration_minutes=30,
            ),
            is_mandatory=True,
        )
        graph.add_edge(edge)

        retrieved = graph.get_edge("e1", "e2")
        assert retrieved is not None
        assert retrieved.temporal_constraint.max_duration_minutes == 30

    def test_get_successors_predecessors(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_traversal")
        for i in range(3):
            graph.add_event(ClinicalEvent(
                event_id=f"e{i}", event_type=ClinicalEventType.ASSESSMENT, description=f"Step {i}"
            ))
        graph.add_edge(PathwayEdge(source_event_id="e0", target_event_id="e1"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        succs = graph.get_successors("e0")
        assert len(succs) == 1
        assert succs[0].event_id == "e1"

        preds = graph.get_predecessors("e2")
        assert len(preds) == 1
        assert preds[0].event_id == "e1"

    def test_topological_sort(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_topo")
        for i in range(3):
            graph.add_event(ClinicalEvent(
                event_id=f"e{i}", event_type=ClinicalEventType.ASSESSMENT, description=f"S{i}"
            ))
        graph.add_edge(PathwayEdge(source_event_id="e0", target_event_id="e1"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        sorted_events = graph.topological_sort()
        ids = [e.event_id for e in sorted_events]
        assert ids.index("e0") < ids.index("e1") < ids.index("e2")

    def test_node_edge_count(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_count")
        assert graph.node_count() == 0
        assert graph.edge_count() == 0

        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        assert graph.node_count() == 2
        assert graph.edge_count() == 1

    def test_serialization_roundtrip(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_serial")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        data = graph.to_dict()
        assert len(data["events"]) == 2
        assert len(data["edges"]) == 1

        graph2 = Neo4jClinicalGraph("test_serial_2")
        graph2.from_dict(data)
        assert graph2.node_count() == 2
        assert graph2.edge_count() == 1

    def test_clear(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_clear")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        assert graph.node_count() == 1

        graph.clear()
        assert graph.node_count() == 0

    def test_load_to_memory(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        graph = Neo4jClinicalGraph("test_load_mem")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        in_memory = graph.load_to_memory(graph_type="pathway")
        assert in_memory.node_count() == 2
        assert in_memory.edge_count() == 1
        assert in_memory.get_event("e1") is not None

    def test_save_from_memory(self):
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph
        from knowledge_graph.pathway_graph import PathwayGraph

        # Build in-memory graph
        pg = PathwayGraph("test_save_mem", "Test")
        pg.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        pg.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        pg.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        # Save to Neo4j
        neo4j_graph = Neo4jClinicalGraph("test_save_mem")
        neo4j_graph.save_from_memory(pg)

        assert neo4j_graph.node_count() == 2
        assert neo4j_graph.edge_count() == 1
        assert neo4j_graph.get_event("e1") is not None

    def test_graph_isolation(self):
        """Graphs with different graph_ids should not see each other's data."""
        from knowledge_graph.neo4j_graph import Neo4jClinicalGraph

        g1 = Neo4jClinicalGraph("test_iso_1")
        g2 = Neo4jClinicalGraph("test_iso_2")

        g1.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="G1"))
        g2.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.LAB_ORDER, description="G2"))

        assert g1.node_count() == 1
        assert g2.node_count() == 1

        e1 = g1.get_event("e1")
        e2 = g2.get_event("e1")
        assert e1.event_type == ClinicalEventType.ASSESSMENT
        assert e2.event_type == ClinicalEventType.LAB_ORDER


class TestNeo4jPathwayGraph:
    def test_pathway_meta(self):
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

        graph = Neo4jPathwayGraph("test_pw_meta", "Test Pathway")
        assert graph.pathway_id == "test_pw_meta"
        assert graph.pathway_name == "Test Pathway"

    def test_mandatory_events(self):
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

        graph = Neo4jPathwayGraph("test_pw_mandatory", "Test")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_event(ClinicalEvent(event_id="e3", event_type=ClinicalEventType.PROCEDURE, description="C"))

        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2", is_mandatory=True))
        graph.add_edge(PathwayEdge(source_event_id="e2", target_event_id="e3", is_mandatory=True))

        mandatory = graph.get_mandatory_events()
        assert len(mandatory) == 3

    def test_load_to_memory_pathway(self):
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

        graph = Neo4jPathwayGraph("test_pw_load", "Test Load")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        in_mem = graph.load_to_memory()
        from knowledge_graph.pathway_graph import PathwayGraph
        assert isinstance(in_mem, PathwayGraph)
        assert in_mem.node_count() == 2


class TestNeo4jPatientJourneyGraph:
    def test_events_sorted_by_time(self):
        from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

        graph = Neo4jPatientJourneyGraph("test_pj_time")
        base = datetime(2025, 1, 15, 8, 0)
        graph.add_event(ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER,
            description="B", timestamp=base + timedelta(minutes=30),
        ))
        graph.add_event(ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=base,
        ))

        sorted_events = graph.get_events_sorted_by_time()
        assert sorted_events[0].event_id == "e1"
        assert sorted_events[1].event_id == "e2"

    def test_events_by_type(self):
        from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

        graph = Neo4jPatientJourneyGraph("test_pj_type")
        graph.add_event(ClinicalEvent(event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"))
        graph.add_event(ClinicalEvent(event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"))
        graph.add_event(ClinicalEvent(event_id="e3", event_type=ClinicalEventType.ASSESSMENT, description="C"))

        assessments = graph.get_events_by_type(ClinicalEventType.ASSESSMENT)
        assert len(assessments) == 2

    def test_build_temporal_edges(self):
        from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

        graph = Neo4jPatientJourneyGraph("test_pj_temp_edges")
        base = datetime(2025, 1, 15, 8, 0)
        for i in range(3):
            graph.add_event(ClinicalEvent(
                event_id=f"e{i}", event_type=ClinicalEventType.ASSESSMENT,
                description=f"S{i}", timestamp=base + timedelta(minutes=i * 15),
            ))

        graph.build_temporal_edges()
        assert graph.edge_count() == 2

    def test_load_to_memory_journey(self):
        from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

        graph = Neo4jPatientJourneyGraph("test_pj_load", pathway_id="sepsis")
        graph.add_event(ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 15, 8, 0),
        ))

        in_mem = graph.load_to_memory()
        from knowledge_graph.patient_journey_graph import PatientJourneyGraph
        assert isinstance(in_mem, PatientJourneyGraph)
        assert in_mem.node_count() == 1
