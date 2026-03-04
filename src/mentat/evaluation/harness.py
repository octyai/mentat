import logging

import pandas as pd

from .metrics import label_stability, transition_matrix_similarity, economic_impact
from mentat.labeling.regimes import RegimeEvaluator
from mentat.features.indicators import feature_pipeline

logger = logging.getLogger(__name__)

def run_evaluation(data_path: str, definitions_path: str, output_dir: str, is_daily: bool = False) -> dict:
    """Run the full evaluation harness.
    Returns a dict with computed metrics.
    """
    logger.info("evaluation start data_path=%s definitions=%s", data_path, definitions_path)
    # Load data
    if data_path.endswith('.parquet'):
        df = pd.read_parquet(data_path)
    else:
        # assume directory
        import pathlib
        files = sorted(pathlib.Path(data_path).glob('*.parquet'))
        dfs = [pd.read_parquet(f) for f in files]
        df = pd.concat(dfs)
    # Compute features
    df = feature_pipeline(df, is_daily=is_daily)
    # Apply regime labeling
    evaluator = RegimeEvaluator(definitions_path)
    labeled_df = evaluator.label_dataframe(df)
    # Compute metrics
    stability = label_stability(labeled_df['regime_label'])
    # Transition matrix from labeled data
    # Build matrix
    regimes = labeled_df['regime_label'].values
    n = regimes.max() + 1
    trans = pd.crosstab(pd.Series(regimes[:-1], name='from'), pd.Series(regimes[1:], name='to')).reindex(index=range(n), columns=range(n), fill_value=0).values
    # For simplicity, compare to itself (placeholder similarity)
    similarity = transition_matrix_similarity(trans, trans)
    sharpe, net_pnl = economic_impact(labeled_df)
    # Save report
    import json, os
    os.makedirs(output_dir, exist_ok=True)
    report = {
        'label_stability': stability,
        'transition_matrix_similarity': similarity,
        'sharpe': sharpe,
        'net_pnl': net_pnl,
    }
    with open(os.path.join(output_dir, 'evaluation_report.json'), 'w') as f:
        json.dump(report, f, indent=2)
    logger.info(
        "evaluation done stability=%.4f similarity=%.4f sharpe=%.4f net_pnl=%.2f",
        stability, similarity, sharpe, net_pnl,
    )
    return report
