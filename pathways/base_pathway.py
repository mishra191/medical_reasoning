"""Abstract base class for clinical pathway definitions."""

from __future__ import annotations

from abc import ABC, abstractmethod

from knowledge_graph.pathway_graph import PathwayGraph


class BasePathway(ABC):
    """Abstract base for clinical pathway definitions."""

    @abstractmethod
    def build(self) -> PathwayGraph:
        """Build and return the pathway graph."""

    @property
    @abstractmethod
    def pathway_id(self) -> str:
        """Unique identifier for this pathway."""

    @property
    @abstractmethod
    def pathway_name(self) -> str:
        """Human-readable name for this pathway."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Description of the pathway."""
