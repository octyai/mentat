# 40 — Quality Gates (Do / Don’t)

## Do
- Prefer contracts that are explicit and versionable (schema, fields, artifact metadata).
- Add tests for anything that can lose money, break execution, or corrupt state.
- Keep docs small: PRD = intent + acceptance; PRDM# = checkboxes; PRDS = rollup only.

## Don’t
- Don’t silently change API/config/artifact shapes.
- Don’t merge without updating the active PRDM# checkboxes and PRDS rollup.
- Don’t add features ad hoc; add them to the roadmap phase first.

## Contract change protocol
Any contract change requires:
- PRD update (Interfaces/Contracts + acceptance)
- PRDM# parity task(s)
- explicit mention in PRDS “contract delta” section
