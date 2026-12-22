# devops

Claude Code plugin marketplace. Each plugin lives in its own top-level directory with `.claude-plugin/plugin.json`, `skills/`, optional `agents/`, `evals/`, a `README.md` and a `CHANGELOG.md`.

## Rules

- Semver bumps update `plugin.json` and `.claude-plugin/marketplace.json` together.
- A change to a plugin's shipped files needs a plugin version bump and CHANGELOG section, plus a `metadata.version` bump in `.claude-plugin/marketplace.json` and a root `CHANGELOG.md` section naming the plugin (`scripts/release.py check`). Release tags are marketplace-wide `vX.Y.Z`, signed and created by the maintainer with `scripts/release.py tag --push --release`, never by Claude or CI; there are no per-plugin tags.
- CHANGELOG sections are keyed by ISO date (`## 2026-11-02`), written in the same change.
- Update the plugin README and docs with every behaviour change.
- Run `python3 scripts/lint_skills.py` before committing.
- Lint with `pre-commit run --all-files` (yamllint, ansible-lint, terraform fmt, shellcheck).
- Run evals by path: `claude plugin eval ./<plugin> --trust-plugin --scaffold --no-publish`. Cases that write files need `--allow-tools Write Edit Bash`.
- Commits: conventional (`feat`, `fix`, `chore`, `docs`, `test`), `git commit -s`, no AI attribution.
- No GitHub write (comment, review, push, PR) without an explicit yes.
- `gh api` is never in `allowed-tools`.
- `Bash(git:*)`, `Bash(git *)` and `Bash(git -C:*)` are never pre-allowed, nor is `git grep`; every agent has a scoped `tools:` line.
- Documented `git diff`, `git show` and patch-showing `git log` calls carry `--no-ext-diff --no-textconv` (lint rule `S11-no-ext-diff`).

## Development standard

Non-trivial changes follow the sdlc standard: run `/sdlc:change`. Artifacts go to
`docs/changes/YYYY-MM-DD-<slug>/` and are committed with the code.
