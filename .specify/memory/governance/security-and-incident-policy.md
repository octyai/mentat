# Security and Incident Policy

## Purpose
Defines baseline security, auditing, and incident-readiness expectations for runtime systems and operational interfaces.

## Secret handling
Secrets must not be hard-coded, logged, embedded in fixtures that leak into normal workflows, or exposed through convenience debug paths.

## Least privilege
Service credentials, API keys, and operational controls should use the minimum privilege necessary.

## Mutation control
State-changing endpoints must be authenticated, authorized, and auditable.

## Incident readiness
Systems should support reconstruction of what happened during an outage, reject storm, bad deployment, reconciliation break, or risky execution window.

## Restart and rotation safety
Credential rotation and service restart procedures must preserve correctness and explicitness of runtime state.

## Failure visibility
No silent fallback is allowed in execution, risk, persistence, reconciliation, model inference, or market-data normalization unless governance explicitly allows degraded mode.

## Related references
- `@.specify/memory/governance/authentication-policy.md`
- `@.specify/memory/governance/incident-and-recovery-policy.md`
- `@.specify/memory/governance/metrics-and-observability-convention.md`
