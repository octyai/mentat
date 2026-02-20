# Models

Place exported artifacts here for use by Crank:

- **`*.onnx`** — Trained models (gitignored; add specific versions if you want to track them).
- **Feature config** — JSON or TOML with feature names, order, and normalization (see `docs/DATA_CONTRACTS.md`).
- **Run doc** — Short description per run: labeling rule, train/val/test periods, thresholds for converting model output to signals.

Naming suggestion: e.g. `mentat_v1_<symbol>_<date>.onnx` and a matching `mentat_v1_<symbol>_<date}_features.json` so Crank can load the correct pair.
