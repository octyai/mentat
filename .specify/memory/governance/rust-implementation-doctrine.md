# Rust Implementation Doctrine

## Purpose
Defines the high-level Rust rules for performance, reliability, ownership clarity, async correctness, and boundary hygiene.

## Core stance
Rust changes must favor predictable performance, memory safety, explicit ownership, failure visibility, and simple data flow in hot paths.

## Hot-path rules
In latency-sensitive paths:
- avoid unnecessary allocation and cloning
- avoid stringly-typed hot-path logic
- prefer preallocation and bounded structures where justified
- minimize lock contention
- keep serialization out of critical loops unless required
- separate control-path work from execution-path work

## Async discipline
- do not block Tokio worker threads
- make timeouts, cancellation, and shutdown semantics explicit
- design backpressure intentionally
- use bounded concurrency where fan-out can explode

## Error model
- prefer typed errors for domain-relevant failures
- do not use panic-driven control flow in runtime code
- avoid `unwrap` and `expect` outside tests or true impossible-state assertions

## Trait and interface design
- prefer narrow, capability-oriented traits
- avoid broad god-traits
- keep interfaces mockable and contract-focused

## Serialization discipline
Boundary types must be explicit. Internal engine state should not leak as accidental API shape.

## Reliability rules
- retries must be explicit and duplicate-safe
- shutdown behavior must be deterministic
- shared mutable state must be minimized and justified
- concurrency primitives should be chosen for contention profile, not habit

## Detailed checklist
Use the companion checklist for repo-specific good patterns and anti-patterns.

## Related references
- `@.specify/memory/governance/rust-good-vs-antipatterns.md`
- `@.specify/memory/governance/testing-and-debugging-policy.md`
- `@.specify/memory/governance/metrics-and-observability-convention.md`
