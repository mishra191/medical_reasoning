"""Rule DSL helpers for defining clinical deviation rules."""

from __future__ import annotations

from typing import Any, Callable

from reasoning.rules.rule_engine import Fact, Rule, WorkingMemory


def make_deviation_rule(
    name: str,
    condition_patterns: list[dict[str, Any]],
    deviation_type: str,
    severity: float,
    explanation_template: str,
    priority: int = 0,
    pathway: str = "",
    description: str = "",
) -> Rule:
    """Create a rule that produces a deviation fact when conditions are met.

    Args:
        name: Rule name (unique identifier).
        condition_patterns: List of fact patterns to match.
        deviation_type: Type of deviation to produce.
        severity: Severity score (0.0-1.0).
        explanation_template: Template for the explanation.
        priority: Higher priority rules fire first.
        pathway: Which pathway this rule applies to.
        description: Human-readable description.
    """

    def action(matched_facts: list[Fact], memory: WorkingMemory) -> list[Fact]:
        # Build explanation from matched facts
        explanation = explanation_template
        attrs = {}
        for i, fact in enumerate(matched_facts):
            for k, v in fact.attributes.items():
                attrs[f"fact{i}_{k}"] = v
                attrs[k] = v  # Also store without prefix for simpler templates

        try:
            explanation = explanation.format(**attrs)
        except (KeyError, IndexError):
            pass

        return [Fact(
            fact_type="deviation",
            attributes={
                "rule_name": name,
                "deviation_type": deviation_type,
                "severity": severity,
                "explanation": explanation,
                "source_facts": [f.fact_type for f in matched_facts],
                **{k: v for k, v in attrs.items() if isinstance(v, (str, int, float, bool))},
            },
        )]

    return Rule(
        name=name,
        conditions=condition_patterns,
        action=action,
        priority=priority,
        description=description or explanation_template,
        pathway=pathway,
    )


def make_inference_rule(
    name: str,
    condition_patterns: list[dict[str, Any]],
    produced_fact_type: str,
    produced_attributes: dict[str, Any] | None = None,
    attribute_mapper: Callable[[list[Fact]], dict[str, Any]] | None = None,
    priority: int = 10,
    pathway: str = "",
    description: str = "",
) -> Rule:
    """Create a rule that infers new facts from existing ones.

    Used for intermediate reasoning steps (not directly producing deviations).
    """

    def action(matched_facts: list[Fact], memory: WorkingMemory) -> list[Fact]:
        attrs = dict(produced_attributes) if produced_attributes else {}
        if attribute_mapper:
            attrs.update(attribute_mapper(matched_facts))
        return [Fact(fact_type=produced_fact_type, attributes=attrs)]

    return Rule(
        name=name,
        conditions=condition_patterns,
        action=action,
        priority=priority,
        description=description,
        pathway=pathway,
    )
