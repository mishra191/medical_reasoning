"""Configuration module."""

import os
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent
_SETTINGS_PATH = _ROOT / "config" / "settings.yaml"


def load_settings() -> dict:
    """Load settings from YAML configuration file."""
    with open(_SETTINGS_PATH) as f:
        return yaml.safe_load(f)


def get_project_root() -> Path:
    """Return the project root directory."""
    return _ROOT


SETTINGS = load_settings()
