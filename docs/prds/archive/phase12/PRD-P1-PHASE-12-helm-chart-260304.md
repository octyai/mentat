# PRD — Helm Chart

**Doc ID:** M-PRD-110
**Priority:** P1
**Phase scope:** Phase 12 — Track B (Deployment)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Create a full Helm chart in `deploy/helm/mentat/` with templated Kubernetes resources, values.yaml for configuration, ServiceMonitor for Prometheus Operator integration, and NOTES.txt for post-install instructions.

---

## Context

Phase 12 Kubernetes manifests (M-PRD-109) provide static deployment. A Helm chart adds parameterization, versioning, and release management. The `deploy/helm/mentat/` directory already contains Chart.yaml, values.yaml, templates/, and a test connection template.

---

## Phase Scope

1. **Chart.yaml:** Chart version 0.1.0, appVersion matching Mentat release, description, maintainers
2. **values.yaml:** All configurable parameters (replicas, image, resources, probes, persistence, autoscaling, monitoring, alerting)
3. **Templates:** Deployment, Service, ConfigMap, Secret, PVC, HPA, PDB templates with Helm value injection and _helpers.tpl for common labels/selectors
4. **ServiceMonitor:** Prometheus Operator CRD for automatic scrape target discovery on /metrics endpoint
5. **NOTES.txt:** Post-install instructions showing service URL and monitoring setup
6. **Test:** templates/tests/test-connection.yaml for `helm test` validation

---

## Non-goals

- No Helm chart repository publishing (local chart only)
- No subchart dependencies
- No Helmfile or ArgoCD integration

---

## Interfaces / Contracts

**values.yaml key parameters:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| replicaCount | 2 | Pod replicas |
| image.repository | mentat | Container image |
| image.tag | latest | Image tag |
| resources.limits.memory | 512Mi | Memory limit |
| resources.limits.cpu | 500m | CPU limit |
| persistence.size | 10Gi | PVC size |
| autoscaling.enabled | true | HPA toggle |
| autoscaling.minReplicas | 2 | Min pods |
| autoscaling.maxReplicas | 8 | Max pods |
| monitoring.enabled | true | ServiceMonitor toggle |
| monitoring.interval | 30s | Scrape interval |

---

## Acceptance Criteria

- `helm lint deploy/helm/mentat/` passes without errors or warnings
- `helm template mentat deploy/helm/mentat/` renders valid YAML for all resources
- ServiceMonitor created when monitoring.enabled=true; omitted when false
- `helm test` passes with test-connection pod verifying service reachability
- values.yaml overrides propagate correctly to all templates
- Chart.yaml contains valid semver version and appVersion

---

## Risks

| Risk | Mitigation |
|------|------------|
| Template logic errors in complex conditionals | Helm lint + template rendering in CI |
| values.yaml defaults not suitable for all environments | Document override patterns; provide example overlay files |
| ServiceMonitor CRD not installed in cluster | Conditional rendering; clear error message in NOTES.txt |

---

## Cross-Repo Work Items

- `[repo: mentat]` Helm chart in deploy/helm/mentat/ (Chart.yaml, values.yaml, templates/, tests/)
