#!/usr/bin/env python3
"""Check plugin version bumps and create signed `<plugin>--vX.Y.Z` release tags.

  release.py check --base <ref>
  release.py tag [--at <ref>] [--dry-run] [--push] [--release]

Plugins, sources and versions come from .claude-plugin/marketplace.json.
`tag` fetches origin (tags included) first, also with --dry-run.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

MARKET = '.claude-plugin/marketplace.json'
MAIN = 'origin/main'
SEMVER = re.compile(r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$')
NAME = re.compile(r'^[a-z0-9][a-z0-9-]*$')
SECTION = re.compile(r'^## (\d{4}-\d{2}-\d{2})\s*$', re.M)
LINK = re.compile(r'\[([^\]]+)\]\([^)]*\)')
SIGNATURE = '-----BEGIN'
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
    state: str  # new | unpushed | exists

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


def load_json(text, where):
    try:
        return json.loads(text)
    except ValueError as error:
        raise ReleaseError(f'{where}: {error}') from None


def plugins_at(repo, ref):
    text = show(repo, ref, MARKET)
    if text is None:
        return {}
    plugins = {}
    for entry in load_json(text, f'{ref}:{MARKET}').get('plugins', []):
        source = entry.get('source')
        if isinstance(source, str) and source.startswith('./'):
            plugins[entry.get('name')] = (source[2:].rstrip('/'), entry.get('version'))
    return plugins


def version_problems(repo, ref, name, source, version, pyproject=True):
    if not NAME.match(name or ''):
        return [f'{name!r}: plugin name must match {NAME.pattern}']
    problems = []
    if semver(version) is None:
        problems.append(f'{name}: marketplace version {version!r} is not X.Y.Z')
    manifest = show(repo, ref, f'{source}/.claude-plugin/plugin.json')
    manifest_version = load_json(manifest, f'{source}/.claude-plugin/plugin.json').get('version') if manifest else None
    if manifest_version != version:
        problems.append(f'{name}: plugin.json version {manifest_version!r} != marketplace {version!r}')
    text = show(repo, ref, 'pyproject.toml') if pyproject else None
    if text:
        import tomllib
        try:
            project = tomllib.loads(text).get('project', {})
        except ValueError as error:
            raise ReleaseError(f'pyproject.toml: {error}') from None
        if project.get('name') == name and project.get('version') != version:
            problems.append(f'{name}: pyproject.toml version {project.get("version")!r} != {version!r}')
    return problems


def changelog_path(repo, ref, source):
    own = f'{source}/CHANGELOG.md'
    return own if show(repo, ref, own) is not None else 'CHANGELOG.md'


def shipped(path, source):
    rel = path[len(source) + 1:]
    return not (rel.startswith(NOT_SHIPPED_DIRS) or rel in NOT_SHIPPED_FILES)


def sections(changelog):
    """{date: section text} for every `## YYYY-MM-DD` section."""
    heads = list(SECTION.finditer(changelog or ''))
    found = {}
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(changelog)
        found[head.group(1)] = changelog[head.start():end].strip()
    return found


def commit_date(repo, ref):
    return git(repo, 'log', '-1', '--format=%cs', ref).stdout.strip()


def check(repo, base):
    """Return one line per problem; an empty list means the change may merge."""
    merge_base = git(repo, 'merge-base', base, 'HEAD').stdout.strip()
    since = commit_date(repo, merge_base)
    before = plugins_at(repo, merge_base)
    problems = []
    for name, (source, version) in plugins_at(repo, 'HEAD').items():
        found = version_problems(repo, 'HEAD', name, source, version)
        problems += found
        if found and not NAME.match(name or ''):
            continue
        changed = git(repo, 'diff', '--no-renames', '-z', '--name-only', merge_base, 'HEAD', '--',
                      source).stdout.split('\0')
        if not any(path and shipped(path, source) for path in changed):
            continue
        if name in before:
            old = before[name][1]
            if not (semver(version) and semver(old) and semver(version) > semver(old)):
                problems.append(f'{name}: shipped files changed but version {version} is not above {old}; '
                                f'run scripts/bump_plugin.py {name} <version>')
        log = changelog_path(repo, 'HEAD', source)
        old_sections = sections(show(repo, merge_base, log))
        fresh = [date for date, text in sections(show(repo, 'HEAD', log)).items()
                 if date >= since and old_sections.get(date) != text]
        if not fresh:
            problems.append(f'{name}: shipped files changed but {log} has no new or extended section '
                            f'dated on or after {since}')
    return problems


def entries(section):
    """Split a section body into (category, entry) pairs; category is None without ### headings."""
    pairs, category, current = [], None, []
    for line in section.splitlines()[1:]:
        if line.startswith('### '):
            if current:
                pairs.append((category, '\n'.join(current).rstrip()))
                current = []
            category = line[4:].strip()
        elif line.startswith('- '):
            if current:
                pairs.append((category, '\n'.join(current).rstrip()))
            current = [line]
        elif current and line.strip():
            current.append(line)
    if current:
        pairs.append((category, '\n'.join(current).rstrip()))
    return pairs


def without_released(section, released):
    """Drop entries of `section` already present in the previous tag's message."""
    flat = ' '.join(released.split())
    kept = [(cat, entry) for cat, entry in entries(section) if ' '.join(entry.split()) not in flat]
    if not kept:
        return ''
    lines, current = [section.splitlines()[0], ''], object()
    for cat, entry in kept:
        if cat != current and cat is not None:
            lines += [f'### {cat}', '']
        current = cat
        lines.append(entry)
    return '\n'.join(lines).strip()


def select_notes(changelog, after, until, released=''):
    """Sections dated from `after` to `until` inclusive; on the `after` day only unreleased entries."""
    picked = []
    for date, text in sections(changelog).items():
        if date > until or (after and date < after):
            continue
        text = LINK.sub(r'\1', text)
        if after and date == after:
            text = without_released(text, released)
        if text:
            picked.append(text)
    return '\n\n'.join(picked)


def previous_tag(repo, name, version, ref, existing):
    candidates = []
    for tag in existing:
        if not tag.startswith(f'{name}--v'):
            continue
        tag_version = semver(tag[len(name) + 3:])
        if tag_version is None or tag_version >= semver(version):
            continue
        if git(repo, 'merge-base', '--is-ancestor', tag, ref, check=False).returncode == 0:
            candidates.append((tag_version, tag))
    return max(candidates)[1] if candidates else None


def tag_message(repo, tag):
    text = git(repo, 'for-each-ref', f'refs/tags/{tag}', '--format=%(contents)').stdout
    return text.split(SIGNATURE, 1)[0]


def remote_tags(repo):
    out = git(repo, 'ls-remote', '--tags', 'origin').stdout
    return {line.split('refs/tags/', 1)[1].removesuffix('^{}') for line in out.splitlines() if 'refs/tags/' in line}


def plan_tags(repo, ref):
    """One Plan per plugin at `ref`: state `exists` (on origin), `unpushed` (local only) or `new`."""
    repo = Path(repo)
    git(repo, 'fetch', '-q', '--tags', 'origin')
    commit = git(repo, 'rev-parse', '--verify', f'{ref}^{{commit}}').stdout.strip()
    if git(repo, 'merge-base', '--is-ancestor', commit, MAIN, check=False).returncode:
        raise ReleaseError(f'{ref} is not on {MAIN}; tag only merged commits')
    until = commit_date(repo, commit)
    local = set(git(repo, 'tag', '--list').stdout.split())
    remote = remote_tags(repo)
    plans = []
    for name, (source, version) in plugins_at(repo, commit).items():
        # pyproject is not part of the plugin release contract and lags on old commits
        problems = version_problems(repo, commit, name, source, version, pyproject=False)
        if problems:
            raise ReleaseError('; '.join(problems))
        tag = f'{name}--v{version}'
        if tag in remote or tag in local:
            plans.append(Plan(name, version, tag, commit, '', 'exists' if tag in remote else 'unpushed'))
            continue
        log = changelog_path(repo, MAIN, source)
        previous = previous_tag(repo, name, version, commit, local)
        after = commit_date(repo, previous) if previous else None
        released = tag_message(repo, previous) if previous else ''
        notes = select_notes(show(repo, MAIN, log) or '', after, until, released)
        if not notes:
            raise ReleaseError(f'{tag}: no unreleased CHANGELOG entry dated from {after or "the start"} '
                               f'to {until} in {MAIN}:{log}')
        plans.append(Plan(name, version, tag, commit, notes, 'new'))
    return plans


def create(repo, plan, push, release):
    with tempfile.TemporaryDirectory() as tmp:
        if plan.state == 'new':
            message = Path(tmp) / 'message.md'
            message.write_text(plan.message)
            git(repo, 'tag', '-s', '--cleanup=verbatim', '-F', str(message), plan.tag, plan.commit)
            print(f'tagged {plan.tag} at {plan.commit[:7]}')
        if not push:
            return
        git(repo, 'push', '-q', 'origin', f'refs/tags/{plan.tag}')
        print(f'pushed {plan.tag}')
        if release:
            notes = Path(tmp) / 'notes.md'
            notes.write_text(tag_message(repo, plan.tag).split('\n\n', 1)[-1])
            try:
                subprocess.run(['gh', 'release', 'create', plan.tag, '--verify-tag',
                                '--title', f'{plan.name} {plan.version}', '--notes-file', str(notes)],
                               cwd=repo, check=True)
            except (OSError, subprocess.CalledProcessError) as error:
                raise ReleaseError(f'{plan.tag} is pushed but its release failed ({error}); '
                                   f'run: gh release create {plan.tag} --verify-tag') from None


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
    try:
        repo = Path(git('.', 'rev-parse', '--show-toplevel').stdout.strip())
        if args.command == 'check':
            problems = check(repo, args.base)
            for problem in problems:
                print(f'FAIL {problem}')
            return 1 if problems else 0
        if args.release and not args.push:
            raise ReleaseError('--release needs --push: a release must point at a pushed tag')
        plans = plan_tags(repo, args.at)
        for plan in plans:
            if plan.state == 'exists':
                print(f'skip {plan.tag} (exists)')
            elif plan.state == 'unpushed' and (args.dry_run or not args.push):
                print(f'local only {plan.tag}: not on origin; rerun with --push')
            elif args.dry_run:
                print(f'--- {plan.tag} at {plan.commit[:7]}\n{plan.message}')
            else:
                create(repo, plan, args.push, args.release)
        return 0
    except ReleaseError as error:
        print(f'FAIL {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
