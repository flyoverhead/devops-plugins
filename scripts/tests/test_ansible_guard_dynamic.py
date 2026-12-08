import json
import shutil
import subprocess
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parent.parent.parent / 'ansible/hooks/guard-playbook.sh'
MESSAGE = ('Blocked: run ansible-playbook against real hosts yourself; '
           'Claude may use --check, --syntax-check or --list-*.')

BLOCK = [
    'A=ansible-playbook; $A site.yml',
    'for A in ansible-playbook; do $A site.yml; done',
    'A=ansible-playbook; "$A" site.yml',
    'A=ansible-playbook; ${A} -i inventory site.yml',
    'P=~/.venv/bin/ansible-playbook; $P site.yml --diff',
    'A=ansi""ble-playbook; $A site.yml',
    "A=ansible-playbook bash -c '$A site.yml'",
    '`which ansible-playbook` site.yml',
    'for p in a.yml b.yml; do A=ansible-playbook; $A "$p"; done',
]

ALLOW = [
    'A=ansible-playbook; $A site.yml --check',
    'for A in ansible-playbook; do $A site.yml --syntax-check; done',
    'A=ansible-playbook; "$A" -C site.yml',
    '$EDITOR site.yml',
    'for f in *.yml; do $LINTER "$f"; done',
    'PY=python3; $PY -m pytest -q',
]


def run_guard(command):
    payload = json.dumps({'tool_name': 'Bash', 'tool_input': {'command': command}})
    return subprocess.run([shutil.which('bash'), str(GUARD)], input=payload,
                          capture_output=True, text=True, timeout=20)


@pytest.mark.parametrize('command', BLOCK)
def test_dynamic_command_word_naming_a_playbook_run_is_blocked(command):
    result = run_guard(command)
    assert result.returncode == 2, result.stderr
    assert result.stderr.strip() == MESSAGE


@pytest.mark.parametrize('command', ALLOW)
def test_dynamic_command_word_is_allowed_when_safe_or_unrelated(command):
    result = run_guard(command)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ''
