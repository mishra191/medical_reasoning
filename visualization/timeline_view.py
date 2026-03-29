"""Patient event timeline visualization."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from knowledge_graph.graph_models import ClinicalEventType, Deviation, DeviationReport, DeviationType
from knowledge_graph.patient_journey_graph import PatientJourneyGraph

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


def render_timeline(
    journey: PatientJourneyGraph,
    deviations: Optional[list[Deviation]] = None,
    output_path: Optional[Path] = None,
    title: Optional[str] = None,
    figsize: tuple[int, int] = (16, 6),
) -> None:
    """Render a patient journey as a timeline with optional deviation markers.

    Args:
        journey: PatientJourneyGraph to visualize.
        deviations: Optional list of deviations to highlight.
        output_path: If provided, save to file.
        title: Optional title.
        figsize: Figure size.
    """
    try:
        import matplotlib.pyplot as plt
        import matplotlib.dates as mdates
    except ImportError:
        print("matplotlib required for visualization.")
        return

    events = journey.get_events_sorted_by_time()
    if not events:
        print("No events to display.")
        return

    fig, ax = plt.subplots(1, 1, figsize=figsize)

    timestamps = []
    labels = []
    colors = []
    deviation_events = set()

    if deviations:
        for dev in deviations:
            if dev.actual_event:
                deviation_events.add(dev.actual_event.event_id)

    for i, event in enumerate(events):
        if event.timestamp is None:
            continue
        timestamps.append(event.timestamp)
        labels.append(f"{event.description[:25]}")
        if event.event_id in deviation_events:
            colors.append("#F44336")  # Red for deviations
        else:
            colors.append(EVENT_TYPE_COLORS.get(event.event_type, "#BDBDBD"))

    if not timestamps:
        print("No timestamped events to display.")
        return

    # Plot events as scatter points on timeline
    y_positions = list(range(len(timestamps)))
    ax.scatter(timestamps, y_positions, c=colors, s=150, zorder=5, edgecolors="black", linewidths=0.5)

    # Add labels
    for i, (ts, label) in enumerate(zip(timestamps, labels)):
        ax.annotate(label, (ts, i), textcoords="offset points",
                    xytext=(10, 0), fontsize=7, va="center")

    # Connect with lines
    ax.plot(timestamps, y_positions, color="#CCCCCC", linewidth=1, zorder=1)

    # Format x-axis
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.xaxis.set_major_locator(mdates.MinuteLocator(interval=15))
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha="right")

    ax.set_yticks([])
    ax.set_xlabel("Time")
    ax.set_title(
        title or f"Patient Timeline: {journey.patient_id}",
        fontsize=13, fontweight="bold",
    )
    ax.grid(axis="x", alpha=0.3)

    # Add deviation markers if present
    if deviations:
        missing = [d for d in deviations if d.deviation_type == DeviationType.MISSING_STEP]
        if missing:
            note = f"{len(missing)} missing step(s)"
            ax.annotate(note, xy=(0.99, 0.01), xycoords="axes fraction",
                        ha="right", va="bottom", fontsize=8,
                        bbox=dict(boxstyle="round,pad=0.3", facecolor="#FFCDD2"))

    plt.tight_layout()
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
    else:
        plt.show()
