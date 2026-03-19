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

# CodeGraphContext MCP

MCP server registered as `CodeGraphContext` in `~/.mcp.json`. Indexes local codebases into a graph database. Use graph tools instead of grep.

## Starting the Server
`cgc mcp start`

## Before any session
```
list_indexed_repositories → if missing: add_code_to_graph(path) → check_job_status(job_id)
```
For active development use `watch_directory` instead — it indexes and watches simultaneously.

## Tools
| Tool | Use |
|---|---|
| `add_code_to_graph` | Index a directory (background, returns job_id) |
| `add_package_to_graph` | Add a package by name |
| `watch_directory` | Index + live-watch |
| `unwatch_directory` | Stop watching |
| `list_watched_paths` | Active watched dirs |
| `check_job_status` | Poll indexing job |
| `list_jobs` | All background jobs |
| `list_indexed_repositories` | All indexed repos |
| `delete_repository` | Remove a repo |
| `find_code` | Symbol/keyword search |
| `list_imports` | Imports in a file |
| `analyze_code_relationships` | Callers, callees, call chains, class hierarchies |
| `find_dead_code` | Unused symbols — verify callers before deleting |
| `calculate_cyclomatic_complexity` | Function complexity score |
| `find_most_complex_functions` | Top N complex functions |
| `execute_cypher_query` | Raw read-only Cypher |
| `visualize_graph_query` | Neo4j Browser visualization URL |

## Impact analysis — always run before editing shared symbols
```
analyze_code_relationships(fn, "callers")     → direct callers
analyze_code_relationships(fn, "call_chain")  → full blast radius
```
Report to user before making changes.

## Graph schema
- Nodes: `File` `Function` `Class` `Method` `Module`
- Edges: `CALLS` `IMPORTS` `EXTENDS` `IMPLEMENTS` `DEFINES`

## What CGC does not have
- **Rename** — use callers + find_code + IMPORTS cypher query to build site list, then rename manually
- **Detect changes from diff** — run `cgc reindex` in terminal after pulls, then re-query
- **Heritage named tool** — query via `execute_cypher_query` with `EXTENDS*` / `IMPLEMENTS`
- **Process-grouped or hybrid search** — `find_code` returns a flat list only
