# Changelog

## 2026-12-07

### Added

- Skill `change` (`/sdlc:change [what to change]`, also model-invoked in opted-in repositories): picks a tier (trivial, standard, feature), drives `superpowers` brainstorming, writing-plans, worktrees, subagent-driven or inline execution, TDD, code review and branch finishing, and writes `intent.md`, `spec.md` and `plan.md` to `docs/changes/YYYY-MM-DD-<slug>/` instead of the superpowers default paths. Stops for approval after each artifact; arguments never count as approval.
- Bug fixes start with a failing test that is shown failing and locked through `.superpowers/sdlc-state.json` before any plan or fix.
- Review step compares the diff with `plan.md` and `spec.md` task by task, and adds `differential-review` for security-relevant diffs.
- Reference `standard.md` (tiers, artifacts, gates, tests, review, autonomy, Definition of Done) and `intent`, `spec`, `plan` templates.
- Hook `test-lock`: blocks Edit, Write, MultiEdit and NotebookEdit on locked test files while in fix mode.
- Hook `artifact-scrub`: blocks `git commit` when staged `docs/changes/` files contain IPv4 addresses outside loopback and documentation ranges, private keys, token shapes, secret assignments or patterns from `~/.config/sdlc/scrub-deny`; reports file, line and rule without the value.
- `scripts/tests/test_sdlc_hooks.py` and evals for triggering, tier choice, artifact paths and the fix-mode lock.
