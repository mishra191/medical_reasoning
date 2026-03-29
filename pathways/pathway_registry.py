"""Registry for looking up clinical pathway definitions."""

from __future__ import annotations

from typing import Optional

from knowledge_graph.pathway_graph import PathwayGraph


class PathwayRegistry:
    """Registry for clinical pathway definitions."""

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

    def get(self, pathway_id: str) -> Optional[PathwayGraph]:
        """Get a pathway by ID."""
        builder = self._pathways.get(pathway_id)
        if builder is None:
            return None
        return builder()

    def list_pathways(self) -> list[str]:
        """List all registered pathway IDs."""
        return list(self._pathways.keys())

    def _register_defaults(self) -> None:
        """Register the default clinical pathways."""
        from pathways.sepsis_pathway import build_sepsis_pathway
        from pathways.stroke_pathway import build_stroke_pathway
        from pathways.diabetes_pathway import build_diabetes_pathway

        self._pathways["sepsis"] = build_sepsis_pathway
        self._pathways["stroke"] = build_stroke_pathway
        self._pathways["diabetes"] = build_diabetes_pathway
