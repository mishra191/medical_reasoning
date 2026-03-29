"""End-to-end benchmark runner — runs all scenarios, computes metrics, compares baselines."""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from evaluation.metrics import (
    DetectionMetrics,
    aggregate_metrics,
    evaluate_scenario,
    format_metrics_table,
)
from evaluation.scenarios import EvaluationScenario, load_all_scenarios
from knowledge_graph.graph_models import Deviation, DeviationReport
from knowledge_graph.pathway_graph import PathwayGraph
from reasoning.deviation.detector import DeviationDetector


@dataclass
class BenchmarkResult:
    """Result from running a benchmark."""

    label: str
    metrics: DetectionMetrics
    per_scenario: dict[str, DetectionMetrics] = field(default_factory=dict)
    total_time_seconds: float = 0.0
    scenario_count: int = 0


class BenchmarkRunner:
    """Runs evaluation scenarios and computes metrics."""

    def __init__(
        self,
        scenarios_dir: Optional[Path] = None,
        temporal_tolerance_minutes: float = 5.0,
    ):
        self.scenarios_dir = scenarios_dir
        self.detector = DeviationDetector(
            temporal_tolerance_minutes=temporal_tolerance_minutes,
        )
        self._pathway_cache: dict[str, PathwayGraph] = {}

    def _get_pathway(self, pathway_id: str) -> Optional[PathwayGraph]:
        """Get a pathway graph by ID, using cache."""
        if pathway_id in self._pathway_cache:
            return self._pathway_cache[pathway_id]

        try:
            from pathways.pathway_registry import PathwayRegistry
            registry = PathwayRegistry()
            pathway = registry.get(pathway_id)
            self._pathway_cache[pathway_id] = pathway
            return pathway
        except Exception:
            return None

    def run_full_system(
        self,
        scenarios: Optional[list[EvaluationScenario]] = None,
    ) -> BenchmarkResult:
        """Run the full system (ontology + temporal + rules + graph alignment) on all scenarios."""
        if scenarios is None:
            scenarios = load_all_scenarios(self.scenarios_dir)

        all_metrics = []
        per_scenario = {}
        start = time.time()

        for scenario in scenarios:
            pathway = self._get_pathway(scenario.pathway)
            if pathway is None:
                print(f"  Skipping {scenario.scenario_id}: pathway '{scenario.pathway}' not found",
                      file=sys.stderr)
                continue

            journey = scenario.build_journey()

            try:
                report = self.detector.detect(
                    pathway=pathway,
                    journey=journey,
                    patient_conditions=scenario.patient_conditions,
                )

                metrics = evaluate_scenario(
                    actual_deviations=report.deviations,
                    expected_deviations=scenario.expected_deviations,
                    actual_compliance_score=report.overall_compliance_score,
                    expected_score_min=scenario.expected_compliance_score_min,
                    expected_score_max=scenario.expected_compliance_score_max,
                )
                all_metrics.append(metrics)
                per_scenario[scenario.scenario_id] = metrics
            except Exception as e:
                print(f"  Error on {scenario.scenario_id}: {e}", file=sys.stderr)

        elapsed = time.time() - start
        aggregated = aggregate_metrics(all_metrics) if all_metrics else DetectionMetrics()

        return BenchmarkResult(
            label="Full System",
            metrics=aggregated,
            per_scenario=per_scenario,
            total_time_seconds=elapsed,
            scenario_count=len(all_metrics),
        )

    def run_rule_only_baseline(
        self,
        scenarios: Optional[list[EvaluationScenario]] = None,
    ) -> BenchmarkResult:
        """Run rule-only baseline (no ontological/temporal reasoning)."""
        if scenarios is None:
            scenarios = load_all_scenarios(self.scenarios_dir)

        # Use a detector with very high tolerance (effectively disabling temporal checks)
        baseline_detector = DeviationDetector(temporal_tolerance_minutes=10000)

        all_metrics = []
        per_scenario = {}
        start = time.time()

        for scenario in scenarios:
            pathway = self._get_pathway(scenario.pathway)
            if pathway is None:
                continue

            journey = scenario.build_journey()

            try:
                report = baseline_detector.detect(
                    pathway=pathway,
                    journey=journey,
                    patient_conditions=[],  # Disable contraindication checking
                )

                metrics = evaluate_scenario(
                    actual_deviations=report.deviations,
                    expected_deviations=scenario.expected_deviations,
                    actual_compliance_score=report.overall_compliance_score,
                    expected_score_min=scenario.expected_compliance_score_min,
                    expected_score_max=scenario.expected_compliance_score_max,
                )
                all_metrics.append(metrics)
                per_scenario[scenario.scenario_id] = metrics
            except Exception as e:
                print(f"  Error on {scenario.scenario_id}: {e}", file=sys.stderr)

        elapsed = time.time() - start
        aggregated = aggregate_metrics(all_metrics) if all_metrics else DetectionMetrics()

        return BenchmarkResult(
            label="Rule-Only Baseline",
            metrics=aggregated,
            per_scenario=per_scenario,
            total_time_seconds=elapsed,
            scenario_count=len(all_metrics),
        )

    def run_comparison(
        self,
        scenarios: Optional[list[EvaluationScenario]] = None,
    ) -> list[BenchmarkResult]:
        """Run 3-way comparison: full system, rule-only, and structural-only baselines."""
        if scenarios is None:
            scenarios = load_all_scenarios(self.scenarios_dir)

        results = []

        print("Running Full System benchmark...")
        results.append(self.run_full_system(scenarios))

        print("Running Rule-Only Baseline...")
        results.append(self.run_rule_only_baseline(scenarios))

        return results

    def print_comparison(self, results: list[BenchmarkResult]) -> None:
        """Print comparison table for all benchmark results."""
        print("\n" + "=" * 60)
        print("  BENCHMARK COMPARISON")
        print("=" * 60)

        for result in results:
            print(f"\n{format_metrics_table(result.metrics, result.label)}")
            print(f"  Scenarios: {result.scenario_count}  Time: {result.total_time_seconds:.2f}s")

        # Target comparison
        print("\n" + "─" * 60)
        print("  TARGETS")
        print("─" * 60)
        targets = {
            "Detection Precision": 0.90,
            "Detection Recall": 0.85,
            "Type Accuracy": 0.80,
            "Severity MAE": 0.15,
        }
        for name, target in targets.items():
            print(f"  {name}: {target}")


def main():
    """Run the full benchmark suite."""
    runner = BenchmarkRunner()
    results = runner.run_comparison()
    runner.print_comparison(results)


if __name__ == "__main__":
    main()
