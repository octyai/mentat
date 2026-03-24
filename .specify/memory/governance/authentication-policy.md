# Authentication Policy

## Purpose
Defines authentication and authorization requirements for Crank-Control and Crank backend access.

## Authentication requirements
- email/password login is required for normal user access unless an approved alternative flow is documented
- GitHub OAuth may be supported when the required environment variables are present
- sessions are database-backed and server-validated; JWT-only stateless auth is not the default architecture
- session expiry and refresh intervals must be explicit and documented
- session revocation must be effective immediately or near-immediately through the canonical session store

## Approval gate
- new users start unapproved by default unless a bootstrap flow is explicitly documented
- an admin must approve access before dashboard use
- first-user bootstrap logic, if supported, must be explicit, reviewable, and limited to initial setup

## RBAC enforcement
- identity must be resolved from the canonical auth session
- forwarded identity headers to Crank must be generated only by trusted backend layers
- Crank must validate auth context and enforce route-level authorization
- roles must be explicit, documented, and least-privilege by default

## Dev bypass rule
Development bypasses may exist only when all of the following are true:
- they are environment-gated
- they are impossible to enable silently in production
- they are obvious in logs and operator-visible state
- they never weaken production defaults

## Public-route rule
Public routes must be explicitly enumerated and justified. Health and auth bootstrap routes may be public; state-changing operational routes may not.

## Audit and secret rules
- auth actions that grant, revoke, or elevate access must be auditable
- secrets and session material must not be logged
- auth config must not drift independently from documented policy

## Related references
- @./control-plane-api-boundary-policy.md
- @./incident-and-recovery-policy.md
