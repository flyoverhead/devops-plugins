# sdlc

A development standard for personal repositories, adapted from the Claude article "The AI-native
SDLC playbook". Every non-trivial change leaves its intent, design and plan in git next to the
code, and Claude stops for your approval after each one. The work itself is done by the
`superpowers` skills; this plugin decides which run, where their output goes and where to stop.

```text
/plugin install sdlc@devops
```

Requires the `superpowers` plugin. `differential-review@devops` is used for risky diffs when
installed.

## Opt a repository in

Add to the repository's `CLAUDE.md`:

```markdown
## Development standard

Non-trivial changes follow the sdlc standard: run `/sdlc:change`. Artifacts go to
`docs/changes/YYYY-MM-DD-<slug>/` and are committed with the code.
```

and make sure `.gitignore` does not ignore `docs/` or `docs/changes/`; keep `.superpowers/`
ignored.

## Usage

```text
/sdlc:change add a fail2ban jail for caddy
/sdlc:change fix: parse_port returns 0 for "8080 "
```

The skill also starts on its own for build, change and fix requests in an opted-in repository.

| Tier | When | Artifacts | Gates |
|---|---|---|---|
| trivial | typo, bump, lint-only | none | — |
| standard | bug fix, small change in one component | `plan.md` | plan |
| feature | new component, interface change, breaking change | `intent.md`, `spec.md`, `plan.md` | intent, spec, plan |

Then: test-first build, verification with the repository's own gates, a review of the diff
against the plan, code review, and a PR on your yes. Merge, tags and releases stay yours.
The full rules are in [the standard](skills/change/references/standard.md).

## Hooks

| Hook | Event | Effect |
|---|---|---|
| `test-lock` | PreToolUse Edit, Write, MultiEdit, NotebookEdit | While `.superpowers/sdlc-state.json` has `"mode": "fix"`, blocks edits to the files in `locked_tests`, so a bug's failing test is made to pass by fixing code |
| `artifact-scrub` | PreToolUse Bash | On `git commit`, scans staged files under `docs/changes/` (and the working tree with `-a`) for IPv4 addresses, private keys, token shapes and `password:`-style assignments; blocks with file, line and rule, never the value |

Both are inactive in repositories without `.superpowers/sdlc-state.json` or `docs/changes/`
changes, so the plugin is safe to enable globally.

`artifact-scrub` allows `0.0.0.0`, `127.*`, `255.*` and the documentation ranges `192.0.2.0/24`,
`198.51.100.0/24`, `203.0.113.0/24`, and placeholders such as `{{ vault_x }}`, `<token>`,
`${VAR}`. Add your own patterns (host names, domains) one regex per line to
`~/.config/sdlc/scrub-deny` (or `$XDG_CONFIG_HOME/sdlc/scrub-deny`). That file lives outside
every repository, so the names it lists are never published.

### Limits

- Hooks guard Claude's tool calls only. An edit through `sed -i` or a commit from your own
  terminal is not checked.
- `test-lock` is a guard against accidental edits, not against a session that deletes its state
  file; the skill tells Claude only you decide that.
- `artifact-scrub` does not resolve `git commit` hidden inside scripts, aliases or `eval`.
