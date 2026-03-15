# PRDM2: ONNX Export + Inference Integration (M-PRD-034)

**Milestone goal:** Export trained LightGBM model to ONNX, integrate ML inference path into classifier with heuristic fallback.

## Tasks

- [ ] **T1:** `export_leader_model_onnx()` — LightGBM → ONNX + config JSON. Files: `src/mentat/polymarket/leader_model.py`. Tests: 4 in `tests/test_leader_ml.py`.
- [ ] **T2:** ML inference path in `classify_leader()` with heuristic fallback. Files: `src/mentat/polymarket/classifier.py`. Tests: 3 in `tests/test_polymarket_leader.py`.
- [ ] **T3:** `ClassificationResult.method` field ("heuristic" or "ml_model"). Files: `src/mentat/polymarket/classifier.py`. Tests: via T2.
- [ ] **T4:** Include ONNX in `build_polymarket_bundle()` when available. Files: `src/mentat/polymarket/bundle.py`. Tests: 2 in `tests/test_polymarket_edge.py`.
- [ ] **T5:** Add `onnxmltools>=1.12` dependency. Files: `pyproject.toml`, `requirements.txt`. Tests: N/A.
- [ ] **T6:** Document optional ONNX artifact in `artifact_schema.py`. Files: `src/mentat/export/artifact_schema.py`. Tests: 1 in `tests/test_artifact_schema.py`.

## Definition of Done

All 6 tasks complete, 10 tests passing, no regressions.
