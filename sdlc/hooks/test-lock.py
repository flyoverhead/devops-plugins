#!/usr/bin/env python3
import json
import os
import subprocess
import sys

STATE = os.path.join(".superpowers", "sdlc-state.json")


def repo_root(start):
    try:
        out = subprocess.run(["git", "-C", start, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    tool_input = event.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return 0
    cwd = event.get("cwd") or os.getcwd()
    target = os.path.realpath(os.path.join(cwd, target))
    root = repo_root(os.path.dirname(target) if os.path.isdir(os.path.dirname(target)) else cwd)
    if not root:
        return 0
    try:
        with open(os.path.join(root, STATE)) as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        return 0
    if state.get("mode") != "fix":
        return 0
    for rel in state.get("locked_tests") or []:
        if os.path.realpath(os.path.join(root, rel)) == target:
            sys.stderr.write(
                f"test-lock: {rel} is the locked failing test for this fix. Make it pass by "
                "changing the code under test, not the test. If the test itself is wrong, stop "
                f"and ask the user; only they decide to remove {STATE}.\n")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
