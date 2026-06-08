"""Pathway graph rendering using matplotlib and networkx."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import networkx as nx

from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_models import ClinicalEventType, DeviationType


def _get_networkx_graph(graph: BaseClinicalGraph):
    """Extract a NetworkX DiGraph from a graph, loading from Neo4j if needed."""
    # Direct access for NetworkX-backed graphs
    if hasattr(graph, "_graph"):
        return graph._graph
    # Neo4j-backed: load to memory first
    if hasattr(graph, "load_to_memory"):
        in_memory = graph.load_to_memory()
        return in_memory._graph
    raise TypeError(f"Cannot extract NetworkX graph from {type(graph).__name__}")

# Color schemes
EVENT_TYPE_COLORS = {
    ClinicalEventType.ASSESSMENT: "#4CAF50",
    ClinicalEventType.LAB_ORDER: "#2196F3",
    ClinicalEventType.LAB_RESULT: "#03A9F4",
    ClinicalEventType.MEDICATION_ORDER: "#FF9800",
    ClinicalEventType.MEDICATION_ADMINISTRATION: "#FF5722",
    ClinicalEventType.PROCEDURE: "#9C27B0",
    ClinicalEventType.DIAGNOSIS: "#E91E63",
    ClinicalEventType.VITAL_SIGN: "#00BCD4",
    ClinicalEventType.IMAGING: "#607D8B",
    ClinicalEventType.DISCHARGE: "#795548",
    ClinicalEventType.TRIAGE: "#8BC34A",
    ClinicalEventType.CONSULT: "#673AB7",
    ClinicalEventType.REFERRAL: "#3F51B5",
    ClinicalEventType.COUNSELING: "#009688",
}

DEVIATION_COLORS = {
    DeviationType.MISSING_STEP: "#F44336",
    DeviationType.DELAYED_STEP: "#FF9800",
    DeviationType.WRONG_ORDER: "#FF5722",
    DeviationType.EXTRA_STEP: "#9E9E9E",
    DeviationType.CONTRAINDICATED_ACTION: "#D32F2F",
    DeviationType.WRONG_MEDICATION: "#E91E63",
    DeviationType.WRONG_DOSAGE: "#FF7043",
    DeviationType.TEMPORAL_VIOLATION: "#FFC107",
    DeviationType.PREMATURE_DISCHARGE: "#B71C1C",
}


def render_pathway(
    pathway: BaseClinicalGraph,
    output_path: Optional[Path] = None,
    title: Optional[str] = None,
    figsize: tuple[int, int] = (14, 8),
) -> None:
    """Render a pathway graph as a figure.

    Args:
        pathway: PathwayGraph to visualize.
        output_path: If provided, save to file. Otherwise show interactively.
        title: Optional title.
        figsize: Figure size.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib required for visualization. Install with: pip install matplotlib")
        return

    fig, ax = plt.subplots(1, 1, figsize=figsize)

    G = _get_networkx_graph(pathway)
    pos = nx.spring_layout(G, k=2.0, seed=42)

    events = pathway.get_events()
    colors = [EVENT_TYPE_COLORS.get(e.event_type, "#BDBDBD") for e in events]
    labels = {e.event_id: f"{e.description[:20]}" for e in events}

    nx.draw_networkx_nodes(G, pos, node_color=colors, node_size=800, alpha=0.9, ax=ax)
    nx.draw_networkx_labels(G, pos, labels, font_size=7, font_weight="bold", ax=ax)
    nx.draw_networkx_edges(G, pos, edge_color="#666", arrows=True,
                           arrowsize=15, connectionstyle="arc3,rad=0.1", ax=ax)

    # Add edge labels for temporal constraints
    edge_labels = {}
    for edge in pathway.get_edges():
        tc = edge.temporal_constraint
        if tc and tc.max_duration_minutes:
            label = f"≤{tc.max_duration_minutes}m"
            edge_labels[(edge.source_event_id, edge.target_event_id)] = label
    if edge_labels:
        nx.draw_networkx_edge_labels(G, pos, edge_labels, font_size=6, ax=ax)

    name = getattr(pathway, "pathway_name", "Pathway")
    ax.set_title(title or name, fontsize=14, fontweight="bold")
    ax.axis("off")

    plt.tight_layout()
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
    else:
        plt.show()


def render_comparison(
    pathway: BaseClinicalGraph,
    journey: BaseClinicalGraph,
    output_path: Optional[Path] = None,
    figsize: tuple[int, int] = (18, 8),
) -> None:
    """Render pathway and journey side by side for comparison."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib required for visualization.")
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize)

    # Left: Expected pathway
    G1 = _get_networkx_graph(pathway)
    pos1 = nx.spring_layout(G1, k=2.0, seed=42)
    colors1 = [EVENT_TYPE_COLORS.get(e.event_type, "#BDBDBD") for e in pathway.get_events()]
    labels1 = {e.event_id: e.description[:18] for e in pathway.get_events()}

    nx.draw_networkx_nodes(G1, pos1, node_color=colors1, node_size=600, ax=ax1)
    nx.draw_networkx_labels(G1, pos1, labels1, font_size=6, ax=ax1)
    nx.draw_networkx_edges(G1, pos1, edge_color="#666", arrows=True, arrowsize=12, ax=ax1)
    ax1.set_title("Expected Pathway", fontsize=12, fontweight="bold")
    ax1.axis("off")

    # Right: Actual journey
    G2 = _get_networkx_graph(journey)
    pos2 = nx.spring_layout(G2, k=2.0, seed=42)
    colors2 = [EVENT_TYPE_COLORS.get(e.event_type, "#BDBDBD") for e in journey.get_events()]
    labels2 = {e.event_id: e.description[:18] for e in journey.get_events()}

    nx.draw_networkx_nodes(G2, pos2, node_color=colors2, node_size=600, ax=ax2)
    nx.draw_networkx_labels(G2, pos2, labels2, font_size=6, ax=ax2)
    nx.draw_networkx_edges(G2, pos2, edge_color="#666", arrows=True, arrowsize=12, ax=ax2)
    pid = getattr(journey, "patient_id", "Unknown")
    ax2.set_title(f"Actual Journey ({pid})", fontsize=12, fontweight="bold")
    ax2.axis("off")

    plt.tight_layout()
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
    else:
        plt.show()
