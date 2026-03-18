# Mentat

Quantitative research engine and production ML service for prediction market copy trading and crypto strategy inference. Named after the human computers in Frank Herbert's *Dune* — Mentat is the thinking side of a three-repo system where research insight feeds real-time execution.

**Mentat** (Python, research brain) / **Crank** (Rust, execution engine) / **Crank-Control** (Next.js, command interface)

---

## Architecture

```
┌──────────────┐  REST / SSE   ┌──────────────┐  REST / SSE / Dragonfly  ┌──────────────┐
│Crank-Control │◄─────────────►│    Mentat     │◄────────────────────────►│    Crank      │
│  (Next.js)   │               │   (Python)    │                          │    (Rust)     │
│  Command UI  │               │ Research brain│───ONNX + configs────────►│  Exec engine  │
└──────────────┘               └──────────────┘                           └──────────────┘
```

Mentat runs as a production HTTP service alongside Crank. Crank-Control consumes both.

| Integration Surface | Details |
|---------------------|---------|
| REST API | 185 endpoints — models, backtesting, analytics, governance, features, copy trading, research |
| SSE | 39 event types — real-time streaming to Crank and Crank-Control |
| DragonflyDB | 7 inbound channels from Crank (orders, regime, risk, strategy events, wallet intel, market discovery, copytrade) + 1 outbound (mentat_events) |
| Artifacts | ONNX models + feature config JSON + Parquet schemas — consumed by Crank's inference layer |

---

## What You Can Do Today

### ML Pipeline & Model Management

- Train classifiers, regressors, ensembles, temporal attention models, and online learning
- ONNX export with feature config (names, order, normalization) for Crank inference
- Walk-forward, regime-aware, and portfolio-level backtesting
- Monte Carlo simulation, A/B model testing, hyperparameter grid/random search
- Model registry with versioning, promotion, and rollback
- 4 drift detectors (edge decay, classification drift, quality drop, inactivity) with automated retraining pipeline

### Copy Trading Intelligence

- Leader wallet analysis: edge estimation, temporal arbitrage detection, red flag filtering
- Leader quality scoring (heuristic + ML meta-model with LightGBM + ONNX export)
- Multi-leader portfolio optimization (SLSQP, Ledoit-Wolf shrinkage covariance)
- Cross-venue portfolio construction across 4 venues with venue exposure constraints
- 5-factor PnL attribution (leader alpha, timing slippage, fee drag, regime mismatch, correlation cost)
- EWMA-based leader reputation with regime-conditional decay (calm/transition/crisis)
- Automated discovery pipeline with crawler integration and event-driven rebalancing reactor
- Copy-trading backtester: replay leader streams through full pipeline with fee-adjusted returns

### Research & Data Collection

- 5 indexers: Kalshi trades + markets, Polymarket trades + markets, blockchain (FPMM/OrderFilled)
- 22 market microstructure analyses (18 Kalshi, 3 Polymarket, 1 cross-venue animated)
- Blockchain trade decoding: Polygon OrderFilled events, FPMM buy/sell, block timestamp resolution
- Calibration bridge: empirical win-rate curves blended into fair value estimation (IDW adjustment)
- Feature bridge: 20+ research-derived feature specs with extractor DSL, auto-publish, lineage
- On-chain fee verification: uint256-to-USDC conversion, tx hash matching, accuracy metrics

### Quantitative Analytics

- Kelly criterion: binary, general, trade-based, and ruin-adjusted variants
- CVaR / tail risk: historical, parametric, and EVT/GPD; stress test scenarios
- Strategy drift: Sharpe CUSUM, IC decay, regime mismatch, composite score
- Execution algorithms: TWAP, VWAP, optimal-split simulation and comparison
- Volatility regime forecasting: transition model with calibration, prediction, status endpoints
- Market microstructure: Kyle's lambda, liquidity scoring, slippage prediction and calibration

### Production Serving & Observability

- FastAPI with 185 endpoints, SSE streaming (39 event types), OpenAPI + Swagger UI
- Prometheus metrics (counters, histograms, gauges across API, ML, drift, governance)
- Structured alerting pipeline with rules engine and notification dispatch
- DragonflyDB bridge: dual-write events to 7 Crank channels, snapshot state cache
- Background scheduler with configurable jobs (discovery scan, research backfill, retention purge)
- Model governance: audit log, lineage chain/DAG, model cards, promotion decisions, event bridge
- Feature store: 10 modules (registry, streaming, PIT retrieval, caching, serving, contract, lineage, normalization, indicator adapters)
- Database abstraction: SQLite (default) or PostgreSQL + TimescaleDB with shared backend, connection pooling, WAL mode
- K8s manifests, Helm chart (HPA, PDB, ServiceMonitor), Docker, structured logging, DB migrations

---

## Module Maturity

| Module | Purpose | Maturity |
|--------|---------|----------|
| `api` | FastAPI application, 185 endpoints, SSE, Dragonfly bridge, Prometheus | Mature |
| `features` | Feature engineering pipeline, temporal features, config export | Mature |
| `training` | Classifiers, regressors, ensembles, temporal attention, online learning | Mature |
| `backtest` | Standard, walk-forward, regime-aware, portfolio-level, copy-trading | Mature |
| `export` | ONNX export for classifiers, ensembles, attention models | Mature |
| `analytics` | Kelly criterion, CVaR/tail risk, strategy drift, execution algorithms | Mature |
| `evaluation` | Model evaluation metrics, ROC/AUC, calibration | Mature |
| `labeling` | Labeling rules, forward return, train/val/test splits | Mature |
| `pipeline` | End-to-end pipeline orchestration with config | Mature |
| `tuning` | Hyperparameter search (grid, random), cross-validation | Mature |
| `loaders` | Parquet data loading, multi-symbol, incremental | Mature |
| `feature_store` | Registry, streaming, PIT retrieval, caching, serving (10 modules) | Solid |
| `governance` | Audit log, lineage, model cards, promotion, event bridge | Solid |
| `execution` | Drift detection (4 detectors), retraining executor | Solid |
| `alerting` | Rules engine, notification dispatch, Prometheus integration | Solid |
| `polymarket` | Edge analysis, leader quality, portfolio optimization, discovery, rebalancing | Solid |
| `kalshi` | Edge model, fair value, leader analysis, cross-venue comparison | Solid |
| `venues` | VenueAdapter ABC, 4 adapters (Polymarket, Kalshi, Manifold, Metaculus) | Solid |
| `forecasting` | Volatility regime transition model, prediction serving | Solid |
| `microstructure` | Kyle's lambda, liquidity scoring, slippage prediction/calibration | Solid |
| `inference` | Strategy inference job pipeline, rule induction, artifact builder | Solid |
| `db` | Database abstraction (SQLite + PostgreSQL/TimescaleDB), backend factory, schema DDL, connection pooling | Solid |
| `migrations` | Versioned schema migrations for SQLite databases | Solid |
| `research` | PMA fork: 5 indexers, 22 analyses, calibration/feature/attribution bridges | New |

---

## What's Missing

### ML Pipeline

- No GPU training support (CPU-only scikit-learn, LightGBM)
- No distributed training across multiple machines
- No live A/B traffic splitting (offline comparison only)
- No model performance dashboard (metrics exist but no built-in visualization)

### Copy Trading

- No live rebalancing integration with Crank (reactor runs in Mentat, needs execution wiring)
- Discovery relies on Polymarket leaderboard — no independent on-chain wallet scanning
- Attribution is post-settlement only (no real-time P&L estimation)
- No automated leader ejection (reputation decay must be actioned manually)

### Research

- No automated backfill scheduling (scheduler job exists but is disabled by default)
- Blockchain indexing requires archive node access for historical data
- No data quality validation layer (ingested data is trusted)
- On-chain fee verification is Polymarket-only (no Kalshi equivalent)

### Analytics

- Execution algorithms are simulation-only (not wired to Crank's order routing)
- No portfolio-level risk aggregation across copy-trading and direct strategies
- Vol regime model needs retraining workflow (manual reload via API)

### Production

- No authentication layer (wire-ready placeholder at `/api/auth/me`)
- No rate limiting on API endpoints
- CI pipeline exists (3 Python versions, mypy, pipeline-export) but no CD (auto-deploy)
- No live integration tests between Mentat and Crank (Mentat-side PG integration tests exist but cross-repo is manual)
- PostgreSQL mode requires `psycopg[binary,pool]>=3.1` extra and a TimescaleDB instance

---

## Roadmap

### Phase 13 — Cross-Repo Completion (current)

All tracks target Crank or Crank-Control; no Mentat code changes required.

| Track | Item | Owner |
|-------|------|-------|
| B | Promotion hot-swap with feature contract validation | Crank |
| C | Optimal-split execution wiring (decision gate) | Crank |
| D | SSE-to-toast UI wiring, auto-refresh on events | Crank-Control |
| A | Governance API consumption (audit log, model cards) | Crank |

### Natural Next Steps

- **Auth layer** — JWT or API key authentication with role-based access control
- **CI/CD** — GitHub Actions for lint, type-check, test, build
- **Live integration tests** — End-to-end Mentat-to-Crank scenario tests
- **Research backfill scheduling** — Automated periodic indexer runs with data freshness monitoring
- **Model performance dashboards** — Time-series metrics visualization
- **GPU training** — PyTorch/XGBoost GPU backends for larger datasets

---

## Future: AI-Augmented Trading Intelligence

The long-term vision: LLM agents connected via a TUI with bounded tool surfaces that direct Crank and Mentat through their existing APIs.

### Tool Surface

Mentat's 185 endpoints map to four permission categories:

| Category | Description | Examples |
|----------|-------------|---------|
| **Query** (read-only) | Portfolio state, leader analysis, model registry, drift status, feature store, audit log | `GET /api/polymarket/leaders`, `GET /api/governance/audit-log` |
| **Analysis** (compute) | Run backtests, Kelly sizing, CVaR analysis, algo comparison, copy-trading backtest | `POST /api/kelly/sizing`, `POST /api/backtest/copy-trading` |
| **Action** (side effects) | Trigger discovery, submit retraining, optimize portfolio, promote model | `POST /api/discovery/scan`, `POST /api/retraining/requests` |
| **Observation** (streaming) | SSE event stream, regime changes, drift alerts, rebalance decisions | `GET /api/events/stream` |

### MCP-Style Capability Definitions

Each endpoint becomes a tool with:

- **Name** and **description** from OpenAPI schema at `/openapi.json`
- **Input schema** derived from Pydantic request models
- **Permission level** (query / analysis / action / observation)
- **Confirmation gate** — action-category tools require explicit user approval

The OpenAPI schema already provides machine-readable definitions for all 185 endpoints, making automated tool generation straightforward.

### Example Agent Interactions

```
User: "Show me leaders with declining reputation"
  -> GET /api/polymarket/leaders/reputation -> filter trend="declining"

User: "Run a copy-trading backtest for the last 30 days"
  -> POST /api/backtest/copy-trading -> stream results via SSE

User: "Is there drift on the primary model?"
  -> POST /api/models/{name}/drift -> interpret severity -> recommend retraining

User: "Kelly-optimal size for a 60% edge on Polymarket?"
  -> POST /api/kelly/sizing -> return fraction + ruin probability

User: "What happened during the last regime change?"
  -> GET /api/events/history?type=crank.regime_changed -> correlate with drift + attribution
```

### Bounded Architecture

- Agent operates within Mentat's permission model — no raw DB access, no direct exchange interaction
- Financial actions route through Crank's safeguards (Kelly caps, CVaR gates, circuit breakers)
- All agent actions logged to governance audit trail with `source: "agent"`
- Configurable confirmation gates per tool category

### Implementation Path

1. **MCP tool definitions** — Generate from `/openapi.json` schema with permission annotations
2. **Read-only agent** — Query + analysis tools, no side effects
3. **Action tools** — Confirmation gates for discovery, retraining, portfolio optimization, model promotion
4. **Streaming observation** — SSE subscription with proactive alerting and context-aware recommendations

---

## Quick Start

For a complete walkthrough, see **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**.

```bash
# Install
uv sync
uv sync --extra dev                    # tests
uv sync --extra dragonfly              # DragonflyDB pub/sub
uv sync --extra postgres               # PostgreSQL + TimescaleDB backend
uv sync --extra research-all           # research module + blockchain + viz

# Serve
mentat serve                           # http://0.0.0.0:8000
mentat serve --host 0.0.0.0 --port 9000

# Train
mentat --data path/to/snapshots.parquet --output models --model-name my_model

# Test
pytest tests/ -x -q                    # 1966 tests

# Explore API
open http://localhost:8000/docs        # Swagger UI
```

### PostgreSQL + TimescaleDB (optional)

```bash
docker compose -f deploy/docker-compose.test.yml up -d
export DATABASE_URL=postgresql://mentat:mentat@localhost:5433/mentat_test
pytest tests/test_db_integration.py -v  # 32 live PG tests
```

### Kubernetes / Helm

```bash
kubectl apply -f deploy/k8s/            # raw manifests
helm install mentat deploy/helm/mentat/  # Helm chart (HPA, PDB, ServiceMonitor)
```

---

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `MENTAT_HOST` | Bind host | `0.0.0.0` |
| `MENTAT_PORT` | Bind port | `8000` |
| `MENTAT_MODELS_DIR` | Model registry directory | `models` |
| `MENTAT_BASE_DIR` | Root for backtest data paths | cwd |
| `MENTAT_CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:3000` |
| `MENTAT_AUTO_SCHEDULER` | Start background scheduler on boot | `0` |
| `MENTAT_AUTO_REACTOR` | Start rebalancing reactor on boot | `0` |
| `DRAGONFLY_URL` | DragonflyDB/Redis connection URL | disabled |
| `DATABASE_URL` | PostgreSQL connection URL (`postgresql://user:pass@host:5432/db`) | SQLite |
| `DATABASE_MAX_CONNECTIONS` | Connection pool size | `20` |
| `MENTAT_LOG_LEVEL` | Logging level | `INFO` |
| `MENTAT_JSON_LOGS` | Enable JSON structured logging | `0` |
| `MENTAT_LOG_FILE` | File path for file handler | — |

See `examples/mentat-serve.env` for all options.

---

## Repository Layout

```
src/mentat/
  api/              FastAPI app (185 endpoints), SSE, Dragonfly bridge, Prometheus
  features/         Feature engineering pipeline, temporal features, config export
  feature_store/    Registry, streaming, PIT retrieval, caching, serving (10 modules)
  training/         Classifiers, ensembles, temporal attention, online learning
  backtest/         Standard, walk-forward, regime-aware, portfolio, copy-trading
  export/           ONNX export for all model types
  analytics/        Kelly, CVaR/tail risk, strategy drift, execution algorithms
  evaluation/       Model evaluation metrics and calibration
  labeling/         Labeling rules and train/val/test splits
  pipeline/         End-to-end orchestration with config
  polymarket/       Edge analysis, quality scoring, portfolio, discovery, rebalancing
  kalshi/           Edge model, fair value, cross-venue comparison
  venues/           VenueAdapter ABC + 4 adapters
  research/         5 indexers, 22 analyses, calibration/feature/attribution bridges
  governance/       Audit log, lineage, model cards, event bridge
  db/               Database abstraction (SQLite/PostgreSQL), backend factory, schema DDL
  execution/        Drift detection, retraining executor
  forecasting/      Vol regime transition model
  microstructure/   Kyle's lambda, liquidity, slippage
  inference/        Strategy inference jobs, rule induction
  alerting/         Rules engine, notification dispatch
  tuning/           Hyperparameter search
  loaders/          Parquet data loading
  migrations/       Versioned schema migrations
data/               Parquet datasets (gitignored)
models/             ONNX models + feature configs (gitignored)
notebooks/          Jupyter exploration notebooks
deploy/
  docker-compose.test.yml  PostgreSQL + TimescaleDB for integration testing
  k8s/              Raw Kubernetes manifests
  helm/mentat/      Helm chart (Deployment, Service, HPA, PDB, ServiceMonitor)
docs/               Data contracts, API contract, integration guides
tests/              1966 tests
```

---

## Cross-Repo Integration

### Crank (Rust execution engine)

- **Artifacts:** ONNX models + feature config JSON (names, order, normalization)
- **REST API:** Kelly sizing, CVaR limits, execution posting, drift detection, promotion, portfolio weights
- **SSE:** 39 event types streaming from Mentat to Crank
- **DragonflyDB:** 7 inbound channels (orders, regime, risk, strategy events, wallet intel, market discovery, copytrade) + 1 outbound (mentat_events)
- **Contracts:** [CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md), [DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md)

### Crank-Control (Next.js command interface)

- **Environment:** `NEXT_PUBLIC_MENTAT_API_URL=http://localhost:8000`
- **Consumption:** All 185 endpoints, SSE for real-time updates
- **Setup:** [CRANK_CONTROL_INTEGRATION.md](docs/CRANK_CONTROL_INTEGRATION.md)

---

## Documentation

| Document | Contents |
|----------|----------|
| [GETTING_STARTED.md](docs/GETTING_STARTED.md) | Step-by-step guide: install, train, serve, connect to Crank |
| [API_CONTRACT.md](docs/API_CONTRACT.md) | All 185 endpoints with request/response schemas |
| [DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md) | Parquet snapshot schema, feature vector contract |
| [CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md) | ONNX contract, feature config, backtest parity |
| [CRANK_CONTROL_INTEGRATION.md](docs/CRANK_CONTROL_INTEGRATION.md) | Quick setup guide for Crank-Control |
| [ROADMAP.md](ROADMAP.md) | 18-phase implementation history and current roadmap |
| Swagger UI | `http://localhost:8000/docs` (live) |
| OpenAPI JSON | `http://localhost:8000/openapi.json` (machine-readable) |

---

## License

Proprietary. Copyright (c) 2024-2026 John Knowles. All Rights Reserved. No use, copying, modification, or distribution permitted without prior written consent. See [LICENSE](LICENSE) for full terms.
