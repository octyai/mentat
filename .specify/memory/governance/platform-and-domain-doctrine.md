# Platform and Domain Doctrine

## Purpose
Defines the core shape of the codebase so AI can reason about boundaries, ownership, modularity, and machine-readable contracts without loading the full constitution.

## Platform identity
Crank is a latency-sensitive, capital-at-risk, multi-venue financial trading platform. It is not a generic CRUD application.

## Domain pillars
- **Prediction**: tick-native market logic, discrete price increments, probability-style settlement semantics.
- **Exchange**: bps-native execution controls, order-book microstructure, venue-specific execution flags.
- **Quant**: research, analytics, inference, and portfolio logic that must operate honestly across both venue families.

## Repo ownership
- **Crank** owns runtime trading, execution, adapters, reconciliation, risk enforcement, and machine-readable runtime truth.
- **Crank-Control** owns operator UX and control-plane presentation.
- **Mentat** owns ML, research, backtesting, insights, feature engineering, experimentation, and promotion evidence.

## Control-plane boundary
Crank-Control and TUIs consume Crank endpoints. They MUST NOT become shadow backends or duplicate server-side trading logic.

## Library-first rule
Reusable behavior should begin as a focused domain module with explicit contracts, tests, and documentation.

## No monolith rule
Files and modules must not accumulate unrelated responsibilities. Split before one unit owns transport, persistence, risk logic, orchestration, config mutation, and presentation at the same time.

## Extension model
New venues, strategies, policies, classifiers, storage backends, or feature sources must be added through traits, registries, adapters, factories, and config gates rather than by forking large orchestrators.

## Optionality rule
Optional subsystems must degrade cleanly when disabled. Disabled means inactive, not half-initialized.

## Boundary-first structure
Prefer top-level partitions by domain boundary, such as:
- `venues/` or `adapters/`
- `execution/`
- `risk/`
- `portfolio/`
- `strategy/`
- `quant/`
- `research_contracts/`
- `persistence/`
- `api/`
- `control_plane/`
- `observability/`
- `config/`
- `governance/`
- `testing/fixtures/`

## Interface rules
- Runtime truth and operator-facing machine-readable data must be published through explicit APIs, streams, or contracts.
- Boundary-crossing types must use DTOs, schemas, or event contracts.
- Internal engine types must not casually leak as public payloads.
- Breaking changes to schemas, APIs, or persisted semantics must be versioned and documented.

## Related references
- `@.specify/memory/governance/repo-runtime-boundaries-policy.md`
- `@.specify/memory/governance/control-plane-api-boundary-policy.md`
- `@.specify/memory/governance/storage-and-data-contract-policy.md`
- `@.specify/memory/governance/naming-and-units-convention.md`
