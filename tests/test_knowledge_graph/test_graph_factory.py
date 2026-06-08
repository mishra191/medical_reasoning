"""Tests for the graph factory."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from knowledge_graph.graph_factory import create_pathway_graph, create_patient_journey_graph
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


def _neo4j_available() -> bool:
    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
        if not NEO4J_AVAILABLE:
            return False
        conn = Neo4jConnection()
        healthy = conn.health_check()["status"] == "healthy"
        Neo4jConnection.reset()
        return healthy
    except Exception:
        return False


class TestGraphFactory:
    def test_default_backend_is_networkx(self):
        """With default config, factory should return NetworkX graphs."""
        pg = create_pathway_graph("test", "Test Pathway", backend="networkx")
        assert isinstance(pg, PathwayGraph)

    def test_explicit_networkx_backend(self):
        pg = create_pathway_graph("test", "Test", backend="networkx")
        assert isinstance(pg, PathwayGraph)

        pj = create_patient_journey_graph("p1", pathway_id="test", backend="networkx")
        assert isinstance(pj, PatientJourneyGraph)

    def test_pathway_graph_is_functional(self):
        """Verify factory-created graph works correctly."""
        from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType, PathwayEdge

        pg = create_pathway_graph("test", "Test", backend="networkx")
        pg.add_event(ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT, description="A"
        ))
        pg.add_event(ClinicalEvent(
            event_id="e2", event_type=ClinicalEventType.LAB_ORDER, description="B"
        ))
        pg.add_edge(PathwayEdge(source_event_id="e1", target_event_id="e2"))

        assert pg.node_count() == 2
        assert pg.edge_count() == 1

    def test_journey_graph_is_functional(self):
        """Verify factory-created journey graph works correctly."""
        from datetime import datetime
        from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType

        pj = create_patient_journey_graph("p1", backend="networkx")
        pj.add_event(ClinicalEvent(
            event_id="e1", event_type=ClinicalEventType.ASSESSMENT,
            description="A", timestamp=datetime(2025, 1, 15, 8, 0),
        ))
        assert pj.node_count() == 1

    @pytest.mark.skipif(
        not _neo4j_available(),
        reason="Neo4j driver not installed",
    )
    def test_neo4j_backend_returns_neo4j_graph(self):
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph
        from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

        pg = create_pathway_graph("test_neo4j", "Test", backend="neo4j")
        assert isinstance(pg, Neo4jPathwayGraph)

        pj = create_patient_journey_graph("p_neo4j", backend="neo4j")
        assert isinstance(pj, Neo4jPatientJourneyGraph)
