"""Neo4j-backed implementation of BaseClinicalGraph."""

from __future__ import annotations

import json
from datetime import datetime
from graphlib import TopologicalSorter, CycleError
from typing import Any, Optional

from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.neo4j_connection import Neo4jConnection


def _event_to_props(event: ClinicalEvent) -> dict:
    """Convert a ClinicalEvent to a dict of Neo4j node properties."""
    ts = event.timestamp.isoformat() if event.timestamp else None
    return {
        "event_id": event.event_id,
        "event_type": event.event_type.value,
        "snomed_code": event.snomed_code,
        "icd10_code": event.icd10_code,
        "description": event.description,
        "timestamp": ts,
        "duration_minutes": event.duration_minutes,
        "metadata_json": json.dumps(event.metadata),
    }


def _props_to_event(props: dict) -> ClinicalEvent:
    """Convert Neo4j node properties back to a ClinicalEvent."""
    ts = None
    if props.get("timestamp"):
        ts = datetime.fromisoformat(props["timestamp"])
    metadata = {}
    if props.get("metadata_json"):
        metadata = json.loads(props["metadata_json"])
    return ClinicalEvent(
        event_id=props["event_id"],
        event_type=ClinicalEventType(props["event_type"]),
        snomed_code=props.get("snomed_code"),
        icd10_code=props.get("icd10_code"),
        description=props["description"],
        timestamp=ts,
        duration_minutes=props.get("duration_minutes"),
        metadata=metadata,
    )


def _edge_to_props(edge: PathwayEdge) -> dict:
    """Convert a PathwayEdge to relationship properties."""
    tc_json = None
    if edge.temporal_constraint is not None:
        tc_json = edge.temporal_constraint.model_dump_json()
    cond_json = None
    if edge.condition is not None:
        cond_json = edge.condition.model_dump_json()
    return {
        "temporal_constraint_json": tc_json,
        "condition_json": cond_json,
        "is_mandatory": edge.is_mandatory,
    }


def _props_to_edge(source_id: str, target_id: str, props: dict) -> PathwayEdge:
    """Convert relationship properties back to a PathwayEdge."""
    tc = None
    if props.get("temporal_constraint_json"):
        tc = TemporalConstraint(**json.loads(props["temporal_constraint_json"]))
    cond = None
    if props.get("condition_json"):
        cond = ConditionalBranch(**json.loads(props["condition_json"]))
    return PathwayEdge(
        source_event_id=source_id,
        target_event_id=target_id,
        temporal_constraint=tc,
        condition=cond,
        is_mandatory=props.get("is_mandatory", True),
    )


class Neo4jClinicalGraph(BaseClinicalGraph):
    """Neo4j-backed clinical graph implementation.

    Every node and edge is scoped by a `graph_id` to avoid cross-contamination
    between different pathway/journey instances stored in the same database.
    """

    def __init__(self, graph_id: str) -> None:
        self.graph_id = graph_id
        self._conn = Neo4jConnection()

    def add_event(self, event: ClinicalEvent) -> None:
        props = _event_to_props(event)
        props["graph_id"] = self.graph_id
        with self._conn.get_session() as session:
            session.run(
                """
                MERGE (n:ClinicalEvent {graph_id: $graph_id, event_id: $event_id})
                SET n.event_type = $event_type,
                    n.snomed_code = $snomed_code,
                    n.icd10_code = $icd10_code,
                    n.description = $description,
                    n.timestamp = $timestamp,
                    n.duration_minutes = $duration_minutes,
                    n.metadata_json = $metadata_json
                """,
                **props,
            )

    def add_edge(self, edge: PathwayEdge) -> None:
        rel_props = _edge_to_props(edge)
        with self._conn.get_session() as session:
            session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid, event_id: $src})
                MATCH (b:ClinicalEvent {graph_id: $gid, event_id: $tgt})
                MERGE (a)-[r:PATHWAY_EDGE]->(b)
                SET r.temporal_constraint_json = $tc_json,
                    r.condition_json = $cond_json,
                    r.is_mandatory = $is_mandatory
                """,
                gid=self.graph_id,
                src=edge.source_event_id,
                tgt=edge.target_event_id,
                tc_json=rel_props["temporal_constraint_json"],
                cond_json=rel_props["condition_json"],
                is_mandatory=rel_props["is_mandatory"],
            )

    def get_event(self, event_id: str) -> Optional[ClinicalEvent]:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid, event_id: $eid})
                RETURN n
                """,
                gid=self.graph_id,
                eid=event_id,
            )
            record = result.single()
            if record is None:
                return None
            return _props_to_event(dict(record["n"]))

    def get_events(self) -> list[ClinicalEvent]:
        with self._conn.get_session() as session:
            result = session.run(
                "MATCH (n:ClinicalEvent {graph_id: $gid}) RETURN n",
                gid=self.graph_id,
            )
            return [_props_to_event(dict(rec["n"])) for rec in result]

    def get_edges(self) -> list[PathwayEdge]:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid})-[r:PATHWAY_EDGE]->(b:ClinicalEvent {graph_id: $gid})
                RETURN a.event_id AS src, b.event_id AS tgt, r
                """,
                gid=self.graph_id,
            )
            return [
                _props_to_edge(rec["src"], rec["tgt"], dict(rec["r"]))
                for rec in result
            ]

    def get_successors(self, event_id: str) -> list[ClinicalEvent]:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid, event_id: $eid})-[:PATHWAY_EDGE]->(b:ClinicalEvent)
                RETURN b
                """,
                gid=self.graph_id,
                eid=event_id,
            )
            return [_props_to_event(dict(rec["b"])) for rec in result]

    def get_predecessors(self, event_id: str) -> list[ClinicalEvent]:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (b:ClinicalEvent)-[:PATHWAY_EDGE]->(a:ClinicalEvent {graph_id: $gid, event_id: $eid})
                RETURN b
                """,
                gid=self.graph_id,
                eid=event_id,
            )
            return [_props_to_event(dict(rec["b"])) for rec in result]

    def get_edge(self, source_id: str, target_id: str) -> Optional[PathwayEdge]:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid, event_id: $src})
                      -[r:PATHWAY_EDGE]->
                      (b:ClinicalEvent {graph_id: $gid, event_id: $tgt})
                RETURN r
                """,
                gid=self.graph_id,
                src=source_id,
                tgt=target_id,
            )
            record = result.single()
            if record is None:
                return None
            return _props_to_edge(source_id, target_id, dict(record["r"]))

    def get_temporal_constraints(self) -> list[TemporalConstraint]:
        edges = self.get_edges()
        return [e.temporal_constraint for e in edges if e.temporal_constraint is not None]

    def topological_sort(self) -> list[ClinicalEvent]:
        """Topological sort using Python stdlib graphlib (avoids NetworkX dependency)."""
        events = self.get_events()
        edges = self.get_edges()

        event_map = {e.event_id: e for e in events}
        sorter = TopologicalSorter()
        for eid in event_map:
            sorter.add(eid)
        for edge in edges:
            sorter.add(edge.target_event_id, edge.source_event_id)

        try:
            sorter.prepare()
            sorted_ids = []
            while sorter.is_active():
                ready = sorter.get_ready()
                sorted_ids.extend(ready)
                for node in ready:
                    sorter.done(node)
            return [event_map[eid] for eid in sorted_ids if eid in event_map]
        except CycleError:
            return list(event_map.values())

    def to_dict(self) -> dict:
        events = self.get_events()
        edges = self.get_edges()
        return {
            "graph_id": self.graph_id,
            "events": [e.model_dump(mode="json") for e in events],
            "edges": [e.model_dump(mode="json") for e in edges],
        }

    def from_dict(self, data: dict) -> None:
        self.graph_id = data.get("graph_id", self.graph_id)
        for event_data in data["events"]:
            self.add_event(ClinicalEvent(**event_data))
        for edge_data in data["edges"]:
            self.add_edge(PathwayEdge(**edge_data))

    def node_count(self) -> int:
        with self._conn.get_session() as session:
            result = session.run(
                "MATCH (n:ClinicalEvent {graph_id: $gid}) RETURN count(n) AS cnt",
                gid=self.graph_id,
            )
            return result.single()["cnt"]

    def edge_count(self) -> int:
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (a:ClinicalEvent {graph_id: $gid})-[r:PATHWAY_EDGE]->(b:ClinicalEvent {graph_id: $gid})
                RETURN count(r) AS cnt
                """,
                gid=self.graph_id,
            )
            return result.single()["cnt"]

    # --- Hybrid bridge methods ---

    def load_to_memory(self, graph_type: str = "pathway") -> BaseClinicalGraph:
        """Load the Neo4j graph into an in-memory NetworkX-backed graph.

        Args:
            graph_type: Either "pathway" or "journey".

        Returns:
            A PathwayGraph or PatientJourneyGraph populated from Neo4j.
        """
        data = self.to_dict()
        if graph_type == "pathway":
            from knowledge_graph.pathway_graph import PathwayGraph

            graph = PathwayGraph(
                pathway_id=data.get("pathway_id", self.graph_id),
                pathway_name=data.get("pathway_name", ""),
            )
        else:
            from knowledge_graph.patient_journey_graph import PatientJourneyGraph

            graph = PatientJourneyGraph(
                patient_id=data.get("patient_id", self.graph_id),
                pathway_id=data.get("pathway_id"),
            )
        for event_data in data["events"]:
            graph.add_event(ClinicalEvent(**event_data))
        for edge_data in data["edges"]:
            graph.add_edge(PathwayEdge(**edge_data))
        return graph

    def save_from_memory(self, graph: BaseClinicalGraph) -> None:
        """Persist an in-memory graph to Neo4j.

        Clears existing data for this graph_id, then writes all events and edges.
        """
        self.clear()
        for event in graph.get_events():
            self.add_event(event)
        for edge in graph.get_edges():
            self.add_edge(edge)

    def clear(self) -> None:
        """Remove all nodes and edges for this graph_id."""
        with self._conn.get_session() as session:
            session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid})
                DETACH DELETE n
                """,
                gid=self.graph_id,
            )
