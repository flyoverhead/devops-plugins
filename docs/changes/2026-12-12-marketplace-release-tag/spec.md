# Spec: one release tag for the whole marketplace

Intent: `intent.md` in this folder.

## Approach

`scripts/release.py` gets a second mode, picked by `marketplace.json` itself:

- **Marketplace mode:** the marketplace has a version (`metadata.version`, or the top-level
  `version` that Claude Code also accepts). `check` validates the plugins as before and also the
  marketplace bump. `tag` creates one `vX.Y.Z` tag and never a `<plugin>--v` tag.
- **Plugin mode:** the marketplace has no version. Behaviour is exactly as today.

`video-summary` has no marketplace version, so it stays in plugin mode. Both repositories keep
byte-identical `release.py` and `bump_plugin.py`, and one test suite covers both modes.

Rejected:
- **A separate `release_marketplace.py`:** it would duplicate the CHANGELOG windowing and the
  tag and push code, and the two copies would drift.
- **Letting `release.py` diverge between the repositories:** two scripts and two test suites
  for one job.
- **Generating the plugin list in the tag notes instead of writing it in the CHANGELOG:** the tag
  message would no longer equal the CHANGELOG entries, which your tag standard requires.

**Flagged (deviation from the intent):** `v1.0.0` goes on the merge commit of this change, not on
`d56807c`. `d56807c` has no `metadata.version`, so a tag there would name a version that its
own commit does not declare. "No backfill" still holds. `intent.md` is updated to match.

## Interfaces

**`.claude-plugin/marketplace.json`** *(public interface)*: new `metadata.version`, set to
`"1.0.0"`. Claude Code reads it as the marketplace manifest version; plugin updates still follow
each `plugin.json`.

**Root `CHANGELOG.md`** (new): the marketplace CHANGELOG. It uses the same format as the plugin
CHANGELOGs:
- sections `## YYYY-MM-DD`, newest first;
- `### Added|Changed|Deprecated|Removed|Fixed|Security`;
- entries ending `— @flyoverhead`, each with a `**Action:**` line.

A plugin version change is one entry naming the plugin in backticks, for example
``- `static-analysis` 1.0.1: here-strings instead of `echo |` pipes (SC2337). — @flyoverhead``.
The first section, for 1.0.0, lists all 23 plugins at their current versions.

**`release.py check --base <ref>`**, in marketplace mode. It runs everything plugin mode runs,
then checks the marketplace:
1. The marketplace version is `X.Y.Z`.
2. The required bump level comes from the plugin set at the merge base compared with `HEAD`:

   | Change | Level |
   |---|---|
   | plugin removed, or a plugin's major version raised | major |
   | plugin added, or a plugin's minor version raised | minor |
   | a plugin's patch version raised | patch |
   | no plugin version change | none |

3. When the level is not `none`, the marketplace version must be at least the old version bumped
   at that level, for example 1.2.3 with a minor change needs 1.3.0 or more. The `FAIL` line
   names the minimum.
4. When the marketplace version changed, it must be strictly higher, and the root CHANGELOG
   needs a section that is new or changed and dated on or after the merge-base date. That
   section must name, in backticks, every plugin that was added, removed or re-versioned.
5. A marketplace bump without plugin changes is allowed. It needs a CHANGELOG section, as in 4.
6. Bootstrap: when the merge base has no marketplace version, only 1, the CHANGELOG section and
   the version check apply. No level is checked and no plugin needs naming.
7. A marketplace that has a version at the merge base but none at `HEAD` fails: going back to
   plugin mode is not allowed silently.

**`release.py tag [--at <ref>] [--dry-run] [--push] [--release]`**, in marketplace mode:
- It creates one tag, `v<version>`, at `<ref>`. Every plugin's versions must still agree, as
  today.
- The previous tag is the highest-semver `vX.Y.Z` tag that is an ancestor of `<ref>`. Notes are
  the root CHANGELOG sections on `origin/main`, with the same window and same-day deduplication
  as today's plugin tags.
- The message is `<marketplace name> <version>`, a blank line, then the notes; for example
  `devops 1.0.0`. The release title is the same.
- A tag already on `origin` is skipped; a local-only tag is pushed with `--push`. `--release`
  creates the GitHub release, so the maintainer always runs `tag --push --release`.
- No `<plugin>--v` tag is created or read. The ancestor and fetch rules stay the same.

**Removed `<plugin>--vX.Y.Z` tags**: the maintainer deletes all 30 after this change merges:

```bash
git fetch --tags origin
git tag -l '*--v*' | sed 's|^|:refs/tags/|' | xargs git push origin   # one push, 30 deletions
git tag -l '*--v*' | xargs git tag -d
```

Deleting tags triggers no workflow: `ci.yml` runs on pushes to `main`, pull requests, a schedule
and dispatch only. devops-plugins has no GitHub releases to delete.

**Files**
- devops-plugins:
  - `scripts/release.py` and `scripts/tests/test_release.py`.
  - `.claude-plugin/marketplace.json` (`metadata.version`) and a new root `CHANGELOG.md`.
  - README "Releasing" rewritten for the marketplace tag; the CLAUDE.md rule line updated.
  - This folder.
- video-summary (follow-up pull request): the same `release.py` and `test_release.py`, with no
  behaviour change. It is needed only to keep the copies identical.
- flyoverhead profile (follow-up pull request): the devops-plugins Release cell becomes
  `https://img.shields.io/github/v/release/flyoverhead/devops-plugins?label=&color=blue`, linked
  to `/releases`. It shows `v1.0.0`.

## Behaviour

- **Idempotent:** a second `tag --push --release` prints `skip v1.0.0 (exists)`.
- **This pull request passes its own check:** it changes no shipped plugin files. The marketplace
  goes from no version to 1.0.0 (bootstrap) and the root CHANGELOG gains its first section.
- **A future plugin pull request:** run `bump_plugin.py <plugin> <v>`, raise `metadata.version`
  by hand to at least the minimum, and add one entry to both the plugin CHANGELOG and the root
  CHANGELOG. If any of these is missing, CI prints a `FAIL` line naming the gap.
- **Failure modes:** unchanged from the previous change. A GPG failure stops the run, a failed
  push leaves a local tag that a rerun pushes, and a failed `gh release` names the command to run
  by hand.
- **`check` still needs no network or GPG.**

## Rollback

- Tag and release: `gh release delete v1.0.0 --cleanup-tag` and `git tag -d v1.0.0`.
- Code: revert the merge. This returns to plugin mode. Without `metadata.version`, the reverted
  script never sees a marketplace version.
- **Deleted plugin tags:** they can be rebuilt with the previous script from `d56807c`. Run
  `git show d56807c:scripts/release.py > /tmp/r.py` and backfill with `tag --at` over the five
  commits listed in the earlier spec. The rebuilt tags have the same names, commits and notes,
  but new signatures and dates. The original tag objects cannot be restored.

## Testing

`scripts/tests/test_release.py` gains marketplace-mode cases on throwaway repositories:

- **`check`:**
  - bootstrap passes with a CHANGELOG section and fails without one;
  - a plugin patch bump passes with a marketplace patch bump;
  - a plugin minor bump with only a marketplace patch bump fails and names the minimum;
  - a new plugin needs minor; a removed plugin needs major;
  - a marketplace bump without a CHANGELOG section fails;
  - a section that leaves out a changed plugin's name fails;
  - removing the marketplace version fails;
  - a marketplace bump alone (scripts only) passes.
- **`tag`:**
  - `--dry-run` plans only `v<version>` and no plugin tags;
  - notes come from the root CHANGELOG, with the same-day windowing;
  - existing `v*` tags are skipped;
  - stray `<plugin>--v*` tags are ignored when picking the previous tag.
- **Plugin mode:** the existing 31 tests stay unchanged and green.

Repository gates: `python3 scripts/lint_skills.py`, pytest per `*/tests` directory, yamllint,
shellcheck, the global pre-commit hook, and `release.py check --base origin/main` on the branch.
After the merge, the maintainer reviews `release.py tag --dry-run` before tagging.

## Out of scope

- CI-created or unsigned tags.
- Tags or releases for individual plugins, and anything else in `video-summary`'s release scheme.
- A bump helper for `metadata.version`. It is one JSON field, and `check` prints the minimum.
- Plugin `dependencies`, which would need `<plugin>--v` tags again.
