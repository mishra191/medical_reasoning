"""Forward-chaining rule engine for clinical deviation detection.

This is a deterministic rule engine - no LLM involved. Rules fire based on
pattern matching against working memory facts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class Fact:
    """A fact in the working memory."""

    fact_type: str  # e.g., "event_present", "event_missing", "timing_violation"
    attributes: dict[str, Any] = field(default_factory=dict)

    def matches(self, pattern: dict[str, Any]) -> bool:
        """Check if this fact matches a pattern (all pattern keys must match)."""
        for key, value in pattern.items():
            if key == "fact_type":
                if self.fact_type != value:
                    return False
            elif key not in self.attributes:
                return False
            elif callable(value):
                if not value(self.attributes[key]):
                    return False
            elif self.attributes[key] != value:
                return False
        return True

    def get(self, key: str, default: Any = None) -> Any:
        return self.attributes.get(key, default)

    def __repr__(self):
        return f"Fact({self.fact_type}, {self.attributes})"


@dataclass
class RuleFiring:
    """Record of a rule that fired."""

    rule_name: str
    matched_facts: list[Fact]
    produced_facts: list[Fact]
    metadata: dict = field(default_factory=dict)


class Rule:
    """A forward-chaining rule with conditions and actions."""

    def __init__(
        self,
        name: str,
        conditions: list[dict[str, Any]],
        action: Callable[[list[Fact], "WorkingMemory"], list[Fact]],
        priority: int = 0,
        description: str = "",
        pathway: str = "",
    ):
        self.name = name
        self.conditions = conditions
        self.action = action
        self.priority = priority
        self.description = description
        self.pathway = pathway  # "sepsis", "stroke", "diabetes", or "" for generic

    def match(self, memory: WorkingMemory) -> list[list[Fact]] | None:
        """Try to match all conditions against working memory.

        Returns list of matched fact combinations, or None if no match.
        """
        if not self.conditions:
            return None

        # Find facts matching each condition
        matched_per_condition: list[list[Fact]] = []
        for condition in self.conditions:
            matching = memory.query(condition)
            if not matching:
                return None
            matched_per_condition.append(matching)

        # Return the first valid combination (for simplicity)
        # Each condition needs at least one match
        return matched_per_condition

    def __repr__(self):
        return f"Rule({self.name}, priority={self.priority})"


class WorkingMemory:
    """Working memory containing facts for the rule engine."""

    def __init__(self):
        self._facts: list[Fact] = []
        self._fact_set: set[tuple] = set()  # For dedup

    def add_fact(self, fact: Fact) -> bool:
        """Add a fact to working memory. Returns True if new."""
        key = (fact.fact_type, tuple(sorted(fact.attributes.items())))
        if key in self._fact_set:
            return False
        self._fact_set.add(key)
        self._facts.append(fact)
        return True

    def query(self, pattern: dict[str, Any]) -> list[Fact]:
        """Find all facts matching a pattern."""
        return [f for f in self._facts if f.matches(pattern)]

    def has_fact(self, fact_type: str, **kwargs) -> bool:
        """Check if a fact of given type with given attributes exists."""
        pattern = {"fact_type": fact_type, **kwargs}
        return len(self.query(pattern)) > 0

    def get_facts(self, fact_type: Optional[str] = None) -> list[Fact]:
        """Get all facts, optionally filtered by type."""
        if fact_type is None:
            return list(self._facts)
        return [f for f in self._facts if f.fact_type == fact_type]

    @property
    def size(self) -> int:
        return len(self._facts)

    def clear(self) -> None:
        self._facts.clear()
        self._fact_set.clear()


class ForwardChainingEngine:
    """Forward-chaining rule engine.

    Repeatedly applies rules to working memory until no new facts are produced
    or max iterations is reached.
    """

    def __init__(self, max_iterations: int = 100):
        self.max_iterations = max_iterations
        self._rules: list[Rule] = []
        self._firings: list[RuleFiring] = []

    def add_rule(self, rule: Rule) -> None:
        """Add a rule to the engine."""
        self._rules.append(rule)
        # Sort by priority (higher = fires first)
        self._rules.sort(key=lambda r: r.priority, reverse=True)

    def add_rules(self, rules: list[Rule]) -> None:
        """Add multiple rules."""
        for rule in rules:
            self.add_rule(rule)

    def run(self, memory: WorkingMemory) -> list[RuleFiring]:
        """Run forward chaining until fixpoint or max iterations."""
        self._firings = []
        fired_rules: set[str] = set()

        for iteration in range(self.max_iterations):
            any_fired = False

            for rule in self._rules:
                # Skip rules that already fired (prevents infinite loops)
                rule_key = rule.name
                matched = rule.match(memory)

                if matched is None:
                    continue

                # Get the first match from each condition
                matched_facts = [m[0] for m in matched]

                # Create a firing key to avoid duplicate firings with same facts
                fact_ids = tuple(id(f) for f in matched_facts)
                firing_key = f"{rule.name}:{fact_ids}"

                if firing_key in fired_rules:
                    continue

                # Fire the rule
                new_facts = rule.action(matched_facts, memory)

                if new_facts:
                    added_any = False
                    for fact in new_facts:
                        if memory.add_fact(fact):
                            added_any = True

                    if added_any:
                        any_fired = True
                        fired_rules.add(firing_key)
                        self._firings.append(RuleFiring(
                            rule_name=rule.name,
                            matched_facts=matched_facts,
                            produced_facts=new_facts,
                        ))

            if not any_fired:
                break

        return self._firings

    @property
    def firings(self) -> list[RuleFiring]:
        return self._firings

    @property
    def rule_count(self) -> int:
        return len(self._rules)
