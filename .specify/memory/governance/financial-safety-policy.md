# Financial Safety Policy

## Purpose
These rules protect real money, real exposure, and financial truth. They override convenience, style preferences, and implementation shortcuts.

## Cardinal rule
Never invent a number. Return `Err`, `None`, or an explicit rejected state.

No synthetic defaults, silent fallbacks, placeholder balances, phantom prices, fake fills, or mock financial values may reach production paths.

## Non-negotiable requirements
- missing financial fields must stay missing until resolved or rejected
- callers must explicitly handle absent prices, sizes, balances, fees, and sides
- financial parsing functions return `Option` or `Result`, not fabricated defaults
- position, equity, exposure, and PnL truth must derive from canonical state
- runtime must reject or degrade explicitly; it must never fill gaps with made-up values

## Prohibited patterns
Never use the following in financial code paths:
- `unwrap_or(0.0)` on price, size, equity, cost, exposure, fee-sensitive values, or PnL inputs
- `unwrap_or_default()` on financial values or financial structs
- sentinel values such as `-1.0` or `999.0` to mean missing data
- parsers that hide missingness behind default arguments
- defaulting trade direction, outcome side, or order side
- phantom constructors that seed non-zero financial state
- silent parse swallowing that allows execution to continue on missing financial inputs
- mock seed data in non-test runtime code

## Narrowly allowed defaults
Only provably harmless metadata defaults may use a fallback, such as:
- empty string identifiers that do not affect execution semantics
- telemetry timestamps used only for logging
- explicitly conservative fee defaults when governance confirms that the default cannot create phantom profit or understate risk

When in doubt, do not default.

## Runtime verification rules
- account state must expose a verified gate before trading actions are allowed
- cancel or event emission code must not fabricate market identifiers or financial context
- in-memory adapters and sims must not seed fake profitable balances unless the mode is an explicitly labeled test harness
- any sim balance or test balance must be clearly mode-scoped and impossible to confuse with live state

## Review and linter hazard rule
After editing financial-safety-sensitive files, re-read the produced file or diff to verify that formatting tools, codegen, or linters did not reintroduce unsafe defaults.

## Required checklist
- no defaulted financial values in parse or transform layers
- no sentinel markers treated as numbers
- no side or outcome inference from absence
- missing balances cause explicit failure or block, not zero substitution
- verified gates are enforced before trading
- replay and regression coverage exists for the changed risk surface

## Change-control rule
Any change to financial semantics requires approval first and must update the relevant governance and policy documents in the same approved change set.

## Related references
- @./risk-policy.md
- @./execution-policy.md
- @./testing-and-debugging-policy.md
