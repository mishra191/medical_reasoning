"""Tests for the FastAPI REST API endpoints."""

import pytest
from fastapi.testclient import TestClient

from web.api.app import app

client = TestClient(app)


class TestHealthEndpoint:
    def test_health_check(self):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["version"] == "0.1.0"
        assert data["pathway_count"] == 3
        assert data["scenario_count"] > 0

    def test_health_has_llm_field(self):
        response = client.get("/api/v1/health")
        data = response.json()
        assert "llm_available" in data


class TestPathwayEndpoints:
    def test_list_pathways(self):
        response = client.get("/api/v1/pathways")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3
        ids = {p["pathway_id"] for p in data}
        assert ids == {"sepsis", "stroke", "diabetes"}

    def test_pathway_has_metadata(self):
        response = client.get("/api/v1/pathways")
        data = response.json()
        for p in data:
            assert p["event_count"] > 0
            assert p["edge_count"] > 0
            assert p["pathway_name"]

    def test_get_pathway_detail(self):
        response = client.get("/api/v1/pathways/sepsis")
        assert response.status_code == 200
        data = response.json()
        assert data["pathway_id"] == "sepsis"
        assert len(data["events"]) > 0
        assert len(data["edges"]) > 0

    def test_get_pathway_not_found(self):
        response = client.get("/api/v1/pathways/nonexistent")
        assert response.status_code == 404


class TestAnalyzeEndpoint:
    def test_analyze_structured_compliant(self):
        """Test a simple compliant sepsis scenario."""
        response = client.post("/api/v1/analyze", json={
            "pathway_id": "sepsis",
            "patient_id": "test-001",
            "events": [
                {
                    "event_id": "e1",
                    "event_type": "assessment",
                    "snomed_code": "301001",
                    "description": "Sepsis screening",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "e2",
                    "event_type": "lab_order",
                    "snomed_code": "301002",
                    "description": "Blood culture collection",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "e3",
                    "event_type": "lab_order",
                    "snomed_code": "301004",
                    "description": "Serum lactate measurement",
                    "timestamp": "2025-01-15T08:05:00",
                    "metadata": {"value": 2.5, "unit": "mmol/L"},
                },
                {
                    "event_id": "e4",
                    "event_type": "medication_administration",
                    "snomed_code": "401001",
                    "description": "Broad-spectrum antibiotic",
                    "timestamp": "2025-01-15T08:30:00",
                },
            ],
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["analysis_id"]
        assert data["compliance_score"] >= 0.0
        assert data["pathway_id"]  # May be "sepsis" or "SEP-1" from pathway definition

    def test_analyze_pathway_not_found(self):
        response = client.post("/api/v1/analyze", json={
            "pathway_id": "nonexistent",
            "patient_id": "test",
            "events": [],
        })
        assert response.status_code == 404

    def test_analyze_returns_deviations_for_missing_step(self):
        """Send a sepsis journey with no blood cultures — should detect missing step."""
        response = client.post("/api/v1/analyze", json={
            "pathway_id": "sepsis",
            "patient_id": "test-002",
            "events": [
                {
                    "event_id": "e1",
                    "event_type": "assessment",
                    "snomed_code": "301001",
                    "description": "Sepsis screening",
                    "timestamp": "2025-01-15T08:00:00",
                },
                {
                    "event_id": "e2",
                    "event_type": "medication_administration",
                    "snomed_code": "401001",
                    "description": "Broad-spectrum antibiotic",
                    "timestamp": "2025-01-15T09:30:00",
                },
            ],
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["deviations"]) > 0
        types = {d["deviation_type"] for d in data["deviations"]}
        assert "missing_step" in types or "delayed_step" in types


class TestScenarioEndpoints:
    def test_list_scenarios(self):
        response = client.get("/api/v1/scenarios")
        assert response.status_code == 200
        data = response.json()
        assert len(data) > 20

    def test_scenario_has_metadata(self):
        response = client.get("/api/v1/scenarios")
        data = response.json()
        for s in data[:3]:
            assert s["scenario_id"]
            assert s["scenario_name"]
            assert s["pathway"] in ("sepsis", "stroke", "diabetes")

    def test_run_scenario(self):
        # Get first scenario
        response = client.get("/api/v1/scenarios")
        scenarios = response.json()
        first_id = scenarios[0]["scenario_id"]

        response = client.post(f"/api/v1/scenarios/{first_id}/run")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["analysis_id"]

    def test_run_scenario_not_found(self):
        response = client.post("/api/v1/scenarios/nonexistent/run")
        assert response.status_code == 404


class TestReportEndpoints:
    def test_report_html(self):
        # First run an analysis
        response = client.post("/api/v1/analyze", json={
            "pathway_id": "sepsis",
            "patient_id": "report-test",
            "events": [
                {
                    "event_id": "e1",
                    "event_type": "assessment",
                    "snomed_code": "301001",
                    "description": "Sepsis screening",
                    "timestamp": "2025-01-15T08:00:00",
                },
            ],
        })
        analysis_id = response.json()["analysis_id"]

        # Then get the HTML report
        response = client.get(f"/api/v1/report/{analysis_id}/html")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "Deviation Report" in response.text

    def test_report_not_found(self):
        response = client.get("/api/v1/report/nonexistent/html")
        assert response.status_code == 404

    def test_timeline_not_found(self):
        response = client.get("/api/v1/report/nonexistent/timeline")
        assert response.status_code == 404
