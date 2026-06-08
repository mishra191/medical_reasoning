"""Registry for looking up clinical pathway definitions."""

from __future__ import annotations

import logging
from typing import Optional

from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_factory import _get_backend

logger = logging.getLogger(__name__)


class PathwayRegistry:
    """Registry for clinical pathway definitions.

    When the backend is 'neo4j', the registry also discovers pathways
    stored in Neo4j alongside the hardcoded defaults.
    """

    _instance: Optional[PathwayRegistry] = None

    def __init__(self):
        self._pathways: dict[str, callable] = {}
        self._register_defaults()

    @classmethod
    def get_instance(cls) -> PathwayRegistry:
        """Get singleton registry instance."""
        if cls._instance is None:
            cls._instance = PathwayRegistry()
        return cls._instance

    def register(self, pathway_id: str, builder: callable) -> None:
        """Register a pathway builder function."""
        self._pathways[pathway_id] = builder

    def get(self, pathway_id: str) -> Optional[BaseClinicalGraph]:
        """Get a pathway by ID.

        When backend is 'neo4j', checks Neo4j first for stored pathways,
        then falls back to registered builders.
        """
        if _get_backend() == "neo4j":
            neo4j_pathway = self._load_from_neo4j(pathway_id)
            if neo4j_pathway is not None:
                return neo4j_pathway

        builder = self._pathways.get(pathway_id)
        if builder is None:
            return None
        return builder()

    def list_pathways(self) -> list[str]:
        """List all registered pathway IDs (including Neo4j-stored ones)."""
        ids = list(self._pathways.keys())
        if _get_backend() == "neo4j":
            ids.extend(self._list_neo4j_pathways())
        return sorted(set(ids))

    def register_from_neo4j(self) -> int:
        """Discover and register pathways stored in Neo4j.

        Returns:
            Number of pathways discovered.
        """
        neo4j_ids = self._list_neo4j_pathways()
        count = 0
        for pid in neo4j_ids:
            if pid not in self._pathways:
                # Create a closure that captures the pathway_id
                def _make_builder(pathway_id: str):
                    def builder():
                        return self._load_from_neo4j(pathway_id)
                    return builder

                self._pathways[pid] = _make_builder(pid)
                count += 1
        return count

    def _load_from_neo4j(self, pathway_id: str) -> Optional[BaseClinicalGraph]:
        """Try to load a pathway from Neo4j."""
        try:
            from knowledge_graph.neo4j_connection import Neo4jConnection

            # Get pathway name from PathwayMeta node
            conn = Neo4jConnection()
            pathway_name = ""
            with conn.get_session() as session:
                result = session.run(
                    "MATCH (m:PathwayMeta {pathway_id: $pid}) RETURN m.pathway_name AS name",
                    pid=pathway_id,
                )
                record = result.single()
                if record and record["name"]:
                    pathway_name = record["name"]

            from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

            graph = Neo4jPathwayGraph(pathway_id=pathway_id, pathway_name=pathway_name)
            if graph.node_count() > 0:
                return graph.load_to_memory()
            return None
        except Exception as e:
            logger.debug(f"Neo4j pathway lookup failed for '{pathway_id}': {e}")
            return None

    def _list_neo4j_pathways(self) -> list[str]:
        """List pathway IDs stored in Neo4j."""
        try:
            from knowledge_graph.neo4j_connection import Neo4jConnection

            conn = Neo4jConnection()
            with conn.get_session() as session:
                result = session.run(
                    "MATCH (m:PathwayMeta) RETURN m.pathway_id AS pid"
                )
                return [rec["pid"] for rec in result if rec["pid"]]
        except Exception:
            return []

    def _register_defaults(self) -> None:
        """Register the default clinical pathways."""
        from pathways.sepsis_pathway import build_sepsis_pathway
        from pathways.stroke_pathway import build_stroke_pathway
        from pathways.diabetes_pathway import build_diabetes_pathway

        self._pathways["sepsis"] = build_sepsis_pathway
        self._pathways["stroke"] = build_stroke_pathway
        self._pathways["diabetes"] = build_diabetes_pathway
