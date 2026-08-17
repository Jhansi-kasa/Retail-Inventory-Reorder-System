"""
ml/src/evaluate.py

Metric calculation and model comparison for demand forecasting.

Metrics
-------
- MAE  : Mean Absolute Error
- RMSE : Root Mean Squared Error
- RMSLE: Root Mean Squared Log Error (predictions clipped >= 0)
- WAPE : Weighted Absolute Percentage Error = sum(|y - yhat|) / sum(y)
"""
import logging
from typing import Dict, Any

import numpy as np

logger = logging.getLogger(__name__)


def _safe_clip(preds: np.ndarray) -> np.ndarray:
    """Clip predictions to be non-negative (required for RMSLE)."""
    return np.clip(preds, 0.0, None)


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Absolute Error."""
    return float(np.mean(np.abs(y_true - y_pred)))


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root Mean Squared Error."""
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def rmsle(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """
    Root Mean Squared Log Error.
    Predictions are clipped to 0 before log to avoid invalid values.
    """
    y_pred_safe = _safe_clip(y_pred)
    return float(np.sqrt(np.mean((np.log1p(y_true) - np.log1p(y_pred_safe)) ** 2)))


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """
    Weighted Absolute Percentage Error.
    WAPE = sum(|y - yhat|) / sum(y)
    Handles zero-sum edge case by returning NaN.
    """
    total = np.sum(y_true)
    if total == 0:
        logger.warning("WAPE: sum of actuals is 0, returning NaN.")
        return float("nan")
    return float(np.sum(np.abs(y_true - y_pred)) / total)


def compute_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, model_name: str = "model"
) -> Dict[str, float]:
    """
    Compute all evaluation metrics for a set of predictions.

    Parameters
    ----------
    y_true     : Ground-truth sales values.
    y_pred     : Predicted sales values.
    model_name : Label used in log messages.

    Returns
    -------
    Dict with keys: mae, rmse, rmsle, wape.
    """
    metrics = {
        "mae": mae(y_true, y_pred),
        "rmse": rmse(y_true, y_pred),
        "rmsle": rmsle(y_true, y_pred),
        "wape": wape(y_true, y_pred),
    }
    logger.info(
        f"{model_name} metrics — "
        f"MAE={metrics['mae']:.2f}  RMSE={metrics['rmse']:.2f}  "
        f"RMSLE={metrics['rmsle']:.4f}  WAPE={metrics['wape']:.4f}"
    )
    return metrics


def compare_models(
    baseline_metrics: Dict[str, float],
    xgb_metrics: Dict[str, float],
) -> Dict[str, Any]:
    """
    Compute absolute and percentage improvement of XGBoost over the baseline.

    Improvement is computed per metric: positive = XGBoost is better (lower error).

    Returns
    -------
    Dict with:
        is_better       : bool, True if XGBoost beats baseline on RMSE
        improvement     : Dict[metric -> absolute improvement]
        improvement_pct : Dict[metric -> % improvement]
    """
    is_better_rmse = xgb_metrics["rmse"] < baseline_metrics["rmse"]
    is_better_mae = xgb_metrics["mae"] < baseline_metrics["mae"]

    improvement: Dict[str, float] = {}
    improvement_pct: Dict[str, float] = {}

    for metric in ("mae", "rmse", "rmsle", "wape"):
        base_val = baseline_metrics[metric]
        xgb_val = xgb_metrics[metric]
        abs_imp = base_val - xgb_val  # positive = XGBoost better
        pct_imp = (abs_imp / base_val * 100) if base_val != 0 else float("nan")
        improvement[metric] = round(abs_imp, 4)
        improvement_pct[metric] = round(pct_imp, 2)

    verdict = "BETTER" if is_better_rmse else "NOT BETTER"
    logger.info(
        f"XGBoost vs Baseline — RMSE improvement: {improvement['rmse']:.2f} "
        f"({improvement_pct['rmse']:.2f}%) — {verdict}"
    )

    return {
        "is_better": is_better_rmse and is_better_mae,
        "improvement": improvement,
        "improvement_pct": improvement_pct,
    }
