"""
backend/tests/test_inventory.py

Tests for store inventory configuration endpoints:
- GET /api/stores/{store_id}/inventory
- PUT /api/stores/{store_id}/inventory
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig


def test_get_inventory_store_not_found(client: TestClient):
    """GET inventory for a non-existent store returns 404."""
    response = client.get("/api/stores/9999/inventory")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_inventory_not_configured(client: TestClient, sample_store: Store):
    """GET inventory for existing store without configuration returns 404."""
    response = client.get(f"/api/stores/{sample_store.store_id}/inventory")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_inventory_success(
    client: TestClient, sample_inventory_config: InventoryConfig
):
    """GET inventory for configured store returns 200 and valid schema."""
    response = client.get(
        f"/api/stores/{sample_inventory_config.store_id}/inventory"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["store_id"] == sample_inventory_config.store_id
    assert data["current_inventory"] == 1200.0
    assert data["on_order_inventory"] == 300.0
    assert data["lead_time_days"] == 7.0
    assert data["service_level"] == 0.95
    assert data["review_period_days"] == 7.0
    assert "updated_at" in data


def test_put_inventory_create_success(client: TestClient, sample_store: Store):
    """PUT inventory creates configuration when none existed."""
    payload = {
        "current_inventory": 850.0,
        "on_order_inventory": 150.0,
        "lead_time_days": 5.0,
        "service_level": 0.975,
        "review_period_days": 7.0,
    }
    response = client.put(
        f"/api/stores/{sample_store.store_id}/inventory", json=payload
    )
    assert response.status_code == 200
    data = response.json()
    assert data["store_id"] == sample_store.store_id
    assert data["current_inventory"] == 850.0
    assert data["service_level"] == 0.975


def test_put_inventory_update_existing(
    client: TestClient, sample_inventory_config: InventoryConfig
):
    """PUT inventory updates existing configuration."""
    payload = {
        "current_inventory": 2000.0,
        "on_order_inventory": 500.0,
        "lead_time_days": 10.0,
        "service_level": 0.99,
        "review_period_days": 14.0,
    }
    response = client.put(
        f"/api/stores/{sample_inventory_config.store_id}/inventory", json=payload
    )
    assert response.status_code == 200
    data = response.json()
    assert data["store_id"] == sample_inventory_config.store_id
    assert data["current_inventory"] == 2000.0
    assert data["service_level"] == 0.99
    assert data["lead_time_days"] == 10.0


def test_put_inventory_non_existent_store_returns_404(client: TestClient):
    """PUT inventory for non-existent store returns 404."""
    payload = {
        "current_inventory": 500.0,
        "on_order_inventory": 0.0,
        "lead_time_days": 7.0,
        "service_level": 0.95,
        "review_period_days": 7.0,
    }
    response = client.put("/api/stores/9999/inventory", json=payload)
    assert response.status_code == 404


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"current_inventory": -10.0, "on_order_inventory": 0, "lead_time_days": 7, "service_level": 0.95, "review_period_days": 7},
        {"current_inventory": 100.0, "on_order_inventory": -5, "lead_time_days": 7, "service_level": 0.95, "review_period_days": 7},
        {"current_inventory": 100.0, "on_order_inventory": 0, "lead_time_days": 0, "service_level": 0.95, "review_period_days": 7},
        {"current_inventory": 100.0, "on_order_inventory": 0, "lead_time_days": -1, "service_level": 0.95, "review_period_days": 7},
        {"current_inventory": 100.0, "on_order_inventory": 0, "lead_time_days": 7, "service_level": 0.85, "review_period_days": 7},
        {"current_inventory": 100.0, "on_order_inventory": 0, "lead_time_days": 7, "service_level": 0.95, "review_period_days": -2},
    ],
)
def test_put_inventory_validation_errors_return_422(
    client: TestClient, sample_store: Store, bad_payload: dict
):
    """Invalid inventory parameters return 422 Unprocessable Entity."""
    response = client.put(
        f"/api/stores/{sample_store.store_id}/inventory", json=bad_payload
    )
    assert response.status_code == 422
