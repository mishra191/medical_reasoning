"""Pathway parser agent — uses LLM to convert guideline text into a PathwayGraph."""

from __future__ import annotations

import json
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.graph_factory import create_pathway_graph
from knowledge_graph.pathway_graph import PathwayGraph

SYSTEM_PROMPT = """You are a clinical pathway extraction specialist. Given clinical guideline text,
extract a structured care pathway as JSON.

Output format:
{
  "pathway_id": "string",
  "pathway_name": "string",
  "events": [
    {
      "event_id": "string",
      "event_type": "ASSESSMENT|LAB_ORDER|LAB_RESULT|MEDICATION_ORDER|MEDICATION_ADMINISTRATION|PROCEDURE|DIAGNOSIS|VITAL_SIGN|IMAGING|DISCHARGE|TRIAGE|CONSULT|REFERRAL|COUNSELING",
      "snomed_code": "string or null",
      "description": "string"
    }
  ],
  "edges": [
    {
      "source_id": "string",
      "target_id": "string",
      "relation": "BEFORE|MEETS|DURING|EQUALS",
      "max_duration_minutes": "number or null",
      "is_mandatory": true,
      "condition": "string or null"
    }
  ]
}

Rules:
- Each clinical step becomes an event node
- Temporal ordering becomes edges with Allen relations
- Time constraints (e.g., "within 60 minutes") become max_duration_minutes on BEFORE edges
- Conditional branches get a condition string (e.g., "lactate >= 4.0")
- Use SNOMED codes from the synthetic subset when possible (100xxx-801xxx range)
- Maintain clinical accuracy in temporal constraints
"""


class PathwayParserAgent(BaseAgent):
    """Agent that uses LLM to parse clinical guideline text into a PathwayGraph.

    This is one of only two agents that requires LLM access.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.PATHWAY_PARSER)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Parse guideline text into a PathwayGraph.

        Args:
            input_data: str containing clinical guideline text.

        Returns:
            AgentResult with PathwayGraph as data.
        """
        self._start_timer()

        if not isinstance(input_data, str):
            return self._make_result(
                success=False,
                error=f"Expected guideline text (str), got {type(input_data).__name__}",
            )

        if not self.llm.available:
            return self._make_result(
                success=False,
                error="LLM client not available. Set ANTHROPIC_API_KEY.",
            )

        try:
            parsed = self.llm.send_for_json(
                user_message=f"Extract the clinical pathway from this guideline:\n\n{input_data}",
                system_prompt=SYSTEM_PROMPT,
                max_tokens=4096,
            )
            pathway = self._build_pathway(parsed)
            return self._make_result(
                success=True,
                data=pathway,
                event_count=pathway.node_count,
                edge_count=pathway.edge_count,
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _build_pathway(self, parsed: dict) -> PathwayGraph:
        """Convert parsed JSON into a PathwayGraph."""
        pathway = create_pathway_graph(
            pathway_id=parsed.get("pathway_id", "parsed_pathway"),
            pathway_name=parsed.get("pathway_name", "Parsed Pathway"),
        )

        # Add events
        for ev in parsed.get("events", []):
            raw_type = ev["event_type"]
            try:
                event_type = ClinicalEventType(raw_type)
            except ValueError:
                event_type = ClinicalEventType(raw_type.lower())
            event = ClinicalEvent(
                event_id=ev["event_id"],
                event_type=event_type,
                snomed_code=ev.get("snomed_code"),
                description=ev["description"],
            )
            pathway.add_event(event)

        # Add edges
        for edge in parsed.get("edges", []):
            raw_relation = edge.get("relation", "BEFORE")
            try:
                relation = TemporalRelation(raw_relation)
            except ValueError:
                relation = TemporalRelation(raw_relation.lower())
            constraint = TemporalConstraint(
                source_event_id=edge["source_id"],
                target_event_id=edge["target_id"],
                relation=relation,
                max_duration_minutes=edge.get("max_duration_minutes"),
                is_mandatory=edge.get("is_mandatory", True),
            )
            condition = edge.get("condition")
            pathway_edge = PathwayEdge(
                source_event_id=edge["source_id"],
                target_event_id=edge["target_id"],
                temporal_constraint=constraint,
                condition=condition,
            )
            pathway.add_edge(pathway_edge)

        return pathway
