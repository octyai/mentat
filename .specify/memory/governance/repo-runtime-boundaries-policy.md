# Repo and Runtime Boundaries Policy

## Purpose
Defines repo-specific ownership, module boundaries, and runtime expectations for Crank.

## Repo ownership
Crank owns execution, risk gating, exchange and venue adapters, runtime state, reconciliation, and machine-readable APIs.

Crank-Control owns operator UX and control-plane presentation.

Mentat owns ML, research, backtesting, discovery, feature engineering, and promotion evidence.

## Required stance
- correctness over feature velocity
- deterministic timeouts and retries
- tests for risk, execution, and contract behavior
- no API-shape breaks without updating docs and contracts

## Probability-market module ownership
Use explicit applicability boundaries such as:
- `shared_probability_market`
- `copytrade_only`
- `quant_engine_only`
- `polymarket_only`
- `kalshi_pending`

Shared logic must not be duplicated across copytrade and quant engines.

## Searchable markup conventions
The following review markers are allowed in engineering docs and handovers:
- `+++ ADDITION`
- `!!! RECOMMENDATION`
- `??? OPEN QUESTION`
- `*** DECISION REQUIRED`
- `--- DEPRECATED`
- `>>> TODO PRESERVED`

These markers aid review; they do not create governance on their own.

## Testing expectations
Repo-specific financial and execution changes should include:
- unit tests per formula or contract
- property or invariant tests where useful
- replay tests for market data and state reconstruction
- fuzz or boundary tests for parser and guard surfaces
- latency-bucket or performance tests when hot-path behavior changes

## Related references
- @./documentation-and-roadmap-policy.md
- @./control-plane-api-boundary-policy.md
- @./quant-promotion-policy.md
