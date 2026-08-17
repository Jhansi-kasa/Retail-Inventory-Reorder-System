"""
backend/app/services/store_service.py

Store data access and initialization service.
"""
import logging
from typing import List, Optional
import pandas as pd
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.store import Store

logger = logging.getLogger(__name__)


def _build_store_query(
    db: Session,
    search: Optional[str] = None,
    store_type: Optional[str] = None,
    assortment: Optional[str] = None,
    promo2: Optional[int] = None,
):
    query = db.query(Store)
    if search:
        search_clean = search.strip().lower()
        if search_clean.isdigit():
            query = query.filter(Store.store_id == int(search_clean))
        else:
            query = query.filter(Store.store_type.ilike(f"%{search_clean}%"))
    if store_type:
        query = query.filter(Store.store_type == store_type.lower())
    if assortment:
        query = query.filter(Store.assortment == assortment.lower())
    if promo2 is not None:
        query = query.filter(Store.promo2 == promo2)
    return query


def get_stores(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    store_type: Optional[str] = None,
    assortment: Optional[str] = None,
    promo2: Optional[int] = None,
) -> List[Store]:
    """Retrieve stores ordered by store_id with optional search and filters."""
    query = _build_store_query(
        db, search=search, store_type=store_type, assortment=assortment, promo2=promo2
    )
    return query.order_by(Store.store_id).offset(skip).limit(limit).all()


def count_stores(
    db: Session,
    search: Optional[str] = None,
    store_type: Optional[str] = None,
    assortment: Optional[str] = None,
    promo2: Optional[int] = None,
) -> int:
    """Return total count of registered stores matching optional filters."""
    query = _build_store_query(
        db, search=search, store_type=store_type, assortment=assortment, promo2=promo2
    )
    return query.count()


def get_store_by_id(db: Session, store_id: int) -> Optional[Store]:
    """Retrieve a single store by its identifier."""
    return db.query(Store).filter(Store.store_id == store_id).first()


def seed_stores_if_empty(db: Session) -> int:
    """
    Seed stores into the database from processed store metadata if table is empty.

    Returns the number of stores seeded.
    """
    existing_count = count_stores(db)
    if existing_count > 0:
        logger.info(f"Stores table already contains {existing_count} records. Skipping seed.")
        return existing_count

    store_csv_path = settings.STORE_DATA_PATH
    if not store_csv_path.exists():
        # Fallback to raw store.csv if processed is missing
        store_csv_path = settings.STORE_DATA_PATH.parent.parent / "raw" / "store.csv"

    if not store_csv_path.exists():
        logger.warning(f"Store data file not found at {store_csv_path}. Cannot seed stores.")
        return 0

    logger.info(f"Seeding stores from {store_csv_path} ...")
    df = pd.read_csv(store_csv_path)

    # Normalize column names
    col_map = {
        "Store": "store_id",
        "StoreType": "store_type",
        "Assortment": "assortment",
        "CompetitionDistance": "competition_distance",
        "Promo2": "promo2",
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})

    stores_to_add = []
    for _, row in df.iterrows():
        comp_dist = (
            float(row["competition_distance"])
            if pd.notna(row.get("competition_distance"))
            else None
        )
        store = Store(
            store_id=int(row["store_id"]),
            store_type=str(row["store_type"]),
            assortment=str(row["assortment"]),
            competition_distance=comp_dist,
            promo2=int(row.get("promo2", 0)),
        )
        stores_to_add.append(store)

    db.bulk_save_objects(stores_to_add)
    db.commit()
    logger.info(f"Successfully seeded {len(stores_to_add)} stores into database.")
    return len(stores_to_add)
