# Platform Constitution

**Version**: 1.0.0
**Status**: Draft
**Ratified**: TBD
**Last Amended**: 2026-03-23

## 1. Constitutional hierarchy

### 1.1 Order of authority
When rules conflict, authority resolves in this order:

1. Freeze documents for the affected scope and timeframe
2. This constitution
3. Domain governance and policy documents
4. Implementation specs / PRDs / handover guides
5. Repo-local overlays, conventions, and code comments
6. Ad hoc prompts or temporary instructions

### 1.2 Canonical governance rule
Governance is canonical truth unless a freeze document explicitly supersedes it for the exact subject, scope, and time period.

### 1.3 No silent override rule
AI MUST NOT silently override governance with convenience, precedent, or local code patterns.

### 1.4 Financial-governance update rule
Any approved change to financial behavior, execution behavior, portfolio behavior, risk behavior, reconciliation behavior, or market semantics MUST trigger review of the relevant governance and policy documents. If the implementation changes the rules, the governance docs MUST be updated in the same approved change set.

---

## 2. Platform facts

- This platform spans three primary repos: **Crank**, **Crank-Control**, and **Mentat**.
- Persistent storage is **Postgres + TimescaleDB**.
- In-memory coordination and ephemeral shared state are handled by **Dragonfly**.
- There is **no SQLite usage** in the platform architecture unless explicitly approved.
- Prediction-market logic is **tick-native**.
- Exchange-market logic is **bps-native**.
- Quant serves both domains and MUST label conversions explicitly.
- Commits go to the **`dev`** branch unless explicitly specified otherwise.

Platform ownership detail lives in:
- `@.specify/memory/governance/platform-and-domain-doctrine.md`
- `@.specify/memory/governance/repo-runtime-boundaries-policy.md`
- `@.specify/memory/repo/<repo-name>.md`

---

## 3. Required engineering behavior

### 3.1 Blast-radius-first rule
Before making non-trivial changes, AI MUST use Gitnexus or equivalent repo-analysis tooling to understand ownership, blast radius, call paths, dependencies, and likely consequences.

### 3.2 Approval-first rule for sensitive domains
Approval is required before implementing changes that alter financial semantics, execution semantics, fill handling, risk controls, fee handling, persisted contracts, public API behavior, auth behavior, promotion gates, gate structure, or frozen thresholds.

### 3.3 Debugging doctrine
Debugging is investigation first, implementation second. Unless the issue is both obvious and very low blast radius, AI MUST validate the hypothesis with scripts, replays, fixtures, probes, or targeted tests before changing implementation code.

### 3.4 Masking check rule
After implementing a debugging-driven fix, AI MUST perform one more pass to verify the resolved issue was not merely masking a deeper root cause.

### 3.5 No speculative refactor rule
AI MUST NOT use debugging, cleanup, or uncertainty as cover for unrelated refactors or architecture rewrites.

### 3.6 Work-tracking rule
Meaningful work MUST follow the required tracking chain unless a documented fast-path exception clearly applies.

Detailed operating rules live in:
- `@.specify/memory/governance/ai-change-management-policy.md`
- `@.specify/memory/governance/testing-and-debugging-policy.md`
- `@.specify/memory/governance/work-tracking-policy.md`
- `@.specify/memory/governance/documentation-and-roadmap-policy.md`
- `@.specify/memory/governance/handover-and-outsourced-review-policy.md`

---

## 4. Non-negotiable runtime and financial principles

- Capital preservation outranks feature velocity.
- Runtime risk enforcement is mandatory.
- Position and exposure truth derive from canonical execution state, not intent.
- Never invent financial values, fills, balances, prices, or safety-critical defaults.
- Venue-native semantics must be preserved; do not flatten materially different market structures into fake universal abstractions.
- Latency and stability are co-equal requirements.
- No critical path may be added without observability, auditability, and explicit degraded-mode behavior when applicable.

Detailed policy lives in:
- `@.specify/memory/governance/financial-safety-policy.md`
- `@.specify/memory/governance/execution-policy.md`
- `@.specify/memory/governance/risk-policy.md`
- `@.specify/memory/governance/metrics-and-observability-convention.md`
- `@.specify/memory/governance/gate-framework-contract.md`
- `@.specify/memory/freeze/frozen-thresholds.md`

---

## 5. Codebase construction rules

- Prefer focused modules and explicit contracts over monoliths.
- New venues, strategies, policies, and subsystems MUST be added through composable boundaries such as traits, registries, adapters, factories, and config gates.
- Boundary-crossing types MUST use explicit DTOs, schemas, or contracts.
- Hot-path Rust code MUST favor predictable performance, memory safety, explicit ownership, bounded concurrency, and failure visibility.
- Disabled subsystems must degrade cleanly rather than remain half-initialized.

Detailed policy lives in:
- `@.specify/memory/governance/platform-and-domain-doctrine.md`
- `@.specify/memory/governance/rust-implementation-doctrine.md`
- `@.specify/memory/governance/rust-good-vs-antipatterns.md`
- `@.specify/memory/governance/naming-and-units-convention.md`
- `@.specify/memory/governance/config-and-state-ownership-policy.md`

---

## 6. Quant and promotion rules

- Mentat researches; Crank executes.
- Research assumptions MUST NOT enter live runtime paths without explicit promotion criteria, parity evidence, and governance approval.
- Quant logic must preserve unit semantics across ticks, bps, price, returns, probabilities, contracts, and scores.
- Venue-specific microstructure features remain venue-specific unless the methodology explicitly uses cross-venue confirmation.

Detailed policy lives in:
- `@.specify/memory/governance/quant-promotion-policy.md`
- `@.specify/memory/governance/venue-and-market-semantics-policy.md`
- `@.specify/memory/governance/repo-runtime-boundaries-policy.md`

---

## 7. Security and control-plane rules

- State-changing endpoints MUST be authenticated, authorized, and auditable.
- Secrets MUST NOT be hard-coded or logged.
- Crank publishes runtime truth; control planes consume it.
- If a UI or TUI needs more data, extend Crank contracts first.

Detailed policy lives in:
- `@.specify/memory/governance/authentication-policy.md`
- `@.specify/memory/governance/control-plane-api-boundary-policy.md`
- `@.specify/memory/governance/security-and-incident-policy.md`

---

## 8. Repo overlay rule

Each repo MUST carry exactly one repo-local overlay in `.specify/memory/repo/<repo-name>.md`. That overlay should contain only repo-specific truth: ownership, boundaries, common task loading guidance, and local reminders that are worth loading every time.

Recommended overlays:
- Crank: `@.specify/memory/repo/crank.md`
- Crank-Control: `@.specify/memory/repo/crank-control.md`
- Mentat: `@.specify/memory/repo/mentat.md`

---

## 9. Reference index

Load only the documents relevant to the task at hand.

### Core architecture and boundaries
- `@.specify/memory/governance/platform-and-domain-doctrine.md`
- `@.specify/memory/governance/repo-runtime-boundaries-policy.md`
- `@.specify/memory/governance/control-plane-api-boundary-policy.md`

### Financial behavior and runtime safety
- `@.specify/memory/governance/financial-safety-policy.md`
- `@.specify/memory/governance/risk-policy.md`
- `@.specify/memory/governance/execution-policy.md`
- `@.specify/memory/governance/gate-framework-contract.md`
- `@.specify/memory/freeze/frozen-thresholds.md`
- `@.specify/memory/governance/venue-capability-matrix.md`
- `@.specify/memory/governance/venue-and-market-semantics-policy.md`

### Storage, contracts, and units
- `@.specify/memory/governance/storage-and-data-contract-policy.md`
- `@.specify/memory/governance/config-and-state-ownership-policy.md`
- `@.specify/memory/governance/naming-and-units-convention.md`

### Rust and implementation quality
- `@.specify/memory/governance/rust-implementation-doctrine.md`
- `@.specify/memory/governance/rust-good-vs-antipatterns.md`
- `@.specify/memory/governance/testing-and-debugging-policy.md`
- `@.specify/memory/governance/metrics-and-observability-convention.md`

### AI workflow and planning
- `@.specify/memory/governance/ai-change-management-policy.md`
- `@.specify/memory/governance/work-tracking-policy.md`
- `@.specify/memory/governance/documentation-and-roadmap-policy.md`
- `@.specify/memory/governance/handover-and-outsourced-review-policy.md`

### Quant and research
- `@.specify/memory/governance/quant-promotion-policy.md`

### Security and operations
- `@.specify/memory/governance/authentication-policy.md`
- `@.specify/memory/governance/security-and-incident-policy.md`
- `@.specify/memory/freeze/README.md`
