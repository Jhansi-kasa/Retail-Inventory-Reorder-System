"""
ml/src/model_pipeline.py

End-to-end Phase 3 orchestration:
  1. Load Phase 2 feature CSVs
  2. Derive feature list from config + CSV columns
  3. Baseline predictions & metrics
  4. XGBoost training & metrics
  5. Compare baseline vs XGBoost
  6. Feature importance (native + SHAP)
  7. Save model, metadata, importance artifacts

Usage
-----
    python -m ml.src.model_pipeline
"""
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

import joblib
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend — safe in CI / headless
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ml.src.config import (
    DATA_PROCESSED_DIR,
    FEATURES_TRAIN_PATH,
    FEATURES_VAL_PATH,
    TARGET_COL,
    EXCLUDED_COLS,
    RAW_CATEGORICAL_COLS,
    ENCODED_CATEGORICAL_COLS,
)
from ml.src.baseline import predict_baseline
from ml.src.evaluate import compute_metrics, compare_models
from ml.src.train import load_model_feature_cols, get_X_y, train_xgboost, XGB_PARAMS, RANDOM_SEED

logger = logging.getLogger(__name__)

# ── Output paths ──────────────────────────────────────────────────────────────
MODELS_DIR = DATA_PROCESSED_DIR.parent.parent / "models"
MODEL_PATH = MODELS_DIR / "demand_forecaster.joblib"
MODEL_METADATA_PATH = MODELS_DIR / "model_metadata.json"
FEATURE_IMPORTANCE_CSV = DATA_PROCESSED_DIR / "feature_importance.csv"
FEATURE_IMPORTANCE_PNG = DATA_PROCESSED_DIR / "feature_importance.png"
SHAP_IMPORTANCE_CSV = DATA_PROCESSED_DIR / "shap_feature_importance.csv"
SHAP_SUMMARY_PNG = DATA_PROCESSED_DIR / "shap_summary.png"

# SHAP sample size: use at most this many rows to avoid memory/time issues
SHAP_SAMPLE_SIZE = 2000


def _load_feature_csvs() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load Phase 2 feature CSVs and parse Date."""
    if not FEATURES_TRAIN_PATH.exists():
        raise FileNotFoundError(
            f"Training features not found at {FEATURES_TRAIN_PATH}. "
            "Run the Phase 2 feature pipeline first."
        )
    if not FEATURES_VAL_PATH.exists():
        raise FileNotFoundError(
            f"Validation features not found at {FEATURES_VAL_PATH}. "
            "Run the Phase 2 feature pipeline first."
        )

    logger.info(f"Loading training features from {FEATURES_TRAIN_PATH} ...")
    train_df = pd.read_csv(FEATURES_TRAIN_PATH, parse_dates=["Date"])
    logger.info(f"  → {train_df.shape[0]:,} rows × {train_df.shape[1]} cols")

    logger.info(f"Loading validation features from {FEATURES_VAL_PATH} ...")
    val_df = pd.read_csv(FEATURES_VAL_PATH, parse_dates=["Date"])
    logger.info(f"  → {val_df.shape[0]:,} rows × {val_df.shape[1]} cols")

    return train_df, val_df


def _save_feature_importance(
    model, feature_cols: list[str], out_csv: Path, out_png: Path
) -> pd.DataFrame:
    """Save XGBoost native feature importance as CSV and bar-chart PNG."""
    scores = model.feature_importances_
    imp_df = (
        pd.DataFrame({"feature": feature_cols, "importance": scores})
        .sort_values("importance", ascending=False)
        .reset_index(drop=True)
    )
    imp_df.to_csv(out_csv, index=False)
    logger.info(f"Feature importance saved → {out_csv}")

    # Bar chart (top 20)
    top = imp_df.head(20)
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.barh(top["feature"][::-1], top["importance"][::-1], color="#2196F3")
    ax.set_xlabel("Importance (gain)")
    ax.set_title("XGBoost Feature Importance — Top 20")
    ax.tick_params(axis="y", labelsize=9)
    plt.tight_layout()
    fig.savefig(out_png, dpi=120)
    plt.close(fig)
    logger.info(f"Feature importance chart saved → {out_png}")

    return imp_df


def _save_shap_importance(
    model,
    X_val: pd.DataFrame,
    out_csv: Path,
    out_png: Path,
    sample_size: int = SHAP_SAMPLE_SIZE,
) -> Optional[pd.DataFrame]:
    """
    Generate SHAP-based feature importance using a random sample of validation rows.
    Returns None if shap is unavailable or fails.
    """
    try:
        import shap  # noqa: F401 — import check
    except ImportError:
        logger.warning("shap not installed — skipping SHAP explainability.")
        return None

    try:
        import shap as shap_lib

        rng = np.random.default_rng(RANDOM_SEED)
        n = min(sample_size, len(X_val))
        sample_idx = rng.choice(len(X_val), size=n, replace=False)
        X_sample = X_val.iloc[sample_idx].reset_index(drop=True)

        logger.info(f"Computing SHAP values on {n} validation rows ...")
        explainer = shap_lib.TreeExplainer(model)
        shap_values = explainer.shap_values(X_sample)

        mean_abs_shap = np.abs(shap_values).mean(axis=0)
        shap_df = (
            pd.DataFrame({"feature": X_val.columns.tolist(), "importance": mean_abs_shap})
            .sort_values("importance", ascending=False)
            .reset_index(drop=True)
        )
        shap_df.to_csv(out_csv, index=False)
        logger.info(f"SHAP feature importance saved → {out_csv}")

        # SHAP bar plot (top 20)
        top = shap_df.head(20)
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.barh(top["feature"][::-1], top["importance"][::-1], color="#FF7043")
        ax.set_xlabel("Mean |SHAP value|")
        ax.set_title(f"SHAP Feature Importance — Top 20 (n={n} val rows)")
        ax.tick_params(axis="y", labelsize=9)
        plt.tight_layout()
        fig.savefig(out_png, dpi=120)
        plt.close(fig)
        logger.info(f"SHAP summary chart saved → {out_png}")

        return shap_df

    except Exception as exc:
        logger.warning(f"SHAP explainability failed: {exc}. Skipping.")
        return None


def run_model_pipeline() -> Dict[str, Any]:
    """
    Full Phase 3 pipeline:
      load → baseline → XGBoost train → evaluate → compare → save artifacts.

    Returns
    -------
    Summary dict with all metrics and paths.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )

    logger.info("=" * 60)
    logger.info("Phase 3 — XGBoost Demand Forecasting Pipeline")
    logger.info("=" * 60)

    # ── 1. Load data ─────────────────────────────────────────────────────────
    train_df, val_df = _load_feature_csvs()

    # ── 2. Derive feature list ────────────────────────────────────────────────
    feature_cols = load_model_feature_cols(df=train_df)
    logger.info(f"Model feature columns ({len(feature_cols)}): {feature_cols}")

    y_val = val_df[TARGET_COL].values.astype(float)

    # ── 3. Baseline ───────────────────────────────────────────────────────────
    logger.info("--- Baseline prediction ---")
    baseline_preds = predict_baseline(val_df)
    baseline_metrics = compute_metrics(y_val, baseline_preds, model_name="Baseline")

    # ── 4. XGBoost training ───────────────────────────────────────────────────
    logger.info("--- XGBoost training ---")
    t0 = time.time()
    model, n_trees = train_xgboost(train_df, val_df, feature_cols)
    training_time_s = round(time.time() - t0, 1)
    logger.info(f"Training time: {training_time_s}s  |  Trees used: {n_trees}")

    # ── 5. XGBoost evaluation ─────────────────────────────────────────────────
    logger.info("--- XGBoost evaluation ---")
    X_val, _ = get_X_y(val_df, feature_cols)
    xgb_preds = model.predict(X_val)
    xgb_metrics = compute_metrics(y_val, xgb_preds, model_name="XGBoost")

    # ── 6. Compare ────────────────────────────────────────────────────────────
    comparison = compare_models(baseline_metrics, xgb_metrics)

    # ── 7. Feature importance (native) ───────────────────────────────────────
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    imp_df = _save_feature_importance(model, feature_cols, FEATURE_IMPORTANCE_CSV, FEATURE_IMPORTANCE_PNG)

    # ── 8. SHAP ───────────────────────────────────────────────────────────────
    shap_df = _save_shap_importance(model, X_val, SHAP_IMPORTANCE_CSV, SHAP_SUMMARY_PNG)

    # ── 9. Save model artifact ────────────────────────────────────────────────
    joblib.dump(model, MODEL_PATH)
    logger.info(f"Model saved → {MODEL_PATH}")

    # Verify round-trip
    loaded = joblib.load(MODEL_PATH)
    verify_preds = loaded.predict(X_val[:5])
    logger.info(f"Model load verification — first 5 predictions: {verify_preds.tolist()}")

    # ── 10. Build model_metadata.json ─────────────────────────────────────────
    metadata: Dict[str, Any] = {
        "model_type": "XGBRegressor",
        "target_column": TARGET_COL,
        "feature_columns": feature_cols,
        "n_features": len(feature_cols),
        "training_rows": int(len(train_df)),
        "validation_rows": int(len(val_df)),
        "training_date_range": [
            str(train_df["Date"].min().date()),
            str(train_df["Date"].max().date()),
        ],
        "validation_date_range": [
            str(val_df["Date"].min().date()),
            str(val_df["Date"].max().date()),
        ],
        "baseline_metrics": {k: round(v, 4) for k, v in baseline_metrics.items()},
        "xgboost_metrics": {k: round(v, 4) for k, v in xgb_metrics.items()},
        "improvement_absolute": comparison["improvement"],
        "improvement_pct": comparison["improvement_pct"],
        "xgboost_better_than_baseline": comparison["is_better"],
        "xgboost_params": XGB_PARAMS,
        "n_trees_used": n_trees,
        "random_seed": RANDOM_SEED,
        "training_timestamp": datetime.utcnow().isoformat() + "Z",
        "training_time_seconds": training_time_s,
        "excluded_from_model": {
            "leakage": EXCLUDED_COLS,
            "raw_categoricals_kept_in_csv": RAW_CATEGORICAL_COLS,
            "date_index": ["Date"],
        },
        "top_10_features_by_importance": imp_df.head(10)[["feature", "importance"]].to_dict("records"),
        "top_10_shap_features": (
            shap_df.head(10)[["feature", "importance"]].to_dict("records")
            if shap_df is not None else None
        ),
    }

    with open(MODEL_METADATA_PATH, "w") as f:
        json.dump(metadata, f, indent=2)
    logger.info(f"Model metadata saved → {MODEL_METADATA_PATH}")

    # ── 11. Summary report ────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("PHASE 3 COMPLETE — RESULTS SUMMARY")
    logger.info("=" * 60)
    logger.info(f"Training rows  : {len(train_df):,}")
    logger.info(f"Validation rows: {len(val_df):,}")
    logger.info(f"Train period   : {metadata['training_date_range']}")
    logger.info(f"Val period     : {metadata['validation_date_range']}")
    logger.info("")
    logger.info("Baseline  — MAE={mae:.2f}  RMSE={rmse:.2f}  RMSLE={rmsle:.4f}  WAPE={wape:.4f}".format(**baseline_metrics))
    logger.info("XGBoost   — MAE={mae:.2f}  RMSE={rmse:.2f}  RMSLE={rmsle:.4f}  WAPE={wape:.4f}".format(**xgb_metrics))
    logger.info(f"RMSE improvement: {comparison['improvement']['rmse']:.2f} ({comparison['improvement_pct']['rmse']:.2f}%)")
    logger.info(f"XGBoost better than baseline: {comparison['is_better']}")
    logger.info(f"Training time  : {training_time_s}s")
    logger.info(f"Trees used     : {n_trees}")
    logger.info("")
    logger.info("Top 5 features:")
    for row in imp_df.head(5).itertuples():
        logger.info(f"  {row.feature:35s}  {row.importance:.5f}")

    return metadata


if __name__ == "__main__":
    result = run_model_pipeline()
    print("\n--- Phase 3 Pipeline Completed ---")
    print(json.dumps(
        {k: v for k, v in result.items() if k != "feature_columns"},
        indent=2
    ))
