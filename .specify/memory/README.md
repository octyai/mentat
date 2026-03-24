# Multi-Repo Specify Pack

This pack separates platform-wide memory from repo-local overlays so you can reuse `.specify` across Crank, Crank-Control, and Mentat without making each repo think it owns the others.

## Recommended installation
For each repo:

1. Copy `shared/specify/` into the repo root as `.specify/`
2. Copy the repo-appropriate overlay from `repo-overlays/<repo>/specify/memory/repo/` into `.specify/memory/repo/`
3. Copy the repo-appropriate `repo-overlays/<repo>/claude.md` into the repo root as `./claude.md`
4. Verify that `.specify/memory/constitution.md` remains identical across repos
5. Verify that only the repo overlay and `claude.md` differ

## Resulting per-repo shape

```text
.specify/
  memory/
    constitution.md
    governance/
    freeze/
    repo/
      crank.md           # or crank-control.md or mentat.md
./claude.md
```

## Important note on paths
All symlink/index references in this pack use the root-style format expected by Claude:
- `@.specify/memory/...`

## What not to do
- Do not copy Crank's old constitution into Crank-Control or Mentat unchanged
- Do not use the same `claude.md` in all repos
- Do not move repo-local truth back into the shared constitution unless it is truly platform-wide
