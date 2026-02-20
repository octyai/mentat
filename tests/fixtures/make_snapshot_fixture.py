# One-off script to generate the Parquet fixture with Crank-compatible schema.
# Run from repo root: python tests/fixtures/make_snapshot_fixture.py

import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path

# Schema matching Crank BacktestEngine::load_data: timestamp UInt64, list of float64 for books.
schema = pa.schema([
    ("timestamp", pa.uint64()),
    ("bid_prices", pa.list_(pa.float64())),
    ("bid_qtys", pa.list_(pa.float64())),
    ("ask_prices", pa.list_(pa.float64())),
    ("ask_qtys", pa.list_(pa.float64())),
])

# Two snapshots: simple books for testing.
data = [
    (1000, [99.0, 98.0], [2.0, 1.0], [101.0, 102.0], [1.0, 2.0]),
    (2000, [100.0, 99.0], [1.5, 1.0], [101.0, 102.0], [1.0, 1.5]),
    (3000, [100.0, 99.0], [3.0, 2.0], [101.0, 102.0], [1.0, 1.0]),
]

arrays = [
    pa.array([r[0] for r in data], type=pa.uint64()),
    pa.array([r[1] for r in data], type=pa.list_(pa.float64())),
    pa.array([r[2] for r in data], type=pa.list_(pa.float64())),
    pa.array([r[3] for r in data], type=pa.list_(pa.float64())),
    pa.array([r[4] for r in data], type=pa.list_(pa.float64())),
]
table = pa.table(arrays, names=list(schema.names))

out = Path(__file__).resolve().parent / "snapshots.parquet"
pq.write_table(table, out)
print(f"Wrote {out}")
