"""Pathway creation agent — converts cleaned guidelines into PathwayGraph structures.

Uses a multi-step LLM chain: extract steps → temporal constraints → conditional branches.
Reuses CodeMappingAgent from Phase 2 for SNOMED code assignment.
"""

from __future__ import annotations

from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.guideline.source_registry import CleanedGuideline
from knowledge_graph.graph_factory import create_pathway_graph
from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
    TemporalRelation,
)

STEP_EXTRACTION_PROMPT = """You are a clinical pathway step extraction specialist. Given cleaned
clinical guideline text, extract the discrete clinical steps.

Output JSON:
{
  "pathway_id": "short_id",
  "pathway_name": "Full Pathway Name",
  "steps": [
    {
      "step_id": "s1",
      "event_type": "ASSESSMENT|LAB_ORDER|MEDICATION_ADMINISTRATION|PROCEDURE|IMAGING|CONSULT|DISCHARGE|TRIAGE",
      "description": "Clinical step description",
      "is_mandatory": true
    }
  ]
}

Extract ALL discrete clinical steps, diagnostic procedures, medication administrations,
and decision points from the guideline. Assign sequential step_ids.
"""

TEMPORAL_EXTRACTION_PROMPT = """You are a clinical temporal constraint specialist. Given a list
of clinical pathway steps, extract temporal ordering and time constraints between steps.

Output JSON:
{
  "edges": [
    {
      "source_id": "s1",
      "target_id": "s2",
      "relation": "before",
      "max_duration_minutes": 60,
      "is_mandatory": true
    }
  ]
}

Rules:
- Use Allen's temporal relations: before, meets, during, equals
- Extract time constraints from the guideline (e.g., "within 60 minutes" → max_duration_minutes: 60)
- "Immediately" → max_duration_minutes: 5
- "Within 1 hour" → max_duration_minutes: 60
- "Within 3 hours" → max_duration_minutes: 180
"""

CONDITIONAL_EXTRACTION_PROMPT = """You are a clinical decision logic specialist. Given pathway
steps, identify conditional branches (decision points).

Output JSON:
{
  "conditionals": [
    {
      "source_id": "s2",
      "target_id": "s5",
      "condition_field": "lactate_level",
      "condition_operator": ">=",
      "condition_value": 4.0,
      "description": "If lactate >= 4.0 mmol/L"
    }
  ]
}

Extract clinical decision points where the next step depends on a lab value,
vital sign, or clinical finding.
"""


class PathwayCreationAgent(BaseAgent):
    """Converts cleaned guideline text into a formal PathwayGraph.

    Uses a 3-step LLM chain:
    1. Extract clinical steps
    2. Extract temporal constraints between steps
    3. Extract conditional branches

    Then uses CodeMappingAgent for SNOMED code assignment.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.PATHWAY_CREATION)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Create a PathwayGraph from a cleaned guideline.

        Args:
            input_data: CleanedGuideline.

        Returns:
            AgentResult with PathwayGraph as data.
        """
        self._start_timer()

        if not isinstance(input_data, CleanedGuideline):
            return self._make_result(
                success=False,
                error=f"Expected CleanedGuideline, got {type(input_data).__name__}",
            )

        if not self.llm.available:
            return self._make_result(
                success=False,
                error="LLM required for pathway creation",
            )

        try:
            content = input_data.clinical_content

            # Step 1: Extract clinical steps (limit to first 8000 chars to fit in context)
            content_trimmed = content[:8000]
            steps_parsed = self.llm.send_for_json(
                user_message=f"Extract the TOP 10 most important clinical steps from this guideline:\n\n{content_trimmed}",
                system_prompt=STEP_EXTRACTION_PROMPT,
                max_tokens=8192,
            )

            # Step 2: Extract temporal constraints
            steps_summary = [
                {"id": s["step_id"], "desc": s["description"]}
                for s in steps_parsed.get("steps", [])
            ]
            temporal_parsed = self.llm.send_for_json(
                user_message=(
                    f"Extract temporal constraints between these clinical steps:\n\n"
                    f"Steps: {steps_summary}\n\n"
                    f"Guideline context:\n{content_trimmed[:5000]}"
                ),
                system_prompt=TEMPORAL_EXTRACTION_PROMPT,
                max_tokens=8192,
            )

            # Step 3: Extract conditional branches
            conditional_parsed = self.llm.send_for_json(
                user_message=(
                    f"Extract conditional branches from these clinical steps:\n\n"
                    f"Steps: {steps_summary}\n\n"
                    f"Guideline context:\n{content_trimmed[:5000]}"
                ),
                system_prompt=CONDITIONAL_EXTRACTION_PROMPT,
                max_tokens=8192,
            )

            # Build the PathwayGraph
            pathway = self._build_graph(
                steps_parsed, temporal_parsed, conditional_parsed, input_data
            )

            # Step 4: SNOMED code assignment via CodeMappingAgent
            pathway = self._assign_snomed_codes(pathway)

            return self._make_result(
                success=True,
                data=pathway,
                event_count=pathway.node_count(),
                edge_count=pathway.edge_count(),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _build_graph(
        self,
        steps_parsed: dict,
        temporal_parsed: dict,
        conditional_parsed: dict,
        guideline: CleanedGuideline,
    ):
        """Assemble the PathwayGraph from parsed components."""
        pathway_id = steps_parsed.get("pathway_id", guideline.source.source_id)
        pathway_name = steps_parsed.get("pathway_name", guideline.title)

        pathway = create_pathway_graph(pathway_id=pathway_id, pathway_name=pathway_name)

        # Add steps as events
        for step in steps_parsed.get("steps", []):
            try:
                event_type = ClinicalEventType(step["event_type"].lower())
            except ValueError:
                event_type = ClinicalEventType.PROCEDURE

            pathway.add_event(ClinicalEvent(
                event_id=step["step_id"],
                event_type=event_type,
                description=step["description"],
            ))

        # Add temporal edges
        for edge in temporal_parsed.get("edges", []):
            try:
                relation_str = str(edge.get("relation", "before")).lower()
                try:
                    relation = TemporalRelation(relation_str)
                except ValueError:
                    relation = TemporalRelation.BEFORE

                src = edge.get("source_id", "")
                tgt = edge.get("target_id", "")
                if not src or not tgt:
                    continue
                if pathway.get_event(src) is None or pathway.get_event(tgt) is None:
                    continue

                max_dur = edge.get("max_duration_minutes")
                if max_dur is not None:
                    try:
                        max_dur = int(max_dur)
                    except (ValueError, TypeError):
                        max_dur = None

                constraint = TemporalConstraint(
                    source_event_id=src,
                    target_event_id=tgt,
                    relation=relation,
                    max_duration_minutes=max_dur,
                    is_mandatory=edge.get("is_mandatory", True),
                )
                pathway.add_edge(PathwayEdge(
                    source_event_id=src,
                    target_event_id=tgt,
                    temporal_constraint=constraint,
                    is_mandatory=edge.get("is_mandatory", True),
                ))
            except Exception:
                continue

        # Add conditional branches
        for cond in conditional_parsed.get("conditionals", []):
            try:
                # Normalize condition_value: LLM sometimes returns lists or nested types
                cond_value = cond["condition_value"]
                if isinstance(cond_value, list):
                    cond_value = ", ".join(str(v) for v in cond_value)
                elif not isinstance(cond_value, (int, float, str, bool)):
                    cond_value = str(cond_value)

                # Ensure source and target events exist
                if pathway.get_event(cond["source_id"]) is None or pathway.get_event(cond["target_id"]) is None:
                    continue

                condition = ConditionalBranch(
                    condition_field=str(cond["condition_field"]),
                    condition_operator=str(cond["condition_operator"]),
                    condition_value=cond_value,
                    target_event_id=cond["target_id"],
                    description=cond.get("description", ""),
                )
                pathway.add_edge(PathwayEdge(
                    source_event_id=cond["source_id"],
                    target_event_id=cond["target_id"],
                    condition=condition,
                    is_mandatory=False,
                ))
            except Exception:
                # Skip malformed conditionals rather than failing the whole pathway
                continue

        return pathway

    def _assign_snomed_codes(self, pathway):
        """Use LLM to extract key medical terms, then map to SNOMED codes."""
        from agents.ingestion.code_mapping_agent import CodeMappingAgent
        from agents.ingestion.models import ClinicalEntity, EntityType

        # Step 1: Use LLM to extract the key medical term from each long description
        events = pathway.get_events()
        descriptions = [{"id": e.event_id, "desc": e.description[:100]} for e in events]

        key_terms = {}
        if self.llm and self.llm.available:
            try:
                parsed = self.llm.send_for_json(
                    user_message=(
                        f"For each clinical step, extract the single key medical term or procedure name "
                        f"that would match a SNOMED CT concept. Return short terms (1-3 words).\n\n"
                        f"Steps: {descriptions}\n\n"
                        f'Output JSON: {{"terms": [{{"id": "s1", "term": "sepsis screening"}}]}}'
                    ),
                    system_prompt="You are a clinical terminology specialist. Extract concise medical terms.",
                    max_tokens=2048,
                )
                for t in parsed.get("terms", []):
                    key_terms[t["id"]] = t["term"]
            except Exception:
                pass

        # Step 2: Map the short terms (or fall back to event_type-based mapping)
        mapper = CodeMappingAgent(llm_client=self.llm)

        entities = []
        event_list = list(events)
        for event in event_list:
            # Use LLM-extracted key term, or fall back to first 3 words of description
            term = key_terms.get(event.event_id)
            if not term:
                words = event.description.split()[:4]
                term = " ".join(words)

            # Map event type to entity type
            etype_map = {
                "assessment": EntityType.PROCEDURE,
                "triage": EntityType.PROCEDURE,
                "lab_order": EntityType.LAB_TEST,
                "lab_result": EntityType.LAB_TEST,
                "medication_administration": EntityType.MEDICATION,
                "medication_order": EntityType.MEDICATION,
                "procedure": EntityType.PROCEDURE,
                "imaging": EntityType.PROCEDURE,
                "diagnosis": EntityType.CONDITION,
            }
            etype = etype_map.get(event.event_type.value, EntityType.PROCEDURE)

            entities.append(ClinicalEntity(
                text=term,
                entity_type=etype,
            ))

        result = mapper.execute(entities)
        if result.success:
            for coded, event in zip(result.data, event_list):
                if coded.snomed_code:
                    event.snomed_code = coded.snomed_code

        return pathway
