# Intent: track plugin releases with tags and changelogs

## Problem

The `devops` marketplace (this repository, 23 plugins) and the `video-summary` marketplace
bump plugin versions in `plugin.json` and `marketplace.json`, but no release is ever tagged. Nothing
records which commit a version came from, and nothing stops a pull request from changing a
plugin without a version bump. Claude Code only offers an update when the version changes, so
an unbumped change never reaches people who installed the plugin. `video-summary`'s CHANGELOG lacks
its 0.2.1 change, and its `pyproject.toml` version (0.1.0) has drifted from the plugin (0.2.1).

## Outcome

- Every released plugin version has a signed, annotated git tag in Claude Code's own format,
  `<plugin>--vX.Y.Z` (the format `claude plugin tag` produces and plugin dependency resolution
  reads). Its message is that plugin's CHANGELOG entries since its previous tag.
- Past versions are backfilled on the `main` commits that introduced them: 30 tags here,
  3 in `video-summary`.
- After a merge, the maintainer runs one command that tags every plugin version not yet tagged.
- A pull request that changes a plugin's shipped files fails CI unless it bumps that plugin's
  version and adds a dated CHANGELOG section.
- `video-summary/CHANGELOG.md` covers 0.1.0, 0.2.0 and 0.2.1; the repository gets a
  `bump_plugin.py`, and a `pyproject.toml` that matches the plugin version. Each of its tags also
  gets a GitHub release. This repository gets tags only.

## Affected

- Repositories: `flyoverhead/devops-plugins`, `flyoverhead/video-summary`.
- People who install these plugins: they only see more reliable version bumps. The tags are new
  and nothing else changes.
- CI: one new pull-request check in each repository.

## Constraints

- Tags are signed (`git tag -s`), annotated, never lightweight. CI cannot sign, so tags are
  created locally by the maintainer, never by CI.
- Tag names follow `<plugin>--vX.Y.Z`. The version must match `plugin.json` and the marketplace
  entry (`claude plugin tag` checks the same thing).
- CHANGELOG format stays as each repository has it: sections keyed by ISO date.
- Scripts use only the Python standard library, plus `git`, and `gh` for releases.
- The CI check must not block changes to tests, evals or docs only.

## Open questions

- None. Releases only in `video-summary`, local signed tagging and the CI check were chosen on
  2026-12-12.

## Links

- Claude Code plugin docs: version resolution and `{name}--v{version}` tags
  (code.claude.com/docs/en/plugins/manifest-reference, …/plugins/dependencies).
