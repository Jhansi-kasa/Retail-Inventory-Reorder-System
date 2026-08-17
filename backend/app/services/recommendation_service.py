"""
backend/app/services/recommendation_service.py

Reorder recommendation orchestration service connecting:
Store -> Inventory Config -> Phase 3 Forecast -> Phase 4 Optimizer -> Database.
"""
import logging
from typing import List, Optional
from sqlalchemy.orm import Session

from backend.app.models.recommendation import ReorderRecommendation
from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig
from backend.app.services.ml_client import ml_client
from ml.src.inventory_optimizer import optimize_inventory

logger = logging.getLogger(__name__)


# Documented standard defaults for retail store replenishment
DEFAULT_INVENTORY_CONFIG = {
    "lead_time_days": 7.0,
    "service_level": 0.95,
    "review_period_days": 7.0,
}


def get_or_create_default_inventory_config(
    db: Session,
    store_id: int,
) -> InventoryConfig:
    """
    Retrieve existing inventory configuration or automatically create and persist
    a configuration derived from the store's simulated forecast demand.
    Preserves any existing user customizations (where is_customized=1).
    """
    inv_config = (
        db.query(InventoryConfig).filter(InventoryConfig.store_id == store_id).first()
    )
    if not inv_config:
        from backend.app.models.simulation import InventorySimulationState
        sim_state = (
            db.query(InventorySimulationState)
            .filter(InventorySimulationState.store_id == store_id)
            .first()
        )
        if sim_state:
            starting_stock = int(round(float(sim_state.current_stock)))
            incoming_stock = int(round(float(sim_state.incoming_stock)))
        else:
            forecast_daily_demand, demand_std = ml_client.predict_demand_and_std(store_id)
            starting_stock = int(round(max(100.0, 5.0 * float(forecast_daily_demand))))
            incoming_stock = 0

        logger.info(
            f"No existing inventory config found for store {store_id}. "
            f"Creating dynamic inventory config with starting stock {starting_stock}."
        )
        inv_config = InventoryConfig(
            store_id=store_id,
            current_inventory=starting_stock,
            on_order_inventory=incoming_stock,
            lead_time_days=7.0,
            service_level=0.95,
            review_period_days=7.0,
            is_customized=0,
        )
        db.add(inv_config)
        db.commit()
        db.refresh(inv_config)
    return inv_config


def generate_recommendation_for_store(
    db: Session,
    store_id: int,
    auto_provision_defaults: bool = False,
) -> ReorderRecommendation:
    """
    Generate, persist, and return an inventory replenishment recommendation for a store.
    Uses saved simulated Current Stock and Incoming Stock as the single source of truth.
    Stock Position = Current Stock + Incoming Stock.
    """
    # 1. Load store
    store = db.query(Store).filter(Store.store_id == store_id).first()
    if not store:
        raise LookupError(f"Store with ID {store_id} not found.")

    # 2. Check simulation state and inventory configuration
    from backend.app.models.simulation import InventorySimulationState
    sim_state = (
        db.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )

    if auto_provision_defaults:
        inv_config = get_or_create_default_inventory_config(db, store_id)
    else:
        inv_config = (
            db.query(InventoryConfig).filter(InventoryConfig.store_id == store_id).first()
        )
        if not inv_config:
            if sim_state:
                inv_config = InventoryConfig(
                    store_id=store_id,
                    current_inventory=sim_state.current_stock,
                    on_order_inventory=sim_state.incoming_stock,
                    lead_time_days=7.0,
                    service_level=0.95,
                    review_period_days=7.0,
                    is_customized=0,
                )
                db.add(inv_config)
                db.commit()
                db.refresh(inv_config)
            else:
                raise ValueError(
                    f"No inventory configuration found for store {store_id}. "
                    f"Please configure inventory parameters first."
                )

    # Use simulated Current Stock and Incoming Stock when available, or model-initialized stock if not customized
    if sim_state:
        current_inv = float(sim_state.current_stock)
        on_order_inv = float(sim_state.incoming_stock)
        inv_config.current_inventory = current_inv
        inv_config.on_order_inventory = on_order_inv
    elif inv_config.is_customized == 0 and inv_config.current_inventory == 1200.0:
        # Auto-migrate stale 1200 default to ML prediction
        forecast_daily_demand, _ = ml_client.predict_demand_and_std(store_id)
        current_inv = float(int(round(max(100.0, 5.0 * float(forecast_daily_demand)))))
        on_order_inv = 0.0
        inv_config.current_inventory = current_inv
        inv_config.on_order_inventory = on_order_inv
        db.commit()
    else:
        current_inv = float(inv_config.current_inventory)
        on_order_inv = float(inv_config.on_order_inventory)

    lead_time_days = float(inv_config.lead_time_days)
    service_level = float(inv_config.service_level)
    review_period_days = float(inv_config.review_period_days)

    # 3 & 4. Demand forecast and historical demand standard deviation
    forecast_daily_demand, demand_std = ml_client.predict_demand_and_std(store_id)

    # 5. Run Phase 4 inventory optimizer (Stock Position = current_inv + on_order_inv)
    opt_result = optimize_inventory(
        current_inventory=current_inv,
        on_order_inventory=on_order_inv,
        lead_time_days=lead_time_days,
        service_level=service_level,
        review_period_days=review_period_days,
        forecast_daily_demand=float(forecast_daily_demand),
        demand_std=float(demand_std),
        store_id=int(store_id),
    )

    stock_pos = int(round(current_inv + on_order_inv))

    # 6. Save recommendation in DB
    recommendation = ReorderRecommendation(
        store_id=int(store_id),
        forecast_daily_demand=float(round(opt_result.forecast_daily_demand, 4)),
        demand_std=float(round(opt_result.demand_std, 4)),
        lead_time_demand=float(round(opt_result.lead_time_demand, 2)),
        safety_stock=float(round(opt_result.safety_stock, 2)),
        reorder_point=float(round(opt_result.reorder_point, 2)),
        inventory_position=stock_pos,
        target_stock=float(round(opt_result.target_stock, 2)),
        recommended_order_qty=int(round(max(0, opt_result.recommended_order_qty))),
        decision=str(opt_result.decision.value),
    )
    db.add(recommendation)

    # Sync simulation state if present
    if sim_state:
        sim_state.inventory_position = stock_pos
        sim_state.reorder_point = float(round(opt_result.reorder_point, 2))
        sim_state.safety_stock = float(round(opt_result.safety_stock, 2))
        sim_state.target_stock = float(round(opt_result.target_stock, 2))
        sim_state.decision = str(opt_result.decision.value)

    db.commit()
    db.refresh(recommendation)

    logger.info(
        f"Generated and saved recommendation #{recommendation.id} for store {store_id}: "
        f"StockPosition={stock_pos} (Current={current_inv} + Incoming={on_order_inv}), "
        f"Decision={recommendation.decision}, ROP={recommendation.reorder_point}, "
        f"OrderQty={recommendation.recommended_order_qty}"
    )

    return recommendation


def get_latest_recommendation_for_store(
    db: Session,
    store_id: int,
) -> Optional[ReorderRecommendation]:
    """Retrieve the latest saved recommendation for a specific store from database."""
    return (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .order_by(ReorderRecommendation.created_at.desc(), ReorderRecommendation.id.desc())
        .first()
    )


def get_recommendations_for_store(
    db: Session,
    store_id: int,
    limit: int = 50,
) -> List[ReorderRecommendation]:
    """Retrieve historical recommendations generated for a specific store."""
    return (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.store_id == store_id)
        .order_by(ReorderRecommendation.created_at.desc())
        .limit(limit)
        .all()
    )


def get_all_recommendations(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    store_id: Optional[int] = None,
    decision: Optional[str] = None,
) -> List[ReorderRecommendation]:
    """Retrieve all historical recommendations with optional store and decision filters."""
    query = db.query(ReorderRecommendation)
    if store_id is not None:
        query = query.filter(ReorderRecommendation.store_id == store_id)
    if decision:
        query = query.filter(ReorderRecommendation.decision == decision.upper())
    return (
        query.order_by(ReorderRecommendation.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def count_all_recommendations(
    db: Session,
    store_id: Optional[int] = None,
    decision: Optional[str] = None,
) -> int:
    """Return total count of historical recommendations matching filters."""
    query = db.query(ReorderRecommendation)
    if store_id is not None:
        query = query.filter(ReorderRecommendation.store_id == store_id)
    if decision:
        query = query.filter(ReorderRecommendation.decision == decision.upper())
    return query.count()


def get_network_summary(
    db: Session,
    store_type: Optional[str] = None,
    assortment: Optional[str] = None,
) -> dict:
    """
    Compute lightweight network-level KPI aggregates from the LATEST recommendation
    for each store. Supports optional Store Type and Assortment filters.
    Never returns individual store records — only aggregated scalar values.
    """
    from sqlalchemy import func

    # Sub-query: latest recommendation id per store
    latest_subq = (
        db.query(
            ReorderRecommendation.store_id,
            func.max(ReorderRecommendation.id).label("max_id"),
        )
        .group_by(ReorderRecommendation.store_id)
        .subquery()
    )

    # Join to get latest recs
    base_query = (
        db.query(ReorderRecommendation)
        .join(
            latest_subq,
            (ReorderRecommendation.store_id == latest_subq.c.store_id)
            & (ReorderRecommendation.id == latest_subq.c.max_id),
        )
    )

    # Apply store type / assortment filters via Store join
    if store_type or assortment:
        base_query = base_query.join(
            Store, Store.store_id == ReorderRecommendation.store_id
        )
        if store_type:
            base_query = base_query.filter(Store.store_type == store_type.lower())
        if assortment:
            base_query = base_query.filter(Store.assortment == assortment.lower())

    latest_recs = base_query.all()

    total_stores_in_db = db.query(Store).count()
    evaluated_count = len(latest_recs)
    reorder_count = sum(1 for r in latest_recs if r.decision == "REORDER")
    healthy_count = evaluated_count - reorder_count
    total_order_units = sum(r.recommended_order_qty or 0.0 for r in latest_recs)
    avg_daily_demand = (
        sum(r.forecast_daily_demand or 0.0 for r in latest_recs) / evaluated_count
        if evaluated_count > 0 else 0.0
    )
    avg_inventory_position = (
        sum(r.inventory_position or 0.0 for r in latest_recs) / evaluated_count
        if evaluated_count > 0 else 0.0
    )
    avg_target_stock = (
        sum(r.target_stock or 0.0 for r in latest_recs) / evaluated_count
        if evaluated_count > 0 else 0.0
    )
    avg_reorder_point = (
        sum(r.reorder_point or 0.0 for r in latest_recs) / evaluated_count
        if evaluated_count > 0 else 0.0
    )
    reorder_pct = (
        round(reorder_count / evaluated_count * 100.0, 1)
        if evaluated_count > 0 else 0.0
    )

    # Sample store chart data (up to 20 stores, ordered by store_id for chart visual)
    sample_chart = [
        {
            "store_id": r.store_id,
            "inventory_position": round(r.inventory_position or 0.0),
            "reorder_point": round(r.reorder_point or 0.0),
            "target_stock": round(r.target_stock or 0.0),
            "decision": r.decision,
        }
        for r in sorted(latest_recs, key=lambda x: x.store_id)[:20]
    ]

    return {
        "total_stores_in_db": total_stores_in_db,
        "evaluated_stores": evaluated_count,
        "reorder_count": reorder_count,
        "healthy_count": healthy_count,
        "total_order_units": int(round(total_order_units)),
        "avg_daily_demand": round(avg_daily_demand, 2),
        "avg_inventory_position": round(avg_inventory_position, 2),
        "avg_target_stock": round(avg_target_stock, 2),
        "avg_reorder_point": round(avg_reorder_point, 2),
        "reorder_pct": reorder_pct,
        "filter_store_type": store_type or None,
        "filter_assortment": assortment or None,
        "sample_chart_stores": sample_chart,
    }


import uuid
import threading
from backend.app.schemas.recommendation import ReorderRecommendationResponse

# In-memory status tracker for asynchronous batch jobs
_BATCH_JOBS_LOCK = threading.Lock()
_BATCH_JOBS = {}
# Overrideable session factory — set to TestingSessionLocal in tests to use in-memory SQLite
_TEST_SESSION_FACTORY = None


def start_async_batch_evaluation(db_session_factory=None) -> dict:
    """
    Start an asynchronous batch evaluation job across all registered stores.

    If a batch job is already running or pending, raises RuntimeError to prevent duplicate jobs.
    Returns immediately with job_id, status='running', and total_stores count.
    """
    if db_session_factory is None:
        if _TEST_SESSION_FACTORY is not None:
            db_session_factory = _TEST_SESSION_FACTORY
        else:
            from backend.app.core.database import SessionLocal
            db_session_factory = SessionLocal

    with _BATCH_JOBS_LOCK:
        # Check if any job is currently running or pending
        for jid, job in _BATCH_JOBS.items():
            if job["status"] in ("pending", "running"):
                raise RuntimeError("A batch evaluation job is already in progress.")

        # Determine total stores using a temporary session
        db = db_session_factory()
        try:
            total_stores = db.query(Store).count()
        finally:
            db.close()

        job_id = str(uuid.uuid4())
        job_state = {
            "job_id": job_id,
            "status": "running",
            "total_stores": total_stores,
            "evaluated_count": 0,
            "skipped_count": 0,
            "failed_count": 0,
            "progress_percentage": 0.0,
            "results": [],
            "error_message": None,
        }
        _BATCH_JOBS[job_id] = job_state

    # Launch background thread for computation
    thread = threading.Thread(
        target=_run_batch_evaluation_worker,
        args=(job_id, db_session_factory),
        daemon=True,
    )
    thread.start()

    return {
        "job_id": job_id,
        "status": "running",
        "total_stores": total_stores,
    }


def get_batch_job_status(job_id: str) -> Optional[dict]:
    """Retrieve status, progress percentage, and results for a given job_id."""
    with _BATCH_JOBS_LOCK:
        job = _BATCH_JOBS.get(job_id)
        if not job:
            return None
        # Return a copy of job metadata to avoid race conditions
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "total_stores": job["total_stores"],
            "evaluated_count": job["evaluated_count"],
            "skipped_count": job["skipped_count"],
            "failed_count": job["failed_count"],
            "progress_percentage": job["progress_percentage"],
            "results": list(job["results"]),
            "error_message": job["error_message"],
        }


def _run_batch_evaluation_worker(job_id: str, db_session_factory):
    """
    Background worker thread executing optimized batch inventory evaluation.

    Optimizations:
    - Pre-loads all Store records and existing InventoryConfig records in 2 queries.
    - Pre-loads model artifact and feature validation dataset into memory (lazy loaded once).
    - Batch creates missing default InventoryConfig records in a single transaction.
    - Runs Phase 3 forecast + Phase 4 optimizer and converts numpy outputs to native Python types.
    - Updates progress percentage in real time.
    """
    db = db_session_factory()
    try:
        stores = db.query(Store).order_by(Store.store_id).all()
        total_stores = len(stores)

        if total_stores == 0:
            with _BATCH_JOBS_LOCK:
                if job_id in _BATCH_JOBS:
                    _BATCH_JOBS[job_id]["status"] = "completed"
                    _BATCH_JOBS[job_id]["progress_percentage"] = 100.0
            return

        # Pre-query existing InventoryConfig records to avoid N+1 SELECT queries
        existing_configs = {
            c.store_id: c for c in db.query(InventoryConfig).all()
        }

        # Pre-query existing InventorySimulationState records as single source of truth for stock
        from backend.app.models.simulation import InventorySimulationState
        existing_sim_states = {
            s.store_id: s for s in db.query(InventorySimulationState).all()
        }

        # Identify stores needing default inventory configs or auto-correcting uncustomized 1200 defaults
        new_configs = []
        for store in stores:
            s_id = store.store_id
            if s_id not in existing_configs:
                try:
                    sim = existing_sim_states.get(s_id)
                    if sim:
                        starting_stock = int(round(float(sim.current_stock)))
                        incoming_stock = int(round(float(sim.incoming_stock)))
                    else:
                        forecast_demand, _ = ml_client.predict_demand_and_std(int(s_id))
                        starting_stock = int(round(max(100.0, 5.0 * float(forecast_demand))))
                        incoming_stock = 0
                except Exception:
                    starting_stock = 5000
                    incoming_stock = 0

                cfg = InventoryConfig(
                    store_id=s_id,
                    current_inventory=starting_stock,
                    on_order_inventory=incoming_stock,
                    lead_time_days=float(DEFAULT_INVENTORY_CONFIG["lead_time_days"]),
                    service_level=float(DEFAULT_INVENTORY_CONFIG["service_level"]),
                    review_period_days=float(DEFAULT_INVENTORY_CONFIG["review_period_days"]),
                    is_customized=0,
                )
                db.add(cfg)
            else:
                # Existing config: check if it's an uncustomized stale 1200 config needing auto-update
                cfg = existing_configs[s_id]
                if getattr(cfg, "is_customized", 0) == 0 and cfg.current_inventory == 1200.0:
                    try:
                        sim = existing_sim_states.get(s_id)
                        if sim:
                            cfg.current_inventory = float(int(round(float(sim.current_stock))))
                            cfg.on_order_inventory = float(int(round(float(sim.incoming_stock))))
                        else:
                            forecast_demand, _ = ml_client.predict_demand_and_std(int(s_id))
                            cfg.current_inventory = float(int(round(max(100.0, 5.0 * float(forecast_demand)))))
                            cfg.on_order_inventory = 0.0
                    except Exception:
                        pass

        db.commit()
        # Refresh map with all configs
        existing_configs = {c.store_id: c for c in db.query(InventoryConfig).all()}

        # Ensure ML model & datasets are warmed up / cached in memory
        _ = ml_client.model
        _ = ml_client.feature_cols
        _ = ml_client.features_val_df
        _ = ml_client.sales_history_df

        evaluated_count = 0
        skipped_count = 0
        failed_count = 0

        for idx, store in enumerate(stores, start=1):
            store_id = int(store.store_id)
            inv_config = existing_configs.get(store_id)
            sim_state = existing_sim_states.get(store_id)

            if not inv_config:
                skipped_count += 1
                item_result = {
                    "store_id": store_id,
                    "status": "skipped",
                    "message": f"Store {store_id} has no inventory configuration.",
                    "recommendation": None,
                }
            else:
                try:
                    # 1 & 2. Forecast & variability
                    forecast_daily_demand, demand_std = ml_client.predict_demand_and_std(store_id)

                    # Determine authoritative stock values (simulation state > config)
                    if sim_state:
                        cur_stock = float(sim_state.current_stock)
                        inc_stock = float(sim_state.incoming_stock)
                    else:
                        cur_stock = float(inv_config.current_inventory)
                        inc_stock = float(inv_config.on_order_inventory)

                    # 3. Phase 4 optimizer
                    opt_result = optimize_inventory(
                        current_inventory=cur_stock,
                        on_order_inventory=inc_stock,
                        lead_time_days=float(inv_config.lead_time_days),
                        service_level=float(inv_config.service_level),
                        review_period_days=float(inv_config.review_period_days),
                        forecast_daily_demand=float(forecast_daily_demand),
                        demand_std=float(demand_std),
                        store_id=store_id,
                    )

                    # 4. Convert numpy values to native Python types
                    cur_stock_int = int(round(cur_stock))
                    inc_stock_int = int(round(inc_stock))
                    stock_pos_int = cur_stock_int + inc_stock_int
                    rec = ReorderRecommendation(
                        store_id=store_id,
                        forecast_daily_demand=float(round(opt_result.forecast_daily_demand, 4)),
                        demand_std=float(round(opt_result.demand_std, 4)),
                        lead_time_demand=float(round(opt_result.lead_time_demand, 2)),
                        safety_stock=float(round(opt_result.safety_stock, 2)),
                        reorder_point=float(round(opt_result.reorder_point, 2)),
                        inventory_position=stock_pos_int,
                        target_stock=float(round(opt_result.target_stock, 2)),
                        recommended_order_qty=int(round(max(0, opt_result.recommended_order_qty))),
                        decision=str(opt_result.decision.value),
                    )
                    db.add(rec)
                    db.commit()
                    db.refresh(rec)

                    rec_response = ReorderRecommendationResponse.model_validate(rec)
                    evaluated_count += 1
                    item_result = {
                        "store_id": store_id,
                        "status": "success",
                        "message": None,
                        "recommendation": rec_response,
                    }
                except Exception as exc:
                    db.rollback()
                    logger.exception(f"Error evaluating store {store_id} in background batch: {exc}")
                    failed_count += 1
                    item_result = {
                        "store_id": store_id,
                        "status": "failed",
                        "message": str(exc),
                        "recommendation": None,
                    }

            # Real-time progress update
            progress = round((idx / total_stores) * 100.0, 1)
            with _BATCH_JOBS_LOCK:
                if job_id in _BATCH_JOBS:
                    _BATCH_JOBS[job_id]["evaluated_count"] = evaluated_count
                    _BATCH_JOBS[job_id]["skipped_count"] = skipped_count
                    _BATCH_JOBS[job_id]["failed_count"] = failed_count
                    _BATCH_JOBS[job_id]["progress_percentage"] = progress
                    _BATCH_JOBS[job_id]["results"].append(item_result)

        with _BATCH_JOBS_LOCK:
            if job_id in _BATCH_JOBS:
                _BATCH_JOBS[job_id]["status"] = "completed"
                _BATCH_JOBS[job_id]["progress_percentage"] = 100.0
        logger.info(f"Batch evaluation job {job_id} completed successfully for {total_stores} stores.")

    except Exception as global_exc:
        logger.exception(f"Global failure in batch worker job {job_id}: {global_exc}")
        with _BATCH_JOBS_LOCK:
            if job_id in _BATCH_JOBS:
                _BATCH_JOBS[job_id]["status"] = "failed"
                _BATCH_JOBS[job_id]["error_message"] = str(global_exc)
    finally:
        db.close()



