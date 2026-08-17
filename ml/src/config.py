from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = BASE_DIR / "data" / "raw"
DATA_PROCESSED_DIR = BASE_DIR / "data" / "processed"

# Dataset Schemas
REQUIRED_TRAIN_COLS = [
    "Store",
    "DayOfWeek",
    "Date",
    "Sales",
    "Customers",
    "Open",
    "Promo",
    "StateHoliday",
    "SchoolHoliday",
]

REQUIRED_STORE_COLS = [
    "Store",
    "StoreType",
    "Assortment",
    "CompetitionDistance",
    "CompetitionOpenSinceMonth",
    "CompetitionOpenSinceYear",
    "Promo2",
    "Promo2SinceWeek",
    "Promo2SinceYear",
    "PromoInterval",
]

REQUIRED_TEST_COLS = [
    "Id",
    "Store",
    "DayOfWeek",
    "Date",
    "Open",
    "Promo",
    "StateHoliday",
    "SchoolHoliday",
]

# Imputation Defaults
DEFAULT_COMPETITION_DISTANCE = 0.0
DEFAULT_PROMO_INTERVAL = "NoPromo"

# Phase 2 Feature Engineering Paths & Constants
FEATURES_TRAIN_PATH = DATA_PROCESSED_DIR / "features_train.csv"
FEATURES_VAL_PATH = DATA_PROCESSED_DIR / "features_validation.csv"
FEATURE_METADATA_PATH = DATA_PROCESSED_DIR / "feature_metadata.json"

LAG_WINDOWS = [1, 7, 14, 28]
ROLLING_MEAN_WINDOWS = [7, 14, 28]
ROLLING_STD_WINDOWS = [7, 28]
VALIDATION_WINDOW_DAYS = 42
TARGET_COL = "Sales"
EXCLUDED_COLS = ["Customers"]

# Raw categorical columns: kept in CSV for interpretability but excluded from model feature matrix
RAW_CATEGORICAL_COLS = ["StoreType", "Assortment", "StateHoliday", "PromoInterval"]

# Encoded categorical columns: integer-coded versions used by the model
ENCODED_CATEGORICAL_COLS = [
    "StoreType_encoded",
    "Assortment_encoded",
    "StateHoliday_encoded",
    "PromoInterval_encoded",
]

STORE_TYPE_MAP = {"a": 0, "b": 1, "c": 2, "d": 3}
ASSORTMENT_MAP = {"a": 0, "b": 1, "c": 2}
STATE_HOLIDAY_MAP = {"0": 0, "a": 1, "b": 2, "c": 3}
PROMO_INTERVAL_MAP = {
    "NoPromo": 0,
    "Jan,Apr,Jul,Oct": 1,
    "Feb,May,Aug,Nov": 2,
    "Mar,Jun,Sept,Dec": 3,
}
