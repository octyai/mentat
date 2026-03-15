# Artifact bundle schema: universal metadata and per-type required files.

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class BundleType(str, enum.Enum):
    """All supported artifact bundle types."""

    MODEL = "model"
    BACKTEST_REALISM = "backtest_realism"
    REGIME = "regime"
    RUIN = "ruin"
    CONVEXITY = "convexity"
    FEATURE_IMPORTANCE = "feature_importance"
    VOL_TRANSITION = "vol_transition"
    CROSS_VENUE = "cross_venue"
    STRATEGY_INFERENCE = "strategy_inference"
    STRATEGY_ARTIFACT = "strategy_artifact"
    POLYMARKET_EDGE = "polymarket_edge"
    PORTFOLIO_ALLOCATION = "portfolio_allocation"
    VENUE_EDGE = "venue_edge"
    AB_TEST = "ab_test"
    KALSHI_EDGE = "kalshi_edge"
    ENSEMBLE = "ensemble"
    WALK_FORWARD = "walk_forward"
    PORTFOLIO_BACKTEST = "portfolio_backtest"


# Required files per bundle type (relative to bundle directory).
# Every bundle also requires bundle.json (written by BundleWriter) and report.md.
REQUIRED_FILES: dict[BundleType, list[str]] = {
    BundleType.MODEL: [
        # model bundles validated separately via validate_export; no extra required files here
    ],
    BundleType.BACKTEST_REALISM: [
        "fill_breakdown.json",
    ],
    BundleType.REGIME: [
        "regime_rules.json",
        "regime_labels.parquet",
        "regime_stats.json",
        "transition_matrix.json",
    ],
    BundleType.RUIN: [
        "ruin_curve.json",
        "scenario_bundle.json",
    ],
    BundleType.CONVEXITY: [
        "convexity_metrics.json",
    ],
    BundleType.FEATURE_IMPORTANCE: [
        "feature_importance_bundle.json",
    ],
    BundleType.VOL_TRANSITION: [
        "vol_trans_model.json",
        "predictions.parquet",
    ],
    BundleType.CROSS_VENUE: [
        "xvenue_metrics.json",
    ],
    BundleType.STRATEGY_INFERENCE: [
        "hypothesis_results.json",
        "account_stats.json",
    ],
    BundleType.STRATEGY_ARTIFACT: [
        "strategy_spec.json",
        "feature_mapping.json",
    ],
    BundleType.POLYMARKET_EDGE: [
        "edge_summary.json",
        # Optional artifact (not required for validation):
        #   leader_model.onnx       — exported LightGBM classifier in ONNX format
        #   leader_model_config.json — feature names, class names, n_features for ONNX inference
        # Present when export_leader_model_onnx() has been run before build_polymarket_bundle().
    ],
    BundleType.PORTFOLIO_ALLOCATION: [
        "portfolio_weights.json",
    ],
    BundleType.VENUE_EDGE: [
        "edge_summary.json",
    ],
    BundleType.AB_TEST: [
        "ab_test_result.json",
    ],
    BundleType.KALSHI_EDGE: [
        "edge_summary.json",
    ],
    BundleType.ENSEMBLE: [
        "ensemble_config.json",
    ],
    BundleType.WALK_FORWARD: [
        "walk_forward_results.json",
    ],
    BundleType.PORTFOLIO_BACKTEST: [
        "portfolio_results.json",
    ],
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ArtifactBundle:
    """Metadata written to bundle.json in every artifact bundle."""

    bundle_type: BundleType
    name: str

    schema_version: int = 1
    created_at: str = field(default_factory=_now_iso)

    # Provenance
    git_commit: str | None = None
    dataset_hash: str | None = None
    config_hash: str | None = None
    feature_schema_hash: str | None = None

    # Reproducibility
    training_window: dict[str, Any] | None = None
    hyperparameters: dict[str, Any] | None = None
    seed: int | None = None

    # Artifact hashes
    model_artifact_hash: str | None = None
    metadata_hash: str | None = None

    # Files included in the bundle (populated by BundleWriter)
    files: list[str] = field(default_factory=list)

    # Extension point for type-specific metadata
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict."""
        d: dict[str, Any] = {
            "schema_version": self.schema_version,
            "bundle_type": self.bundle_type.value if isinstance(self.bundle_type, BundleType) else self.bundle_type,
            "name": self.name,
            "created_at": self.created_at,
            "git_commit": self.git_commit,
            "dataset_hash": self.dataset_hash,
            "config_hash": self.config_hash,
            "feature_schema_hash": self.feature_schema_hash,
            "training_window": self.training_window,
            "hyperparameters": self.hyperparameters,
            "seed": self.seed,
            "model_artifact_hash": self.model_artifact_hash,
            "metadata_hash": self.metadata_hash,
            "files": self.files,
            "extra": self.extra,
        }
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtifactBundle:
        """Deserialize from a dict (e.g. loaded from bundle.json)."""
        bt = data.get("bundle_type", "")
        try:
            bundle_type = BundleType(bt)
        except ValueError:
            raise ValueError(f"Unknown bundle_type: {bt!r}")
        return cls(
            schema_version=data.get("schema_version", 1),
            bundle_type=bundle_type,
            name=data.get("name", ""),
            created_at=data.get("created_at", ""),
            git_commit=data.get("git_commit"),
            dataset_hash=data.get("dataset_hash"),
            config_hash=data.get("config_hash"),
            feature_schema_hash=data.get("feature_schema_hash"),
            training_window=data.get("training_window"),
            hyperparameters=data.get("hyperparameters"),
            seed=data.get("seed"),
            model_artifact_hash=data.get("model_artifact_hash"),
            metadata_hash=data.get("metadata_hash"),
            files=data.get("files", []),
            extra=data.get("extra", {}),
        )
