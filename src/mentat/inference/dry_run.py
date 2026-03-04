# Dry-run validation for strategy artifacts.

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def validate_strategy(strategy_dir: Path) -> dict[str, Any]:
    """Run dry-run validation on a strategy artifact bundle.

    Checks:
    1. Required files exist (strategy_spec.json, feature_mapping.json, bundle.json, report.md)
    2. Strategy spec has valid structure (name, rules, feature_names)
    3. Feature mapping is consistent with spec
    4. Status field is valid

    Returns:
        Dict with "valid" bool, "checks" list, and "errors" list.
    """
    strategy_dir = Path(strategy_dir)
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    # Check 1: Required files
    required = ["strategy_spec.json", "bundle.json", "report.md", "feature_mapping.json"]
    for fname in required:
        exists = (strategy_dir / fname).is_file()
        checks.append({"check": f"file_exists:{fname}", "passed": exists})
        if not exists:
            errors.append(f"Missing required file: {fname}")

    # Check 2: Strategy spec structure
    spec_path = strategy_dir / "strategy_spec.json"
    spec_data: dict[str, Any] = {}
    if spec_path.is_file():
        try:
            spec_data = json.loads(spec_path.read_text())
            has_name = bool(spec_data.get("name"))
            checks.append({"check": "spec_has_name", "passed": has_name})
            if not has_name:
                errors.append("Strategy spec missing 'name' field")

            has_rules = "rules" in spec_data
            checks.append({"check": "spec_has_rules", "passed": has_rules})

            # Validate status
            from mentat.inference.artifact import StrategyStatus
            status = spec_data.get("status", "draft")
            valid_status = status in [s.value for s in StrategyStatus]
            checks.append({"check": "valid_status", "passed": valid_status})
            if not valid_status:
                errors.append(f"Invalid status: {status}")
        except (json.JSONDecodeError, OSError) as e:
            checks.append({"check": "spec_parseable", "passed": False})
            errors.append(f"Cannot parse strategy_spec.json: {e}")

    # Check 3: Feature mapping consistency
    mapping_path = strategy_dir / "feature_mapping.json"
    if mapping_path.is_file() and spec_data:
        try:
            mapping_data = json.loads(mapping_path.read_text())
            from mentat.inference.feature_mapping import FeatureMapping
            fm = FeatureMapping.from_dict(mapping_data)

            # Check feature names match spec
            spec_features = spec_data.get("feature_contract", {}).get("feature_names", [])
            if spec_features and fm.feature_names:
                match = set(fm.feature_names) == set(spec_features)
                checks.append({"check": "feature_mapping_matches_spec", "passed": match})
                if not match:
                    errors.append("Feature mapping names don't match spec feature_names")
            else:
                checks.append({
                    "check": "feature_mapping_matches_spec",
                    "passed": True,
                    "note": "skipped (empty features)",
                })

            # Check indices are consistent
            idx_ok = len(fm.feature_indices) == len(fm.feature_names)
            checks.append({"check": "feature_indices_consistent", "passed": idx_ok})
        except (json.JSONDecodeError, OSError) as e:
            checks.append({"check": "mapping_parseable", "passed": False})
            errors.append(f"Cannot parse feature_mapping.json: {e}")

    valid = len(errors) == 0
    logger.info(
        "dry-run validation: valid=%s checks=%d errors=%d",
        valid,
        len(checks),
        len(errors),
    )

    return {
        "valid": valid,
        "strategy_dir": str(strategy_dir),
        "checks": checks,
        "errors": errors,
        "n_checks": len(checks),
        "n_passed": sum(1 for c in checks if c["passed"]),
    }
