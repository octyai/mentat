# 30 — Cross-Repo Dependencies (Origin-Repo Driven)

## Default behavior (required)
If work in this repo requires changes in another repo:
- DO NOT create a new PRD in the other repo by default.
- Instead, record cross-repo work as tasks inside THIS repo’s PRD/PRDM#.

## How to record cross-repo tasks
In the PRD include a section:

### Cross-Repo Work Items
- [repo: crank] …
- [repo: crank-control] …
- [repo: mentat] …

In PRDM# tasks, prefix every cross-repo checkbox:
- [ ] [repo: crank-control] Add UI panel for …
- [ ] [repo: mentat] Export artifact …
- [ ] [repo: crank] Add endpoint …

## Linking (required)
Every cross-repo task must link to:
- the relevant file/endpoint/contract section in THIS repo’s PRD
- the target repo path(s) it touches

## Exception (optional)
If the other repo’s team needs local tracking (or you explicitly ask):
- create a “mirror stub” PRD in the other repo that links back here.
