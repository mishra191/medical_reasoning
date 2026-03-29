"""Tests for the forward-chaining rule engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from reasoning.rules.rule_engine import Fact, ForwardChainingEngine, Rule, WorkingMemory


class TestWorkingMemory:
    def test_add_fact(self):
        wm = WorkingMemory()
        f = Fact("event_present", {"snomed_code": "301002"})
        assert wm.add_fact(f) is True
        assert wm.size == 1

    def test_no_duplicates(self):
        wm = WorkingMemory()
        f1 = Fact("event_present", {"snomed_code": "301002"})
        f2 = Fact("event_present", {"snomed_code": "301002"})
        wm.add_fact(f1)
        wm.add_fact(f2)
        assert wm.size == 1

    def test_query(self):
        wm = WorkingMemory()
        wm.add_fact(Fact("event_present", {"snomed_code": "301002", "type": "lab"}))
        wm.add_fact(Fact("event_present", {"snomed_code": "401002", "type": "med"}))
        wm.add_fact(Fact("event_missing", {"snomed_code": "302002"}))

        results = wm.query({"fact_type": "event_present"})
        assert len(results) == 2

        results = wm.query({"fact_type": "event_present", "type": "lab"})
        assert len(results) == 1

    def test_has_fact(self):
        wm = WorkingMemory()
        wm.add_fact(Fact("event_present", {"snomed_code": "301002"}))
        assert wm.has_fact("event_present", snomed_code="301002")
        assert not wm.has_fact("event_missing")

    def test_callable_pattern(self):
        wm = WorkingMemory()
        wm.add_fact(Fact("lab_value", {"test": "lactate", "value": 4.5}))
        wm.add_fact(Fact("lab_value", {"test": "lactate", "value": 1.8}))

        results = wm.query({"fact_type": "lab_value", "value": lambda v: v >= 4.0})
        assert len(results) == 1
        assert results[0].get("value") == 4.5


class TestForwardChainingEngine:
    def test_simple_rule(self):
        engine = ForwardChainingEngine()
        wm = WorkingMemory()

        wm.add_fact(Fact("event_present", {"snomed_code": "301002"}))
        wm.add_fact(Fact("event_present", {"snomed_code": "401002"}))

        def action(matched, memory):
            return [Fact("both_present", {"cultures": True, "abx": True})]

        rule = Rule(
            name="test_rule",
            conditions=[
                {"fact_type": "event_present", "snomed_code": "301002"},
                {"fact_type": "event_present", "snomed_code": "401002"},
            ],
            action=action,
        )
        engine.add_rule(rule)
        firings = engine.run(wm)

        assert len(firings) == 1
        assert wm.has_fact("both_present")

    def test_chaining(self):
        """Test that rules can chain - output of one rule triggers another."""
        engine = ForwardChainingEngine()
        wm = WorkingMemory()

        wm.add_fact(Fact("A", {}))

        def make_b(matched, memory):
            return [Fact("B", {})]

        def make_c(matched, memory):
            return [Fact("C", {})]

        engine.add_rule(Rule("r1", [{"fact_type": "A"}], make_b))
        engine.add_rule(Rule("r2", [{"fact_type": "B"}], make_c))

        firings = engine.run(wm)
        assert len(firings) == 2
        assert wm.has_fact("C")

    def test_max_iterations(self):
        engine = ForwardChainingEngine(max_iterations=2)
        wm = WorkingMemory()
        wm.add_fact(Fact("start", {}))

        call_count = [0]

        def infinite_rule(matched, memory):
            call_count[0] += 1
            return [Fact(f"gen_{call_count[0]}", {})]

        engine.add_rule(Rule("inf", [{"fact_type": "start"}], infinite_rule))
        engine.run(wm)

        # Should stop after max iterations
        assert call_count[0] <= 2

    def test_no_match_no_fire(self):
        engine = ForwardChainingEngine()
        wm = WorkingMemory()
        wm.add_fact(Fact("X", {}))

        def action(matched, memory):
            return [Fact("result", {})]

        engine.add_rule(Rule("r1", [{"fact_type": "Y"}], action))
        firings = engine.run(wm)

        assert len(firings) == 0
        assert not wm.has_fact("result")

    def test_priority_ordering(self):
        engine = ForwardChainingEngine()
        wm = WorkingMemory()
        wm.add_fact(Fact("trigger", {}))

        order = []

        def high_action(matched, memory):
            order.append("high")
            return [Fact("high_result", {})]

        def low_action(matched, memory):
            order.append("low")
            return [Fact("low_result", {})]

        engine.add_rule(Rule("low", [{"fact_type": "trigger"}], low_action, priority=1))
        engine.add_rule(Rule("high", [{"fact_type": "trigger"}], high_action, priority=10))
        engine.run(wm)

        assert order[0] == "high"
