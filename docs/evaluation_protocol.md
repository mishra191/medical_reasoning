# Evaluation Protocol

## Dataset

40+ YAML-defined scenarios across 3 pathways (balanced distribution):

| Category | Sepsis | Stroke | Diabetes | Total |
|---|---|---|---|---|
| Compliant | 4 | 4 | 4 | 12 |
| Missing Step | 2 | 1 | 2 | 5 |
| Delayed Step | 2 | 2 | 1 | 5 |
| Wrong Order | 2 | 1 | 0 | 3 |
| Contraindicated | 1 | 1 | 1 | 3 |
| Multi-deviation | 1 | 1 | 1 | 3 |
| Other | 0 | 0 | 1 | 1 |

Each scenario defines:
- Patient journey (timestamped clinical events with SNOMED codes)
- Expected deviations (type, severity range)
- Expected compliance score range

## Metrics

| Metric | Definition | Target |
|---|---|---|
| Detection Precision | TP / (TP + FP) | > 0.90 |
| Detection Recall | TP / (TP + FN) | > 0.85 |
| F1 Score | Harmonic mean of P and R | > 0.87 |
| Type Accuracy | Correct type / Total matched | > 0.80 |
| Severity MAE | Mean absolute error of severity | < 0.15 |
| Compliance Score MAE | MAE of overall compliance | < 0.10 |

## Matching Strategy

1. Match actual deviations to expected by deviation type (primary)
2. Among type-matched candidates, select the one with closest severity
3. Each expected deviation matches at most one actual deviation
4. Unmatched expected → false negative
5. Unmatched actual (severity ≥ 0.3) → false positive

## Baseline Comparisons

### 1. Full System
All reasoning components active: Allen's temporal algebra, OWL ontological reasoning, forward-chaining rules, graph alignment.

### 2. Rule-Only Baseline
Forward-chaining rules and graph alignment only. Temporal tolerance set very high (effectively disabled). No contraindication checking. Measures the value added by formal temporal and ontological reasoning.

### 3. LLM-Only Baseline (optional)
Feed pathway + journey as text to Claude, ask for deviations. Measures LLM capability vs. structured reasoning. Requires API key.

## Running the Benchmark

```bash
# Run full benchmark
python -m evaluation.benchmark

# Run specific pathway
python -c "
from evaluation.benchmark import BenchmarkRunner
from evaluation.scenarios import load_all_scenarios
scenarios = load_all_scenarios(pathway_filter='sepsis')
runner = BenchmarkRunner()
result = runner.run_full_system(scenarios)
from evaluation.metrics import format_metrics_table
print(format_metrics_table(result.metrics, 'Sepsis'))
"
```
