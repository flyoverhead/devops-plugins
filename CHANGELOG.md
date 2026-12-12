# Changelog

Releases of the `devops` marketplace as a whole. Each plugin keeps its own `CHANGELOG.md`; a
section here names every plugin added, removed or re-versioned in that marketplace release.

## 2026-12-12

### Added

- Marketplace version `metadata.version` in `.claude-plugin/marketplace.json`, released as one
  signed `vX.Y.Z` tag with a GitHub release. `scripts/release.py check` requires a marketplace
  bump (major for a removed plugin or a plugin major bump, minor for an added plugin or a minor
  bump, patch otherwise) and a new entry here naming each changed plugin. 1.0.0 ships `ansible`
  1.0.3, `api` 1.0.1, `audit-context-building` 1.0.0, `code-improver` 1.0.0, `differential-review`
  1.0.0, `fp-check` 1.0.0, `git-cleanup` 1.0.0, `golang` 1.0.1, `insecure-defaults` 1.0.0,
  `mutation-testing` 1.0.0, `patching-bugs` 1.0.0, `post-patch-validation` 1.0.1,
  `property-based-testing` 1.0.0, `regression-hunt` 1.0.0, `sdlc` 0.1.0, `semgrep-rule-creator`
  1.0.0, `semgrep-rule-variant-creator` 1.0.0, `sharp-edges` 1.0.0, `spec-to-code-compliance` 1.0.0,
  `static-analysis` 1.0.1, `terraform` 1.0.2, `variant-analysis` 1.0.0,
  `vulnerability-triage-brocards` 1.0.0. — @flyoverhead
  **Action:** none

### Removed

- Per-plugin release tags `<plugin>--vX.Y.Z`; `scripts/release.py tag` creates only the
  marketplace tag. — @flyoverhead
  **Action:** delete local copies of the old tags: `git tag -l '*--v*' | xargs git tag -d`.
