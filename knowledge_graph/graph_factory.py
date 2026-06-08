"""Factory functions for creating graph instances based on configured backend."""

from __future__ import annotations

import logging
import os
from typing import Optional

import yaml

from knowledge_graph.base_graph import BaseClinicalGraph

logger = logging.getLogger(__name__)


def _get_backend(override: Optional[str] = None) -> str:
    """Resolve the graph backend from override, config, or default."""
    if override:
        return override

    config_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "config", "settings.yaml"
    )
    try:
        with open(config_path) as f:
            settings = yaml.safe_load(f)
            return settings.get("knowledge_graph", {}).get("backend", "networkx")
    except (FileNotFoundError, yaml.YAMLError):
        return "networkx"


def _neo4j_available() -> bool:
    """Check if Neo4j driver is installed and service is reachable."""
    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE

        if not NEO4J_AVAILABLE:
            return False
        conn = Neo4jConnection()
        return conn.health_check()["status"] == "healthy"
    except Exception:
        return False


def create_pathway_graph(
    pathway_id: str,
    pathway_name: str,
    backend: Optional[str] = None,
) -> BaseClinicalGraph:
    """Create a pathway graph using the configured or specified backend.

    Falls back to NetworkX if Neo4j is configured but unavailable.
    """
    resolved = _get_backend(backend)

    if resolved == "neo4j":
        if _neo4j_available():
            from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

            return Neo4jPathwayGraph(pathway_id=pathway_id, pathway_name=pathway_name)
        else:
            logger.warning("Neo4j unavailable, falling back to NetworkX")

    from knowledge_graph.pathway_graph import PathwayGraph

    return PathwayGraph(pathway_id=pathway_id, pathway_name=pathway_name)


def create_patient_journey_graph(
    patient_id: str,
    pathway_id: Optional[str] = None,
    backend: Optional[str] = None,
) -> BaseClinicalGraph:
    """Create a patient journey graph using the configured or specified backend.

    Falls back to NetworkX if Neo4j is configured but unavailable.
    """
    resolved = _get_backend(backend)

    if resolved == "neo4j":
        if _neo4j_available():
            from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

            return Neo4jPatientJourneyGraph(patient_id=patient_id, pathway_id=pathway_id)
        else:
            logger.warning("Neo4j unavailable, falling back to NetworkX")

    from knowledge_graph.patient_journey_graph import PatientJourneyGraph

    return PatientJourneyGraph(patient_id=patient_id, pathway_id=pathway_id)
