"""Tests for the guideline source registry."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from agents.guideline.source_registry import GuidelineSourceRegistry


class TestGuidelineSourceRegistry:
    def test_load_sources(self):
        registry = GuidelineSourceRegistry()
        sources = registry.get_sources()
        assert len(sources) > 0

    def test_sources_have_required_fields(self):
        registry = GuidelineSourceRegistry()
        for source in registry.get_sources():
            assert source.source_id
            assert source.name
            assert source.url
            assert source.source_type
            assert source.clinical_domain

    def test_filter_by_domain(self):
        registry = GuidelineSourceRegistry()
        sepsis = registry.get_sources_by_domain("sepsis")
        assert len(sepsis) > 0
        assert all(s.clinical_domain == "sepsis" for s in sepsis)

    def test_get_source_by_id(self):
        registry = GuidelineSourceRegistry()
        source = registry.get_source("cdc_sepsis_2024")
        assert source is not None
        assert source.clinical_domain == "sepsis"

    def test_nonexistent_source(self):
        registry = GuidelineSourceRegistry()
        assert registry.get_source("nonexistent") is None

    def test_missing_file(self):
        registry = GuidelineSourceRegistry(sources_path="/nonexistent/path.json")
        sources = registry.get_sources()
        assert sources == []
