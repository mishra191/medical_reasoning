"""Patient journey graph representing the actual care events for a patient."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import networkx as nx

from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_models import ClinicalEvent, PathwayEdge, TemporalConstraint


class PatientJourneyGraph(BaseClinicalGraph):
    """Directed graph representing a patient's actual clinical journey."""

    def __init__(self, patient_id: str, pathway_id: Optional[str] = None):
        self.patient_id = patient_id
        self.pathway_id = pathway_id
        self._graph = nx.DiGraph()
        self._events: dict[str, ClinicalEvent] = {}
        self._edges: dict[tuple[str, str], PathwayEdge] = {}

    def add_event(self, event: ClinicalEvent) -> None:
        self._events[event.event_id] = event
        self._graph.add_node(event.event_id, event=event)

    def add_edge(self, edge: PathwayEdge) -> None:
        self._edges[(edge.source_event_id, edge.target_event_id)] = edge
        self._graph.add_edge(
            edge.source_event_id,
            edge.target_event_id,
            edge=edge,
        )

    def get_event(self, event_id: str) -> Optional[ClinicalEvent]:
        return self._events.get(event_id)

    def get_events(self) -> list[ClinicalEvent]:
        return list(self._events.values())

    def get_events_sorted_by_time(self) -> list[ClinicalEvent]:
        """Get events sorted by timestamp."""
        timed = [e for e in self._events.values() if e.timestamp is not None]
        untimed = [e for e in self._events.values() if e.timestamp is None]
        return sorted(timed, key=lambda e: e.timestamp) + untimed

    def get_events_by_type(self, event_type) -> list[ClinicalEvent]:
        """Get all events of a given type."""
        return [e for e in self._events.values() if e.event_type == event_type]

    def get_events_in_window(self, start: datetime, end: datetime) -> list[ClinicalEvent]:
        """Get events within a time window."""
        return [
            e for e in self._events.values()
            if e.timestamp is not None and start <= e.timestamp <= end
        ]

    def get_edges(self) -> list[PathwayEdge]:
        return list(self._edges.values())

    def get_successors(self, event_id: str) -> list[ClinicalEvent]:
        if event_id not in self._graph:
            return []
        return [self._events[nid] for nid in self._graph.successors(event_id) if nid in self._events]

    def get_predecessors(self, event_id: str) -> list[ClinicalEvent]:
        if event_id not in self._graph:
            return []
        return [self._events[nid] for nid in self._graph.predecessors(event_id) if nid in self._events]

    def get_edge(self, source_id: str, target_id: str) -> Optional[PathwayEdge]:
        return self._edges.get((source_id, target_id))

    def get_temporal_constraints(self) -> list[TemporalConstraint]:
        constraints = []
        for edge in self._edges.values():
            if edge.temporal_constraint is not None:
                constraints.append(edge.temporal_constraint)
        return constraints

    def build_temporal_edges(self) -> None:
        """Automatically build BEFORE edges between events based on timestamps."""
        sorted_events = self.get_events_sorted_by_time()
        for i in range(len(sorted_events) - 1):
            src = sorted_events[i]
            tgt = sorted_events[i + 1]
            if (src.event_id, tgt.event_id) not in self._edges:
                edge = PathwayEdge(
                    source_event_id=src.event_id,
                    target_event_id=tgt.event_id,
                )
                self.add_edge(edge)

    def topological_sort(self) -> list[ClinicalEvent]:
        try:
            sorted_ids = list(nx.topological_sort(self._graph))
            return [self._events[eid] for eid in sorted_ids if eid in self._events]
        except nx.NetworkXUnfeasible:
            return self.get_events_sorted_by_time()

    def to_dict(self) -> dict:
        return {
            'patient_id': self.patient_id,
            'pathway_id': self.pathway_id,
            'events': [e.model_dump(mode='json') for e in self._events.values()],
            'edges': [e.model_dump(mode='json') for e in self._edges.values()],
        }

    def from_dict(self, data: dict) -> None:
        self.patient_id = data['patient_id']
        self.pathway_id = data.get('pathway_id')
        for event_data in data['events']:
            self.add_event(ClinicalEvent(**event_data))
        for edge_data in data['edges']:
            self.add_edge(PathwayEdge(**edge_data))

    def node_count(self) -> int:
        return len(self._events)

    def edge_count(self) -> int:
        return len(self._edges)
