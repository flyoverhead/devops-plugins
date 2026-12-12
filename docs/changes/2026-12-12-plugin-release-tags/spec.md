# Spec: track plugin releases with tags and changelogs

Intent: `intent.md` in this folder.

## Approach

One stdlib script, `scripts/release.py`, kept byte-identical in both repositories. It has two
subcommands:

- `check` runs in CI on pull requests.
- `tag` is what the maintainer runs locally after a merge, and also does the backfill.

The script reads plugin names, sources and versions from `.claude-plugin/marketplace.json`, so
the same file works for the 23-plugin marketplace and the single-plugin one. `bump_plugin.py`
becomes identical in both repositories too. It also learns to keep a matching `pyproject.toml`
version in step.

Rejected:
- **`claude plugin tag`:** it cannot sign a tag and takes a one-line message. Its name format and
  version agreement check are kept.
- **CI auto-tagging, as in travel-assistant:** the tags would be unsigned.
- **One marketplace-wide tag:** it would hide each plugin's own version history, and Claude Code
  dependency resolution reads `<plugin>--v*`.
- **A GitHub release for every devops-plugins tag:** 30 backfilled releases would all show today's
  date. The tags carry the notes.

## Interfaces

**`scripts/release.py check --base <ref>`**: exit 0 or 1, with one line per problem. For each
plugin in the marketplace at `HEAD`:
1. `plugin.json` `version` equals the marketplace entry `version`. When a root `pyproject.toml`
   has `name = "<plugin>"`, its `version` matches as well.
2. *Shipped files* changed between `merge-base(<ref>, HEAD)` and `HEAD`: anything under the
   plugin's `source` directory except `tests/`, `evals/`, `README.md` and `CHANGELOG.md`. When
   they did:
   - The version must be a higher semver than the plugin's version at the merge base. A plugin
     that is new at `HEAD` is exempt.
   - The plugin's CHANGELOG must differ from the merge base.
   - The CHANGELOG is `<source>/CHANGELOG.md` when it exists, otherwise the root `CHANGELOG.md`.

**`scripts/release.py tag [--at <ref>] [--dry-run] [--push] [--release]`**: for each plugin at
`<ref>` (default `HEAD`):
- Tag name `<name>--v<version>`. A tag that already exists locally or on `origin` is skipped and
  reported.
- `<ref>` must be an ancestor of `origin/main` after `git fetch`, so only merged commits get
  tagged.
- Notes come from the **working tree's** CHANGELOG: every `## YYYY-MM-DD` section dated after the
  plugin's previous tag commit (if it has one) and on or before the commit date of `<ref>`. Notes
  come from the current CHANGELOG, not the one at `<ref>`, so that backfilling commits that
  predate a CHANGELOG still gets text, and so that date corrections apply. Category headings and
  `**Action:**` lines are kept, and Markdown links are reduced to their text.
- The previous tag is the highest-semver `<name>--v*` tag whose commit is an ancestor of `<ref>`.
- The command is `git tag -s --cleanup=verbatim -F <notes> <tag> <ref>`, with the message
  `<name> <version>`, a blank line, then the sections.
- `--push` pushes each new tag to `origin`. `--release` also runs
  `gh release create <tag> --verify-tag --title "<name> <version>" --notes-file <notes>`.
- `--dry-run` prints the tags and notes and changes nothing.
- Exit 1 when a plugin needs a tag but no CHANGELOG section falls in its window, or when the
  versions disagree.

**`scripts/bump_plugin.py <plugin> <version>`**: as today, plus a root `pyproject.toml` whose
`[project]` `name` equals the plugin gets its `version` line rewritten.

**CI**: a `release-check` job on `pull_request` in each `ci.yml` (`fetch-depth: 0`) running
`python scripts/release.py check --base "origin/$BASE_REF"`.

**Files**
- devops-plugins:
  - `scripts/release.py`, `scripts/tests/test_release.py`.
  - The `bump_plugin.py` change, with its test.
  - The `ci.yml` job.
  - README "Releasing" section, and a CLAUDE.md rule line.
  - `static-analysis/CHANGELOG.md` date 2026-12-11 changed to 2026-12-12, its merge date.
- video-summary:
  - The same scripts and tests.
  - `video-summary/CHANGELOG.md` gains its missing 2026-11-29 (0.2.1) section.
  - `pyproject.toml` set to 0.2.1.
  - The `ci.yml` job, README "Releasing", a CLAUDE.md rule line, and a copy of this change
    folder.

## Behaviour

- **`tag` is idempotent:** a second run creates nothing. Backfill is `tag --at <sha>` for each
  version-introducing `main` commit, oldest first, so each run sees the previous tags:
  - devops-plugins: `519a613`, `21eed43`, `776c44c`, `372349f`, `d7a7a65`.
  - video-summary: `19e3fe4`, `36c9d28`, `52db0aa`.
- **Failure modes:**
  - GPG unavailable: `git tag -s` fails, the script stops, and the tags made before it stay. A
    rerun continues, because existing tags are skipped.
  - Push rejected: reported. The local tag stays for a retry.
  - No `gh`: `--release` fails after the push. A rerun skips the existing tag and does not create
    the release, so to recover, run `gh release create` by hand. This is documented.
- **`check` never needs a network or GPG.** It reads only git objects.

## Rollback

- Tags: `git push origin :refs/tags/<tag>` and `git tag -d <tag>`.
- Releases: `gh release delete <tag>`.
- The CI job and scripts: revert the merge. No plugin behaviour changes, so nothing reaches
  users.

## Testing

`test_release.py` uses unittest, which pytest also collects, on throwaway git repositories:
- `check` passes on a bump plus a CHANGELOG change. It fails when there's no bump, when there's
  no CHANGELOG change, when the versions disagree, or when the `pyproject` is stale. It ignores
  changes only to `tests/`, `evals/` and `README.md`.
- Section windowing for first and later tags, and link stripping.
- `tag --dry-run` lists only untagged versions.

The repository gates run as well:
- devops-plugins: `lint_skills.py`, per-directory pytest, yamllint, shellcheck and the global
  hook.
- video-summary: `pytest`.

A real `tag --dry-run --at <sha>` for every backfill commit is reviewed before any tag is
created.

## Out of scope

- CI-created or unsigned tags. GitHub releases in devops-plugins.
- A marketplace-level CHANGELOG in devops-plugins. Repository tooling is not a consumer change.
- `claude plugin validate` in CI.
- Changing any plugin's behaviour.
