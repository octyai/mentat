---
name: mentat
description: Python research + backtest + dataset pipelines + model/artifact export to Crank.
version: 1.0
owner: john
priority: enforce-work-tracking
---

# Claude Rules — Mentat

## Source of Truth
Read and follow: `docs/prds/_RULES.md`.

## Repo Identity
Mentat owns research artifacts and contracts consumed by Crank:
- Dataset schemas (Parquet), feature engineering specs, labeling policies
- Training/evaluation pipelines, model selection, ONNX export
- Parity tests and contract drift detection

## Compaction Priority

When compacting, preserve in this order:
1. Current plan steps and their completion status
2. File paths and line numbers referenced in the current task
3. Any financial formulas, thresholds, or risk parameters discussed
4. Decisions made and their rationale
5. Worker results that were applied (discard discarded results)

Discard freely:
- Exploration output from files already committed
- Intermediate build/test output that passed
- Conversational back-and-forth about approach selection

Then when you manually compact, give it direction:
```
/compact Preserve the plan steps, file:line references, and all risk thresholds. Discard exploration output and test results.
```
hooks

## Absolute Do / Don’t
### Do
- Treat artifacts as versioned contracts: feature order, normalization, ONNX I/O names.
- Require parity tests when features or labeling changes.
- Keep research outputs reproducible (fixed seeds, logged params, saved configs).
- Keep config + API contracts documented and stable.
- Use DragonflyDb for routing coms - clean up legacy connections and makes ure their replacement exists.

### Don’t
- Don’t change feature vectors or labeling logic without updating contracts + parity tasks.
- Don’t ship a model artifact without an acceptance section that includes PnL/drawdown metrics and robustness checks.
- Don’t add features without: PRD → PRDM# tasks → PRDS roll-up.
- Don't EVER use fallbacks, synthetic values, defaults, placeholders, or mock data wrt financial items.

## Documentation Discipline
- All feature work documented in `docs/prds/` using the naming convention.
- Roadmap updated when adding new pipelines, datasets, or model families.
- README only for major installation / run / developer workflow changes.

## Cross-Repo Rule
If Mentat changes anything Crank consumes (features/onnx/config):
- Create/update a PRD in Crank documenting required ingestion changes.
- Link the PRDs bidirectionally.

## Work Tracking Priority
Milestones must include checkboxes for:
- dataset contract changes (if any)
- feature contract changes (if any)
- training + evaluation outputs (metrics table)
- export + ingestion validation
- parity test pass/fail

---

## Handover & Outsourced Review Pipeline

### Toggle
Script: `.claude/scripts/toggle-handover.sh`
File: `.claude/settings/handover-team.json` → `handover_team.enabled: true/false`
When disabled, `/handover` is a no-op. Individual reviewers also have their own toggles.

### Domain Expert Team (Outsourced — Qwen 3.5 via LiteLLM on localhost:4000)

| Role | Model | Focus |
|------|-------|-------|
| Quant Risk | qwen3.5-397b | Ruin prevention, Kelly sizing, decision gates, probability math, crypto risk, backtesting integrity |
| Performance | qwen3.5-plus | Hot-path latency, allocations, memory, complexity |
| Architecture | qwen3.5-397b | Signal/risk/execution separation, contract stability, cross-repo impact |
| Tests | qwen3.5-35b-a3b | Ruin scenario tests, edge cases on financial values, state restoration |
| DX | qwen3.5-flash | Naming, docs, error messages |

### In-House Contrarian (Claude — this session)
Runs after all external reviews. Argues against consensus, finds cross-domain blind spots.
Can issue CONTRARIAN OVERRIDE to flag for human decision.

### Workflow
```
/handover <branch> <context>
  → Check toggle (enabled: true?)
  → Gather diff
  → 5 parallel Qwen reviews via MCP
  → Contrarian pass (Claude)
  → Synthesize report to .claude/handover-reports/
```

### Cheap LLM Proxy
`/cheap <task>` routes trivial work to Qwen 3.5 Flash ($0.10/$0.40 per 1M tokens).
NEVER route trading logic, financial calculations, or risk code to cheap. Ever.

### Infrastructure
- LiteLLM: global in `~/.claude/litellm_config.yaml`: `litellm --config ~/.claude/litellm_config.yaml --port 4000`
- MCP servers: global in `~/.claude/mcp.json` (qwen-review + cheap-llm)
- Requires: OPENROUTER_API_KEY in environment
- Skill: `quant-trading-reviewer/` for review checklists and Rust implementation patterns

### Quant Skill
When implementing or reviewing any trading logic, read `quant-trading-reviewer/SKILL.md`.
For concrete Rust patterns (Decimal types, Kelly sizing, risk gate traits, devig functions,
backtest harness guards), read `quant-trading-reviewer/resources/implementation-playbook.md`.

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **mentat** (7079 symbols, 18208 relationships, 300 execution flows). Use the GitNexus MCP tools to understand code, assess impact, and navigate safely.

> If any GitNexus tool warns the index is stale, run `npx gitnexus analyze` in terminal first.

## Always Do

- **MUST run impact analysis before editing any symbol.** Before modifying a function, class, or method, run `gitnexus_impact({target: "symbolName", direction: "upstream"})` and report the blast radius (direct callers, affected processes, risk level) to the user.
- **MUST run `gitnexus_detect_changes()` before committing** to verify your changes only affect expected symbols and execution flows.
- **MUST warn the user** if impact analysis returns HIGH or CRITICAL risk before proceeding with edits.
- When exploring unfamiliar code, use `gitnexus_query({query: "concept"})` to find execution flows instead of grepping. It returns process-grouped results ranked by relevance.
- When you need full context on a specific symbol — callers, callees, which execution flows it participates in — use `gitnexus_context({name: "symbolName"})`.

## When Debugging

1. `gitnexus_query({query: "<error or symptom>"})` — find execution flows related to the issue
2. `gitnexus_context({name: "<suspect function>"})` — see all callers, callees, and process participation
3. `READ gitnexus://repo/mentat/process/{processName}` — trace the full execution flow step by step
4. For regressions: `gitnexus_detect_changes({scope: "compare", base_ref: "main"})` — see what your branch changed

## When Refactoring

- **Renaming**: MUST use `gitnexus_rename({symbol_name: "old", new_name: "new", dry_run: true})` first. Review the preview — graph edits are safe, text_search edits need manual review. Then run with `dry_run: false`.
- **Extracting/Splitting**: MUST run `gitnexus_context({name: "target"})` to see all incoming/outgoing refs, then `gitnexus_impact({target: "target", direction: "upstream"})` to find all external callers before moving code.
- After any refactor: run `gitnexus_detect_changes({scope: "all"})` to verify only expected files changed.

## Never Do

- NEVER edit a function, class, or method without first running `gitnexus_impact` on it.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis.
- NEVER rename symbols with find-and-replace — use `gitnexus_rename` which understands the call graph.
- NEVER commit changes without running `gitnexus_detect_changes()` to check affected scope.

## Tools Quick Reference

| Tool | When to use | Command |
|------|-------------|---------|
| `query` | Find code by concept | `gitnexus_query({query: "auth validation"})` |
| `context` | 360-degree view of one symbol | `gitnexus_context({name: "validateUser"})` |
| `impact` | Blast radius before editing | `gitnexus_impact({target: "X", direction: "upstream"})` |
| `detect_changes` | Pre-commit scope check | `gitnexus_detect_changes({scope: "staged"})` |
| `rename` | Safe multi-file rename | `gitnexus_rename({symbol_name: "old", new_name: "new", dry_run: true})` |
| `cypher` | Custom graph queries | `gitnexus_cypher({query: "MATCH ..."})` |

## Impact Risk Levels

| Depth | Meaning | Action |
|-------|---------|--------|
| d=1 | WILL BREAK — direct callers/importers | MUST update these |
| d=2 | LIKELY AFFECTED — indirect deps | Should test |
| d=3 | MAY NEED TESTING — transitive | Test if critical path |

## Resources

| Resource | Use for |
|----------|---------|
| `gitnexus://repo/mentat/context` | Codebase overview, check index freshness |
| `gitnexus://repo/mentat/clusters` | All functional areas |
| `gitnexus://repo/mentat/processes` | All execution flows |
| `gitnexus://repo/mentat/process/{name}` | Step-by-step execution trace |

## Self-Check Before Finishing

Before completing any code modification task, verify:
1. `gitnexus_impact` was run for all modified symbols
2. No HIGH/CRITICAL risk warnings were ignored
3. `gitnexus_detect_changes()` confirms changes match expected scope
4. All d=1 (WILL BREAK) dependents were updated

## Keeping the Index Fresh

After committing code changes, the GitNexus index becomes stale. Re-run analyze to update it:

```bash
npx gitnexus analyze
```

If the index previously included embeddings, preserve them by adding `--embeddings`:

```bash
npx gitnexus analyze --embeddings
```

To check whether embeddings exist, inspect `.gitnexus/meta.json` — the `stats.embeddings` field shows the count (0 means no embeddings). **Running analyze without `--embeddings` will delete any previously generated embeddings.**

> Claude Code users: A PostToolUse hook handles this automatically after `git commit` and `git merge`.

## CLI

| Task | Read this skill file |
|------|---------------------|
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
