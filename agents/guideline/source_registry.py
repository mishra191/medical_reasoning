"""Registry of curated clinical guideline sources."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import get_project_root


@dataclass
class GuidelineSource:
    """A curated clinical guideline source."""

    source_id: str
    name: str
    url: str
    source_type: str  # "pubmed", "who", "cdc", "nice", "custom"
    clinical_domain: str  # "sepsis", "stroke", "diabetes", etc.
    last_fetched: Optional[datetime] = None
    content_hash: Optional[str] = None


@dataclass
class FetchedDocument:
    """A document fetched from a guideline source."""

    source: GuidelineSource
    raw_content: str
    content_type: str  # "html", "text", "pdf"
    fetch_timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class CleanedGuideline:
    """A cleaned and structured guideline document."""

    source: GuidelineSource
    title: str
    clinical_content: str
    sections: list[str] = field(default_factory=list)
    publication_date: Optional[str] = None
    evidence_level: Optional[str] = None  # "A", "B", "C"


class GuidelineSourceRegistry:
    """Manages the curated list of clinical guideline sources."""

    def __init__(self, sources_path: Optional[str] = None):
        self._sources_path = sources_path or str(
            get_project_root() / "airflow" / "data" / "guideline_sources.json"
        )
        self._sources: dict[str, GuidelineSource] = {}
        self._loaded = False

    def load(self) -> None:
        """Load sources from JSON file."""
        path = Path(self._sources_path)
        if not path.exists():
            self._loaded = True
            return

        with open(path) as f:
            data = json.load(f)

        for entry in data.get("sources", []):
            source = GuidelineSource(
                source_id=entry["source_id"],
                name=entry["name"],
                url=entry["url"],
                source_type=entry["source_type"],
                clinical_domain=entry["clinical_domain"],
            )
            self._sources[source.source_id] = source

        self._loaded = True

    def get_sources(self) -> list[GuidelineSource]:
        """Get all registered guideline sources."""
        if not self._loaded:
            self.load()
        return list(self._sources.values())

    def get_sources_by_domain(self, domain: str) -> list[GuidelineSource]:
        """Get sources filtered by clinical domain."""
        if not self._loaded:
            self.load()
        return [s for s in self._sources.values() if s.clinical_domain == domain]

    def get_source(self, source_id: str) -> Optional[GuidelineSource]:
        """Get a specific source by ID."""
        if not self._loaded:
            self.load()
        return self._sources.get(source_id)

    def update_last_fetched(self, source_id: str, timestamp: datetime, content_hash: str) -> None:
        """Update the last fetched timestamp and content hash for a source."""
        if not self._loaded:
            self.load()
        source = self._sources.get(source_id)
        if source:
            source.last_fetched = timestamp
            source.content_hash = content_hash
