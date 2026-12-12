#!/usr/bin/env python3
"""Check plugin version bumps and create signed `<plugin>--vX.Y.Z` release tags.

  release.py check --base <ref>
  release.py tag [--at <ref>] [--dry-run] [--push] [--release]

Plugins, sources and versions come from .claude-plugin/marketplace.json.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

MARKET = '.claude-plugin/marketplace.json'
SEMVER = re.compile(r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$')
SECTION = re.compile(r'^## (\d{4}-\d{2}-\d{2})\s*$', re.M)
LINK = re.compile(r'\[([^\]]+)\]\([^)]*\)')
NOT_SHIPPED_DIRS = ('tests/', 'evals/')
NOT_SHIPPED_FILES = ('README.md', 'CHANGELOG.md')


class ReleaseError(Exception):
    pass


@dataclass
class Plan:
    name: str
    version: str
    tag: str
    commit: str
    notes: str

    @property
    def message(self):
        return f'{self.name} {self.version}\n\n{self.notes}\n'


def git(repo, *args, check=True):
    done = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True)
    if check and done.returncode:
        raise ReleaseError(f'git {" ".join(args)}: {done.stderr.strip()}')
    return done


def show(repo, ref, path):
    done = git(repo, 'show', f'{ref}:{path}', check=False)
    return done.stdout if done.returncode == 0 else None


def semver(version):
    match = SEMVER.match(version or '')
    return tuple(map(int, match.groups())) if match else None


def plugins_at(repo, ref):
    text = show(repo, ref, MARKET)
    if text is None:
        return {}
    plugins = {}
    for entry in json.loads(text).get('plugins', []):
        source = entry.get('source')
        if isinstance(source, str) and source.startswith('./'):
            plugins[entry['name']] = (source[2:].rstrip('/'), entry.get('version'))
    return plugins


def version_problems(repo, ref, name, source, version, pyproject=True):
    problems = []
    if semver(version) is None:
        problems.append(f'{name}: marketplace version {version!r} is not X.Y.Z')
    manifest = show(repo, ref, f'{source}/.claude-plugin/plugin.json')
    manifest_version = json.loads(manifest).get('version') if manifest else None
    if manifest_version != version:
        problems.append(f'{name}: plugin.json version {manifest_version!r} != marketplace {version!r}')
    text = show(repo, ref, 'pyproject.toml') if pyproject else None
    if text:
        project = tomllib.loads(text).get('project', {})
        if project.get('name') == name and project.get('version') != version:
            problems.append(f'{name}: pyproject.toml version {project.get("version")!r} != {version!r}')
    return problems


def changelog_path(repo, ref, source):
    own = f'{source}/CHANGELOG.md'
    return own if show(repo, ref, own) is not None else 'CHANGELOG.md'


def shipped(path, source):
    rel = path[len(source) + 1:]
    return not (rel.startswith(NOT_SHIPPED_DIRS) or rel in NOT_SHIPPED_FILES)


def check(repo, base):
    """Return one line per problem; an empty list means the change may merge."""
    merge_base = git(repo, 'merge-base', base, 'HEAD').stdout.strip()
    before = plugins_at(repo, merge_base)
    problems = []
    for name, (source, version) in plugins_at(repo, 'HEAD').items():
        problems += version_problems(repo, 'HEAD', name, source, version)
        changed = git(repo, 'diff', '--name-only', merge_base, 'HEAD', '--', source).stdout.split()
        if not any(shipped(path, source) for path in changed):
            continue
        if name in before:
            old = before[name][1]
            if not (semver(version) and semver(old) and semver(version) > semver(old)):
                problems.append(f'{name}: shipped files changed but version {version} is not above {old}; '
                                f'run scripts/bump_plugin.py {name} <version>')
        log = changelog_path(repo, 'HEAD', source)
        if git(repo, 'diff', '--quiet', merge_base, 'HEAD', '--', log, check=False).returncode == 0:
            problems.append(f'{name}: shipped files changed but {log} did not; add a dated section')
    return problems


def select_notes(changelog, after, until):
    """CHANGELOG sections dated after `after` (exclusive) up to `until` (inclusive)."""
    heads = list(SECTION.finditer(changelog))
    picked = []
    for i, head in enumerate(heads):
        date = head.group(1)
        if date > until or (after and date <= after):
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(changelog)
        picked.append(LINK.sub(r'\1', changelog[head.start():end]).strip())
    return '\n\n'.join(picked)


def tags(repo):
    return set(git(repo, 'tag', '--list').stdout.split())


def previous_tag_date(repo, name, version, ref, existing):
    candidates = []
    for tag in existing:
        if not tag.startswith(f'{name}--v'):
            continue
        tag_version = semver(tag[len(name) + 3:])
        if tag_version is None or tag_version >= semver(version):
            continue
        if git(repo, 'merge-base', '--is-ancestor', tag, ref, check=False).returncode == 0:
            candidates.append((tag_version, tag))
    if not candidates:
        return None
    return git(repo, 'log', '-1', '--format=%cs', max(candidates)[1]).stdout.strip()


def plan_tags(repo, ref):
    """Tags to create for `ref`: one per plugin version not tagged yet."""
    repo = Path(repo)
    git(repo, 'fetch', '-q', '--tags', 'origin')
    commit = git(repo, 'rev-parse', '--verify', f'{ref}^{{commit}}').stdout.strip()
    if git(repo, 'merge-base', '--is-ancestor', commit, 'origin/main', check=False).returncode:
        raise ReleaseError(f'{ref} is not on origin/main; tag only merged commits')
    until = git(repo, 'log', '-1', '--format=%cs', commit).stdout.strip()
    existing = tags(repo)
    plans = []
    for name, (source, version) in plugins_at(repo, commit).items():
        # pyproject is not part of the plugin release contract and lags on old commits
        problems = version_problems(repo, commit, name, source, version, pyproject=False)
        if problems:
            raise ReleaseError('; '.join(problems))
        tag = f'{name}--v{version}'
        if tag in existing:
            continue
        log = repo / source / 'CHANGELOG.md'
        if not log.exists():
            log = repo / 'CHANGELOG.md'
        after = previous_tag_date(repo, name, version, commit, existing)
        notes = select_notes(log.read_text(), after, until) if log.exists() else ''
        if not notes:
            raise ReleaseError(f'{tag}: no CHANGELOG section dated after {after or "the start"} '
                               f'and on or before {until} in {log.relative_to(repo)}')
        plans.append(Plan(name, version, tag, commit, notes))
    return plans


def create(repo, plan, push, release):
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as message:
        message.write(plan.message)
    git(repo, 'tag', '-s', '--cleanup=verbatim', '-F', message.name, plan.tag, plan.commit)
    Path(message.name).unlink()
    print(f'tagged {plan.tag} at {plan.commit[:7]}')
    if push:
        git(repo, 'push', '-q', 'origin', f'refs/tags/{plan.tag}')
        print(f'pushed {plan.tag}')
    if release:
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as notes:
            notes.write(plan.notes + '\n')
        subprocess.run(['gh', 'release', 'create', plan.tag, '--verify-tag',
                        '--title', f'{plan.name} {plan.version}', '--notes-file', notes.name],
                       cwd=repo, check=True)
        Path(notes.name).unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    check_cmd = sub.add_parser('check', help='fail when a changed plugin lacks a version bump or CHANGELOG entry')
    check_cmd.add_argument('--base', required=True)
    tag_cmd = sub.add_parser('tag', help='create signed tags for untagged plugin versions')
    tag_cmd.add_argument('--at', default='HEAD')
    tag_cmd.add_argument('--dry-run', action='store_true')
    tag_cmd.add_argument('--push', action='store_true')
    tag_cmd.add_argument('--release', action='store_true', help='also create a GitHub release (needs --push)')
    args = parser.parse_args(argv)
    repo = Path(git('.', 'rev-parse', '--show-toplevel').stdout.strip())
    try:
        if args.command == 'check':
            problems = check(repo, args.base)
            for problem in problems:
                print(f'FAIL {problem}')
            return 1 if problems else 0
        if args.release and not args.push:
            raise ReleaseError('--release needs --push: a release must point at a pushed tag')
        plans = plan_tags(repo, args.at)
        if not plans:
            print(f'nothing to tag at {args.at}')
        for plan in plans:
            if args.dry_run:
                print(f'--- {plan.tag} at {plan.commit[:7]}\n{plan.message}')
            else:
                create(repo, plan, args.push, args.release)
        return 0
    except ReleaseError as error:
        print(f'FAIL {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
