# Rule induction: extract human-readable decision rules from trade features.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class ExtractedRule:
    """A single human-readable decision rule."""

    condition: str  # e.g. "hour_sin <= -0.50 AND moneyness > 0.20"
    prediction: str  # e.g. "buy" or "win"
    support: int  # number of samples matching this rule
    confidence: float  # fraction of matching samples with this prediction
    lift: float = 1.0  # confidence / base rate

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition": self.condition,
            "prediction": self.prediction,
            "support": self.support,
            "confidence": round(self.confidence, 4),
            "lift": round(self.lift, 4),
        }


@dataclass
class StrategyCandidate:
    """A candidate strategy inferred from account trades."""

    name: str
    rules: list[ExtractedRule]
    feature_names: list[str]
    description: str = ""
    validation_metrics: dict[str, Any] = field(default_factory=dict)
    hypothesis_support: list[str] = field(default_factory=list)  # which hypotheses support this

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "rules": [r.to_dict() for r in self.rules],
            "feature_names": self.feature_names,
            "validation_metrics": self.validation_metrics,
            "hypothesis_support": self.hypothesis_support,
        }


def extract_tree_rules(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    *,
    max_depth: int = 4,
    min_samples_leaf: int = 10,
    random_state: int = 42,
) -> list[ExtractedRule]:
    """Fit a DecisionTree and extract rules as human-readable conditions.

    Args:
        X: Feature matrix (n_samples, n_features).
        y: Target labels (binary: 1=win/buy, 0=loss/sell).
        feature_names: Feature column names.
        max_depth: Max tree depth (controls rule complexity).
        min_samples_leaf: Min samples per leaf (controls overfitting).
        random_state: Random seed.

    Returns:
        List of ExtractedRule sorted by lift descending.
    """
    from sklearn.tree import DecisionTreeClassifier

    tree = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=random_state,
    )
    tree.fit(X, y)

    # Extract rules from tree paths
    rules = _extract_paths(tree, feature_names, X, y)

    # Sort by lift
    rules.sort(key=lambda r: r.lift, reverse=True)
    return rules


def _extract_paths(
    tree,
    feature_names: list[str],
    X: np.ndarray,
    y: np.ndarray,
) -> list[ExtractedRule]:
    """Walk tree paths from root to each leaf to extract rules."""
    tree_ = tree.tree_
    feature_name = [
        feature_names[i] if i != -2 else "undefined"
        for i in tree_.feature
    ]

    base_rate = float(y.mean()) if len(y) > 0 else 0.5
    rules: list[ExtractedRule] = []

    def recurse(node: int, conditions: list[str]) -> None:
        # Leaf node
        if tree_.children_left[node] == tree_.children_right[node]:
            values = tree_.value[node][0]
            total_normalized = values.sum()
            if total_normalized < 1e-10:
                return
            prediction_idx = int(np.argmax(values))
            prediction = "win" if prediction_idx == 1 else "loss"
            confidence = float(values[prediction_idx] / total_normalized)
            lift = confidence / (base_rate if prediction == "win" else (1 - base_rate))
            if lift < 1e-10:
                lift = 0.0

            # Use n_node_samples for actual sample count (value may be normalized)
            n_samples = int(tree_.n_node_samples[node])

            condition_str = " AND ".join(conditions) if conditions else "TRUE"
            rules.append(ExtractedRule(
                condition=condition_str,
                prediction=prediction,
                support=n_samples,
                confidence=confidence,
                lift=lift,
            ))
            return

        fname = feature_name[node]
        threshold = tree_.threshold[node]

        # Left child: feature <= threshold
        left_cond = f"{fname} <= {threshold:.4f}"
        recurse(tree_.children_left[node], conditions + [left_cond])

        # Right child: feature > threshold
        right_cond = f"{fname} > {threshold:.4f}"
        recurse(tree_.children_right[node], conditions + [right_cond])

    recurse(0, [])
    return rules


def extract_rules_from_trades(
    df: pd.DataFrame,
    feature_names: list[str],
    *,
    target: str = "outcome",
    max_depth: int = 4,
    min_samples_leaf: int = 10,
    random_state: int = 42,
) -> tuple[list[ExtractedRule], dict[str, Any]]:
    """Extract decision rules from enriched trade DataFrame.

    Args:
        df: Enriched trade DataFrame with feature columns.
        feature_names: Feature columns to use.
        target: Target column — "outcome" (win/loss) or "side" (buy/sell).
        max_depth: Tree max depth.
        min_samples_leaf: Min samples per leaf.
        random_state: Random seed.

    Returns:
        (rules, tree_metadata) where tree_metadata has accuracy, n_leaves, etc.
    """
    available = [f for f in feature_names if f in df.columns]
    if len(available) < 2:
        return [], {"error": "Too few features available"}

    X = df[available].values.astype(np.float64)
    X = np.nan_to_num(X, nan=0.0)

    if target == "outcome":
        if "outcome" in df.columns:
            y = (df["outcome"] == "win").astype(int).values
        elif "realized_pnl" in df.columns:
            y = (df["realized_pnl"] > 0).astype(int).values
        else:
            return [], {"error": "No outcome/realized_pnl column"}
    elif target == "side":
        y = (df["side"] == "buy").astype(int).values
    else:
        return [], {"error": f"Unknown target: {target}"}

    if len(y) < 2 * min_samples_leaf:
        return [], {"error": f"Too few samples ({len(y)})"}

    rules = extract_tree_rules(
        X, y, available,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=random_state,
    )

    # Tree metadata
    from sklearn.tree import DecisionTreeClassifier
    tree = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=random_state,
    )
    tree.fit(X, y)
    accuracy = float(tree.score(X, y))

    metadata = {
        "n_rules": len(rules),
        "n_leaves": int(tree.get_n_leaves()),
        "max_depth_used": int(tree.get_depth()),
        "accuracy_train": round(accuracy, 4),
        "n_samples": len(y),
        "target": target,
        "features_used": available,
    }

    logger.info("extracted %d rules, train accuracy=%.4f", len(rules), accuracy)
    return rules, metadata


def generate_candidates(
    rules: list[ExtractedRule],
    hypothesis_results: list[dict[str, Any]],
    feature_names: list[str],
    *,
    min_lift: float = 1.2,
    min_support: int = 5,
) -> list[StrategyCandidate]:
    """Generate ranked strategy candidates from rules and hypothesis evidence.

    Filters rules by lift and support, groups by prediction type,
    and attaches supporting hypothesis evidence.

    Returns:
        List of StrategyCandidate sorted by best rule lift descending.
    """
    # Filter rules
    valid_rules = [
        r for r in rules
        if r.lift >= min_lift and r.support >= min_support and r.prediction == "win"
    ]

    if not valid_rules:
        # Fall back to all win rules
        valid_rules = [r for r in rules if r.prediction == "win" and r.support >= min_support]

    # Collect significant hypothesis names
    sig_hypotheses = [
        h["name"] for h in hypothesis_results
        if h.get("significant")
    ]

    candidates: list[StrategyCandidate] = []

    # Top-N rules as individual candidates
    for i, rule in enumerate(valid_rules[:5]):
        cand = StrategyCandidate(
            name=f"rule_{i+1}",
            rules=[rule],
            feature_names=feature_names,
            description=f"Single-rule strategy: {rule.condition} → {rule.prediction} "
                        f"(conf={rule.confidence:.2%}, lift={rule.lift:.2f})",
            hypothesis_support=sig_hypotheses,
        )
        candidates.append(cand)

    # Composite candidate from top-3 rules
    if len(valid_rules) >= 2:
        composite_rules = valid_rules[:3]
        avg_conf = sum(r.confidence for r in composite_rules) / len(composite_rules)
        avg_lift = sum(r.lift for r in composite_rules) / len(composite_rules)
        cand = StrategyCandidate(
            name="composite",
            rules=composite_rules,
            feature_names=feature_names,
            description=f"Composite strategy from top {len(composite_rules)} rules "
                        f"(avg conf={avg_conf:.2%}, avg lift={avg_lift:.2f})",
            hypothesis_support=sig_hypotheses,
        )
        candidates.append(cand)

    logger.info("generated %d strategy candidates from %d rules", len(candidates), len(valid_rules))
    return candidates
