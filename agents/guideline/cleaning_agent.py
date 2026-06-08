"""Guideline cleaning agent — extracts clinical protocol content from raw documents."""

from __future__ import annotations

import re
from typing import Any, Optional

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.llm_client import LLMClient
from agents.guideline.source_registry import CleanedGuideline, FetchedDocument

SYSTEM_PROMPT = """You are a clinical guideline content extraction specialist. Given a raw
document (HTML or text) from a clinical guideline source, extract the core clinical
protocol content.

Output JSON:
{
  "title": "Guideline title",
  "clinical_content": "The cleaned clinical protocol text — procedure steps, timing constraints, medication recommendations, decision points",
  "sections": ["section1 title", "section2 title"],
  "publication_date": "YYYY-MM-DD or null",
  "evidence_level": "A, B, C, or null"
}

Rules:
- REMOVE navigation elements, headers, footers, sidebars, advertisements
- REMOVE reference lists and bibliography (but keep inline citations)
- PRESERVE all clinical procedure steps, timing constraints, and decision logic
- PRESERVE medication names, dosages, and administration routes
- PRESERVE temporal requirements (e.g., "within 3 hours", "every 6 hours")
- PRESERVE conditional logic (e.g., "if lactate > 4 mmol/L, then...")
- Identify the evidence grading level if mentioned (Grade A, B, C or Level I, II, III)
- Identify the publication date if available
"""


class GuidelineCleaningAgent(BaseAgent):
    """Cleans raw guideline documents to extract clinical protocol content."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        super().__init__(role=AgentRole.GUIDELINE_CLEANING)
        self.llm = llm_client or LLMClient()

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Clean raw guideline documents.

        Args:
            input_data: list[FetchedDocument] or single FetchedDocument.

        Returns:
            AgentResult with list[CleanedGuideline] as data.
        """
        self._start_timer()

        if isinstance(input_data, FetchedDocument):
            input_data = [input_data]
        if not isinstance(input_data, list):
            return self._make_result(
                success=False,
                error=f"Expected list[FetchedDocument], got {type(input_data).__name__}",
            )

        try:
            cleaned: list[CleanedGuideline] = []
            for doc in input_data:
                result = self._clean_document(doc)
                if result:
                    cleaned.append(result)

            return self._make_result(
                success=True,
                data=cleaned,
                cleaned_count=len(cleaned),
            )
        except Exception as e:
            return self._make_result(success=False, error=str(e))

    def _clean_document(self, doc: FetchedDocument) -> Optional[CleanedGuideline]:
        """Clean a single document."""
        # Pre-process: strip HTML tags for HTML content
        content = doc.raw_content
        if doc.content_type == "html":
            content = self._strip_html(content)

        # Truncate very long documents for LLM processing
        if len(content) > 50000:
            content = content[:50000] + "\n\n[TRUNCATED]"

        if not self.llm.available:
            # Without LLM, do basic cleaning only
            return CleanedGuideline(
                source=doc.source,
                title=doc.source.name,
                clinical_content=content,
            )

        parsed = self.llm.send_for_json(
            user_message=f"Extract clinical guideline content from this document:\n\n{content}",
            system_prompt=SYSTEM_PROMPT,
            max_tokens=4096,
        )

        return CleanedGuideline(
            source=doc.source,
            title=parsed.get("title", doc.source.name),
            clinical_content=parsed.get("clinical_content", content),
            sections=parsed.get("sections", []),
            publication_date=parsed.get("publication_date"),
            evidence_level=parsed.get("evidence_level"),
        )

    @staticmethod
    def _strip_html(html: str) -> str:
        """Basic HTML tag stripping."""
        # Remove script and style blocks
        text = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
        # Remove tags
        text = re.sub(r"<[^>]+>", " ", text)
        # Collapse whitespace
        text = re.sub(r"\s+", " ", text)
        # Decode common entities
        text = text.replace("&nbsp;", " ").replace("&amp;", "&")
        text = text.replace("&lt;", "<").replace("&gt;", ">")
        return text.strip()
