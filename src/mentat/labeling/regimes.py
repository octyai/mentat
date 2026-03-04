import json
import logging
import os
from typing import Dict, Any, List

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

def parse_rule(feature_val: pd.Series, expression: str) -> pd.Series:
    """
    Parses a string expression like '< 20', '30..60', 'expanding', 'true'
    and applies it to a pandas Series, returning a boolean mask.
    """
    expr = expression.strip().lower()

    if expr in ('true', 'false'):
        target = True if expr == 'true' else False
        return feature_val == target

    if expr in ('expanding', 'stable', 'rising', 'declining', 'stabilizing'):
        return feature_val == expr.lower()

    if '..' in expr:
        parts = expr.split('..')
        if len(parts) == 2:
            try:
                min_val, max_val = float(parts[0]), float(parts[1])
                return (feature_val >= min_val) & (feature_val <= max_val)
            except ValueError:
                pass

    if expr.startswith('>='):
        return feature_val >= float(expr.replace('>=', '').strip())
    elif expr.startswith('<='):
        return feature_val <= float(expr.replace('<=', '').strip())
    elif expr.startswith('>'):
        return feature_val > float(expr.replace('>', '').strip())
    elif expr.startswith('<'):
        return feature_val < float(expr.replace('<', '').strip())

    return pd.Series(False, index=feature_val.index)



class RegimeEvaluator:
    def __init__(self, json_path: str):
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"Regime definitions not found at {json_path}")

        with open(json_path, 'r') as f:
            self.regimes = json.load(f)
        logger.info("loaded %d regime definitions from %s", len(self.regimes), json_path)

    def label_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Evaluates the dataframe against the loaded regime rules.
        Adds 'regime_id' and 'regime_name' to the dataframe.
        Matches the behavior of crank's runtime classifier:
        calculates match scores, filters only complete matches (all rules met),
        and selects the highest matched id.
        """
        results_df = df.copy()
        regime_scores = {}
        regime_matched = {}

        for regime in self.regimes:
            rid = regime['id']
            rules = regime['rules']

            # Create a boolean dataframe for all rules in this regime
            rule_masks = []
            for r in rules:
                feature = r['feature']
                expr = r['expression']

                if feature in df.columns:
                    mask = parse_rule(df[feature], expr)
                else:
                    # Feature missing, assume rule fails.
                    mask = pd.Series(False, index=df.index)
                rule_masks.append(mask)

            if len(rule_masks) == 0:
                continue

            # Count how many rules were met per row
            met_rules = sum(rule_masks)
            total_rules = len(rule_masks)

            # Score is 1.0 if all met, else partial
            score = met_rules / total_rules
            matched = met_rules == total_rules

            regime_scores[rid] = score
            regime_matched[rid] = matched

        # Compile final arrays
        best_rid = np.full(len(df), np.nan)
        best_name = np.full(len(df), "unknown", dtype=object)

        # We need to iterate per row to find the max valid matched
        # For performance, we can just do a vectorized max over the matched regimes

        # Create a dataframe of ONLY the regimes that fully matched
        # Shape: (rows, num_regimes)
        match_df = pd.DataFrame(regime_matched)

        # Since we only consider matched==True, and score for matched is always 1.0,
        # if there are multiple matches, we just pick the first one (idex min) or max_by score.
        # Idx max across columns where value is True:
        def get_best_match(row):
            matches = [col for col in match_df.columns if row[col]]
            if len(matches) > 0:
                # return first match based on the order in JSON
                return matches[0]
            return np.nan

        # Vectorized is faster:
        # idxmax returns the first True column name!
        # But we must mask rows that have no True values
        has_match = match_df.any(axis=1)
        # Using idxmax along axis 1
        best_ids = match_df.idxmax(axis=1)
        best_ids.loc[~has_match] = np.nan

        results_df['regime_id'] = best_ids

        # Map IDs to names
        id_to_name = {r['id']: r['name'] for r in self.regimes}
        results_df['regime_name'] = results_df['regime_id'].map(id_to_name).fillna('unknown')

        dist = results_df['regime_name'].value_counts().to_dict()
        logger.info("regime label distribution: %s", dist)
        return results_df
