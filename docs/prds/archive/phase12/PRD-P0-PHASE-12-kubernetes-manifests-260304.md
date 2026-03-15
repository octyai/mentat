# PRD — Kubernetes Manifests

**Doc ID:** M-PRD-109
**Priority:** P0
**Phase scope:** Phase 12 — Track B (Deployment)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Create production-ready Kubernetes manifests in `deploy/k8s/` covering Deployment, Service, ConfigMap, Secret, PersistentVolumeClaim, HorizontalPodAutoscaler, PodDisruptionBudget, and Kustomization overlay structure for multi-environment deployment.

---

## Context

Mentat has been deployed via Docker Compose and manual processes. Phase 12 introduces Kubernetes-native deployment to support horizontal scaling, rolling updates, and production orchestration. The `deploy/k8s/` directory already contains the 8 manifest files created during implementation.

---

## Phase Scope

1. **Deployment:** 2 replicas, resource limits (512Mi/500m), liveness/readiness probes on `/health`, rolling update strategy (maxSurge=1, maxUnavailable=0)
2. **Service:** ClusterIP on port 8000, named port for ServiceMonitor scraping
3. **ConfigMap:** Non-secret configuration (log level, feature flags, database paths, SSE settings)
4. **Secret:** Opaque secret for API keys, database credentials, webhook URLs (base64-encoded placeholders)
5. **PVC:** 10Gi ReadWriteOnce for SQLite databases and model artifacts
6. **HPA:** Scale 2-8 replicas based on CPU utilization (target 70%) and custom metric mentat_api_request_duration_seconds
7. **PDB:** minAvailable=1 to ensure zero-downtime during voluntary disruptions
8. **Kustomization:** Base overlay with all resources; support for dev/staging/prod overlays

---

## Non-goals

- No Istio/service mesh configuration
- No Ingress definition (cluster-specific)
- No CI/CD pipeline for deployment (separate PRD)

---

## Interfaces / Contracts

**Resource specifications:**

| Resource | Spec | Description |
|----------|------|-------------|
| Deployment | 2 replicas, 512Mi/500m limits | API server pods |
| Service | ClusterIP:8000 | Internal service endpoint |
| ConfigMap | 12 keys | Non-secret configuration |
| Secret | 4 keys | Sensitive credentials |
| PVC | 10Gi RWO | Persistent storage |
| HPA | 2-8 replicas, 70% CPU | Autoscaling |
| PDB | minAvailable=1 | Disruption budget |
| Kustomization | base overlay | Multi-environment support |

---

## Acceptance Criteria

- `kubectl apply -k deploy/k8s/` succeeds without errors (dry-run)
- Deployment creates 2 pods with correct resource limits and probes
- Service exposes port 8000 with correct selector labels
- ConfigMap and Secret mounted as environment variables in pods
- PVC bound and mounted at /data for SQLite databases
- HPA scales pods based on CPU utilization
- PDB prevents all-pod eviction during maintenance
- `kustomize build deploy/k8s/` produces valid YAML
- All manifests pass `kubeval` validation

---

## Risks

| Risk | Mitigation |
|------|------------|
| SQLite + PVC not suitable for multi-replica writes | Single-writer pattern; read replicas use separate PVC |
| Resource limits too low for inference workloads | Benchmark in staging; adjust limits based on P95 latency |
| HPA thrashing on bursty traffic | Stabilization window of 300s; scale-down policy conservative |

---

## Cross-Repo Work Items

- `[repo: mentat]` Kubernetes manifests in deploy/k8s/ (8 files)
