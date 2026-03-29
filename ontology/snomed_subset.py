"""Synthetic SNOMED CT subset for clinical pathway concepts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from config import get_project_root


class SNOMEDSubset:
    """Manages a synthetic SNOMED CT concept subset with IS-A hierarchy."""

    def __init__(self, data_path: Optional[str] = None):
        self._data_path = data_path or str(
            get_project_root() / "ontology" / "data" / "snomed_subset.json"
        )
        self._concepts: dict[str, dict] = {}
        self._display_to_code: dict[str, str] = {}
        self._children: dict[str, list[str]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load SNOMED concepts from JSON file."""
        path = Path(self._data_path)
        if not path.exists():
            return
        with open(path) as f:
            concepts = json.load(f)

        for concept in concepts:
            code = concept["code"]
            self._concepts[code] = concept
            display_lower = concept["display"].lower()
            self._display_to_code[display_lower] = code
            for parent_code in concept.get("parent_codes", []):
                self._children.setdefault(parent_code, []).append(code)

        self._loaded = True

    def get_concept(self, code: str) -> Optional[dict]:
        """Get a concept by SNOMED code."""
        if not self._loaded:
            self.load()
        return self._concepts.get(code)

    def get_display(self, code: str) -> Optional[str]:
        """Get display name for a SNOMED code."""
        concept = self.get_concept(code)
        return concept["display"] if concept else None

    def find_code(self, display: str) -> Optional[str]:
        """Find SNOMED code by display name (case-insensitive)."""
        if not self._loaded:
            self.load()
        return self._display_to_code.get(display.lower())

    def is_a(self, child_code: str, parent_code: str) -> bool:
        """Check if child_code IS-A parent_code (transitive)."""
        if not self._loaded:
            self.load()
        if child_code == parent_code:
            return True
        concept = self._concepts.get(child_code)
        if concept is None:
            return False
        for p_code in concept.get("parent_codes", []):
            if p_code == parent_code or self.is_a(p_code, parent_code):
                return True
        return False

    def get_ancestors(self, code: str) -> set[str]:
        """Get all ancestor codes (transitive IS-A)."""
        if not self._loaded:
            self.load()
        ancestors = set()
        concept = self._concepts.get(code)
        if concept is None:
            return ancestors
        for parent_code in concept.get("parent_codes", []):
            ancestors.add(parent_code)
            ancestors.update(self.get_ancestors(parent_code))
        return ancestors

    def get_descendants(self, code: str) -> set[str]:
        """Get all descendant codes (transitive IS-A)."""
        if not self._loaded:
            self.load()
        descendants = set()
        for child_code in self._children.get(code, []):
            descendants.add(child_code)
            descendants.update(self.get_descendants(child_code))
        return descendants

    def get_all_codes(self) -> list[str]:
        """Get all SNOMED codes in the subset."""
        if not self._loaded:
            self.load()
        return list(self._concepts.keys())

    def get_concepts_by_tag(self, semantic_tag: str) -> list[dict]:
        """Get all concepts with a given semantic tag."""
        if not self._loaded:
            self.load()
        return [c for c in self._concepts.values() if c.get("semantic_tag") == semantic_tag]

    def search(self, query: str) -> list[dict]:
        """Search concepts by display name (substring match)."""
        if not self._loaded:
            self.load()
        query_lower = query.lower()
        return [c for c in self._concepts.values() if query_lower in c["display"].lower()]
