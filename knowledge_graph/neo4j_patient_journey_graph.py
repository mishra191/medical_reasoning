"""Neo4j-backed patient journey graph with journey-specific methods."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    PathwayEdge,
)
from knowledge_graph.neo4j_graph import Neo4jClinicalGraph, _props_to_event


class Neo4jPatientJourneyGraph(Neo4jClinicalGraph):
    """Neo4j-backed directed graph representing a patient's actual clinical journey."""

    def __init__(self, patient_id: str, pathway_id: Optional[str] = None) -> None:
        super().__init__(graph_id=patient_id)
        self.patient_id = patient_id
        self.pathway_id = pathway_id
        self._ensure_meta()

    def _ensure_meta(self) -> None:
        """Create or update the journey metadata node."""
        with self._conn.get_session() as session:
            session.run(
                """
                MERGE (m:PatientJourneyMeta {graph_id: $gid})
                SET m.patient_id = $pid, m.pathway_id = $pwid
                """,
                gid=self.graph_id,
                pid=self.patient_id,
                pwid=self.pathway_id,
            )

    def get_events_sorted_by_time(self) -> list[ClinicalEvent]:
        """Get events sorted by timestamp (nulls last)."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid})
                WHERE n.timestamp IS NOT NULL
                RETURN n
                ORDER BY n.timestamp ASC
                """,
                gid=self.graph_id,
            )
            timed = [_props_to_event(dict(rec["n"])) for rec in result]

            untimed_result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid})
                WHERE n.timestamp IS NULL
                RETURN n
                """,
                gid=self.graph_id,
            )
            untimed = [_props_to_event(dict(rec["n"])) for rec in untimed_result]

        return timed + untimed

    def get_events_by_type(self, event_type: ClinicalEventType) -> list[ClinicalEvent]:
        """Get all events of a given type."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid, event_type: $etype})
                RETURN n
                """,
                gid=self.graph_id,
                etype=event_type.value,
            )
            return [_props_to_event(dict(rec["n"])) for rec in result]

    def get_events_in_window(self, start: datetime, end: datetime) -> list[ClinicalEvent]:
        """Get events within a time window."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:ClinicalEvent {graph_id: $gid})
                WHERE n.timestamp IS NOT NULL
                  AND n.timestamp >= $start AND n.timestamp <= $end
                RETURN n
                ORDER BY n.timestamp ASC
                """,
                gid=self.graph_id,
                start=start.isoformat(),
                end=end.isoformat(),
            )
            return [_props_to_event(dict(rec["n"])) for rec in result]

    def build_temporal_edges(self) -> None:
        """Automatically build BEFORE edges between events based on timestamps."""
        sorted_events = self.get_events_sorted_by_time()
        existing_edges = {
            (e.source_event_id, e.target_event_id) for e in self.get_edges()
        }
        for i in range(len(sorted_events) - 1):
            src = sorted_events[i]
            tgt = sorted_events[i + 1]
            if (src.event_id, tgt.event_id) not in existing_edges:
                edge = PathwayEdge(
                    source_event_id=src.event_id,
                    target_event_id=tgt.event_id,
                )
                self.add_edge(edge)
                existing_edges.add((src.event_id, tgt.event_id))

    def topological_sort(self) -> list[ClinicalEvent]:
        """Topological sort with fallback to time-sorted on cycles."""
        from graphlib import TopologicalSorter, CycleError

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
            return self.get_events_sorted_by_time()

    def to_dict(self) -> dict:
        base = super().to_dict()
        base["patient_id"] = self.patient_id
        base["pathway_id"] = self.pathway_id
        return base

    def from_dict(self, data: dict) -> None:
        self.patient_id = data.get("patient_id", self.patient_id)
        self.pathway_id = data.get("pathway_id")
        self._ensure_meta()
        super().from_dict(data)

    def load_to_memory(self, graph_type: str = "journey"):
        """Load into an in-memory PatientJourneyGraph."""
        data = self.to_dict()
        from knowledge_graph.patient_journey_graph import PatientJourneyGraph

        graph = PatientJourneyGraph(
            patient_id=self.patient_id,
            pathway_id=self.pathway_id,
        )
        for event_data in data["events"]:
            graph.add_event(ClinicalEvent(**event_data))
        for edge_data in data["edges"]:
            graph.add_edge(PathwayEdge(**edge_data))
        return graph
