#!/usr/bin/env python3
import json
import os
import re
import shlex
import subprocess
import sys

ARTIFACTS = "docs/changes"
IPV4 = re.compile(r"(?<![\w.])((?:\d{1,3}\.){3}\d{1,3})(?!\w|\.\d)")
ALLOWED_IP = re.compile(r"^(?:0\.0\.0\.0|127\.|255\.|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.)")
RULES = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("token-shape", re.compile(
        r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_\w{22,}|glpat-[\w-]{20,}|AKIA[0-9A-Z]{16}"
        r"|xox[abprs]-[\w-]{10,}|sk-[A-Za-z0-9_-]{20,})")),
    ("secret-assignment", re.compile(
        r"(?i)\b(?:password|passwd|secret|token|api[_-]?key)\b[\"']?\s*[:=]\s*[\"']?"
        r"(?![{<$]|vault_|changeme|example|placeholder|redacted|xxx)[^\s\"'`]{8,}")),
]
GIT_OPT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def commit_calls(command):
    try:
        words = shlex.split(command, comments=True)
    except ValueError:
        words = command.split()
    seps = {";", "&&", "||", "|", "&"}
    seg = []
    for w in words + [";"]:
        if w in seps:
            call = parse_git(seg)
            if call:
                yield call
            seg = []
        else:
            seg.append(w)


def parse_git(seg):
    for i, w in enumerate(seg):
        if os.path.basename(w) != "git":
            continue
        chdir, j = None, i + 1
        while j < len(seg) and seg[j].startswith("-"):
            if seg[j] in GIT_OPT_ARG and j + 1 < len(seg):
                if seg[j] == "-C":
                    chdir = seg[j + 1]
                j += 2
            else:
                j += 1
        if j < len(seg) and seg[j] == "commit":
            args = seg[j + 1:]
            all_flag = any(a == "--all" or (re.match(r"^-[A-Za-z]+$", a) and "a" in a[1:])
                           for a in args)
            return chdir, all_flag
    return None


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=10)


def candidates(root, all_flag):
    staged = git(root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR",
                 "--no-ext-diff", "--no-textconv", "--", ARTIFACTS)
    for name in filter(None, staged.stdout.decode(errors="replace").split("\0")):
        blob = git(root, "cat-file", "blob", f":{name}")
        yield name, blob.stdout.decode(errors="replace")
    if all_flag:
        wt = git(root, "diff", "--name-only", "-z", "--diff-filter=ACMR",
                 "--no-ext-diff", "--no-textconv", "--", ARTIFACTS)
        for name in filter(None, wt.stdout.decode(errors="replace").split("\0")):
            try:
                with open(os.path.join(root, name), errors="replace") as fh:
                    yield name, fh.read()
            except OSError:
                continue


def user_rules():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(base, "sdlc", "scrub-deny")
    rules = []
    try:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    try:
                        rules.append(("deny-list", re.compile(line)))
                    except re.error:
                        sys.stderr.write(f"artifact-scrub: bad regex in {path} skipped\n")
    except OSError:
        pass
    return rules


def scan(text, rules):
    for no, line in enumerate(text.splitlines(), 1):
        for m in IPV4.finditer(line):
            ip = m.group(1)
            if all(int(o) <= 255 for o in ip.split(".")) and not ALLOWED_IP.match(ip):
                yield no, "ipv4"
                break
        for name, rx in rules:
            if rx.search(line):
                yield no, name


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    if "commit" not in command:
        return 0
    cwd = event.get("cwd") or os.getcwd()
    rules = RULES + user_rules()
    hits = []
    for chdir, all_flag in commit_calls(command):
        start = os.path.join(cwd, chdir) if chdir else cwd
        top = git(start, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            continue
        root = top.stdout.decode().strip()
        for name, text in candidates(root, all_flag):
            hits += [f"{name}:{no}: {rule}" for no, rule in scan(text, rules)]
    if not hits:
        return 0
    sys.stderr.write(
        "artifact-scrub: blocked the commit. Change artifacts under docs/changes/ are published "
        "with the repository and these lines look like infrastructure identifiers or secrets "
        "(values not shown):\n  " + "\n  ".join(sorted(set(hits))) +
        "\nReplace them with roles or placeholders (`<vps-host>`, `{{ vault_x }}`, 192.0.2.10). "
        "If a hit is a false positive, ask the user.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
