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
