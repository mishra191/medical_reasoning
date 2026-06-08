"""Neo4j-backed pathway graph with pathway-specific convenience methods."""

from __future__ import annotations

from typing import Optional

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
)
from knowledge_graph.neo4j_graph import Neo4jClinicalGraph, _props_to_edge, _props_to_event


class Neo4jPathwayGraph(Neo4jClinicalGraph):
    """Neo4j-backed directed graph representing an expected clinical care pathway."""

    def __init__(self, pathway_id: str, pathway_name: str) -> None:
        super().__init__(graph_id=pathway_id)
        self.pathway_id = pathway_id
        self.pathway_name = pathway_name
        self._ensure_meta()

    def _ensure_meta(self) -> None:
        """Create or update the pathway metadata node."""
        with self._conn.get_session() as session:
            session.run(
                """
                MERGE (m:PathwayMeta {graph_id: $gid})
                SET m.pathway_id = $pid, m.pathway_name = $pname
                """,
                gid=self.graph_id,
                pid=self.pathway_id,
                pname=self.pathway_name,
            )

    def add_temporal_edge(
        self,
        source_id: str,
        target_id: str,
        constraint: TemporalConstraint,
        condition: Optional[ConditionalBranch] = None,
        is_mandatory: bool = True,
    ) -> None:
        """Convenience method to add an edge with a temporal constraint."""
        edge = PathwayEdge(
            source_event_id=source_id,
            target_event_id=target_id,
            temporal_constraint=constraint,
            condition=condition,
            is_mandatory=is_mandatory,
        )
        self.add_edge(edge)

    def get_mandatory_events(self) -> list[ClinicalEvent]:
        """Get all events reachable via mandatory unconditional edges from root nodes."""
        with self._conn.get_session() as session:
            # Find root nodes (no incoming PATHWAY_EDGE within this graph)
            root_result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid})
                WHERE NOT EXISTS {
                    MATCH (m:ClinicalEvent {graph_id: $gid})-[:PATHWAY_EDGE]->(n)
                }
                RETURN n
                """,
                gid=self.graph_id,
            )
            roots = [_props_to_event(dict(rec["n"])) for rec in root_result]

        mandatory_ids: set[str] = {r.event_id for r in roots}
        events_map: dict[str, ClinicalEvent] = {r.event_id: r for r in roots}

        # BFS through mandatory unconditional edges
        queue = list(mandatory_ids)
        while queue:
            current = queue.pop(0)
            successors = self.get_successors(current)
            for succ in successors:
                edge = self.get_edge(current, succ.event_id)
                if edge and edge.is_mandatory and edge.condition is None:
                    if succ.event_id not in mandatory_ids:
                        mandatory_ids.add(succ.event_id)
                        events_map[succ.event_id] = succ
                        queue.append(succ.event_id)

        return list(events_map.values())

    def get_conditional_edges(self) -> list[PathwayEdge]:
        """Get all edges with conditions."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid})-[r:PATHWAY_EDGE]->(b:ClinicalEvent {graph_id: $gid})
                WHERE r.condition_json IS NOT NULL
                RETURN a.event_id AS src, b.event_id AS tgt, r
                """,
                gid=self.graph_id,
            )
            return [
                _props_to_edge(rec["src"], rec["tgt"], dict(rec["r"]))
                for rec in result
            ]

    def to_dict(self) -> dict:
        base = super().to_dict()
        base["pathway_id"] = self.pathway_id
        base["pathway_name"] = self.pathway_name
        return base

    def from_dict(self, data: dict) -> None:
        self.pathway_id = data.get("pathway_id", self.pathway_id)
        self.pathway_name = data.get("pathway_name", self.pathway_name)
        self._ensure_meta()
        super().from_dict(data)

    def load_to_memory(self, graph_type: str = "pathway"):
        """Load into an in-memory PathwayGraph."""
        data = self.to_dict()
        from knowledge_graph.pathway_graph import PathwayGraph

        graph = PathwayGraph(
            pathway_id=self.pathway_id,
            pathway_name=self.pathway_name,
        )
        for event_data in data["events"]:
            graph.add_event(ClinicalEvent(**event_data))
        for edge_data in data["edges"]:
            graph.add_edge(PathwayEdge(**edge_data))
        return graph
