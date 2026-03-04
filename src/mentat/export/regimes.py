import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

def extract_episodes(df: pd.DataFrame, is_daily: bool = True) -> pd.DataFrame:
    """
    Extracts contiguous episodes of the same regime from a labeled dataframe.
    """
    if 'regime_id' not in df.columns:
        raise ValueError("Dataframe must have 'regime_id' column.")

    df = df.copy()
    # Mask invalid/unknown regimes
    valid_mask = df['regime_id'].notna()

    # Identify episode boundaries
    # shift(1) != current detects changes.
    regime_changes = (df['regime_id'] != df['regime_id'].shift(1)) & valid_mask
    df['episode_id'] = regime_changes.cumsum()

    # Only keep valid regimes
    valid_df = df[valid_mask]

    # Ensure we have a usable time column for start/end
    if valid_df.index.name and valid_df.index.name != "index":
        time_col = valid_df.index.name
        _use_index = True
    elif "timestamp" in valid_df.columns:
        time_col = "timestamp"
        _use_index = False
    else:
        # Fall back to integer index
        valid_df = valid_df.copy()
        valid_df["_row_idx"] = np.arange(len(valid_df))
        time_col = "_row_idx"
        _use_index = False

    # Group by episode to get start, end, duration, and regime
    agg_spec: dict = {
        "regime_id": pd.NamedAgg(column="regime_id", aggfunc="first"),
        "duration_bars": pd.NamedAgg(column="regime_id", aggfunc="count"),
    }
    if _use_index:
        agg_spec["start_time"] = pd.NamedAgg(column=time_col, aggfunc="min")
        agg_spec["end_time"] = pd.NamedAgg(column=time_col, aggfunc="max")
    else:
        agg_spec["start_time"] = pd.NamedAgg(column=time_col, aggfunc="min")
        agg_spec["end_time"] = pd.NamedAgg(column=time_col, aggfunc="max")

    if "regime_name" in valid_df.columns:
        agg_spec["regime_name"] = pd.NamedAgg(column="regime_name", aggfunc="first")

    episodes = valid_df.groupby("episode_id").agg(**agg_spec)

    if "regime_name" not in episodes.columns:
        episodes["regime_name"] = episodes["regime_id"]

    hours_per_bar = 24 if is_daily else 4
    episodes['duration_days'] = episodes['duration_bars'] * hours_per_bar / 24.0

    return episodes.reset_index(drop=True)

def compute_persistence_stats(episodes_df: pd.DataFrame) -> Dict[str, Any]:
    """
    Computes duration statistics per regime.
    """
    stats = {}
    grouped = episodes_df.groupby(['regime_id', 'regime_name'])

    for (rid, rname), group in grouped:
        durations = group['duration_days']
        stats[str(int(rid))] = {
            "name": str(rname),
            "episode_count": int(len(durations)),
            "mean_duration_days": float(durations.mean()),
            "median_duration_days": float(durations.median()),
            "min_duration_days": float(durations.min()),
            "max_duration_days": float(durations.max()),
            "p25_duration_days": float(durations.quantile(0.25)),
            "p75_duration_days": float(durations.quantile(0.75))
        }

    return stats

def compute_transition_matrix(episodes_df: pd.DataFrame, alpha_prior: float = 1.0) -> Dict[str, Any]:
    """
    Computes empirical transition counts and a smoothed transition probability matrix
    using add-alpha Dirichlet prior (Laplace smoothing).
    Transitions are from episode i to episode i+1.
    """
    # Sort episodes chronologically (assuming index is chronological)
    episodes = episodes_df.sort_values('start_time')

    from_regimes = episodes['regime_id'].values[:-1]
    to_regimes = episodes['regime_id'].values[1:]

    unique_regimes = sorted(episodes['regime_id'].unique().astype(int).tolist())
    n_regimes = len(unique_regimes)

    # Initialize count matrix
    count_matrix = pd.DataFrame(0, index=unique_regimes, columns=unique_regimes)

    for f, t in zip(from_regimes, to_regimes):
        count_matrix.loc[int(f), int(t)] += 1

    # Apply Laplace smoothing
    smoothed_matrix = count_matrix + alpha_prior

    # Convert to probabilities (rows sum to 1)
    prob_matrix = smoothed_matrix.div(smoothed_matrix.sum(axis=1), axis=0)

    return {
        "regimes": unique_regimes,
        "counts": count_matrix.to_dict(orient='index'),
        "probabilities": prob_matrix.to_dict(orient='index')
    }

def export_regime_artifacts(df: pd.DataFrame, is_daily: bool, output_dir: str):
    import os
    os.makedirs(output_dir, exist_ok=True)

    episodes = extract_episodes(df, is_daily)
    persistence = compute_persistence_stats(episodes)
    transitions = compute_transition_matrix(episodes)

    stats_dict = {
        "persistence": persistence,
        "transitions": transitions
    }

    with open(os.path.join(output_dir, 'regime_stats.json'), 'w') as f:
        json.dump(stats_dict, f, indent=2)

    # Save examples md
    with open(os.path.join(output_dir, 'regime_examples.md'), 'w') as f:
        f.write("# Regime Episodes Excerpts\n\n")
        f.write("Generated from most recent data.\n\n")

        # Sort by duration to find most prominent examples
        top_examples = episodes.sort_values('duration_bars', ascending=False)
        for rid, group in top_examples.groupby('regime_id'):
            if len(group) == 0: continue
            best = group.iloc[0]
            f.write(f"## Regime: {best['regime_name']} (ID: {int(rid)})\n")
            f.write(f"- Longest example duration: {best['duration_days']:.2f} days\n")
            f.write(f"- Started: {best['start_time']}\n")
            f.write(f"- Ended: {best['end_time']}\n\n")


# ---------------------------------------------------------------------------
# Bundle-aware exports (PRDM1 regime analytics)
# ---------------------------------------------------------------------------


def export_regime_rules(definitions_path: str | Path, output_path: Path) -> Path:
    """Copy regime definitions JSON to the bundle as ``regime_rules.json``.

    Returns the output path for downstream consumption.
    """
    definitions_path = Path(definitions_path)
    output_path = Path(output_path)
    with open(definitions_path) as f:
        rules = json.load(f)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(rules, indent=2))
    return output_path


def export_regime_labels(labeled_df: pd.DataFrame, output_path: Path) -> Path:
    """Write labeled DataFrame to Parquet with standard columns.

    Selects timestamp (or index), regime_id, regime_name, plus any indicator
    columns present.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = labeled_df.copy()

    # Ensure regime columns exist
    if "regime_id" not in df.columns or "regime_name" not in df.columns:
        raise ValueError("DataFrame must contain 'regime_id' and 'regime_name' columns")

    # Reset index if it's a datetime index so it becomes a column
    if df.index.name and df.index.name != "index":
        df = df.reset_index()

    df.to_parquet(output_path, index=False)
    return output_path


def export_transition_matrix(episodes_df: pd.DataFrame, output_path: Path,
                             alpha_prior: float = 1.0) -> Path:
    """Write transition matrix as standalone JSON with regime name keys."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    matrix = compute_transition_matrix(episodes_df, alpha_prior=alpha_prior)

    # Add regime name mapping if available
    if "regime_name" in episodes_df.columns:
        id_to_name = {}
        for _, row in episodes_df[["regime_id", "regime_name"]].drop_duplicates().iterrows():
            id_to_name[str(int(row["regime_id"]))] = str(row["regime_name"])
        matrix["regime_names"] = id_to_name

    output_path.write_text(json.dumps(matrix, indent=2))
    return output_path


def generate_regime_report(
    labeled_df: pd.DataFrame,
    episodes_df: pd.DataFrame,
    persistence: Dict[str, Any],
    transitions: Dict[str, Any],
    definitions: list[dict],
    is_daily: bool,
) -> str:
    """Generate a human-readable report.md for a regime bundle."""
    lines: list[str] = []
    lines.append("# Regime Analytics Report\n")

    # Summary
    n_rows = len(labeled_df)
    n_valid = int(labeled_df["regime_id"].notna().sum())
    n_regimes = len(persistence)
    lines.append("## Summary\n")
    lines.append(f"- Data rows: {n_rows}")
    lines.append(f"- Labeled rows: {n_valid} ({n_valid / n_rows * 100:.1f}%)")
    lines.append(f"- Regimes: {n_regimes}")
    lines.append(f"- Timeframe: {'daily' if is_daily else '4H'}")
    lines.append(f"- Episodes: {len(episodes_df)}\n")

    # Regime distribution
    lines.append("## Regime Distribution\n")
    lines.append("| Regime | Count | Pct |")
    lines.append("|--------|-------|-----|")
    dist = labeled_df["regime_name"].value_counts()
    for name, count in dist.items():
        pct = count / n_rows * 100
        lines.append(f"| {name} | {count} | {pct:.1f}% |")
    lines.append("")

    # Episode stats
    lines.append("## Episode Statistics\n")
    lines.append("| Regime | Episodes | Mean (d) | Median (d) | Min (d) | Max (d) |")
    lines.append("|--------|----------|----------|------------|---------|---------|")
    for rid, stats in sorted(persistence.items()):
        lines.append(
            f"| {stats['name']} | {stats['episode_count']} "
            f"| {stats['mean_duration_days']:.1f} | {stats['median_duration_days']:.1f} "
            f"| {stats['min_duration_days']:.1f} | {stats['max_duration_days']:.1f} |"
        )
    lines.append("")

    # Transition matrix
    lines.append("## Transition Probabilities\n")
    regimes = transitions["regimes"]
    probs = transitions["probabilities"]

    # Build name mapping
    id_to_name = {}
    for rid_str, stats in persistence.items():
        id_to_name[int(rid_str)] = stats["name"]

    header_names = [id_to_name.get(r, str(r)) for r in regimes]
    lines.append("| From \\ To | " + " | ".join(header_names) + " |")
    lines.append("|" + "---|" * (len(regimes) + 1))
    for r_from in regimes:
        row_probs = probs.get(r_from, probs.get(str(r_from), {}))
        cells = []
        for r_to in regimes:
            p = row_probs.get(r_to, row_probs.get(str(r_to), 0.0))
            cells.append(f"{p:.3f}")
        lines.append(f"| {id_to_name.get(r_from, str(r_from))} | " + " | ".join(cells) + " |")
    lines.append("")

    # Indicator thresholds
    lines.append("## Regime Definitions\n")
    for defn in definitions:
        lines.append(f"### {defn['name']} (ID: {defn['id']})")
        for rule in defn.get("rules", []):
            lines.append(f"- `{rule['feature']}` {rule['expression']}")
        lines.append("")

    return "\n".join(lines)


def _dataset_hash(df: pd.DataFrame) -> str:
    """Compute a fast hash of the DataFrame shape and first/last values."""
    h = hashlib.sha256()
    h.update(f"{df.shape}".encode())
    if len(df) > 0:
        h.update(str(df.iloc[0].values.tolist()).encode())
        h.update(str(df.iloc[-1].values.tolist()).encode())
    return h.hexdigest()[:16]


def build_regime_bundle(
    data_path: str | Path,
    definitions_path: str | Path,
    output_dir: str | Path,
    *,
    is_daily: bool = True,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Run the full regime analytics pipeline and write a validated bundle.

    Steps:
        1. Load data (parquet file or directory)
        2. Compute indicators via ``feature_pipeline``
        3. Label with ``RegimeEvaluator``
        4. Extract episodes, persistence stats, transition matrix
        5. Write all artifacts using ``BundleWriter``
        6. Validate the bundle

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.features.indicators import feature_pipeline
    from mentat.labeling.regimes import RegimeEvaluator

    data_path = Path(data_path)
    definitions_path = Path(definitions_path)
    output_dir = Path(output_dir)

    # 1. Load data
    if data_path.is_dir():
        files = sorted(data_path.glob("*.parquet"))
        if not files:
            raise FileNotFoundError(f"No parquet files in {data_path}")
        df = pd.concat([pd.read_parquet(f) for f in files])
    else:
        df = pd.read_parquet(data_path)

    if "timestamp" in df.columns:
        df = df.sort_values("timestamp")

    # 2. Compute indicators
    logger.info("computing feature pipeline is_daily=%s", is_daily)
    df = feature_pipeline(df, is_daily=is_daily)

    # 3. Label
    evaluator = RegimeEvaluator(str(definitions_path))
    labeled_df = evaluator.label_dataframe(df)

    # 4. Analytics
    episodes = extract_episodes(labeled_df, is_daily=is_daily)
    persistence = compute_persistence_stats(episodes)
    transitions = compute_transition_matrix(episodes)

    # Load definitions for report
    with open(definitions_path) as f:
        definitions = json.load(f)

    # 5. Write bundle
    bundle_name = name or f"regime_{data_path.stem}"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.REGIME,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    # Write individual artifacts to a staging area then add to bundle
    staging = output_dir / "_staging"
    staging.mkdir(parents=True, exist_ok=True)

    rules_path = export_regime_rules(definitions_path, staging / "regime_rules.json")
    writer.add_file(rules_path)

    labels_path = export_regime_labels(labeled_df, staging / "regime_labels.parquet")
    writer.add_file(labels_path)

    # regime_stats.json (persistence + transitions combined, existing format)
    stats_dict = {"persistence": persistence, "transitions": transitions}
    writer.add_json("regime_stats.json", stats_dict)

    trans_path = export_transition_matrix(episodes, staging / "transition_matrix.json")
    writer.add_file(trans_path)

    # Report
    report = generate_regime_report(
        labeled_df, episodes, persistence, transitions, definitions, is_daily
    )
    writer.write_report(report)

    ds_hash = _dataset_hash(labeled_df)
    bundle = writer.finalize(dataset_hash=ds_hash)

    # Clean up staging
    import shutil
    shutil.rmtree(staging, ignore_errors=True)

    # 6. Validate
    validate_bundle(output_dir)
    logger.info("regime bundle validated name=%s path=%s", bundle_name, output_dir)

    return output_dir
