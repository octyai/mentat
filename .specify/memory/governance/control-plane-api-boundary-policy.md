# Control Plane API Boundary Policy

## Ownership
Crank owns runtime truth and machine-readable operational endpoints.
Crank-Control and TUI clients consume those endpoints.

## Forbidden patterns
- no shadow backends in Crank-Control
- no duplicated risk logic in clients
- no private proxy layers unless explicitly approved
- no client-side auth fabrication for privileged runtime actions

## Preferred flow
If the UI needs more data, extend Crank contracts first.

## Related references
- @./authentication-policy.md
- @./repo-runtime-boundaries-policy.md
