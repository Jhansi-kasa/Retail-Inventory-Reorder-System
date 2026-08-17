"""
backend/tests/test_stores.py

Tests for store retrieval endpoints:
- GET /api/stores
- GET /api/stores/{store_id}
"""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models.store import Store


def test_list_stores_empty(client: TestClient):
    """Empty database returns total 0 and empty list."""
    response = client.get("/api/stores")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["stores"] == []


def test_list_stores_with_data(client: TestClient, sample_store: Store):
    """Stores in DB are returned in list response."""
    response = client.get("/api/stores")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["stores"]) == 1
    assert data["stores"][0]["store_id"] == sample_store.store_id
    assert data["stores"][0]["store_type"] == sample_store.store_type


def test_get_store_by_id_success(client: TestClient, sample_store: Store):
    """Retrieving an existing store by store_id returns 200 and store fields."""
    response = client.get(f"/api/stores/{sample_store.store_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["store_id"] == sample_store.store_id
    assert data["store_type"] == sample_store.store_type
    assert data["assortment"] == sample_store.assortment
    assert data["competition_distance"] == sample_store.competition_distance
    assert data["promo2"] == sample_store.promo2


def test_get_store_by_id_not_found(client: TestClient):
    """Requesting non-existent store returns 404."""
    response = client.get("/api/stores/9999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()
