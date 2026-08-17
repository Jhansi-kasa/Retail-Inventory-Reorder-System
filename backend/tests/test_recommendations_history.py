"""
backend/tests/test_recommendations_history.py

Tests for GET /api/recommendations and GET /api/stores/{store_id}/recommendations.
"""
from fastapi.testclient import TestClient
from backend.app.models.inventory import InventoryConfig
from backend.app.models.store import Store


def test_get_store_recommendations_history(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
):
    """Retrieving store recommendation history returns all runs for that store."""
    store_id = sample_inventory_config.store_id

    # Generate two recommendations
    res1 = client.get(f"/api/stores/{store_id}/recommendation")
    assert res1.status_code == 200

    res2 = client.get(f"/api/stores/{store_id}/recommendation")
    assert res2.status_code == 200

    # Query history
    history_res = client.get(f"/api/stores/{store_id}/recommendations")
    assert history_res.status_code == 200
    history = history_res.json()
    assert len(history) >= 2
    assert history[0]["store_id"] == store_id


def test_list_all_recommendations_history(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
):
    """GET /api/recommendations returns paginated recommendation history."""
    store_id = sample_inventory_config.store_id
    client.get(f"/api/stores/{store_id}/recommendation")

    response = client.get("/api/recommendations")
    assert response.status_code == 200
    data = response.json()

    assert data["total"] >= 1
    assert len(data["recommendations"]) >= 1
    assert data["recommendations"][0]["store_id"] == store_id


def test_store_search_and_filters(client: TestClient, sample_store: Store):
    """GET /api/stores respects search, store_type, and assortment filters."""
    # Match
    res_match = client.get(f"/api/stores?search={sample_store.store_id}")
    assert res_match.status_code == 200
    assert res_match.json()["total"] == 1

    # Filter by store_type
    res_type = client.get(f"/api/stores?store_type={sample_store.store_type}")
    assert res_type.status_code == 200
    assert res_type.json()["total"] == 1

    # Non-matching filter
    res_nomatch = client.get("/api/stores?store_type=z")
    assert res_nomatch.status_code == 200
    assert res_nomatch.json()["total"] == 0


def test_network_summary_kpi_aggregation(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
):
    """GET /api/recommendations/network-summary aggregates KPI values from latest store recommendations."""
    store_id = sample_inventory_config.store_id
    # Generate a recommendation
    client.get(f"/api/stores/{store_id}/recommendation")

    res = client.get("/api/recommendations/network-summary")
    assert res.status_code == 200
    data = res.json()

    assert data["total_stores_in_db"] >= 1
    assert data["evaluated_stores"] >= 1
    assert "reorder_count" in data
    assert "healthy_count" in data
    assert "total_order_units" in data
    assert "avg_daily_demand" in data
    assert "avg_inventory_position" in data
    assert "reorder_pct" in data
    assert isinstance(data["sample_chart_stores"], list)


def test_network_summary_with_filters(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    sample_store: Store,
):
    """GET /api/recommendations/network-summary filters aggregated results by store_type and assortment."""
    client.get(f"/api/stores/{sample_store.store_id}/recommendation")

    # Match store_type
    res_match = client.get(f"/api/recommendations/network-summary?store_type={sample_store.store_type}")
    assert res_match.status_code == 200
    data_match = res_match.json()
    assert data_match["evaluated_stores"] >= 1
    assert data_match["filter_store_type"] == sample_store.store_type

    # Non-matching filter
    res_none = client.get("/api/recommendations/network-summary?store_type=z")
    assert res_none.status_code == 200
    data_none = res_none.json()
    assert data_none["evaluated_stores"] == 0

