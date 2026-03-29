"""Explanation agent — uses LLM to generate natural language reports from deviations."""

from __future__ import annotations

import json
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from knowledge_graph.graph_models import DeviationReport

SYSTEM_PROMPT = """You are a clinical quality specialist generating care pathway deviation reports.
Given a structured deviation report (JSON), produce a clear, actionable natural language summary.

Report structure:
1. **Executive Summary**: 2-3 sentence overview of compliance status
2. **Critical Deviations**: Each critical deviation with:
   - What was expected vs what happened
   - Clinical significance
   - Recommended action
3. **Temporal Analysis**: Key timing issues
4. **Overall Assessment**: Compliance score interpretation and recommendations

Guidelines:
- Use precise clinical language
- Highlight patient safety concerns
- Be specific about timing deviations (e.g., "antibiotic administered 45 minutes late")
- Prioritize by severity
- Do NOT speculate about causes not supported by the data
"""


class ExplanationAgent(BaseAgent):
    """Agent that generates natural language explanations of detected deviations.

    Uses LLM to convert structured DeviationReport into readable clinical summaries.
    Falls back to template-based output when LLM is unavailable.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.EXPLANATION)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Generate explanation from a DeviationReport.

        Args:
            input_data: DeviationReport to explain.

        Returns:
            AgentResult with explanation string as data.
        """
        self._start_timer()

        if not isinstance(input_data, DeviationReport):
            return self._make_result(
                success=False,
                error=f"Expected DeviationReport, got {type(input_data).__name__}",
            )

        try:
            if self.llm.available:
                explanation = self._generate_with_llm(input_data)
            else:
                explanation = self._generate_template(input_data)

            return self._make_result(
                success=True,
                data=explanation,
                used_llm=self.llm.available,
            )
        except Exception as e:
            # Fall back to template on LLM failure
            explanation = self._generate_template(input_data)
            return self._make_result(
                success=True,
                data=explanation,
                used_llm=False,
                llm_error=str(e),
            )

    def _generate_with_llm(self, report: DeviationReport) -> str:
        """Generate explanation using LLM."""
        report_json = report.model_dump_json(indent=2)
        response = self.llm.send(
            user_message=f"Generate a clinical deviation report from this data:\n\n{report_json}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=2048,
        )
        return response.content

    def _generate_template(self, report: DeviationReport) -> str:
        """Generate template-based explanation (no LLM required)."""
        lines = []
        lines.append(f"# Care Pathway Deviation Report")
        lines.append(f"**Patient:** {report.patient_id}")
        lines.append(f"**Pathway:** {report.pathway_id}")
        lines.append(f"**Compliance Score:** {report.overall_compliance_score:.1%}")
        lines.append("")

        if report.is_compliant:
            lines.append("## Status: COMPLIANT")
            lines.append("No significant deviations detected from the expected care pathway.")
        else:
            lines.append("## Status: NON-COMPLIANT")
            lines.append("")

            critical = report.critical_deviations
            if critical:
                lines.append(f"### Critical Deviations ({len(critical)})")
                for dev in critical:
                    lines.append(f"- **{dev.deviation_type.value}** (severity: {dev.severity:.2f})")
                    lines.append(f"  {dev.explanation}")
                    if dev.expected_event:
                        lines.append(f"  Expected: {dev.expected_event.description}")
                    if dev.actual_event:
                        lines.append(f"  Actual: {dev.actual_event.description}")
                lines.append("")

            non_critical = [d for d in report.deviations if d.severity < 0.5]
            if non_critical:
                lines.append(f"### Other Deviations ({len(non_critical)})")
                for dev in non_critical:
                    lines.append(f"- {dev.deviation_type.value}: {dev.explanation}")
                lines.append("")

        if report.summary:
            lines.append("## Summary")
            lines.append(report.summary)

        return "\n".join(lines)
