# Consuming live or replay data from Crank

Mentat can use the same Parquet snapshot schema when data is produced by Crank (e.g. backtest export or a live/replay writer). This doc describes the contract so both systems stay aligned.

---

## Snapshot schema (unchanged)

Same as [DATA_CONTRACTS.md](DATA_CONTRACTS.md) and Crank’s `BacktestEngine::load_data`:

- **Columns:** `timestamp` (UInt64), `bid_prices`, `bid_qtys`, `ask_prices`, `ask_qtys` (List&lt;Float64&gt;).
- **Order:** Bids best-first descending; asks best-first ascending.

If Crank writes snapshots to file or to a queue that Mentat reads (e.g. a directory of Parquet files, or a single file appended per session), use this schema so Mentat’s loader and feature pipeline work without change.

---

## Possible integration patterns

1. **Crank writes Parquet after backtest or replay**  
   Crank writes one or more Parquet files (e.g. under `data/` or a shared path). Mentat loads them with `load_snapshots(path)` or `load_snapshots_from_directory(dir_path)`. No change needed in Mentat beyond pointing `data_path` at that location.

2. **Crank streams snapshots to a file (append)**  
   If Crank appends rows to a Parquet file or writes a new file per day/session, Mentat can load the file(s) when the run is finished. Same schema and loaders apply.

3. **Queue or message bus (future)**  
   If Crank publishes snapshot messages (e.g. over a queue), a small adapter in Mentat could consume them and either (a) build an in-memory DataFrame and run the pipeline, or (b) write Parquet with the same schema and then call the existing loader. The Parquet schema remains the single contract.

---

## Mentat side

- **Loaders:** `mentat.loaders.load_snapshots` and `load_snapshots_from_directory` already expect the Crank schema. Use `time_min_ms` / `time_max_ms` (and optional `symbol` if the data has a symbol column) to restrict to the desired range.
- **No replay loop in Mentat:** Mentat is offline-only; it does not connect to Crank’s live process. Data flows via files (or a future queue consumer that produces the same schema).

---

## Crank side (reference)

To support “Mentat consumes Crank output,” Crank would:

- Reuse the same Parquet row format (timestamp + bid_prices, bid_qtys, ask_prices, ask_qtys) when writing backtest or replay output.
- Optionally document the output path or naming (e.g. in config or docs) so Mentat’s `data_path` or `--data` is easy to set.

No change to Mentat’s data contracts is required; Crank writes the schema that Mentat already reads.
