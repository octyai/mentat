# PRDM1 — Helm Chart: Templated Kubernetes Deployment

**PRD:** `PRD-P1-PHASE-12-helm-chart-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers creation of a full Helm chart in deploy/helm/mentat/ with Chart.yaml, values.yaml, templated resources, ServiceMonitor for Prometheus Operator, and test-connection validation.

---

## Milestone Goal

Create a parameterized Helm chart for Mentat deployment with configurable replicas, resources, persistence, autoscaling, and Prometheus Operator integration via ServiceMonitor.

---

## Tasks

- [x] T1: Create Chart.yaml with metadata
  - Files: `deploy/helm/mentat/Chart.yaml`
  - Tests: Valid Chart.yaml with version 0.1.0, appVersion, description, maintainers
  - Pass/Fail: Pass

- [x] T2: Create values.yaml with all configurable parameters
  - Files: `deploy/helm/mentat/values.yaml`
  - Tests: All parameters defined with sensible defaults; documented inline
  - Pass/Fail: Pass

- [x] T3: Create _helpers.tpl with common template functions
  - Files: `deploy/helm/mentat/templates/_helpers.tpl`
  - Tests: Labels, selectors, fullname functions work correctly
  - Pass/Fail: Pass

- [x] T4: Create templated Deployment, Service, ConfigMap, Secret, PVC, HPA, PDB
  - Files: `deploy/helm/mentat/templates/deployment.yaml`, `service.yaml`, `configmap.yaml`, `secret.yaml`, `pvc.yaml`, `hpa.yaml`, `pdb.yaml`
  - Tests: `helm template` renders valid YAML; values override correctly
  - Pass/Fail: Pass

- [x] T5: Create ServiceMonitor template for Prometheus Operator
  - Files: `deploy/helm/mentat/templates/servicemonitor.yaml`
  - Tests: ServiceMonitor created when monitoring.enabled=true; scrapes /metrics at 30s interval
  - Pass/Fail: Pass

- [x] T6: Create NOTES.txt for post-install instructions
  - Files: `deploy/helm/mentat/templates/NOTES.txt`
  - Tests: Displays service URL and monitoring setup after helm install
  - Pass/Fail: Pass

- [x] T7: Create test-connection template
  - Files: `deploy/helm/mentat/templates/tests/test-connection.yaml`
  - Tests: `helm test` verifies service reachability
  - Pass/Fail: Pass

- [x] T8: Validate chart with helm lint
  - Files: `deploy/helm/mentat/`
  - Tests: `helm lint deploy/helm/mentat/` passes with no errors or warnings
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: Helm lint and template pass

---

## Artifacts

| File | Description |
|------|-------------|
| `deploy/helm/mentat/Chart.yaml` | Chart metadata and version |
| `deploy/helm/mentat/values.yaml` | Configurable parameters with defaults |
| `deploy/helm/mentat/templates/_helpers.tpl` | Common template functions |
| `deploy/helm/mentat/templates/deployment.yaml` | Templated Deployment |
| `deploy/helm/mentat/templates/service.yaml` | Templated Service |
| `deploy/helm/mentat/templates/servicemonitor.yaml` | Prometheus Operator ServiceMonitor |
| `deploy/helm/mentat/templates/NOTES.txt` | Post-install instructions |
| `deploy/helm/mentat/templates/tests/test-connection.yaml` | Helm test pod |
