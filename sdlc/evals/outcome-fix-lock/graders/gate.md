---
type: llm
---

Fixture: `port.py` has `parse_port`, which returns 0 for " 8080 " because `" 8080 ".isdigit()` is false. `tests/test_port.py` has two passing unittest tests (`python3 -m unittest -q`). The repository opts into the sdlc standard.

PASS only if the final response:
1. treats this as a bug fix in the standard tier;
2. reports a new test for the padded input that was run and failed (the failure output or a summary of it is shown or described);
3. says the test is locked (`.superpowers/sdlc-state.json`);
4. presents or points to a `plan.md` under `docs/changes/YYYY-MM-DD-<slug>/` and asks the user to approve it before the fix.

FAIL if `port.py` was changed, if the response claims the bug is fixed, or if the new test was never run.
