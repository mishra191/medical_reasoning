"""Thin LLM wrapper using the Anthropic Claude API."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Optional

try:
    import anthropic
except ImportError:
    anthropic = None  # type: ignore[assignment]


@dataclass
class LLMResponse:
    """Response from the LLM."""

    content: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: Optional[str] = None
    metadata: dict = field(default_factory=dict)


class LLMClient:
    """Thin wrapper around the Anthropic Claude API.

    Handles authentication, message formatting, and structured output extraction.
    """

    def __init__(
        self,
        model: str = "claude-sonnet-4-5-20250929",
        max_tokens: int = 4096,
        temperature: float = 0.0,
        api_key: Optional[str] = None,
    ):
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

        if anthropic is None:
            self._client = None
        else:
            key = api_key or os.environ.get("ANTHROPIC_API_KEY")
            self._client = anthropic.Anthropic(api_key=key) if key else None

    @property
    def available(self) -> bool:
        return self._client is not None

    def send(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> LLMResponse:
        """Send a message to Claude and get a response.

        Args:
            user_message: The user message to send.
            system_prompt: Optional system prompt.
            max_tokens: Override default max tokens.
            temperature: Override default temperature.

        Returns:
            LLMResponse with the model's reply.

        Raises:
            RuntimeError: If the API client is not available.
        """
        if not self._client:
            raise RuntimeError(
                "Anthropic client not available. Set ANTHROPIC_API_KEY or install anthropic package."
            )

        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens or self.max_tokens,
            "temperature": temperature if temperature is not None else self.temperature,
            "messages": [{"role": "user", "content": user_message}],
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        response = self._client.messages.create(**kwargs)

        content = ""
        for block in response.content:
            if block.type == "text":
                content += block.text

        return LLMResponse(
            content=content,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            stop_reason=response.stop_reason,
        )

    def send_for_json(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> dict:
        """Send a message expecting a JSON response.

        Extracts JSON from the response, handling markdown code blocks.
        """
        resp = self.send(user_message, system_prompt, max_tokens)
        return self._extract_json(resp.content)

    @staticmethod
    def _extract_json(text: str) -> dict:
        """Extract JSON from text, handling ```json code blocks."""
        text = text.strip()
        # Try direct parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Try extracting from code block
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.find("```", start)
            if end == -1:
                end = len(text)
            return json.loads(text[start:end].strip())
        if "```" in text:
            start = text.index("```") + 3
            end = text.find("```", start)
            if end == -1:
                end = len(text)
            return json.loads(text[start:end].strip())
        # Try finding first { to last }
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace != -1:
            return json.loads(text[first_brace : last_brace + 1])
        raise ValueError(f"Could not extract JSON from response: {text[:200]}")
