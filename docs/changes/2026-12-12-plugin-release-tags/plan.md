# Plan: track plugin releases with tags and changelogs

Tier: feature. Spec: `spec.md` in this folder.

## Tasks

1. **Tests first for `release.py`.**
   - Files: `scripts/tests/test_release.py`.
   - Test: `python3 -m pytest -q scripts/tests/test_release.py`.
   - Done when the tests fail only because `release.py` is missing. They cover:
     - `check`: passes on a bump with a CHANGELOG change; fails without a bump, without a
       CHANGELOG change, on a version mismatch and on a stale `pyproject`; ignores changes only
       to `tests/`, `evals/` and `README.md`; exempts a new plugin.
     - Notes: section windowing for a first and a later tag, and link stripping.
     - `tag --dry-run`: lists only untagged versions and refuses an unmerged ref.
2. **`release.py`.**
   - Files: `scripts/release.py`.
   - Test: task 1 tests.
   - Done when they pass.
3. **`bump_plugin.py` pyproject sync.**
   - Files: `scripts/bump_plugin.py`, `scripts/tests/test_bump_plugin.py`.
   - Test: a new case where a matching `pyproject.toml` gets its version and a non-matching one
     is untouched.
   - Done when `scripts/tests` passes.
4. **CI job.**
   - Files: `.github/workflows/ci.yml` (`release-check` on `pull_request`, `fetch-depth: 0`).
   - Test: yamllint on tracked YAML, and `python3 scripts/release.py check --base origin/main`
     run locally on this branch.
   - Done when both pass.
5. **Docs.**
   - Files: `README.md` "Releasing" subsection under Development; `CLAUDE.md` rule line;
     `static-analysis/CHANGELOG.md` date 2026-12-11 changed to 2026-12-12.
   - Test: read through.
   - Done when the README shows the post-merge commands, including the backfill.
6. **video-summary port.**
   - Files:
     - `scripts/release.py` and `scripts/bump_plugin.py`, byte-identical to devops-plugins.
     - `tests/test_release.py` and `tests/test_bump_plugin.py`.
     - `CHANGELOG.md` with 2026-10-21, 2026-11-19 and 2026-11-29, written from the commit
       messages.
     - `pyproject.toml` set to 0.2.1.
     - `.github/workflows/ci.yml` `release-check` job.
     - README "Releasing", a CLAUDE.md rule line, and a copy of this change folder.
   - Test: `python3 -m pytest -q`, `cmp` of the two scripts, and
     `python3 scripts/release.py check --base origin/main`.
   - Done when all pass.
7. **Backfill dry run.**
   - Commands: `python3 scripts/release.py tag --dry-run --at <sha>` for each backfill commit, in
     both repositories.
   - Done when the tag names and notes are shown and reviewed:
     - devops-plugins: 30 tags on `519a613`, `21eed43`, `776c44c`, `372349f`, `d7a7a65`.
     - video-summary: 3 tags on `19e3fe4`, `36c9d28`, `52db0aa`.

Merge, creating the tags (`tag --push`, plus `--release` in video-summary) and pushing them
belong to the maintainer after the PRs merge. The README gives the exact commands.

## Verification

- devops-plugins:
  - `python3 scripts/lint_skills.py`
  - `for d in */tests; do python3 -m pytest -q "$d"; done`
  - `git ls-files -z '*.yml' '*.yaml' | xargs -0 yamllint`
  - `git ls-files -z '*.sh' | xargs -0 shellcheck -S warning`
  - `python3 scripts/release.py check --base origin/main`
  - The global pre-commit hook, run on commit.
- video-summary:
  - `python3 -m pytest -q`
  - `git ls-files -z '*.sh' | xargs -0 shellcheck -S warning`
  - `python3 scripts/release.py check --base origin/main`
  - `cmp` of both scripts against devops-plugins.
  - The global pre-commit hook.

## Deviations

- 2026-12-12: `video-summary` already had `video-summary/CHANGELOG.md` (2026-10-21 and 2026-11-18 sections), missed in the survey. Task 6 adds its missing 2026-11-29 section in the file's own format instead of creating a root `CHANGELOG.md`.
- 2026-12-12: `tag` checks only `plugin.json` against the marketplace entry, not `pyproject.toml`. The backfill dry run stopped on `36c9d28`, whose `pyproject.toml` still said 0.1.0. `pyproject.toml` is not part of the plugin release contract, so the rule stays in `check` only. A test covers it.
- 2026-12-12: code review findings, all accepted: same-day second release (inclusive boundary day minus entries already in the previous tag's message); local-only tags pushed on rerun; `check` requires a new or extended section dated on or after the merge base; notes read from `origin/main`, not the working tree; `--no-renames -z` diff; lazy `tomllib` in `bump_plugin.py` (runs on Python 3.9 again) and a clear error when `pyproject.toml` has no settable version; temp files in a `TemporaryDirectory`; `FAIL` lines instead of tracebacks; `skip <tag> (exists)` output; plugin name check. `spec.md` updated to match. Required status check for `release-check` is a GitHub setting left to the maintainer.
