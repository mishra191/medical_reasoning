"""Section parser agent — identifies clinical note sections."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalSection, SectionType

SYSTEM_PROMPT = """You are a clinical note section parser. Given a clinical note, identify
distinct sections and their types.

Output JSON:
{
  "sections": [
    {
      "section_type": "hpi|assessment|plan|medications|labs|vitals|procedures|imaging|discharge_summary|history|physical_exam|review_of_systems|allergies|social_history|family_history|unknown",
      "text": "the full text content of this section",
      "line_start": 0,
      "line_end": 10
    }
  ]
}

Rules:
- Preserve ALL text content — do not summarize or modify
- Line numbers are 0-indexed
- If no clear sections exist, return the entire text as a single "unknown" section
- Common headers: HPI, Assessment, Plan, Medications, Labs, Vitals, Physical Exam, etc.
"""


class SectionParserAgent(BaseAgent):
    """Parses clinical notes into labeled sections.

    Uses regex-based header detection first, falls back to LLM for ambiguous cases.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.SECTION_PARSER)
        self.llm = llm_client or LLMClient()
        self._header_patterns = self._load_header_patterns()

    @staticmethod
    def _load_header_patterns() -> dict[str, list[str]]:
        """Load section header patterns from JSON."""
        data_path = Path(__file__).parent / "data" / "section_headers.json"
        try:
            with open(data_path) as f:
                data = json.load(f)
                return data.get("patterns", {})
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Parse clinical text into sections.

        Args:
            input_data: Raw clinical note text (str).

        Returns:
            AgentResult with list[ClinicalSection] as data.
        """
        self._start_timer()

        if not isinstance(input_data, str):
            return self._make_result(
                success=False,
                error=f"Expected str, got {type(input_data).__name__}",
            )

        try:
            # If text is mostly one line (MT Samples format), split on header patterns inline
            if len(input_data.splitlines()) <= 3 and len(input_data) > 500:
                input_data = self._split_inline_headers(input_data)

            sections = self._parse_by_headers(input_data)
            if not sections:
                sections = self._parse_with_llm(input_data)
            if not sections:
                # Fallback: entire text as one section
                sections = [ClinicalSection(
                    section_type=SectionType.UNKNOWN,
                    text=input_data,
                    line_start=0,
                    line_end=len(input_data.splitlines()) - 1,
                )]

            return self._make_result(
                success=True,
                data=sections,
                section_count=len(sections),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _split_inline_headers(self, text: str) -> str:
        """Split single-line text into multiple lines at known header patterns.

        MT Samples and some EHR systems output notes as one long string with
        headers like 'HISTORY OF PRESENT ILLNESS:,' embedded inline.
        """
        import re

        # Collect all known header phrases
        all_patterns = []
        for patterns in self._header_patterns.values():
            all_patterns.extend(patterns)

        # Also add common UPPERCASE patterns from clinical notes
        uppercase_headers = [
            "chief complaint", "history of present illness", "review of systems",
            "past medical history", "past surgical history", "current medications",
            "medications", "allergies", "social history", "family history",
            "physical examination", "physical exam", "vital signs",
            "laboratory", "laboratory data", "diagnostic studies",
            "diagnostic impression", "assessment", "plan", "diagnoses",
            "neurological exam", "general physical examination",
        ]
        all_patterns.extend(uppercase_headers)

        # Sort by length (longest first) to avoid partial matches
        all_patterns = sorted(set(all_patterns), key=len, reverse=True)

        # Find and insert newlines before header patterns
        result = text
        for pattern in all_patterns:
            # Match UPPERCASE or Title Case header followed by : or :,
            # Can appear after comma, period, start of text, or after ,\s
            escaped = re.escape(pattern)
            regex = re.compile(
                r'((?:^|[.,;])\s*)(' + escaped + r')\s*[:,]',
                re.IGNORECASE,
            )
            result = regex.sub(r'\n\2:', result)

        return result.strip()

    def _parse_by_headers(self, text: str) -> list[ClinicalSection]:
        """Regex-based section parsing using known header patterns."""
        lines = text.splitlines()
        section_boundaries: list[tuple[int, SectionType]] = []

        for i, line in enumerate(lines):
            stripped = line.strip().lower()
            # Remove trailing colon and comma
            clean = stripped.rstrip(":").rstrip(",").strip()
            if not clean:
                continue
            for section_key, patterns in self._header_patterns.items():
                # Check exact match OR starts-with match
                matched = False
                for pattern in patterns:
                    if clean == pattern or clean.startswith(pattern + ":") or clean.startswith(pattern + ","):
                        matched = True
                        break
                if matched:
                    try:
                        stype = SectionType(section_key)
                    except ValueError:
                        stype = SectionType.UNKNOWN
                    section_boundaries.append((i, stype))
                    break

        if not section_boundaries:
            return []

        sections = []
        for idx, (line_num, stype) in enumerate(section_boundaries):
            end = section_boundaries[idx + 1][0] if idx + 1 < len(section_boundaries) else len(lines)

            # Include current line's content (after the header/colon)
            header_line = lines[line_num]
            # Strip the header prefix to get content on the same line
            content_after_header = ""
            for pattern in self._header_patterns.get(stype.value, []):
                import re as _re
                match = _re.match(
                    _re.escape(pattern) + r'\s*[:,]\s*',
                    header_line.strip(),
                    _re.IGNORECASE,
                )
                if match:
                    content_after_header = header_line.strip()[match.end():]
                    break

            # Combine: content from header line + subsequent lines
            subsequent = "\n".join(lines[line_num + 1:end]).strip()
            if content_after_header and subsequent:
                section_text = content_after_header + "\n" + subsequent
            elif content_after_header:
                section_text = content_after_header
            else:
                section_text = subsequent

            section_text = section_text.strip()
            if section_text:
                sections.append(ClinicalSection(
                    section_type=stype,
                    text=section_text,
                    line_start=line_num,
                    line_end=end - 1,
                ))

        return sections

    def _parse_with_llm(self, text: str) -> list[ClinicalSection]:
        """Use LLM to identify sections in ambiguous notes."""
        if not self.llm.available:
            return []

        parsed = self.llm.send_for_json(
            user_message=f"Parse this clinical note into sections:\n\n{text}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=4096,
        )

        sections = []
        for s in parsed.get("sections", []):
            try:
                stype = SectionType(s["section_type"])
            except ValueError:
                stype = SectionType.UNKNOWN
            sections.append(ClinicalSection(
                section_type=stype,
                text=s["text"],
                line_start=s.get("line_start", 0),
                line_end=s.get("line_end", 0),
            ))

        return sections
