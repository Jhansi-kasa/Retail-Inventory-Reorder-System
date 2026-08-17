"""
backend/app/core/database.py

SQLAlchemy database engine, session factory, Base, and dependency.
"""
import logging
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

# Determine connect args based on DB engine (e.g. SQLite requires check_same_thread=False)
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all registered database tables and ensure all columns exist."""
    import backend.app.models  # noqa: F401 - ensure all models are registered with Base
    Base.metadata.create_all(bind=engine)

    # Automatically ensure new columns exist in inventory_history and inventory_configs
    try:
        from sqlalchemy import text, inspect
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        if "inventory_history" in tables:
            columns = [c["name"] for c in inspector.get_columns("inventory_history")]
            with engine.begin() as conn:
                if "predicted_sales" not in columns:
                    conn.execute(text("ALTER TABLE inventory_history ADD COLUMN predicted_sales DOUBLE PRECISION;"))
                if "actual_sales" not in columns:
                    conn.execute(text("ALTER TABLE inventory_history ADD COLUMN actual_sales DOUBLE PRECISION;"))
                if "is_user_actual" not in columns:
                    conn.execute(text("ALTER TABLE inventory_history ADD COLUMN is_user_actual BOOLEAN NOT NULL DEFAULT FALSE;"))

        if "inventory_configs" in tables:
            columns = [c["name"] for c in inspector.get_columns("inventory_configs")]
            with engine.begin() as conn:
                if "is_customized" not in columns:
                    conn.execute(text("ALTER TABLE inventory_configs ADD COLUMN is_customized INTEGER NOT NULL DEFAULT 0;"))

        # Auto-migrate any legacy uncustomized 1200 inventory_configs to model-predicted values & ensure integer stock
        try:
            from backend.app.services.ml_client import ml_client
            from backend.app.models.inventory import InventoryConfig
            from backend.app.models.simulation import InventorySimulationState, PurchaseOrder, InventoryHistory
            db = SessionLocal()
            stale_cfgs = db.query(InventoryConfig).filter(
                InventoryConfig.is_customized == 0,
                InventoryConfig.current_inventory == 1200.0,
            ).all()
            if stale_cfgs:
                _ = ml_client.model
                for cfg in stale_cfgs:
                    try:
                        demand, _ = ml_client.predict_demand_and_std(int(cfg.store_id))
                        cfg.current_inventory = float(int(round(max(100.0, 5.0 * float(demand)))))
                        cfg.on_order_inventory = 0.0
                    except Exception:
                        pass
                db.commit()

            # Ensure all physical inventory numbers in existing records are rounded to whole numbers
            with engine.begin() as conn:
                if "inventory_configs" in tables:
                    conn.execute(text("UPDATE inventory_configs SET current_inventory = ROUND(current_inventory), on_order_inventory = ROUND(on_order_inventory);"))
                if "inventory_simulation_states" in tables:
                    conn.execute(text("UPDATE inventory_simulation_states SET current_stock = ROUND(current_stock), incoming_stock = ROUND(incoming_stock), inventory_position = ROUND(inventory_position), last_order_units = ROUND(last_order_units);"))
                if "purchase_orders" in tables:
                    conn.execute(text("UPDATE purchase_orders SET order_quantity = ROUND(order_quantity);"))
                if "inventory_history" in tables:
                    conn.execute(text("UPDATE inventory_history SET starting_stock = ROUND(starting_stock), ending_stock = ROUND(ending_stock), incoming_stock = ROUND(incoming_stock), inventory_position = ROUND(inventory_position), received_stock = ROUND(received_stock), order_placed_units = ROUND(order_placed_units);"))

            db.close()
        except Exception as mig_exc:
            logger.warning(f"Legacy stock integer auto-migration notice: {mig_exc}")

    except Exception as exc:
        logger.warning(f"Schema column check notice: {exc}")

    logger.info("Database tables and schema initialized successfully.")
