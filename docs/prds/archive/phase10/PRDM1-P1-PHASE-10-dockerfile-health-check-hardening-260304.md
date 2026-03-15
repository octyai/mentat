# PRDM1 — Dockerfile Health Check Hardening: Container Deployment

**PRD:** `PRD-P1-PHASE-10-dockerfile-health-check-hardening-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers creation of production Dockerfile with enhanced /health endpoint verifying database connectivity, models directory, ONNX runtime, and graceful container lifecycle.

---

## Milestone Goal

Enable reliable Mentat deployment in containerized environments (Docker, Kubernetes) with health checks that detect degradation (DB down, models missing, ONNX unavailable) and allow orchestrators to replace unhealthy containers.

---

## Tasks

- [ ] T1: Create base Dockerfile with Python 3.11
  - Files: `Dockerfile`
  - Tests: Docker build succeeds without warnings
  - Pass/Fail: Dockerfile exists and builds

- [ ] T2: Add system dependencies and Python packages
  - Files: `Dockerfile`
  - Tests: Docker build installs psycopg2, onnxruntime, other deps
  - Pass/Fail: All dependencies install; no version conflicts

- [ ] T3: Copy source code and models into image
  - Files: `Dockerfile`, `.dockerignore` (if needed)
  - Tests: Docker build copies files correctly; size reasonable (<2GB)
  - Pass/Fail: Source and models included; build context efficient

- [ ] T4: Define ENTRYPOINT for Mentat process
  - Files: `Dockerfile`
  - Tests: Docker run starts Mentat; process listens on port 8000
  - Pass/Fail: Container starts and API responds to requests

- [ ] T5: Implement /health endpoint with database check
  - Files: `src/health.rs` or `src/api/health.py` (depending on language)
  - Tests: GET /health when DB connected returns 200 OK with db: "ok"
  - Tests: GET /health when DB unavailable returns 503 with error message
  - Pass/Fail: Database connectivity check accurate

- [ ] T6: Implement /health endpoint with models directory check
  - Files: `src/health.rs` or similar
  - Tests: GET /health with models present returns count > 0
  - Tests: GET /health with models missing returns 503
  - Pass/Fail: Model availability detected

- [ ] T7: Implement /health endpoint with ONNX runtime check
  - Files: `src/health.rs` or similar
  - Tests: GET /health can list runtime version, verify library loaded
  - Tests: Mock ONNX load failure; /health returns 503
  - Pass/Fail: ONNX runtime status verified

- [ ] T8: Add HEALTHCHECK instruction to Dockerfile
  - Files: `Dockerfile`
  - Tests: HEALTHCHECK CMD calls /health; interval 10s, timeout 5s, unhealthy after 3 failures
  - Pass/Fail: Docker health check runs correctly

- [ ] T9: Test container startup time (from docker run to /health 200 OK)
  - Files: Script or test to measure startup
  - Tests: Measure startup latency; assert <10s
  - Pass/Fail: Startup time acceptable

- [ ] T10: Test graceful shutdown on SIGTERM
  - Files: Signal handler in main (coordinate with Phase 9)
  - Tests: Send SIGTERM; verify clean exit within 5s
  - Pass/Fail: Graceful shutdown verified

- [ ] T11: Create docker-compose.yml for local testing (Mentat + Crank)
  - Files: `docker-compose.yml`
  - Tests: `docker-compose up` starts all services; health checks pass
  - Pass/Fail: Compose file works for local development

- [ ] T12: Add multi-stage build for smaller image (if applicable)
  - Files: `Dockerfile`
  - Tests: Final image size < 500MB (smaller with multi-stage)
  - Pass/Fail: Image optimized; multi-stage working if Rust

- [ ] T13: Document Dockerfile and deployment in README
  - Files: `docs/DEPLOYMENT.md` or README
  - Tests: Manual review; build, run, troubleshooting documented
  - Pass/Fail: Documentation complete

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: Docker builds and /health checks pass

---

## Artifacts

| File | Description |
|------|-------------|
| `Dockerfile` | Multi-stage production image with HEALTHCHECK |
| `.dockerignore` | Optimize build context (if needed) |
| `src/health.rs` or `src/api/health.py` | Enhanced /health endpoint implementation |
| `docker-compose.yml` | Local development compose file (Mentat + Crank) |
| `docs/DEPLOYMENT.md` | Container deployment documentation |
| Docker image tag | Final built image: `mentat:phase10` or `mentat:latest` |
