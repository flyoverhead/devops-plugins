# Intent: one release tag for the whole marketplace

## Problem

Since `2026-12-12-plugin-release-tags`, every plugin version gets its own signed tag,
`<plugin>--vX.Y.Z`: 30 tags for 23 plugins today. No single version or tag describes the
`devops` marketplace. The shields.io tag badge on the profile picks an arbitrary plugin
(`ansible--v1.0.3`). The GitHub Releases page shows nothing. Nobody can tell from one name
which set of plugin versions a commit of `main` shipped. The maintainer wants the marketplace
versioned and tagged as one unit, like a single product.

## Outcome

- `.claude-plugin/marketplace.json` carries `metadata.version` (semver), starting at `1.0.0`.
- Each marketplace version has one signed, annotated tag `vX.Y.Z` on `main` and a GitHub
  release with the same notes. `v1.0.0` sits on the merge commit of this change, the first
  commit that declares `metadata.version`; there is no backfill.
- A root `CHANGELOG.md` records each marketplace version in sections keyed by ISO date: which
  plugin versions changed, and any changes to the marketplace itself (scripts, CI). The tag
  message and release notes come from it.
- A pull request that changes any plugin version, or a plugin's shipped files, fails CI unless it
  bumps `metadata.version` at least as far as its plugin changes require and adds a dated root
  CHANGELOG section. The existing per-plugin rules (plugin bump plus plugin CHANGELOG) stay.
- `scripts/release.py tag` creates only the marketplace tag; it no longer creates
  `<plugin>--vX.Y.Z` tags.
- The 30 existing `<plugin>--vX.Y.Z` tags are deleted locally and on `origin`.
- The profile README shows the marketplace release badge for `devops-plugins`.

## Affected

- Repository: `flyoverhead/devops-plugins` (scripts, CI check, README, CLAUDE.md, root
  CHANGELOG, `marketplace.json`); its tags and GitHub releases.
- Profile repository `flyoverhead/flyoverhead`: one badge cell.
- People who install these plugins: nothing changes. Claude Code updates plugins on the
  `plugin.json` version, not on tags.
- Not affected: `flyoverhead/video-summary` keeps its `video-summary--vX.Y.Z` tags and releases.

## Constraints

- Tags are signed and annotated and never lightweight. The maintainer creates and pushes them
  (`release.py tag`), never Claude or CI. Deleting the 30 remote tags is a push, so the
  maintainer runs that too.
- Dropping `<plugin>--v` tags removes what Claude Code reads to resolve plugin dependency
  version ranges. No plugin here declares `dependencies` today, and with relative-path sources
  Claude Code falls back to the marketplace copy. If a plugin ever does declare dependencies,
  this decision needs revisiting.
- Plugin CHANGELOGs, plugin version bumps and `scripts/bump_plugin.py` keep working as they do now.
- Stdlib-only Python plus `git` and `gh`. `scripts/release.py` stays byte-identical to
  `video-summary`'s copy only if both repositories need the same behaviour; otherwise the
  copies diverge.

## Open questions

- None. Marketplace tag only, deleting the plugin tags, GitHub releases, and `v1.0.0` without
  backfill were chosen on 2026-12-12. `v1.0.0` moved from `d56807c` to this change's merge
  commit at the spec stage, because `d56807c` declares no marketplace version.

## Links

- `docs/changes/2026-12-12-plugin-release-tags/` (the per-plugin scheme this replaces).
- Claude Code marketplace reference: `metadata.version`
  (code.claude.com/docs/en/plugins/marketplace-reference).
- Claude Code dependencies: tag-based version-range resolution
  (code.claude.com/docs/en/plugins/dependencies).
