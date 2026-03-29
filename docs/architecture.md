# Architecture

## System Overview

The Clinical Pathway Deviation Detection Engine is a formal reasoning system that detects and explains deviations from evidence-based clinical guidelines. Unlike LLM-based approaches, the core reasoning is **deterministic** — the same input always produces the same output.

## Why Not LLM Alone?

| Problem | Why LLMs Fail | Our Approach |
|---|---|---|
| Temporal reasoning | Cannot enforce Allen's interval relations across dozens of events | Allen's Interval Algebra + constraint propagation |
| Ontological constraints | Open-world statistical patterns; no sound negation | OWL Description Logic with HermiT reasoner |
| Graph alignment | Structural problem, not linguistic | Labeled node matching with ontological subsumption |
| Reproducibility | Stochastic; same input can differ | Deterministic rule engine + formal reasoning |

**LLM's confined role:** (a) parsing unstructured clinical text → FHIR events, (b) generating natural-language explanations. All reasoning is formal.

## Layer Architecture

```
┌──────────────────────────────────────────────────┐
│                  Agent Layer                       │
│  PathwayParser │ EHRIngestion │ Detection │ Explain│
├──────────────────────────────────────────────────┤
│               Reasoning Engine                     │
│  Allen's Algebra │ OWL Reasoning │ Rule Engine     │
│  Graph Alignment │ Scoring │ Causal Analysis       │
├──────────────────────────────────────────────────┤
│              Knowledge Graph                       │
│  PathwayGraph │ PatientJourneyGraph │ NetworkX     │
├──────────────────────────────────────────────────┤
│                 Ontology                           │
│  OWL2/owlready2 │ SNOMED Subset │ ICD-10 │ TIME  │
├──────────────────────────────────────────────────┤
│               Clinical Pathways                    │
│  Sepsis SEP-1 │ Acute Stroke │ Type 2 Diabetes    │
└──────────────────────────────────────────────────┘
```

## Deviation Detection Pipeline

1. **Graph Alignment**: Match expected pathway nodes to actual journey nodes using SNOMED subsumption
2. **Temporal Constraint Checking**: Validate Allen interval constraints between matched events
3. **Ontological Constraint Checking**: Classify medications, check contraindications via OWL DL
4. **Rule-Based Checking**: Forward-chaining engine with 45-60 clinical rules
5. **Severity Scoring**: Weighted by type + temporal magnitude + ontological distance
6. **Causal Analysis**: Upstream dependency check, temporal cascade analysis

## Agent Pipeline

```
Guideline Text → [PathwayParser/LLM] → PathwayGraph
                                              ↓
Raw EHR Data → [EHRIngestion/LLM] → JourneyGraph → [DeviationDetector] → Report → [Explanation/LLM] → Text
```

Only 2 of 4 agents use LLM. The core detection agent is entirely deterministic.

## Technology Stack

| Component | Library | Purpose |
|---|---|---|
| Ontology | owlready2 | OWL 2 support, HermiT reasoner |
| Knowledge Graph | networkx | Directed multigraph for pathways |
| Temporal | Custom Allen's Algebra | 13 relations, composition, propagation |
| FHIR | fhir.resources | Pydantic FHIR R4 validation |
| Rule Engine | Custom forward-chaining | Clinical deviation detection |
| LLM | anthropic (Claude) | Text parsing and explanation |
| Data Models | pydantic | Validated clinical event models |
