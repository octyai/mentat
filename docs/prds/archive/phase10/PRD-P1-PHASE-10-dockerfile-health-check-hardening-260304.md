# PRD — Dockerfile Health Check Hardening

**Doc ID:** M-PRD-096
**Priority:** P1
**Phase scope:** Phase 10 — Track E
**Status:** Pending
**Owner:** Mentat
**Platforms:** Mentat (containerized deployment)
**Last updated:** 2026-03-04

**Scope:** Create production Dockerfile for Mentat with enhanced /health endpoint that verifies: (1) database connectivity (SQLite/PostgreSQL); (2) models directory accessibility and ONNX files present; (3) ONNX runtime library availability; (4) graceful container startup sequencing.

---

## Context

Phase 8 and Phase 9 introduced model governance and inference APIs. Mentat now runs in containers (Kubernetes, Docker Compose) alongside Crank. Without a proper health check, orchestrators cannot detect when Mentat is degraded (DB unavailable, missing models, ONNX runtime failed to load). This risks silent failures where requests fail but pod stays "healthy."

A comprehensive health endpoint and Dockerfile ensure reliable containerized deployment.

---

## Phase Scope

1. **Create Dockerfile**
   - Base image: python:3.11-slim (or rust-based if multi-stage)
   - Install dependencies: psycopg2, onnxruntime, other system libs
   - Copy source code and models
   - Expose port (8000 for API, 9999 for metrics)
   - Define ENTRYPOINT (start main.py or mentat binary)

2. **Enhance /health endpoint**
   - Check database: connection pool status, can execute query
   - Check models directory: readable, contains *.onnx files, >= 1 model
   - Check ONNX runtime: can load a test model (or verify library linked)
   - Return 200 OK with JSON: `{ "status": "healthy", "db": "ok", "models": 2, "onnx": "ok" }`
   - Return 503 if any check fails

3. **Docker HEALTHCHECK instruction**
   - Call GET /health every 10s
   - Timeout 5s per check
   - Unhealthy after 3 failures
   - Start period 30s (allow startup time)

4. **Startup sequencing**
   - DB migrations run on container start (if using migrations)
   - Models preloaded into memory before API listens
   - Graceful shutdown on SIGTERM (coordinate with Phase 9 shutdown)

---

## Non-goals

- No Kubernetes manifest files (YAML) in Phase 10; just Dockerfile
- No registry setup or CI/CD integration (Phase 11 concern)
- No performance tuning (Dockerfile focus on correctness)

---

## Interfaces / Contracts

**Health endpoint response:**

```json
{
  "status": "healthy",
  "timestamp": "2026-03-04T12:00:00Z",
  "checks": {
    "database": {
      "status": "ok",
      "type": "sqlite",
      "response_time_ms": 5
    },
    "models": {
      "status": "ok",
      "count": 3,
      "models": ["kelly-v2", "hmm-regime", "cvar-v1"]
    },
    "onnx_runtime": {
      "status": "ok",
      "version": "1.16.0"
    }
  }
}
```

---

## Acceptance Criteria

- Dockerfile exists at repo root: `Dockerfile`
- Image builds without errors: `docker build -t mentat:latest .`
- Container starts: `docker run -p 8000:8000 mentat:latest`
- /health endpoint accessible and returns 200 OK with full JSON
- HEALTHCHECK instruction present in Dockerfile
- Health check fails gracefully if DB unavailable (returns 503, message explains why)
- Health check fails gracefully if models missing (returns 503 + list of expected models)
- ONNX runtime check verifies library loaded (not just import; actual inference capability)
- Startup time: <10s before API listens (measure from docker run to first successful /health)
- Graceful shutdown: SIGTERM triggers cleanup, exits within 5s

---

## Risks

| Risk | Mitigation |
|------|------------|
| Health check too strict; false positives on transient errors | Implement retry logic in health check; distinguish transient vs. permanent failures |
| ONNX runtime version incompatible; runtime fails to load | Pin ONNX runtime version in Dockerfile; test image against real models |
| Models missing after container rebuild | Include models in Docker build context; use .dockerignore to exclude test artifacts |
| Startup time exceeds orchestrator timeout | Log startup milestones; ensure each phase (<3s): migrations → model load → API listen |

---

## Cross-Repo Work Items

- `[repo: mentat]` Dockerfile with /health endpoint enhancements (DB, models, ONNX checks) and HEALTHCHECK instruction
