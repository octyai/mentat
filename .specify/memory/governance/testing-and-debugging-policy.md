# Testing and Debugging Policy

## Debugging doctrine
Debugging is investigation first, implementation second.

## Required debugging flow
1. State the failure clearly.
2. Form a hypothesis.
3. Create a script, replay, targeted test, fixture, or probe to validate the hypothesis.
4. Confirm the failing condition.
5. Implement the smallest justified fix.
6. Re-run the validation artifact.
7. Run a masking check to ensure the fix did not merely hide a deeper issue.

## When direct fixes are allowed
A direct fix is allowed only when the defect is both:

- easy to identify
- very low impact radius

## Validation artifacts
Preferred artifacts include:

- unit tests
- integration tests
- market-data replay scripts
- deterministic fixtures
- one-off diagnostic scripts
- latency or contention benchmarks

## Anti-patterns
Do not:

- patch first and explain later
- convert debugging into a refactor spree
- rely on manual inspection alone for risky domains
- accept a green compile as proof of correctness
