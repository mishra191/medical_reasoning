"""Expected care pathway graph implementation using NetworkX."""

from __future__ import annotations

from typing import Optional

import networkx as nx

from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
)


class PathwayGraph(BaseClinicalGraph):
    """Directed graph representing an expected clinical care pathway."""

    def __init__(self, pathway_id: str, pathway_name: str):
        self.pathway_id = pathway_id
        self.pathway_name = pathway_name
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

    def get_event(self, event_id: str) -> Optional[ClinicalEvent]:
        return self._events.get(event_id)

    def get_events(self) -> list[ClinicalEvent]:
        return list(self._events.values())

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

    def get_mandatory_events(self) -> list[ClinicalEvent]:
        """Get all events that are mandatory (reachable via mandatory edges or root nodes)."""
        mandatory_ids = set()
        # Root nodes are always mandatory
        for event_id in self._events:
            if self._graph.in_degree(event_id) == 0:
                mandatory_ids.add(event_id)

        # BFS through mandatory edges
        queue = list(mandatory_ids)
        while queue:
            current = queue.pop(0)
            for succ_id in self._graph.successors(current):
                edge = self._edges.get((current, succ_id))
                if edge and edge.is_mandatory and edge.condition is None:
                    if succ_id not in mandatory_ids:
                        mandatory_ids.add(succ_id)
                        queue.append(succ_id)

        return [self._events[eid] for eid in mandatory_ids if eid in self._events]

    def get_conditional_edges(self) -> list[PathwayEdge]:
        """Get all edges with conditions."""
        return [e for e in self._edges.values() if e.condition is not None]

    def topological_sort(self) -> list[ClinicalEvent]:
        try:
            sorted_ids = list(nx.topological_sort(self._graph))
            return [self._events[eid] for eid in sorted_ids if eid in self._events]
        except nx.NetworkXUnfeasible:
            return list(self._events.values())

    def to_dict(self) -> dict:
        return {
            'pathway_id': self.pathway_id,
            'pathway_name': self.pathway_name,
            'events': [e.model_dump(mode='json') for e in self._events.values()],
            'edges': [e.model_dump(mode='json') for e in self._edges.values()],
        }

    def from_dict(self, data: dict) -> None:
        self.pathway_id = data['pathway_id']
        self.pathway_name = data['pathway_name']
        for event_data in data['events']:
            self.add_event(ClinicalEvent(**event_data))
        for edge_data in data['edges']:
            self.add_edge(PathwayEdge(**edge_data))

    def node_count(self) -> int:
        return len(self._events)

    def edge_count(self) -> int:
        return len(self._edges)
