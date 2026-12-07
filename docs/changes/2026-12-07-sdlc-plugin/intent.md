# Intent: AI-native SDLC standard for personal projects

## Problem

Personal `flyoverhead` repos have no shared development standard. superpowers produces specs and
plans, but every repo gitignores them (`docs/superpowers/`, `.superpowers/`, and `docs/` in
`terraform` and `flyoverhead.github.io`), so no reviewed artifact survives a squash merge. No repo
has CI, so local hooks and pre-commit are the only gate.

## Outcome

Every non-trivial change in a personal repo leaves `intent.md` → `spec.md` → `plan.md` in git
next to its code, produced by superpowers and orchestrated by one skill, with deterministic
checks where a rule must always hold.

## Source

The Claude article "The AI-native SDLC playbook"
(claude.com/resources/articles/the-ai-native-sdlc-playbook), adapted for a solo maintainer.

## Decisions (2026-12-07)

1. Method: orchestrate superpowers, do not write a parallel workflow.
2. Artifacts are committed to git.
3. Scope: personal projects only. The source of truth for intent is `intent.md` in the repo; there
   is no Jira, and a GitHub issue is optional and only linked.

## Out of scope

Corporate repos (`iac/infra-knowledge`, `iac/infra-skills`), the article's Maintain stage
(σ-band monitoring, Claude Tag), managed settings, DORA metrics, GitHub Actions CI.

## Open questions

See the Questions section of `plan.md`.
