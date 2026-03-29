"""Scenario loader — reads YAML scenario files for evaluation."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import yaml

from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType, DeviationType
from knowledge_graph.patient_journey_graph import PatientJourneyGraph


@dataclass
class ExpectedDeviation:
    """An expected deviation for evaluation comparison."""

    deviation_type: DeviationType
    severity_min: float = 0.0
    severity_max: float = 1.0
    description: str = ""


@dataclass
class EvaluationScenario:
    """A single evaluation scenario loaded from YAML."""

    scenario_id: str
    scenario_name: str
    pathway: str
    patient_id: str
    patient_conditions: list[str]
    events: list[ClinicalEvent]
    expected_deviations: list[ExpectedDeviation]
    expected_compliance_score_min: float
    expected_compliance_score_max: float
    metadata: dict = field(default_factory=dict)

    def build_journey(self) -> PatientJourneyGraph:
        """Build a PatientJourneyGraph from scenario events."""
        journey = PatientJourneyGraph(
            patient_id=self.patient_id,
            pathway_id=self.pathway,
        )
        for event in self.events:
            journey.add_event(event)
        journey.build_temporal_edges()
        return journey

    @property
    def is_compliant_scenario(self) -> bool:
        return len(self.expected_deviations) == 0


def load_scenario(path: Path) -> EvaluationScenario:
    """Load a single scenario from a YAML file."""
    with open(path) as f:
        data = yaml.safe_load(f)

    # Map YAML event types to ClinicalEventType enum values
    _EVENT_TYPE_MAP = {
        "assessment": "assessment",
        "lab_procedure": "lab_order",
        "lab_order": "lab_order",
        "lab_result": "lab_result",
        "therapeutic": "procedure",
        "procedure": "procedure",
        "medication": "medication_administration",
        "medication_order": "medication_order",
        "medication_administration": "medication_administration",
        "imaging": "imaging",
        "condition": "diagnosis",
        "diagnosis": "diagnosis",
        "vital_sign": "vital_sign",
        "triage": "triage",
        "discharge": "discharge",
        "consult": "consult",
        "referral": "referral",
        "counseling": "counseling",
    }

    events = []
    for ev in data.get("events", []):
        ts = ev.get("timestamp")
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)

        raw_type = ev["event_type"]
        mapped_type = _EVENT_TYPE_MAP.get(raw_type, raw_type)
        try:
            event_type = ClinicalEventType(mapped_type)
        except ValueError:
            event_type = ClinicalEventType(raw_type.lower())

        events.append(ClinicalEvent(
            event_id=ev["event_id"],
            event_type=event_type,
            snomed_code=ev.get("snomed_code"),
            description=ev.get("description", ""),
            timestamp=ts,
            metadata=ev.get("metadata", {}),
        ))

    expected_devs = []
    for ed in data.get("expected_deviations", []):
        raw_dev_type = ed["deviation_type"]
        try:
            dev_type = DeviationType(raw_dev_type)
        except ValueError:
            dev_type = DeviationType(raw_dev_type.lower())
        expected_devs.append(ExpectedDeviation(
            deviation_type=dev_type,
            severity_min=ed.get("severity_min", 0.0),
            severity_max=ed.get("severity_max", 1.0),
            description=ed.get("description", ""),
        ))

    return EvaluationScenario(
        scenario_id=data["scenario_id"],
        scenario_name=data["scenario_name"],
        pathway=data["pathway"],
        patient_id=data["patient_id"],
        patient_conditions=data.get("patient_conditions", []),
        events=events,
        expected_deviations=expected_devs,
        expected_compliance_score_min=data.get("expected_compliance_score_min", 0.0),
        expected_compliance_score_max=data.get("expected_compliance_score_max", 1.0),
    )


def load_all_scenarios(
    directory: Optional[Path] = None,
    pathway_filter: Optional[str] = None,
) -> list[EvaluationScenario]:
    """Load all scenario YAML files from the evaluation data directory.

    Args:
        directory: Path to scenarios directory. Defaults to evaluation/data/scenarios.
        pathway_filter: If set, only load scenarios for this pathway (e.g., "sepsis").

    Returns:
        List of loaded EvaluationScenario objects.
    """
    if directory is None:
        directory = Path(__file__).parent / "data" / "scenarios"

    scenarios = []
    for yaml_file in sorted(directory.glob("*.yaml")):
        try:
            scenario = load_scenario(yaml_file)
            if pathway_filter is None or scenario.pathway == pathway_filter:
                scenarios.append(scenario)
        except Exception as e:
            print(f"Warning: Failed to load {yaml_file.name}: {e}", file=sys.stderr)

    return scenarios
