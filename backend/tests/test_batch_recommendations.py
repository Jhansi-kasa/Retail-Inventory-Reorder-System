"""
backend/tests/test_batch_recommendations.py

Tests for async batch recommendation job creation, progress polling, duplicate job prevention, and store failure handling.
"""
import time
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig
from backend.app.models.recommendation import ReorderRecommendation
from backend.app.services.recommendation_service import _BATCH_JOBS, _BATCH_JOBS_LOCK


def test_batch_job_creation_and_completion(
    client: TestClient,
    db_session: Session,
):
    """
    POST /api/recommendations/batch starts an async job (202 Accepted) returning job_id,
    and GET /api/recommendations/batch/{job_id} tracks progress until completion.
    """
    # Clear in-memory job tracker
    with _BATCH_JOBS_LOCK:
        _BATCH_JOBS.clear()

    store1 = Store(store_id=1, store_type="a", assortment="a", promo2=0)
    store2 = Store(store_id=2, store_type="b", assortment="b", promo2=1)
    db_session.add_all([store1, store2])
    db_session.commit()

    config1 = InventoryConfig(
        store_id=1,
        current_inventory=500.0,
        on_order_inventory=100.0,
        lead_time_days=7.0,
        service_level=0.95,
        review_period_days=7.0,
    )
    db_session.add(config1)
    db_session.commit()

    # 1. Start batch job
    start_resp = client.post("/api/recommendations/batch")
    assert start_resp.status_code == 202
    start_data = start_resp.json()

    job_id = start_data["job_id"]
    assert job_id is not None
    assert start_data["status"] in ("pending", "running")
    assert start_data["total_stores"] == 2

    # 2. Poll status endpoint until completed
    completed = False
    for _ in range(30):
        status_resp = client.get(f"/api/recommendations/batch/{job_id}")
        assert status_resp.status_code == 200
        status_data = status_resp.json()

        assert status_data["job_id"] == job_id
        assert status_data["total_stores"] == 2

        if status_data["status"] == "completed":
            completed = True
            assert status_data["evaluated_count"] == 2
            assert status_data["progress_percentage"] == 100.0
            assert len(status_data["results"]) == 2
            break
        time.sleep(0.2)

    assert completed is True


def test_duplicate_job_prevention(
    client: TestClient,
    db_session: Session,
):
    """
    Starting a second batch job while one is currently in progress returns 409 Conflict.
    """
    with _BATCH_JOBS_LOCK:
        _BATCH_JOBS.clear()
        _BATCH_JOBS["active-job-id"] = {
            "job_id": "active-job-id",
            "status": "running",
            "total_stores": 100,
            "evaluated_count": 10,
            "skipped_count": 0,
            "failed_count": 0,
            "progress_percentage": 10.0,
            "results": [],
            "error_message": None,
        }

    resp = client.post("/api/recommendations/batch")
    assert resp.status_code == 409
    assert "already in progress" in resp.json()["detail"]

    # Clear active job
    with _BATCH_JOBS_LOCK:
        _BATCH_JOBS.clear()


def test_batch_job_status_not_found(client: TestClient):
    """Querying a non-existent job_id returns 404 Not Found."""
    resp = client.get("/api/recommendations/batch/non-existent-id")
    assert resp.status_code == 404


def test_batch_job_handles_individual_store_failure(
    client: TestClient,
    db_session: Session,
):
    """
    Individual store calculation failures are recorded under failed_count without failing the entire batch job.
    """
    with _BATCH_JOBS_LOCK:
        _BATCH_JOBS.clear()

    store1 = Store(store_id=1, store_type="a", assortment="a", promo2=0)
    store2 = Store(store_id=2, store_type="b", assortment="b", promo2=0)
    db_session.add_all([store1, store2])
    db_session.commit()

    # Mock predict_demand_and_std to raise an exception for store 2
    def mock_predict(store_id):
        if store_id == 2:
            raise ValueError("Simulated ML inference failure for store 2")
        return (100.0, 15.0)

    with patch("backend.app.services.recommendation_service.ml_client.predict_demand_and_std", side_effect=mock_predict):
        start_resp = client.post("/api/recommendations/batch")
        assert start_resp.status_code == 202
        job_id = start_resp.json()["job_id"]

        completed = False
        for _ in range(30):
            status_resp = client.get(f"/api/recommendations/batch/{job_id}")
            status_data = status_resp.json()
            if status_data["status"] == "completed":
                completed = True
                assert status_data["evaluated_count"] == 1
                assert status_data["failed_count"] == 1
                results_by_store = {r["store_id"]: r for r in status_data["results"]}
                assert results_by_store[1]["status"] == "success"
                assert results_by_store[2]["status"] == "failed"
                assert "Simulated ML inference failure" in results_by_store[2]["message"]
                break
            time.sleep(0.2)

        assert completed is True


def test_batch_job_unconfigured_store_initializes_from_ml_prediction(
    client: TestClient,
    db_session: Session,
):
    """
    Unconfigured store evaluated during batch job gets stock initialized as max(100, 5 * predicted_demand),
    and does NOT default to 1200.
    """
    with _BATCH_JOBS_LOCK:
        _BATCH_JOBS.clear()

    # Create Store 1 with NO InventoryConfig
    store1 = Store(store_id=1, store_type="a", assortment="a", promo2=0)
    db_session.add(store1)
    db_session.commit()

    start_resp = client.post("/api/recommendations/batch")
    assert start_resp.status_code == 202
    job_id = start_resp.json()["job_id"]

    for _ in range(30):
        status_resp = client.get(f"/api/recommendations/batch/{job_id}")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        if status_data["status"] == "completed":
            break
        time.sleep(0.2)

    # Verify recommendation position is approx 5 * predicted_demand (~27,974) and NOT 1200 or 1500
    rec_res = client.get("/api/stores/1/recommendation/latest")
    assert rec_res.status_code == 200
    rec = rec_res.json()
    assert rec["inventory_position"] > 10000.0
    assert rec["inventory_position"] != 1200.0
    assert rec["inventory_position"] != 1500.0



