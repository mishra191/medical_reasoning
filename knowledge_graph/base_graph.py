"""Abstract graph interface for clinical pathway modeling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from knowledge_graph.graph_models import ClinicalEvent, PathwayEdge, TemporalConstraint


class BaseClinicalGraph(ABC):
    """Abstract interface for clinical pathway graphs. Allows swapping NetworkX for Neo4j etc."""

    @abstractmethod
    def add_event(self, event: ClinicalEvent) -> None:
        """Add a clinical event node to the graph."""

    @abstractmethod
    def add_edge(self, edge: PathwayEdge) -> None:
        """Add a directed edge between events."""

    @abstractmethod
    def get_event(self, event_id: str) -> Optional[ClinicalEvent]:
        """Retrieve an event by ID."""

    @abstractmethod
    def get_events(self) -> list[ClinicalEvent]:
        """Get all events in the graph."""

    @abstractmethod
    def get_edges(self) -> list[PathwayEdge]:
        """Get all edges in the graph."""

    @abstractmethod
    def get_successors(self, event_id: str) -> list[ClinicalEvent]:
        """Get events that follow the given event."""

    @abstractmethod
    def get_predecessors(self, event_id: str) -> list[ClinicalEvent]:
        """Get events that precede the given event."""

    @abstractmethod
    def get_edge(self, source_id: str, target_id: str) -> Optional[PathwayEdge]:
        """Get edge between two events."""

    @abstractmethod
    def get_temporal_constraints(self) -> list[TemporalConstraint]:
        """Get all temporal constraints from edges."""

    @abstractmethod
    def topological_sort(self) -> list[ClinicalEvent]:
        """Return events in topological order."""

    @abstractmethod
    def to_dict(self) -> dict:
        """Serialize graph to dictionary."""

    @abstractmethod
    def from_dict(self, data: dict) -> None:
        """Deserialize graph from dictionary."""

    @abstractmethod
    def node_count(self) -> int:
        """Number of event nodes."""

    @abstractmethod
    def edge_count(self) -> int:
        """Number of edges."""
