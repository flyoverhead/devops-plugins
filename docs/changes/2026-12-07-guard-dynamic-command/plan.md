# Plan: playbook guard blocks a run through a dynamic command word

Tier: standard. Bug fix inside `ansible/hooks/guard-playbook.sh`; the hook's interface and message
do not change.

## Problem

On 2026-12-07 a review subagent ran `ansible-playbook` without `--check` through a shell
variable used as the command word (`$A play.yml`). The guard classifies a command by its first
word after assignments; `$A`, `${A}`, `"$A"` and a `` `…` `` substitution are not
`ansible-playbook`, so the segment is allowed. Reproduced by
`scripts/tests/test_ansible_guard_dynamic.py`: 9 bypasses allowed, 6 safe or unrelated commands
allowed.

The corporate `ansible@infra` plugin has the same hole and more: its guard is a one-line `grep`
on segments that start with the literal word `ansible-playbook` (it also misses absolute paths,
`env`, `timeout`, `bash -c`). That is a follow-up in `iac/ai/marketplaces/infra`, not this change.

## Approach

Fail closed on a dynamic command word. In `violates()`, compute once per top-level command
whether any word (after quote removal, nested substitutions included) contains `playbook`. When
a segment's command word, after assignments and redirections, starts with `$` or holds a
substitution, and the command mentions `playbook`, treat the segment as a playbook run and apply
the existing `is_safe()` to its arguments. Unrelated dynamic commands (`$EDITOR file`) stay
allowed. Known limit, documented: a name split across variables (`$A$B`) is not detected; the
guard prevents accidents and is not a security boundary.

## Tasks

1. `ansible/hooks/guard-playbook.sh`: add the mention check and the dynamic-command rule; pass
   the mention flag into nested shells (`bash -c`, `eval`, `su -c`). Test:
   `scripts/tests/test_ansible_guard_dynamic.py` (locked) 15/15; done when it passes unchanged.
2. Regression: `scripts/tests/test_ansible_guard.py` still passes in full.
3. `ansible/README.md`: the hook section names the dynamic-command rule and the split-name limit.
4. `ansible/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` 1.0.2 → 1.0.3;
   `ansible/CHANGELOG.md` section `## 2026-12-07`.

## Verification

```sh
python3 -m pytest scripts/tests -q
python3 scripts/lint_skills.py
claude plugin validate --strict ./ansible
pre-commit hook: runs on git commit (never by hand)
```

## Deviations

- 2026-12-07: the mention check looks for `ansible-playbook`, not `playbook`: `playbook` alone
  matched `playbooks/` paths and blocked `for p in playbooks/*.yml; do $LINTER "$p"; done`. That
  command is now an ALLOW case in `scripts/tests/test_ansible_guard.py`.
- 2026-12-07: accepted false positive, documented in the README: a command that mentions
  `ansible-playbook` and also runs an unrelated `$VAR` command is blocked (fails closed).
- 2026-12-07: `scripts/bump_plugin.py` reflowed `keywords` in `plugin.json` onto one item per
  line, its standard JSON format.
- 2026-12-07, review: the rule moved from `violates()` into `classify()`, so a dynamic name is
  also caught behind wrappers (`sudo $A`, `xargs $A`, `find -exec $A`), and it tests the
  basename, so `$HOME/bin/notify` and `"$(git rev-parse --show-toplevel)"/scripts/x.sh` stay
  allowed. The new cases went into `scripts/tests/test_ansible_guard.py` (7 BLOCK, 4 ALLOW; 9
  failed before the change); the locked test is unchanged.
