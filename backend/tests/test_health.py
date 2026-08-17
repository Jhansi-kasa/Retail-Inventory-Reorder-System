"""
backend/tests/test_health.py

Tests for GET /api/health endpoint.
"""
from fastapi.testclient import TestClient


def test_health_check_returns_200(client: TestClient):
    """Health endpoint must return 200 with status ok."""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "app" in data
    assert "environment" in data
    assert "model_loaded" in data
    assert isinstance(data["model_loaded"], bool)
