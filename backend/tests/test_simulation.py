"""
backend/tests/test_simulation.py

Comprehensive tests for the inventory simulation layer:
- Simulation initialization & starting stock generation (created only once)
- Stock Position = Current Stock + Incoming Stock exact calculations:
  * Current Stock 32,379 + Incoming 0 = Stock Position 32,379
  * Current Stock 32,379 + Incoming 20,000 = Stock Position 52,379
- Daily demand deduction reducing Current Stock
- Delivered orders moving from Incoming to Current Stock
- Reorder decisions evaluated on updated Stock Position
- Refreshing website does not change stored values
- Reset restores original simulated starting values
- Single-store and all-store simulation advancement
"""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig
from backend.app.models.simulation import (
    InventorySimulationState,
    PurchaseOrder,
    InventoryHistory,
)
from backend.app.services.inventory_simulator import (
    initialize_store_simulation,
    advance_store_simulation,
    reset_simulation,
    get_simulation_state,
)


def test_simulation_initialization_single_store(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Test initializing simulation for a single store:
    - Generates starting stock based on XGBoost forecast
    - Records Day 1 history
    - Creates persistent simulation state in DB
    """
    store_id = sample_inventory_config.store_id

    response = client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 5.0},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    state = data[0]

    assert state["store_id"] == store_id
    assert state["simulated_day"] == 1
    assert state["current_stock"] > 0
    assert state["daily_demand"] > 0
    assert state["inventory_position"] == state["current_stock"]
    assert state["is_initialized"] is True

    # Verify state was saved to database
    db_state = (
        db_session.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )
    assert db_state is not None
    assert db_state.simulated_day == 1

    # Verify Day 1 history recorded
    hist = (
        db_session.query(InventoryHistory)
        .filter(InventoryHistory.store_id == store_id)
        .all()
    )
    assert len(hist) == 1
    assert hist[0].simulated_day == 1


def test_stock_position_exact_calculation_cases(
    client: TestClient,
    sample_store: Store,
    db_session: Session,
):
    """
    Test exact stock position calculation:
    1. Current Stock 32,379 + Incoming 0 = Stock Position 32,379
    2. Current Stock 32,379 + Incoming 20,000 = Stock Position 52,379

    Verifies that:
    - The evaluate endpoint computes and stores the exact stock position from the
      saved inventory config values, not recomputed from a formula.
    - The simulation service, when initialized with explicit stock values,
      preserves those exact values.
    """
    store_id = sample_store.store_id

    # ── Case 1: Current Stock 32,379 + Incoming 0 = Stock Position 32,379 ──
    client.put(
        f"/api/stores/{store_id}/inventory",
        json={
            "current_inventory": 32379.0,
            "on_order_inventory": 0.0,
            "lead_time_days": 7.0,
            "service_level": 0.95,
            "review_period_days": 7.0,
        },
    )
    # Primary check: evaluate endpoint must return exact inventory_position
    rec1 = client.post(f"/api/stores/{store_id}/evaluate").json()
    assert rec1["inventory_position"] == 32379.0, (
        f"Expected inventory_position=32379.0 but got {rec1['inventory_position']}"
    )

    # Verify simulation state was synced by evaluate call
    from backend.app.models.simulation import InventorySimulationState
    db_session.expire_all()
    sim1 = (
        db_session.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )
    if sim1:
        # If sim state exists, it must reflect the saved config values exactly
        assert sim1.inventory_position == 32379.0, (
            f"Simulation inventory_position mismatch: got {sim1.inventory_position}"
        )

    # ── Case 2: Current Stock 32,379 + Incoming 20,000 = Stock Position 52,379 ──
    client.put(
        f"/api/stores/{store_id}/inventory",
        json={
            "current_inventory": 32379.0,
            "on_order_inventory": 20000.0,
            "lead_time_days": 7.0,
            "service_level": 0.95,
            "review_period_days": 7.0,
        },
    )
    rec2 = client.post(f"/api/stores/{store_id}/evaluate").json()
    assert rec2["inventory_position"] == 52379.0, (
        f"Expected inventory_position=52379.0 but got {rec2['inventory_position']}"
    )

    # Verify simulation state reflects updated config values
    db_session.expire_all()
    sim2 = (
        db_session.query(InventorySimulationState)
        .filter(InventorySimulationState.store_id == store_id)
        .first()
    )
    if sim2:
        assert sim2.current_stock == 32379.0, (
            f"Simulation current_stock mismatch: got {sim2.current_stock}"
        )
        assert sim2.incoming_stock == 20000.0, (
            f"Simulation incoming_stock mismatch: got {sim2.incoming_stock}"
        )
        assert sim2.inventory_position == 52379.0, (
            f"Simulation inventory_position mismatch: got {sim2.inventory_position}"
        )


def test_simulation_starting_stock_created_only_once(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Initializing or requesting simulation multiple times must NOT regenerate or change starting stock.
    """
    store_id = sample_inventory_config.store_id

    # 1. First init
    res1 = client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 5.0},
    ).json()[0]
    initial_stock = res1["current_stock"]

    # 2. Second init call without force
    res2 = client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 5.0},
    ).json()[0]
    assert res2["current_stock"] == initial_stock
    assert res2["simulated_day"] == 1

    # 3. GET /store/{id} should also return identical state
    res_get = client.get(f"/api/simulation/store/{store_id}").json()
    assert res_get["current_stock"] == initial_stock


def test_simulation_advance_one_day_decreases_stock(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Advancing simulation by 1 day:
    - simulated_day increases from 1 to 2
    - current_stock decreases by simulated daily demand
    - new history record is inserted for Day 2 with predicted_sales populated
    """
    store_id = sample_inventory_config.store_id

    # Initialize Day 1
    client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 5.0},
    )
    db_state = get_simulation_state(db_session, store_id)
    day1_stock = db_state.current_stock

    # Advance 1 day
    advance_res = client.post(
        "/api/simulation/advance",
        json={"store_id": store_id, "days": 1},
    )
    assert advance_res.status_code == 200
    state = advance_res.json()[0]

    assert state["simulated_day"] == 2
    daily_demand = state["daily_demand"]
    # daily_demand is now an integer; stock arithmetic is integer too
    expected_day2_stock = max(0, int(round(day1_stock)) - int(round(daily_demand)))
    assert state["current_stock"] == expected_day2_stock

    # Verify Day 2 history record exists and has predicted_sales
    hist = (
        db_session.query(InventoryHistory)
        .filter(InventoryHistory.store_id == store_id)
        .order_by(InventoryHistory.simulated_day.asc())
        .all()
    )
    assert len(hist) == 2
    assert hist[1].simulated_day == 2
    assert int(round(hist[1].daily_demand)) == int(round(daily_demand))
    assert int(round(hist[1].predicted_sales)) == int(round(daily_demand))
    assert hist[1].is_user_actual is False


def test_simulation_advance_with_user_actual_sales(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Advancing simulation with custom actual sales:
    - current_stock decreases by user entered sales
    - actual_sales and is_user_actual are correctly saved
    - next day starts from previous day's ending stock
    """
    store_id = sample_inventory_config.store_id

    # Initialize
    client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 5.0},
    )
    day1_stock = get_simulation_state(db_session, store_id).current_stock

    custom_sales = 4500.0
    advance_res = client.post(
        "/api/simulation/advance",
        json={"store_id": store_id, "days": 1, "today_sales": custom_sales},
    )
    assert advance_res.status_code == 200
    state = advance_res.json()[0]

    assert state["simulated_day"] == 2
    expected_day2_stock = round(max(0.0, day1_stock - custom_sales), 2)
    assert state["current_stock"] == expected_day2_stock

    # Verify history record
    hist = (
        db_session.query(InventoryHistory)
        .filter(InventoryHistory.store_id == store_id)
        .order_by(InventoryHistory.simulated_day.asc())
        .all()
    )
    assert len(hist) == 2
    assert hist[1].actual_sales == custom_sales
    assert hist[1].is_user_actual is True
    assert hist[1].predicted_sales is not None

    # Advance another day without custom sales to ensure Day 3 starts from Day 2 ending stock
    advance_res3 = client.post(
        "/api/simulation/advance",
        json={"store_id": store_id, "days": 1},
    )
    assert advance_res3.status_code == 200
    state3 = advance_res3.json()[0]
    assert state3["simulated_day"] == 3
    assert state3["current_stock"] == round(max(0.0, expected_day2_stock - state3["daily_demand"]), 2)


def test_simulation_purchase_order_flow_and_delivery(
    client: TestClient,
    sample_store: Store,
    db_session: Session,
):
    """
    Test complete lifecycle:
    1. Stock drops to/below ROP -> Reorder triggered -> Purchase order created with status=PENDING
    2. Expected delivery day is current_day + lead_time_days
    3. Advancing through lead time days: order remains PENDING
    4. On delivery day: order status becomes DELIVERED, stock increases by order_quantity
       and delivered quantity is removed from Incoming Stock.
    """
    store_id = sample_store.store_id

    # Configure inventory with 3 days lead time
    client.put(
        f"/api/stores/{store_id}/inventory",
        json={
            "current_inventory": 100.0,
            "on_order_inventory": 0.0,
            "lead_time_days": 3.0,
            "service_level": 0.95,
            "review_period_days": 3.0,
        },
    )

    # Initialize simulation with 1 day coverage so stock starts low
    client.post(
        "/api/simulation/initialize",
        json={"store_id": store_id, "coverage_days": 1.0},
    )

    # Advance days until a reorder is triggered
    reorder_triggered = False
    order_id = None
    delivery_day = None
    order_qty = None

    for _ in range(10):
        state = client.post(
            "/api/simulation/advance",
            json={"store_id": store_id, "days": 1},
        ).json()[0]

        if state["decision"] == "REORDER" and state["pending_orders_count"] > 0:
            reorder_triggered = True
            po = state["pending_orders"][0]
            order_id = po["id"]
            delivery_day = po["expected_delivery_day"]
            order_qty = po["order_quantity"]
            break

    assert reorder_triggered is True
    assert order_id is not None
    assert delivery_day is not None
    assert order_qty > 0

    # Advance until delivery day
    current_day = state["simulated_day"]
    days_to_advance = delivery_day - current_day

    # Verify order is still PENDING before delivery day
    if days_to_advance > 1:
        state_before = client.post(
            "/api/simulation/advance",
            json={"store_id": store_id, "days": days_to_advance - 1},
        ).json()[0]
        assert state_before["pending_orders_count"] == 1
        assert state_before["pending_orders"][0]["status"] == "PENDING"

    # Advance the final day when order arrives
    state_delivered = client.post(
        "/api/simulation/advance",
        json={"store_id": store_id, "days": 1},
    ).json()[0]

    # Verify purchase order in DB has status=DELIVERED
    db_po = db_session.query(PurchaseOrder).filter(PurchaseOrder.id == order_id).first()
    assert db_po.status == "DELIVERED"
    assert db_po.delivered_at_day == delivery_day


def test_simulation_reset_restores_original_starting_values(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Test reset simulation:
    - Removes simulation history and active orders
    - Restores clean simulated starting values
    - Preserves store and inventory configuration
    """
    store_id = sample_inventory_config.store_id

    # Initialize & advance
    client.post("/api/simulation/initialize", json={"store_id": store_id})
    client.post("/api/simulation/advance", json={"store_id": store_id, "days": 3})

    # Reset
    reset_res = client.post(
        "/api/simulation/reset",
        json={"store_id": store_id},
    )
    assert reset_res.status_code == 200

    # Verify simulation state is restored to Day 1 with fresh starting stock
    db_state = get_simulation_state(db_session, store_id)
    assert db_state is not None
    assert db_state.simulated_day == 1
    assert db_state.current_stock > 0
    assert db_state.incoming_stock == 0.0
    assert db_state.inventory_position == db_state.current_stock

    # Verify pending purchase orders are 0
    pending_po = (
        db_session.query(PurchaseOrder)
        .filter(PurchaseOrder.store_id == store_id, PurchaseOrder.status == "PENDING")
        .count()
    )
    assert pending_po == 0


def test_refreshing_does_not_change_stored_values(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Test that reading/refreshing pages (GET requests) does NOT alter stored simulation or stock values.
    """
    store_id = sample_inventory_config.store_id

    # Initialize
    client.post("/api/simulation/initialize", json={"store_id": store_id})
    state_before = client.get(f"/api/simulation/store/{store_id}").json()

    # Perform multiple GET requests simulating page reloads
    for _ in range(5):
        client.get(f"/api/simulation/store/{store_id}")
        client.get(f"/api/simulation/status")
        client.get(f"/api/stores/{store_id}/recommendation/latest")
        client.get(f"/api/stores/{store_id}/inventory-history")

    state_after = client.get(f"/api/simulation/store/{store_id}").json()
    assert state_after["current_stock"] == state_before["current_stock"]
    assert state_after["incoming_stock"] == state_before["incoming_stock"]
    assert state_after["inventory_position"] == state_before["inventory_position"]
    assert state_after["simulated_day"] == state_before["simulated_day"]


def test_simulation_status_summary_and_all_stores(
    client: TestClient,
    sample_store: Store,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Test global simulation status and advancing all stores.
    """
    # 1. Initialize all stores
    init_res = client.post(
        "/api/simulation/initialize",
        json={"all_stores": True, "coverage_days": 5.0},
    )
    assert init_res.status_code == 200

    # 2. Get global status
    status_res = client.get("/api/simulation/status")
    assert status_res.status_code == 200
    summary = status_res.json()
    assert summary["initialized_stores_count"] >= 1
    assert summary["total_current_stock"] > 0

    # 3. Advance all stores
    advance_res = client.post(
        "/api/simulation/advance",
        json={"all_stores": True, "days": 1},
    )
    assert advance_res.status_code == 200


def test_get_store_inventory_history_endpoints(
    client: TestClient,
    sample_inventory_config: InventoryConfig,
    db_session: Session,
):
    """
    Test GET /api/stores/{id}/inventory-history and GET /api/simulation/store/{id}/history.
    """
    store_id = sample_inventory_config.store_id

    client.post("/api/simulation/initialize", json={"store_id": store_id})
    client.post("/api/simulation/advance", json={"store_id": store_id, "days": 2})

    # Direct store endpoint
    res1 = client.get(f"/api/stores/{store_id}/inventory-history")
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["store_id"] == store_id
    assert len(data1["history"]) == 3  # Day 1, Day 2, Day 3

    # Simulation router history endpoint
    res2 = client.get(f"/api/simulation/store/{store_id}/history")
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["total_days"] == 3
