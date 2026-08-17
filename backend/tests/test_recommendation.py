"""
backend/tests/test_recommendation.py

Tests for GET /api/stores/{store_id}/recommendation endpoint.
Verifies integration across: Store -> Inventory -> Phase 3 XGBoost -> Phase 4 Optimizer -> Database.
"""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig
from backend.app.models.recommendation import ReorderRecommendation


def test_recommendation_store_not_found(client: TestClient):
    """Requesting recommendation for non-existent store returns 404."""
    response = client.get("/api/stores/9999/recommendation")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_recommendation_unconfigured_inventory_returns_400(
    client: TestClient, sample_store: Store
):
    """Requesting recommendation for store without inventory config returns 400 Bad Request."""
    response = client.get(f"/api/stores/{sample_store.store_id}/recommendation")
    assert response.status_code == 400
    assert "inventory configuration" in response.json()["detail"].lower()


def test_recommendation_success(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Generating recommendation for configured store runs Phase 3 forecast and Phase 4 optimizer,
    persists result in DB, and returns structured 200 response matching schema.
    """
    store_id = sample_inventory_config.store_id
    response = client.get(f"/api/stores/{store_id}/recommendation")
    assert response.status_code == 200
    data = response.json()

    # Check required fields in response schema
    assert data["store_id"] == store_id
    assert "forecast_daily_demand" in data
    assert data["forecast_daily_demand"] > 0
    assert "demand_std" in data
    assert data["demand_std"] > 0
    assert "lead_time_demand" in data
    assert "safety_stock" in data
    assert "reorder_point" in data
    assert "inventory_position" in data
    assert "target_stock" in data
    assert "recommended_order_qty" in data
    assert data["decision"] in ("REORDER", "NO_REORDER")
    assert "created_at" in data
    assert "id" in data

    # Verify mathematical consistency
    assert data["inventory_position"] == 1500.0  # 1200 + 300
    assert data["reorder_point"] >= data["lead_time_demand"]
    assert data["recommended_order_qty"] >= 0

    # Verify record was persisted in database
    saved_rec = (
        db_session.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .first()
    )
    assert saved_rec is not None
    assert saved_rec.id == data["id"]
    assert saved_rec.decision == data["decision"]


def test_recommendation_reorder_decision_triggers_correctly(
    client: TestClient,
    sample_store: Store,
):
    """Test reorder triggers when stock is very low vs when stock is abundant."""
    store_id = sample_store.store_id

    # 1. Low inventory -> Should trigger REORDER
    client.put(
        f"/api/stores/{store_id}/inventory",
        json={
            "current_inventory": 50.0,
            "on_order_inventory": 0.0,
            "lead_time_days": 7.0,
            "service_level": 0.95,
            "review_period_days": 7.0,
        },
    )
    res_low = client.get(f"/api/stores/{store_id}/recommendation").json()
    assert res_low["decision"] == "REORDER"
    assert res_low["recommended_order_qty"] > 0

    # 2. High inventory -> Should trigger NO_REORDER
    client.put(
        f"/api/stores/{store_id}/inventory",
        json={
            "current_inventory": 500000.0,
            "on_order_inventory": 10000.0,
            "lead_time_days": 7.0,
            "service_level": 0.95,
            "review_period_days": 7.0,
        },
    )
    res_high = client.get(f"/api/stores/{store_id}/recommendation").json()
    assert res_high["decision"] == "NO_REORDER"
    assert res_high["recommended_order_qty"] == 0.0


def test_get_latest_recommendation_not_found(client: TestClient, sample_store: Store):
    """When no recommendation has been evaluated for a store, GET /recommendation/latest returns 404."""
    response = client.get(f"/api/stores/{sample_store.store_id}/recommendation/latest")
    assert response.status_code == 404
    assert "no saved recommendation" in response.json()["detail"].lower()


def test_evaluate_store_recommendation_and_get_latest(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    POST /api/stores/{store_id}/evaluate explicitly creates exactly one recommendation record.
    GET /api/stores/{store_id}/recommendation/latest retrieves it without creating duplicate records.
    """
    store_id = sample_inventory_config.store_id

    # 1. Count records before evaluation
    initial_count = (
        db_session.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .count()
    )

    # 2. Call POST /evaluate
    post_res = client.post(f"/api/stores/{store_id}/evaluate")
    assert post_res.status_code == 200
    data = post_res.json()
    assert data["store_id"] == store_id

    # Count records after evaluation -> exactly +1
    after_eval_count = (
        db_session.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .count()
    )
    assert after_eval_count == initial_count + 1

    # 3. Call GET /latest multiple times -> count should NOT increase
    get_res1 = client.get(f"/api/stores/{store_id}/recommendation/latest")
    assert get_res1.status_code == 200
    assert get_res1.json()["id"] == data["id"]

    get_res2 = client.get(f"/api/stores/{store_id}/recommendation/latest")
    assert get_res2.status_code == 200
    assert get_res2.json()["id"] == data["id"]

    final_count = (
        db_session.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .count()
    )
    assert final_count == after_eval_count

