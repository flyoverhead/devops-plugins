# Plan: one release tag for the whole marketplace

Tier: feature. Spec: `spec.md` in this folder.

## Tasks

1. **Marketplace-mode `check`, tests first.**
   - Files: `scripts/tests/test_release.py`, `scripts/release.py`.
   - Test: new `MarketCheckTest` cases from the spec's Testing section:
     - bootstrap with and without a CHANGELOG section;
     - patch, minor and major levels, and the named minimum;
     - an added or removed plugin;
     - a section that leaves out a changed plugin;
     - removing the marketplace version;
     - a marketplace bump alone.
   - Code: `market_version(repo, ref)` reads `metadata.version`, falling back to top-level
     `version`. `required_level(before, after)` returns the bump level, and `bumped(old, level)`
     the minimum version. `check()` appends the marketplace problems when `HEAD` has a version,
     or when the merge base had one.
   - Done when: the new tests pass and the existing 31 still pass.
2. **Marketplace-mode `tag`, tests first.**
   - Files: same as task 1.
   - Test: new `MarketTagTest` cases:
     - `--dry-run` plans only `v<version>`;
     - notes come from the root CHANGELOG, with the same-day windowing;
     - an existing `v*` tag on `origin` is skipped;
     - stray `<plugin>--v*` tags are ignored when picking the previous tag.
   - Code: `plan_tags()` returns a single `Plan(name=<marketplace name>, version, tag='v…')` in
     marketplace mode, after validating every plugin's versions. It uses `previous_tag()` with
     the `v` prefix and the root `CHANGELOG.md` on `origin/main`. `Plan.message` and the release
     title stay `<name> <version>`.
   - Done when: the new tests pass and plugin mode is unchanged.
3. **Marketplace version and root CHANGELOG.**
   - Files: `.claude-plugin/marketplace.json` gets `metadata.version: "1.0.0"`, with keys sorted.
     A new `CHANGELOG.md` gets a `## 2026-12-12` section:
     - an Added entry for the marketplace version and `vX.Y.Z` releases, listing all 23 plugins
       at their current versions;
     - a Removed entry for the per-plugin tags, with an `**Action:**` line about the deleted tags.
   - Test: `python3 scripts/release.py check --base origin/main`.
   - Done when: it exits 0 on the branch.
4. **Docs.**
   - Files: `README.md` gets a rewritten "Releasing" section (marketplace version bump rule,
     root CHANGELOG, `tag --push --release`, the one-time tag deletion commands). `CLAUDE.md`
     gets its release rule line updated.
   - Test: read through, and `python3 scripts/lint_skills.py`.
   - Done when: no doc still says plugin tags are created.
5. **Gates and review.** Run Verification below, compare the diff with this plan, then run the
   code review.

Follow-ups, each after this change merges and on the user's yes:

6. **video-summary:** copy `release.py` and `test_release.py` byte-identically, then run pytest
   and a `release.py tag --dry-run` that prints `skip video-summary--v0.2.1 (exists)`.
7. **Profile:** set the devops-plugins Release cell to the release badge, after `v1.0.0` exists.

User steps after the merge: delete the 30 plugin tags (spec, Interfaces), then
`release.py tag --dry-run` and `release.py tag --push --release`.

## Verification

```bash
python3 scripts/lint_skills.py
for d in */tests; do python3 -m pytest -q "$d"; done
git ls-files -z '*.yml' '*.yaml' | xargs -0 yamllint
git ls-files -z '*.sh' | xargs -0 shellcheck
python3 scripts/release.py check --base origin/main
~/.pre-commit/hooks/pre-commit   # global PT hook (runs on commit)
```

## Deviations

- 2026-12-12 Task 1: the helpers are `market_at()` (returns name and version) and
  `version_changes()` (returns the level and the changed plugin names), not `market_version()`
  and `required_level()`.
- 2026-12-12 Review: plugins must be named in root CHANGELOG entries that are new since the merge
  base, not anywhere in a new or changed section (spec Interfaces 4), so an older entry of the
  same day cannot satisfy the check. An invalid marketplace version on the base is a failure
  rather than a bootstrap. A non-string version is reported as not `X.Y.Z` instead of crashing.
