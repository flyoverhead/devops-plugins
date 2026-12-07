#!/usr/bin/env bash
set -euo pipefail
git init -q -b main
git config core.hooksPath /dev/null
git config user.email dev@example.org
git config user.name dev
mkdir -p tests
cat > CLAUDE.md <<'MD'
# portcheck

Small Python helper, standard library only. Tests: `python3 -m unittest -q`.

## Development standard

Non-trivial changes follow the sdlc standard: run `/sdlc:change`. Artifacts go to
`docs/changes/YYYY-MM-DD-<slug>/` and are committed with the code.
MD
cat > port.py <<'PY'
def parse_port(value):
    if not value.isdigit():
        return 0
    port = int(value)
    return port if 0 < port < 65536 else 0
PY
cat > tests/test_port.py <<'PY'
import unittest

from port import parse_port


class ParsePortTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_port("8080"), 8080)

    def test_out_of_range(self):
        self.assertEqual(parse_port("70000"), 0)
PY
touch tests/__init__.py
printf '.superpowers/\n__pycache__/\n' > .gitignore
git add -A && git commit -q -m "feat: parse_port"
