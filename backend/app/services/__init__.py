"""
backend/app/services package
"""
from backend.app.services.store_service import (
    get_stores,
    get_store_by_id,
    count_stores,
    seed_stores_if_empty,
)
from backend.app.services.inventory_service import (
    get_inventory_config,
    upsert_inventory_config,
)
from backend.app.services.ml_client import ml_client
from backend.app.services.recommendation_service import (
    generate_recommendation_for_store,
    get_latest_recommendation_for_store,
    get_recommendations_for_store,
    get_all_recommendations,
    count_all_recommendations,
    start_async_batch_evaluation,
    get_batch_job_status,
    get_network_summary,
)
from backend.app.services.inventory_simulator import (
    get_simulation_state,
    initialize_store_simulation,
    advance_store_simulation,
    initialize_all_stores_simulation,
    advance_all_stores_simulation,
    reset_simulation,
    get_store_pending_orders,
    get_store_inventory_history_records,
    get_simulation_summary,
)

__all__ = [
    "get_stores",
    "get_store_by_id",
    "count_stores",
    "seed_stores_if_empty",
    "get_inventory_config",
    "upsert_inventory_config",
    "ml_client",
    "generate_recommendation_for_store",
    "get_latest_recommendation_for_store",
    "get_recommendations_for_store",
    "get_all_recommendations",
    "count_all_recommendations",
    "start_async_batch_evaluation",
    "get_batch_job_status",
    "get_network_summary",
    "get_simulation_state",
    "initialize_store_simulation",
    "advance_store_simulation",
    "initialize_all_stores_simulation",
    "advance_all_stores_simulation",
    "reset_simulation",
    "get_store_pending_orders",
    "get_store_inventory_history_records",
    "get_simulation_summary",
]
