"""Graph serialization utilities."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


def save_graph(graph: Union[PathwayGraph, PatientJourneyGraph], path: str | Path) -> None:
    """Save a graph to JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w') as f:
        json.dump(graph.to_dict(), f, indent=2, default=str)


def load_pathway_graph(path: str | Path) -> PathwayGraph:
    """Load a pathway graph from JSON file."""
    with open(path) as f:
        data = json.load(f)
    graph = PathwayGraph(
        pathway_id=data.get('pathway_id', ''),
        pathway_name=data.get('pathway_name', ''),
    )
    graph.from_dict(data)
    return graph


def load_patient_journey(path: str | Path) -> PatientJourneyGraph:
    """Load a patient journey graph from JSON file."""
    with open(path) as f:
        data = json.load(f)
    graph = PatientJourneyGraph(
        patient_id=data.get('patient_id', ''),
        pathway_id=data.get('pathway_id'),
    )
    graph.from_dict(data)
    return graph
