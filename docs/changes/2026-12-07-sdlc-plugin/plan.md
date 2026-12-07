# Plan: `sdlc` plugin and rollout to personal repos

Intent: [intent.md](intent.md).

## Design

Three layers, each where it fits:

| Layer | Mechanism | Location |
|---|---|---|
| Standard (rules) | Markdown | `sdlc/references/standard.md` + one pointer block in each repo's `CLAUDE.md` |
| Method (steps) | Skill orchestrating superpowers | `sdlc/skills/change/SKILL.md` → `/sdlc:change` |
| Enforcement | Plugin hooks + git pre-commit | `sdlc/hooks/` |

### Tiers (decided by the skill, stated to the user, overridable)

| Tier | Example | Artifacts |
|---|---|---|
| trivial | typo, version bump, badge, lint fix | none |
| standard | bug fix, small role change | `plan.md` |
| feature | new role/module/plugin, behaviour change, breaking change | `intent.md`, `spec.md`, `plan.md` |

### Artifact layout (committed)

```
docs/changes/YYYY-MM-DD-<slug>/
  intent.md   problem, outcome, constraints, open questions  (brainstorming, step 1)
  spec.md     design; replaces docs/superpowers/specs/...    (brainstorming output)
  plan.md     task plan; replaces docs/superpowers/plans/... (writing-plans)
```

`.superpowers/` (SDD ledgers, scratch state) stays gitignored. The skill tells superpowers to write
to the change folder instead of its default paths (superpowers lets user instructions override
them).

### Stage → superpowers mapping

| Stage | Gate (human) | superpowers / other skill |
|---|---|---|
| Plan: `intent.md` | user approves intent | brainstorming (first half) |
| Design: `spec.md` | user approves spec | brainstorming (design doc) |
| Build: `plan.md` | user approves plan | writing-plans; using-git-worktrees; subagent-driven-development or executing-plans |
| Test | — | test-driven-development; fix = failing test committed first |
| Review | user merges the PR | requesting-code-review, `differential-review` for risky diffs, verification-before-completion |
| Release | user tags/releases (classifier already blocks Claude) | finishing-a-development-branch |

Rule carried from the article: when the implementation departs from `plan.md`, update `plan.md`
in the same commit.

### Hooks (deterministic, fast)

| Hook | Event | Rule |
|---|---|---|
| `test-lock` | PreToolUse Edit/Write | in fix mode (`.superpowers/sdlc-state.json` lists the locked failing tests), block edits to those test files |
| `artifact-scrub` | PreToolUse Bash `git commit` | staged `docs/changes/**` must contain no IPv4 addresses, inventory host names or secret-shaped strings — public repos publish these files |
| `plan-drift` | Stop | warn (non-blocking) when the branch changes code but no `plan.md` in the change folder was touched since it was approved |

Each hook exits 0 when its tool (`jq`, `git`) is missing, and blocks only with exit 2.

### CLAUDE.md pointer (per repo, ≤5 lines)

```markdown
## Development standard
Non-trivial changes follow the sdlc standard: run `/sdlc:change`. Artifacts go to
`docs/changes/YYYY-MM-DD-<slug>/` and are committed with the code.
```

## Tasks

1. Scaffold `sdlc/` plugin: `plugin.json`, `README.md`, `CHANGELOG.md` (`## 2026-12-07`), marketplace
   entry, version `0.1.0`.
2. Write `references/standard.md` (tiers, artifacts, gates, autonomy, Definition of Done) and the
   `intent`/`spec`/`plan` templates.
3. Write `skills/change/SKILL.md`: classify tier → drive the superpowers chain with the paths above
   → stop at each gate.
4. Write the three hooks + `hooks.json`; shell tests under `scripts/tests/`.
5. Evals (5 cases): triggers on a feature request; picks trivial for a typo; writes to
   `docs/changes/`; locks the test in fix mode; refuses to commit an IP in `spec.md`.
6. Gates: `python3 scripts/lint_skills.py`, `pre-commit run --all-files`,
   `claude plugin validate`, `claude plugin eval ./sdlc --trust-plugin --scaffold --no-publish`.
7. PR to `devops-plugins` (on explicit yes).
8. Pilot on one repo (proposed: `terraform-proxmox-compute`): un-ignore `docs/` there, add the
   CLAUDE.md pointer, run one real change through `/sdlc:change`. Stop and revise if it fails.
9. Roll out to the rest in batches of ≤5: `server`, `docker`, `hosting`, `k3s`, `macos`,
   `ansible-openwrt`, `keenetic`, `lab`, `flyoverhead.github.io`, `video-summary`, `travel-assistant`.
   Per repo: `.gitignore` drops `docs/superpowers/`/`docs/`, keeps `.superpowers/`; add the pointer.
   Existing `docs/superpowers/` content stays local, it is not migrated.
10. Enable the plugin and superpowers in the config dir used for personal work.

## Not proven

- That superpowers honours the path override in every sub-skill (subagent-driven-development
  reads the plan path it is given; to be checked in the pilot).
- That the `artifact-scrub` patterns catch inventory host names without false positives in
  `lab` (host names are repo-specific; the hook will read an allow/deny list from the repo).

## Questions

1. Which config dir do you use for personal repos: `~/.claude-enterprise` (this session) or
   `~/.claude-personal`? The latter has neither superpowers nor the `devops` marketplace enabled
   and still points at corporate marketplaces.
2. Pilot repo: `terraform-proxmox-compute` (proposed) or another?
3. Public repos (all except `lab`) will publish `intent`/`spec`/`plan`. OK, or keep artifacts
   committed only in `lab` and private repos?
