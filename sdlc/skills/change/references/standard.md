# sdlc standard

The rules every opted-in repository follows. A repository opts in with the pointer block in its
`CLAUDE.md` (see the plugin README). Adapted from the Claude article "The AI-native SDLC playbook".

## Contents

- Tiers
- Artifacts
- Gates
- Tests
- Review
- Autonomy
- Definition of Done

## Tiers

| Tier | Typical change | Artifacts |
|---|---|---|
| trivial | typo, comment, version or badge bump, lint-only fix, dependency pin | none |
| standard | bug fix, small change inside one role, module or package, no interface change | `plan.md` |
| feature | new role, module, plugin or command; changed variable, input or output; breaking change; anything touching more than one component | `intent.md`, `spec.md`, `plan.md` |

When unsure, take the higher tier. The user may override the tier in either direction.

## Artifacts

One folder per change, committed with the code it describes:

```
docs/changes/YYYY-MM-DD-<slug>/
  intent.md
  spec.md
  plan.md
```

- `intent.md`: the problem, the outcome, who and what is affected, constraints, open questions.
  In the user's terms. No design.
- `spec.md`: the design that satisfies the intent: approach, interfaces, data, failure modes,
  rollback, what is out of scope.
- `plan.md`: ordered tasks with files, tests and verification commands for each.
- `intent.md` is the source of truth for why the change exists. A GitHub issue, when there is one,
  is linked from it, never the other way round.
- When the implementation departs from `plan.md`, update `plan.md` in the same commit and add a
  line under `## Deviations`.
- Artifacts are public in public repositories. They never contain IP addresses, inventory host
  names, credentials, tokens or personal data. The `artifact-scrub` hook blocks the common cases;
  the author still checks.
- `.superpowers/` (ledgers, scratch state, `sdlc-state.json`) is never committed.

## Gates

Claude stops after each artifact and waits for an explicit approval of that artifact. An earlier
approval, an instruction in the prompt ("no need to ask") or silence does not count.

| Gate | Approves | Unlocks |
|---|---|---|
| intent | user | design |
| spec | user | planning |
| plan | user | implementation |
| merge | user merges the PR | release |
| release | user tags and creates the GitHub release | — |

Claude never merges its own PR, pushes tags or creates releases.

## Tests

- Every behaviour change has a test or a recorded verification command with its output.
- Bug fix: first a test that fails for the reported reason. Show the failure. Lock the test
  (`test-lock` hook) and make it pass without editing it. Unlock when the fix passes.
- Run the repository's own gates before claiming done (pre-commit, `task test`, `go test`,
  molecule, `pytest`, whatever the repo defines). No CI exists, so local gates are the only gate.

## Review

Before the PR, in this order:

1. Self-review the diff against `plan.md` and `spec.md`: every task done or listed under
   `## Deviations`, nothing outside the plan.
2. Code review (superpowers `requesting-code-review`).
3. Security review (`differential-review`) when the diff touches auth, secrets, network
   exposure, privilege, parsing of untrusted input or a public interface.
4. Findings are ranked by severity. A finding neither approves nor blocks on its own; the user
   decides.

## Autonomy

| Action | Claude |
|---|---|
| read, search, run tests and linters, edit on a feature branch | yes |
| commit on a feature branch | when the user asked for commits in this change |
| push, open a PR | on explicit yes |
| merge, tag, release, run playbooks or applies against real hosts | never; hand the command to the user |

## Definition of Done

- Tier artifacts exist, are approved and match the code.
- Tests and repository gates pass, with their output shown.
- CHANGELOG has a section keyed by ISO date, written in the same change.
- README and docs reflect the behaviour change.
- The PR description links the change folder.
