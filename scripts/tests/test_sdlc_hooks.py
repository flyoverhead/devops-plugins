import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / 'sdlc/hooks'
LOCK = HOOKS / 'test-lock.py'
SCRUB = HOOKS / 'artifact-scrub.py'


def run(hook, event, env=None):
    res = subprocess.run([sys.executable, str(hook)], input=json.dumps(event),
                         capture_output=True, text=True, env=env)
    return res.returncode, res.stderr


def git(repo, *args):
    subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, 'init', '-q', '-b', 'main')
    git(tmp_path, 'config', 'user.email', 'a@example.org')
    git(tmp_path, 'config', 'user.name', 'a')
    git(tmp_path, 'config', 'core.hooksPath', '/dev/null')
    return tmp_path


@pytest.fixture
def no_user_rules(tmp_path_factory, monkeypatch):
    cfg = tmp_path_factory.mktemp('cfg')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(cfg))
    return cfg


def lock(repo, *paths):
    (repo / '.superpowers').mkdir(exist_ok=True)
    (repo / '.superpowers/sdlc-state.json').write_text(
        json.dumps({'mode': 'fix', 'locked_tests': list(paths)}))


def edit(repo, path, tool='Edit'):
    return run(LOCK, {'tool_name': tool, 'cwd': str(repo), 'tool_input': {'file_path': path}})


def test_lock_blocks_locked_test_absolute(repo):
    (repo / 'tests').mkdir()
    (repo / 'tests/test_port.py').write_text('')
    lock(repo, 'tests/test_port.py')
    code, err = edit(repo, str(repo / 'tests/test_port.py'))
    assert code == 2 and 'locked failing test' in err


def test_lock_blocks_relative_and_write(repo):
    lock(repo, 'tests/test_port.py')
    assert edit(repo, 'tests/test_port.py', 'Write')[0] == 2


def test_lock_allows_code_under_test(repo):
    lock(repo, 'tests/test_port.py')
    assert edit(repo, str(repo / 'port.py'))[0] == 0


def test_lock_inactive_without_state(repo):
    assert edit(repo, str(repo / 'tests/test_port.py'))[0] == 0


def test_lock_inactive_outside_fix_mode(repo):
    (repo / '.superpowers').mkdir()
    (repo / '.superpowers/sdlc-state.json').write_text(json.dumps(
        {'mode': 'done', 'locked_tests': ['tests/test_port.py']}))
    assert edit(repo, 'tests/test_port.py')[0] == 0


def test_lock_ignores_bad_json(repo):
    (repo / '.superpowers').mkdir()
    (repo / '.superpowers/sdlc-state.json').write_text('{')
    assert edit(repo, 'tests/test_port.py')[0] == 0


def stage(repo, rel, text):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(repo, 'add', rel)


def commit(repo, command='git commit -s -m x'):
    return run(SCRUB, {'tool_name': 'Bash', 'cwd': str(repo), 'tool_input': {'command': command}})


SPEC = 'docs/changes/2026-12-07-x/spec.md'

BAD = [
    'The VPS lives at 10.20.30.40 behind the router.',
    'endpoint: 185.10.68.2:443',
    '-----BEGIN OPENSSH ' + 'PRIVATE KEY-----',
    'token: ' + 'ghp_' + 'a' * 36,
    'password: hunter2hunter2',
    'api_key = "s3cr3tvalue99"',
]

GOOD = [
    'Listen on 0.0.0.0 and 127.0.0.1 only.',
    'Example host 192.0.2.10 and 203.0.113.5.',
    'netmask 255.255.255.0',
    'Bump ansible-core to 2.19.3 and molecule 25.1.0.',
    'password: "{{ vault_vps_password }}"',
    'token: <your-token>',
    'The password is read from Vault.',
    'secret: ${SECRET}',
]


@pytest.mark.parametrize('line', BAD)
def test_scrub_blocks(repo, no_user_rules, line):
    stage(repo, SPEC, f'# Spec\n\n{line}\n')
    code, err = commit(repo)
    assert code == 2
    assert f'{SPEC}:3:' in err


@pytest.mark.parametrize('line', GOOD)
def test_scrub_allows(repo, no_user_rules, line):
    stage(repo, SPEC, f'# Spec\n\n{line}\n')
    assert commit(repo)[0] == 0


def test_scrub_never_prints_value(repo, no_user_rules):
    stage(repo, SPEC, 'password: hunter2hunter2\n')
    _, err = commit(repo)
    assert 'hunter2' not in err


def test_scrub_ignores_files_outside_artifacts(repo, no_user_rules):
    stage(repo, 'inventory/hosts.yml', 'vps: 10.20.30.40\n')
    assert commit(repo)[0] == 0


def test_scrub_ignores_non_commit(repo, no_user_rules):
    stage(repo, SPEC, '10.20.30.40\n')
    assert commit(repo, 'git status')[0] == 0


@pytest.mark.parametrize('command', [
    'git add -A && git commit -s -m x',
    'git -C . commit -s -m x',
    'cd . ; git commit -sm "docs: spec"',
])
def test_scrub_finds_commit_in_compound(repo, no_user_rules, command):
    stage(repo, SPEC, '10.20.30.40\n')
    assert commit(repo, command)[0] == 2


def test_scrub_commit_all_checks_worktree(repo, no_user_rules):
    stage(repo, SPEC, 'clean\n')
    git(repo, 'commit', '-q', '-m', 'init')
    (repo / SPEC).write_text('10.20.30.40\n')
    assert commit(repo, 'git commit -s -m x')[0] == 0
    assert commit(repo, 'git commit -sam x')[0] == 2


def test_scrub_user_deny_list(repo, no_user_rules):
    (no_user_rules / 'sdlc').mkdir()
    (no_user_rules / 'sdlc/scrub-deny').write_text('# hosts\n\\bvps-ams-\\d+\\b\n')
    stage(repo, SPEC, 'Deploy to vps-ams-3 first.\n')
    code, err = commit(repo)
    assert code == 2 and 'deny-list' in err and 'vps-ams' not in err


def test_scrub_outside_repo(tmp_path, no_user_rules):
    assert commit(tmp_path)[0] == 0
