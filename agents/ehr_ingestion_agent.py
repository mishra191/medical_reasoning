"""EHR ingestion agent — converts FHIR bundles / clinical notes into PatientJourneyGraph."""

from __future__ import annotations

from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from knowledge_graph.base_graph import BaseClinicalGraph
from knowledge_graph.graph_factory import create_patient_journey_graph
from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType
from knowledge_graph.patient_journey_graph import PatientJourneyGraph

SYSTEM_PROMPT = """You are a clinical data extraction specialist. Given raw clinical text or
semi-structured EHR data, extract a list of clinical events as JSON.

Output format:
{
  "patient_id": "string",
  "condition": "string",
  "events": [
    {
      "event_id": "string",
      "event_type": "ASSESSMENT|LAB_ORDER|LAB_RESULT|MEDICATION_ORDER|MEDICATION_ADMINISTRATION|PROCEDURE|DIAGNOSIS|VITAL_SIGN|IMAGING|DISCHARGE|TRIAGE|CONSULT|REFERRAL|COUNSELING",
      "snomed_code": "string or null",
      "description": "string",
      "timestamp": "ISO 8601 datetime string",
      "metadata": {}
    }
  ]
}

Rules:
- Extract ALL clinical events mentioned in the text
- Assign accurate timestamps based on context
- Map events to the correct event types
- Include lab values in metadata (e.g., {"value": 4.5, "unit": "mmol/L"})
- Use SNOMED codes from the synthetic subset when possible
"""


class EHRIngestionAgent(BaseAgent):
    """Agent that converts raw clinical data into a PatientJourneyGraph.

    Supports two input modes:
    1. Pre-structured FHIR data (dict with 'events' list) — no LLM needed
    2. Unstructured clinical text (str) — uses LLM for extraction
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        use_pipeline: bool = False,
        confidence_threshold: float = 0.7,
    ):
        super().__init__(role=AgentRole.EHR_INGESTION)
        self.llm = llm_client or LLMClient()
        self.use_pipeline = use_pipeline
        self.confidence_threshold = confidence_threshold

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Ingest clinical data into a PatientJourneyGraph.

        Args:
            input_data: Either a dict (pre-structured) or str (needs LLM parsing).

        Returns:
            AgentResult with PatientJourneyGraph as data.
        """
        self._start_timer()

        try:
            if isinstance(input_data, dict):
                journey = self._from_structured(input_data)
            elif isinstance(input_data, str):
                journey = self._from_text(input_data)
            elif isinstance(input_data, (PatientJourneyGraph, BaseClinicalGraph)):
                # Already a journey graph, pass through
                return self._make_result(success=True, data=input_data)
            elif hasattr(input_data, "get_events") and hasattr(input_data, "add_event"):
                # Duck-type check: if it walks like a journey graph, it is one.
                # Handles Streamlit class-reload edge case where isinstance fails
                # because the class was reloaded by the script runner.
                return self._make_result(success=True, data=input_data)
            else:
                return self._make_result(
                    success=False,
                    error=f"Expected dict, str, or PatientJourneyGraph, got {type(input_data).__name__}",
                )

            return self._make_result(
                success=True,
                data=journey,
                event_count=journey.node_count,
                patient_id=journey.patient_id,
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _from_structured(self, data: dict) -> PatientJourneyGraph:
        """Build journey from pre-structured data (e.g., parsed FHIR)."""
        from datetime import datetime

        patient_id = data.get("patient_id", "unknown")
        pathway_id = data.get("pathway_id") or data.get("condition", "unknown")
        journey = create_patient_journey_graph(patient_id=patient_id, pathway_id=pathway_id)

        for ev in data.get("events", []):
            ts = ev.get("timestamp")
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)

            raw_type = ev["event_type"]
            # Handle both uppercase and lowercase event type strings
            try:
                event_type = ClinicalEventType(raw_type)
            except ValueError:
                event_type = ClinicalEventType(raw_type.lower())

            event = ClinicalEvent(
                event_id=ev["event_id"],
                event_type=event_type,
                snomed_code=ev.get("snomed_code"),
                description=ev["description"],
                timestamp=ts,
                metadata=ev.get("metadata", {}),
            )
            journey.add_event(event)

        journey.build_temporal_edges()
        return journey

    def _from_text(self, text: str) -> PatientJourneyGraph:
        """Extract events from unstructured clinical text.

        When use_pipeline is True, delegates to the multi-agent ingestion pipeline
        (Phase 2). Otherwise falls back to the single-LLM-call approach.
        """
        if self.use_pipeline:
            return self._from_text_pipeline(text)
        return self._from_text_single(text)

    def _from_text_single(self, text: str) -> PatientJourneyGraph:
        """Original single-LLM-call approach for text extraction."""
        if not self.llm.available:
            raise RuntimeError("LLM client not available for text extraction.")

        parsed = self.llm.send_for_json(
            user_message=f"Extract clinical events from this text:\n\n{text}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=4096,
        )
        return self._from_structured(parsed)

    def _from_text_pipeline(self, text: str) -> PatientJourneyGraph:
        """Multi-agent pipeline approach for text extraction (Phase 2)."""
        from agents.ingestion.ingestion_coordinator import IngestionPipelineCoordinator

        coordinator = IngestionPipelineCoordinator(
            llm_client=self.llm,
            confidence_threshold=self.confidence_threshold,
        )
        result = coordinator.run(text=text, patient_id="unknown")

        # Convert IngestionResult to structured dict for _from_structured
        events = []
        for event in result.events:
            snomed_code = None
            if event.entities:
                snomed_code = event.entities[0].snomed_code
            events.append({
                "event_id": event.event_id,
                "event_type": event.event_type.value,
                "snomed_code": snomed_code,
                "description": event.description,
                "timestamp": event.timestamp.isoformat() if event.timestamp else None,
                "metadata": event.metadata,
            })

        return self._from_structured({
            "patient_id": result.patient_id,
            "events": events,
        })
