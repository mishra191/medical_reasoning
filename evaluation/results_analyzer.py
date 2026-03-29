"""Results analyzer — detailed breakdown of benchmark results."""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from evaluation.benchmark import BenchmarkResult
from evaluation.metrics import DetectionMetrics


def analyze_by_pathway(result: BenchmarkResult) -> dict[str, DetectionMetrics]:
    """Break down metrics by pathway type."""
    pathway_metrics: dict[str, list[DetectionMetrics]] = defaultdict(list)

    for scenario_id, metrics in result.per_scenario.items():
        # Extract pathway from scenario_id prefix
        pathway = scenario_id.split("_")[0]
        pathway_metrics[pathway].append(metrics)

    from evaluation.metrics import aggregate_metrics
    return {
        pathway: aggregate_metrics(metrics_list)
        for pathway, metrics_list in pathway_metrics.items()
    }


def analyze_by_deviation_type(result: BenchmarkResult) -> dict[str, dict]:
    """Analyze performance broken down by deviation type (from scenario IDs)."""
    type_groups: dict[str, list[DetectionMetrics]] = defaultdict(list)

    for scenario_id, metrics in result.per_scenario.items():
        parts = scenario_id.split("_")
        # Extract deviation type from scenario name
        if "compliant" in scenario_id:
            group = "compliant"
        elif "delayed" in scenario_id:
            group = "delayed"
        elif "missing" in scenario_id:
            group = "missing"
        elif "wrong" in scenario_id:
            group = "wrong_order"
        elif "contraindicated" in scenario_id or "contra" in scenario_id:
            group = "contraindicated"
        elif "multi" in scenario_id:
            group = "multi_deviation"
        else:
            group = "other"
        type_groups[group].append(metrics)

    from evaluation.metrics import aggregate_metrics
    results = {}
    for group, metrics_list in sorted(type_groups.items()):
        agg = aggregate_metrics(metrics_list)
        results[group] = {
            "count": len(metrics_list),
            "precision": agg.precision,
            "recall": agg.recall,
            "f1": agg.f1,
            "severity_mae": agg.severity_mae,
        }

    return results


def print_detailed_analysis(result: BenchmarkResult) -> None:
    """Print detailed analysis of benchmark results."""
    print(f"\n{'=' * 60}")
    print(f"  DETAILED ANALYSIS: {result.label}")
    print(f"{'=' * 60}")

    # By pathway
    pathway_breakdown = analyze_by_pathway(result)
    print(f"\n  By Pathway:")
    print(f"  {'Pathway':<12} {'Prec':>6} {'Rec':>6} {'F1':>6} {'Sev MAE':>8}")
    print(f"  {'─' * 40}")
    for pathway, metrics in sorted(pathway_breakdown.items()):
        print(f"  {pathway:<12} {metrics.precision:>6.3f} {metrics.recall:>6.3f} "
              f"{metrics.f1:>6.3f} {metrics.severity_mae:>8.3f}")

    # By deviation type
    type_breakdown = analyze_by_deviation_type(result)
    print(f"\n  By Scenario Type:")
    print(f"  {'Type':<18} {'N':>3} {'Prec':>6} {'Rec':>6} {'F1':>6}")
    print(f"  {'─' * 40}")
    for group, stats in type_breakdown.items():
        print(f"  {group:<18} {stats['count']:>3} {stats['precision']:>6.3f} "
              f"{stats['recall']:>6.3f} {stats['f1']:>6.3f}")

    # Failure analysis
    failures = [
        (sid, m) for sid, m in result.per_scenario.items()
        if m.false_negatives > 0 or m.false_positives > 0
    ]
    if failures:
        print(f"\n  Scenarios with Errors ({len(failures)}):")
        for sid, m in sorted(failures):
            print(f"    {sid}: FP={m.false_positives} FN={m.false_negatives}")
