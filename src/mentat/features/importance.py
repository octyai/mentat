# Feature importance from model coefficients, tree importances, or MLP first-layer weights.
# Also: fold-level importance via walk-forward CV, stability, per-regime importance, and bundle builder.

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

logger = logging.getLogger(__name__)


def compute_feature_importance(
    model: Any,
    feature_names: list[str],
) -> dict[str, float] | None:
    """Compute per-feature importance when the model supports it.

    - Linear models (LogisticRegression, Ridge): uses |coef_|.
    - RandomForest*: uses feature_importances_.
    - MLP*: uses mean absolute first-layer weight per input (approximate importance).
    Returns None if the model has no supported attribute.

    Args:
        model: Fitted sklearn-style model.
        feature_names: Ordered list of feature names (length must match input dim).

    Returns:
        Dict mapping feature name -> importance (>= 0), or None if not supported.
    """
    # 1. RandomForest / tree ensembles: feature_importances_
    imp = getattr(model, "feature_importances_", None)
    if imp is not None:
        imp = np.asarray(imp).ravel()
        if len(imp) == len(feature_names):
            result = {name: float(imp[i]) for i, name in enumerate(feature_names)}
            top = sorted(result.items(), key=lambda x: -x[1])[:5]
            logger.info("importance method=feature_importances_ top=%s", top)
            return result
        return None

    # 2. Linear models: coef_
    coef = getattr(model, "coef_", None)
    if coef is not None:
        c = np.asarray(coef).ravel()
        if len(c) != len(feature_names):
            return None
        result = {name: float(abs(c[i])) for i, name in enumerate(feature_names)}
        top = sorted(result.items(), key=lambda x: -x[1])[:5]
        logger.info("importance method=coef_ top=%s", top)
        return result

    # 3. MLP: first layer weights (mean abs weight per input feature)
    if hasattr(model, "coefs_") and model.coefs_ is not None and len(model.coefs_) > 0:
        w = np.asarray(model.coefs_[0])  # shape (n_features, n_hidden1)
        if w.shape[0] == len(feature_names):
            importance = np.abs(w).mean(axis=1)
            result = {name: float(importance[i]) for i, name in enumerate(feature_names)}
            top = sorted(result.items(), key=lambda x: -x[1])[:5]
            logger.info("importance method=mlp_weights top=%s", top)
            return result
        return None

    return None


# ---------------------------------------------------------------------------
# Walk-forward fold importance, stability, per-regime importance, bundle
# ---------------------------------------------------------------------------


def _importance_method(model: Any) -> str:
    """Return a human-readable string describing which importance method was used."""
    if getattr(model, "feature_importances_", None) is not None:
        return "tree_feature_importances"
    if getattr(model, "coef_", None) is not None:
        return "abs_coef"
    if hasattr(model, "coefs_") and model.coefs_:
        return "mlp_first_layer_weights"
    return "unknown"


def compute_fold_importances(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    n_folds: int = 5,
    *,
    estimator: str = "logistic",
    model_type: str = "classifier",
    random_state: int = 42,
) -> list[dict[str, float]]:
    """Train a model per walk-forward fold and extract importance per fold.

    Uses a simple expanding-window split (no timestamp needed — just row order).

    Returns:
        List of dicts (one per fold), each mapping feature name -> importance.
    """
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.preprocessing import StandardScaler

    n = len(X)
    if n_folds < 2:
        raise ValueError("n_folds must be >= 2")

    # Simple expanding-window: first segment is train, subsequent are val
    min_train = max(50, n // (n_folds + 1))
    segment = (n - min_train) // n_folds
    if segment < 10:
        raise ValueError(f"Not enough data for {n_folds} folds (n={n})")

    fold_importances: list[dict[str, float]] = []

    for i in range(n_folds):
        train_end = min_train + i * segment
        val_end = train_end + segment
        X_train = X[:train_end]
        y_train = y[:train_end]
        X_val = X[train_end:val_end]
        y_val = y[train_end:val_end]

        # Drop NaN labels
        train_mask = ~np.isnan(y_train)
        val_mask = ~np.isnan(y_val)
        X_t = np.nan_to_num(X_train[train_mask], nan=0.0)
        y_t = y_train[train_mask]

        if len(y_t) < 10:
            continue

        scaler = StandardScaler()
        X_t = scaler.fit_transform(X_t)

        if model_type == "classifier":
            if estimator == "random_forest":
                model = RandomForestClassifier(n_estimators=50, random_state=random_state)
            else:
                model = LogisticRegression(C=1.0, max_iter=500, random_state=random_state)
        else:
            if estimator == "random_forest":
                model = RandomForestRegressor(n_estimators=50, random_state=random_state)
            else:
                model = Ridge(alpha=1.0, random_state=random_state)

        try:
            model.fit(X_t, y_t)
        except Exception:
            logger.warning("fold %d training failed, skipping", i)
            continue

        imp = compute_feature_importance(model, feature_names)
        if imp is not None:
            fold_importances.append(imp)

    return fold_importances


def compute_importance_stability(
    fold_importances: list[dict[str, float]],
    feature_names: list[str],
) -> dict[str, Any]:
    """Compute Spearman rank correlation of importance rankings across folds.

    Returns:
        Dict with "per_feature" (feature → stability score) and "mean_stability".
    """
    if len(fold_importances) < 2:
        return {
            "per_feature": {f: 0.0 for f in feature_names},
            "mean_stability": 0.0,
        }

    n_folds = len(fold_importances)
    n_features = len(feature_names)

    # Build rank matrix: (n_folds, n_features)
    rank_matrix = np.zeros((n_folds, n_features))
    for i, fold_imp in enumerate(fold_importances):
        values = np.array([fold_imp.get(f, 0.0) for f in feature_names])
        # Rank (higher importance = higher rank)
        rank_matrix[i] = scipy_stats.rankdata(values)

    # Per-feature: mean pairwise Spearman between this feature's rank across folds
    # Actually, stability = mean pairwise Spearman of the full ranking vector across folds
    pairwise_corrs = []
    for i in range(n_folds):
        for j in range(i + 1, n_folds):
            corr, _ = scipy_stats.spearmanr(rank_matrix[i], rank_matrix[j])
            if not np.isnan(corr):
                pairwise_corrs.append(corr)

    mean_stability = float(np.mean(pairwise_corrs)) if pairwise_corrs else 0.0

    # Per-feature stability: variance of rank across folds (lower = more stable)
    # Convert to a stability score: 1 - (rank_std / max_possible_std)
    per_feature: dict[str, float] = {}
    max_std = n_features / 2  # rough upper bound for rank std
    for fi, fname in enumerate(feature_names):
        rank_std = float(np.std(rank_matrix[:, fi]))
        stability = max(0.0, 1.0 - rank_std / max(max_std, 1.0))
        per_feature[fname] = round(stability, 4)

    return {
        "per_feature": per_feature,
        "mean_stability": round(mean_stability, 4),
    }


def compute_regime_importances(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    regime_ids: np.ndarray,
    regime_names: dict[int, str] | None = None,
    *,
    estimator: str = "logistic",
    model_type: str = "classifier",
    random_state: int = 42,
) -> dict[str, dict[str, float]]:
    """Train model per regime subset and extract importance.

    Args:
        X: Feature matrix (n_samples, n_features).
        y: Labels/target.
        regime_ids: Array of regime IDs per sample (NaN for unmatched).
        regime_names: Optional mapping of regime_id -> name.
        estimator: Model estimator type.
        model_type: "classifier" or "regressor".
        random_state: Random seed.

    Returns:
        Dict mapping regime name -> (feature -> importance).
    """
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.preprocessing import StandardScaler

    regime_names = regime_names or {}
    unique_regimes = [r for r in np.unique(regime_ids) if not np.isnan(r)]
    result: dict[str, dict[str, float]] = {}

    for rid in unique_regimes:
        mask = regime_ids == rid
        X_r = X[mask]
        y_r = y[mask]

        # Drop NaN labels
        label_mask = ~np.isnan(y_r)
        X_r = np.nan_to_num(X_r[label_mask], nan=0.0)
        y_r = y_r[label_mask]

        if len(y_r) < 20:
            logger.info("regime %s too few samples (%d), skipping", rid, len(y_r))
            continue

        scaler = StandardScaler()
        X_r = scaler.fit_transform(X_r)

        if model_type == "classifier":
            # Need at least 2 classes
            if len(np.unique(y_r)) < 2:
                continue
            if estimator == "random_forest":
                model = RandomForestClassifier(n_estimators=50, random_state=random_state)
            else:
                model = LogisticRegression(C=1.0, max_iter=500, random_state=random_state)
        else:
            if estimator == "random_forest":
                model = RandomForestRegressor(n_estimators=50, random_state=random_state)
            else:
                model = Ridge(alpha=1.0, random_state=random_state)

        try:
            model.fit(X_r, y_r)
        except Exception:
            logger.warning("regime %s training failed", rid)
            continue

        imp = compute_feature_importance(model, feature_names)
        if imp is not None:
            name = regime_names.get(int(rid), str(int(rid)))
            result[name] = imp

    return result


def generate_importance_report(
    feature_names: list[str],
    overall_importance: dict[str, float],
    fold_importances: list[dict[str, float]],
    stability: dict[str, Any],
    regime_importances: dict[str, dict[str, float]] | None,
    method: str,
    top_k: int = 10,
) -> str:
    """Generate a markdown report for a feature importance bundle."""
    lines: list[str] = []
    lines.append("# Feature Importance Report\n")

    # Method
    lines.append("## Method\n")
    lines.append(f"- Importance method: `{method}`")
    lines.append(f"- Folds: {len(fold_importances)}")
    lines.append(f"- Features: {len(feature_names)}\n")

    # Top-k overall
    sorted_imp = sorted(overall_importance.items(), key=lambda x: -x[1])
    top = sorted_imp[:top_k]
    lines.append(f"## Top-{top_k} Features\n")
    lines.append("| Rank | Feature | Importance |")
    lines.append("|------|---------|------------|")
    for i, (fname, val) in enumerate(top, 1):
        lines.append(f"| {i} | {fname} | {val:.6f} |")
    lines.append("")

    # Stability
    lines.append("## Stability Across Folds\n")
    lines.append(f"- Mean rank correlation: {stability['mean_stability']:.4f}\n")
    lines.append("| Feature | Stability |")
    lines.append("|---------|-----------|")
    per_feature = stability.get("per_feature", {})
    for fname, score in sorted(per_feature.items(), key=lambda x: -x[1]):
        lines.append(f"| {fname} | {score:.4f} |")
    lines.append("")

    # Per-regime
    if regime_importances:
        lines.append("## Per-Regime Importance\n")
        for regime_name, imp in sorted(regime_importances.items()):
            lines.append(f"### {regime_name}\n")
            lines.append("| Feature | Importance |")
            lines.append("|---------|------------|")
            for fname, val in sorted(imp.items(), key=lambda x: -x[1])[:top_k]:
                lines.append(f"| {fname} | {val:.6f} |")
            lines.append("")

    return "\n".join(lines)


def build_feature_importance_bundle(
    data_path: str | Path,
    output_dir: str | Path,
    *,
    feature_names_override: list[str] | None = None,
    model_type: str = "classifier",
    estimator: str = "logistic",
    forward_n_steps: int = 1,
    n_folds: int = 5,
    top_k: int = 10,
    regime_definitions_path: str | Path | None = None,
    is_daily: bool = False,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
    random_state: int = 42,
) -> Path:
    """Run the full feature importance pipeline and write a validated bundle.

    Steps:
        1. Load data (Parquet)
        2. Compute features and labels
        3. Train on full train set → overall importance
        4. Walk-forward fold importances → stability
        5. Per-regime importance (if definitions provided)
        6. Write bundle via BundleWriter
        7. Validate

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.features.pipeline import compute_features_batch
    from mentat.labeling.labels import compute_forward_returns, label_direction
    from mentat.loaders import load_snapshots, load_snapshots_from_directory

    data_path = Path(data_path)
    output_dir = Path(output_dir)

    # 1. Load data
    if data_path.is_dir():
        df = load_snapshots_from_directory(data_path)
    else:
        df = load_snapshots(data_path)

    # Resolve feature names
    from mentat.features.pipeline import feature_names as get_feature_names
    names = feature_names_override or get_feature_names()

    # 2. Compute features and labels
    X = compute_features_batch(df, window_length=1)
    fwd = compute_forward_returns(df, n_steps=forward_n_steps)
    if model_type == "classifier":
        y = label_direction(fwd)
    else:
        y = fwd

    # Simple time-based split: 70% train, rest for fold CV
    n = len(X)
    n_train = int(n * 0.7)
    X_train, y_train = X[:n_train], y[:n_train]

    # 3. Overall importance (train on full train set)
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.preprocessing import StandardScaler

    train_mask = ~np.isnan(y_train)
    X_t = np.nan_to_num(X_train[train_mask].copy(), nan=0.0)
    y_t = y_train[train_mask]

    scaler = StandardScaler()
    X_t_scaled = scaler.fit_transform(X_t)

    if model_type == "classifier":
        if estimator == "random_forest":
            overall_model = RandomForestClassifier(n_estimators=100, random_state=random_state)
        else:
            overall_model = LogisticRegression(C=1.0, max_iter=1000, random_state=random_state)
    else:
        if estimator == "random_forest":
            overall_model = RandomForestRegressor(n_estimators=100, random_state=random_state)
        else:
            overall_model = Ridge(alpha=1.0, random_state=random_state)

    overall_model.fit(X_t_scaled, y_t)
    overall_importance = compute_feature_importance(overall_model, names) or {f: 0.0 for f in names}
    method = _importance_method(overall_model)

    # 4. Fold importances + stability
    fold_importances = compute_fold_importances(
        X_train, y_train, names,
        n_folds=n_folds, estimator=estimator,
        model_type=model_type, random_state=random_state,
    )
    stability = compute_importance_stability(fold_importances, names)

    # 5. Per-regime importance (optional)
    regime_importances: dict[str, dict[str, float]] | None = None
    if regime_definitions_path is not None:
        from mentat.features.indicators import feature_pipeline
        from mentat.labeling.regimes import RegimeEvaluator

        # Build OHLCV-like df for regime labeling if we have the columns
        if all(c in df.columns for c in ["open", "high", "low", "close", "volume"]):
            ohlcv_df = feature_pipeline(df, is_daily=is_daily)
            evaluator = RegimeEvaluator(str(regime_definitions_path))
            labeled = evaluator.label_dataframe(ohlcv_df)
            regime_ids = labeled["regime_id"].values[:n_train]
            id_to_name = {r["id"]: r["name"] for r in evaluator.regimes}
            regime_importances = compute_regime_importances(
                X_train, y_train, names, regime_ids,
                regime_names=id_to_name, estimator=estimator,
                model_type=model_type, random_state=random_state,
            )

    # 6. Write bundle
    bundle_name = name or f"feature_importance_{data_path.stem}"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.FEATURE_IMPORTANCE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    # Build the main bundle JSON
    bundle_data: dict[str, Any] = {
        "method": method,
        "model_type": model_type,
        "estimator": estimator,
        "n_folds": len(fold_importances),
        "n_features": len(names),
        "feature_names": names,
        "top_k": sorted(overall_importance.items(), key=lambda x: -x[1])[:top_k],
        "overall_importance": overall_importance,
        "fold_importances": fold_importances,
        "stability": stability,
    }
    if regime_importances:
        bundle_data["regime_importances"] = regime_importances

    writer.add_json("feature_importance_bundle.json", bundle_data)

    # Report
    report = generate_importance_report(
        names, overall_importance, fold_importances,
        stability, regime_importances, method, top_k=top_k,
    )
    writer.write_report(report)

    ds_hash = hashlib.sha256(f"{n}:{names}".encode()).hexdigest()[:16]
    bundle = writer.finalize(dataset_hash=ds_hash, seed=random_state)

    # 7. Validate
    validate_bundle(output_dir)
    logger.info("feature importance bundle validated name=%s path=%s", bundle_name, output_dir)

    return output_dir
