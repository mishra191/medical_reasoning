# Clinical Pathway Deviation Detection Engine

A formal reasoning system that detects and explains deviations from evidence-based clinical guidelines. Unlike pure LLM-based approaches, the core reasoning is **deterministic** — the same input always produces the same output.

## Why This Exists

Hospitals follow clinical pathways (step-by-step protocols) for conditions like sepsis, stroke, and diabetes. When a doctor deviates — skipping a blood culture, delaying antibiotics by 90 minutes — patient outcomes worsen. This engine detects those deviations automatically using formal reasoning, not pattern matching.

## Architecture

```
┌─────────────────────────────────────────────────┐
│                  Agent Layer                      │
│  (LLM for parsing clinical notes & explanation)   │
│  PathwayParser → EHRIngestion → Explanation       │
├─────────────────────────────────────────────────┤
│              Reasoning Engine (deterministic)      │
│  ┌────────────┐ ┌──────────┐ ┌───────────────┐   │
│  │  Graph      │ │ Allen's  │ │ Forward-Chain │   │
│  │  Alignment  │ │ Temporal │ │ Rule Engine   │   │
│  │  (SNOMED)   │ │ Algebra  │ │ (48 rules)    │   │
│  └────────────┘ └──────────┘ └───────────────┘   │
├─────────────────────────────────────────────────┤
│              Knowledge Graph (NetworkX)            │
│  PathwayGraph ←→ PatientJourneyGraph              │
├─────────────────────────────────────────────────┤
│           Clinical Ontology (OWL 2 DL)            │
│  SNOMED subset · ICD-10 mappings · Contraindications │
└─────────────────────────────────────────────────┘
```

### How a Request Flows

1. **Input**: Structured patient events (JSON) or free-text clinical notes
2. **EHR Ingestion**: Converts input into a `PatientJourneyGraph` (directed graph of clinical events)
3. **Graph Alignment**: Matches patient events to pathway steps using SNOMED code subsumption, event type, and description similarity
4. **Missing/Extra Step Detection**: Finds mandatory pathway steps the patient didn't receive, and unrecognized procedures
5. **Temporal Constraint Checking**: Uses Allen's Interval Algebra to verify timing (e.g., "antibiotics within 60 min of sepsis recognition")
6. **Contraindication Checking**: OWL ontology verifies no unsafe medications were given for the patient's conditions
7. **Rule Engine**: 48 forward-chaining clinical rules fire against the working memory
8. **Scoring & Causal Analysis**: Each deviation gets a severity score (0-1) and root cause explanation
9. **Output**: `DeviationReport` with compliance score, deviations list, and optional LLM-generated narrative

## Supported Pathways

| Pathway | Events | Temporal Constraints | Clinical Rules |
|---------|--------|---------------------|---------------|
| **Sepsis** (SEP-1) | 9 | 6+ (e.g., antibiotics within 60 min) | ~16 |
| **Stroke** (acute ischemic) | 10 | door-to-needle time constraints | ~16 |
| **Diabetes** (Type 2 management) | 12 | HbA1c-driven treatment escalation | ~16 |

## Project Structure

```
medical_reasoning/
├── ontology/               # SNOMED subset, ICD-10 mappings, contraindication rules
├── knowledge_graph/        # Graph models, PathwayGraph, PatientJourneyGraph
├── reasoning/
│   ├── deviation/          # Graph alignment, detector pipeline, scoring, causal analysis
│   ├── temporal/           # Allen's Interval Algebra, constraint checker
│   ├── ontological/        # Contraindication checker
│   └── rules/              # Forward-chaining rule engine, 48 clinical rules
├── agents/                 # LLM-powered agents (parsing, ingestion, explanation, coordinator)
├── pathways/               # Pre-built pathway definitions (sepsis, stroke, diabetes)
├── fhir/                   # FHIR R4 resource converters
├── evaluation/             # 32 YAML test scenarios, benchmark runner, metrics
├── visualization/          # Timeline charts, pathway diagrams, HTML reports
├── web/
│   ├── api/                # FastAPI REST API (9 endpoints)
│   └── dashboard/          # Streamlit multi-page dashboard
├── config/                 # Configuration and settings
├── tests/                  # 142 tests across all layers
├── docs/                   # Architecture, ontology design, temporal reasoning docs
├── __main__.py             # CLI entry point
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml
```

## Quick Start

```bash
# Clone and install
git clone <repo-url>
cd medical_reasoning
pip install -e ".[all]"

# Copy env and add your Anthropic API key (optional — only needed for LLM features)
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY

# Run tests
pytest tests/ -q

# Start the REST API
python -m medical_reasoning api

# Start the Streamlit dashboard
python -m medical_reasoning dashboard

# Or use Docker
docker-compose up
```

## REST API

Base URL: `http://localhost:8000`
Swagger docs: `http://localhost:8000/docs`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/health` | GET | Health check (LLM status, pathway count) |
| `/api/v1/pathways` | GET | List available pathways |
| `/api/v1/pathways/{id}` | GET | Pathway detail with events and edges |
| `/api/v1/analyze` | POST | Analyze structured patient events |
| `/api/v1/analyze/text` | POST | Analyze clinical notes text (requires LLM) |
| `/api/v1/report/{id}/html` | GET | HTML deviation report |
| `/api/v1/report/{id}/timeline` | GET | Timeline PNG image |
| `/api/v1/scenarios` | GET | List 32 evaluation scenarios |
| `/api/v1/scenarios/{id}/run` | POST | Run a scenario |

### Example: Analyze Patient Events

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "pathway_id": "sepsis",
    "patient_id": "P-1001",
    "events": [
      {
        "event_id": "e1",
        "event_type": "assessment",
        "snomed_code": "301001",
        "description": "Sepsis screening",
        "timestamp": "2025-01-15T08:00:00"
      },
      {
        "event_id": "e2",
        "event_type": "medication_administration",
        "snomed_code": "401001",
        "description": "Broad-spectrum antibiotic",
        "timestamp": "2025-01-15T09:30:00"
      }
    ],
    "patient_conditions": ["Sepsis"]
  }'
```

### Example Response

```json
{
  "success": true,
  "analysis_id": "a-12345",
  "pathway_id": "SEP-1",
  "patient_id": "P-1001",
  "compliance_score": 0.45,
  "deviations": [
    {
      "deviation_type": "delayed_step",
      "severity": 0.85,
      "description": "Antibiotic took 90 min but max allowed is 60 min"
    },
    {
      "deviation_type": "missing_step",
      "severity": 0.9,
      "description": "Required pathway step 'Blood culture collection' was not performed"
    }
  ]
}
```

## Streamlit Dashboard

```
http://localhost:8501
```

| Page | Description |
|------|-------------|
| **Analysis** | Paste JSON events or clinical notes, select pathway, run detection |
| **Visualization** | Timeline charts, pathway comparison diagrams, HTML reports |
| **Scenarios** | Browse and run 32 built-in evaluation scenarios |
| **Benchmark** | Run full evaluation suite, view precision/recall/F1 metrics |

## Evaluation

32 YAML scenarios across 3 pathways with expected deviations for validation.

| Metric | Target |
|--------|--------|
| Detection Precision | > 0.90 |
| Detection Recall | > 0.85 |
| F1 Score | > 0.87 |
| Severity MAE | < 0.15 |

```bash
python -m evaluation.benchmark
```

## Configuration

Copy `.env.example` to `.env` and set your Anthropic API key:

```
ANTHROPIC_API_KEY=your-api-key-here
```

The API key is **only needed** for LLM-based features (free-text clinical note parsing, natural language explanations). The core reasoning engine — graph alignment, temporal checking, contraindication detection, rule engine — works entirely without it.

## Tests

```bash
# Run all 142 tests
pytest tests/ -q

# Run specific test suites
pytest tests/test_reasoning/ -q       # Reasoning engine tests
pytest tests/test_agents/ -q          # Agent layer tests
pytest tests/test_web/ -q             # API endpoint tests
pytest tests/test_integration/ -q     # End-to-end pipeline tests
```

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Clinical Ontology** | owlready2 (OWL 2 DL) |
| **Knowledge Graph** | NetworkX |
| **Temporal Reasoning** | Allen's Interval Algebra (custom) |
| **Rule Engine** | Forward-chaining (custom, 48 rules) |
| **REST API** | FastAPI + Uvicorn |
| **Dashboard** | Streamlit |
| **LLM** | Anthropic Claude (parsing/explanation only) |
| **Data Models** | Pydantic v2 |
| **FHIR** | fhir.resources (R4) |

## License

MIT
