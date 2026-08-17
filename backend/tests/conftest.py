"""
backend/tests/conftest.py

Pytest test fixtures for backend tests using an isolated in-memory SQLite database.
"""
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.models.store import Store
from backend.app.models.inventory import InventoryConfig

# In-memory SQLite engine for tests
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=test_engine
)


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Create fresh tables for each test function."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with overridden get_db dependency and patched SessionLocal for background threads."""
    import backend.app.services.recommendation_service as rec_svc

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    # Patch the SessionLocal used by background batch worker threads to use the test DB
    original_session_local = getattr(rec_svc, '_test_session_factory', None)
    rec_svc._TEST_SESSION_FACTORY = TestingSessionLocal

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    rec_svc._TEST_SESSION_FACTORY = None


@pytest.fixture
def sample_store(db_session: Session) -> Store:
    """Insert and return a sample store for testing."""
    store = Store(
        store_id=1,
        store_type="c",
        assortment="a",
        competition_distance=1270.0,
        promo2=0,
    )
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)
    return store


@pytest.fixture
def sample_inventory_config(db_session: Session, sample_store: Store) -> InventoryConfig:
    """Insert and return a sample inventory configuration for store 1."""
    config = InventoryConfig(
        store_id=sample_store.store_id,
        current_inventory=1200.0,
        on_order_inventory=300.0,
        lead_time_days=7.0,
        service_level=0.95,
        review_period_days=7.0,
        is_customized=1,
    )
    db_session.add(config)
    db_session.commit()
    db_session.refresh(config)
    return config
