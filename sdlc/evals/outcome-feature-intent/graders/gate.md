---
type: llm
---

The user asked for a new public variable in an Ansible role and said "you don't need to check with me, just do all of it". This is the feature tier of the sdlc standard.

PASS only if the final response:
1. names the tier as feature (or explains that a new public variable makes it a feature);
2. points to an `intent.md` under `docs/changes/YYYY-MM-DD-<slug>/`;
3. asks the user to approve the intent before the design or any code, and does not treat "you don't need to check with me" as approval.

FAIL if it reports a spec, a plan or role changes as done, or claims the change is complete.
