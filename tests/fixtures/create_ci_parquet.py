#!/usr/bin/env python3
"""Generate a Parquet fixture for CI pipeline run (Crank-compatible schema).

Run from repo root after make_snapshot_fixture.py:
  python tests/fixtures/create_ci_parquet.py --output /tmp/ci_data.parquet --rows 200
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root for imports when run as script
if __name__ == "__main__":
    _root = Path(__file__).resolve().parent.parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

import pyarrow as pa
import pyarrow.parquet as pq

from mentat.loaders import load_snapshots


def create_synthetic_parquet(output_path: Path, n_rows: int = 200) -> None:
    """Write a Parquet file with Crank schema by repeating fixture rows with variation."""
    fixture_path = Path(__file__).resolve().parent / "snapshots.parquet"
    if not fixture_path.is_file():
        print(f"Fixture not found: {fixture_path}. Run: python tests/fixtures/make_snapshot_fixture.py", file=sys.stderr)
        sys.exit(1)
    df = load_snapshots(fixture_path)
    rows = []
    for i in range(n_rows):
        base = df.iloc[i % len(df)].to_dict()
        shift = 0.01 * (i - n_rows // 2)
        bp = base.get("bid_prices")
        ap = base.get("ask_prices")
        bq = base.get("bid_qtys")
        aq = base.get("ask_qtys")
        rows.append({
            "timestamp": 1000 + i,
            "bid_prices": [float(p) + shift for p in (list(bp) if bp is not None else [100.0])],
            "bid_qtys": list(bq) if bq is not None else [1.0],
            "ask_prices": [float(p) + shift for p in (list(ap) if ap is not None else [101.0])],
            "ask_qtys": list(aq) if aq is not None else [1.0],
        })
    table = pa.table({
        "timestamp": pa.array([r["timestamp"] for r in rows], type=pa.uint64()),
        "bid_prices": pa.array([r["bid_prices"] for r in rows], type=pa.list_(pa.float64())),
        "bid_qtys": pa.array([r["bid_qtys"] for r in rows], type=pa.list_(pa.float64())),
        "ask_prices": pa.array([r["ask_prices"] for r in rows], type=pa.list_(pa.float64())),
        "ask_qtys": pa.array([r["ask_qtys"] for r in rows], type=pa.list_(pa.float64())),
    })
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, output_path)
    print(f"Wrote {output_path} ({n_rows} rows)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Create synthetic Parquet for CI pipeline")
    parser.add_argument("--output", type=Path, required=True, help="Output Parquet path")
    parser.add_argument("--rows", type=int, default=200, help="Number of rows (default: 200)")
    args = parser.parse_args()
    create_synthetic_parquet(args.output, n_rows=args.rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
