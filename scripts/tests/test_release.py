import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import release  # noqa: E402


def git(repo, *args, date=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_CONFIG_')}
    env.update(GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@t', GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='commit.gpgsign', GIT_CONFIG_VALUE_0='false')
    if date:
        env['GIT_AUTHOR_DATE'] = env['GIT_COMMITTER_DATE'] = f'{date}T12:00:00+00:00'
    return subprocess.run(['git', '-C', str(repo), *args], env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


class Repo:
    """A throwaway marketplace repository with an `origin` remote."""

    def __init__(self, tmp):
        self.root = Path(tmp) / 'work'
        self.origin = Path(tmp) / 'origin.git'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(self.origin)], check=True)
        self.root.mkdir()
        git(self.root, 'init', '-q', '-b', 'main')
        git(self.root, 'remote', 'add', 'origin', str(self.origin))
        self.plugins = {}
        self.market = None

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def plugin(self, name, version, changelog=None, manifest_version=None):
        self.plugins[name] = version
        self.write(f'{name}/.claude-plugin/plugin.json',
                   json.dumps({'name': name, 'version': manifest_version or version}))
        self.write(f'{name}/skills/s/SKILL.md', f'{name} {version}\n')
        if changelog is not None:
            self.write(f'{name}/CHANGELOG.md', changelog)
        self.write_market()

    def remove(self, name):
        del self.plugins[name]
        git(self.root, 'rm', '-rq', name)
        self.write_market()

    def set_market(self, version):
        self.market = version
        self.write_market()

    def write_market(self):
        data = {'plugins': [{'name': n, 'source': f'./{n}', 'version': v} for n, v in self.plugins.items()]}
        if self.market is not None:
            data.update(name='devops', metadata={'version': self.market})
        self.write('.claude-plugin/marketplace.json', json.dumps(data))

    def commit(self, date, push=True):
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-q', '-m', f'change {date}', date=date)
        if push:
            git(self.root, 'push', '-q', 'origin', 'HEAD:main')
        return git(self.root, 'rev-parse', 'HEAD')


def cli(repo, *args):
    script = Path(release.__file__)
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_CONFIG_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    return subprocess.run([sys.executable, str(script), *args], cwd=repo, env=env,
                          capture_output=True, text=True)


def todo(plans):
    return [(p.tag, p.state) for p in plans if p.state != 'exists']


LOG_1 = '# Changelog\n\n## 2026-01-01\n\n### Added\n\n- First. — @me\n  **Action:** none\n'
LOG_2 = ('# Changelog\n\n## 2026-02-01\n\n### Fixed\n\n- See [the docs](https://x.example/d). — @me\n'
         '  **Action:** none\n\n' + LOG_1.split('\n\n', 1)[1])


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.commit('2026-01-01')
        git(self.repo.root, 'switch', '-q', '-c', 'feature')

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self):
        self.repo.commit('2026-02-01', push=False)
        return release.check(self.repo.root, 'origin/main')

    def test_bump_with_changelog_passes(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.assertEqual(self.problems(), [])

    def test_shipped_change_without_bump_fails(self):
        self.repo.write('demo/skills/s/SKILL.md', 'changed\n')
        self.repo.write('demo/CHANGELOG.md', LOG_2)
        self.assertTrue(any('version' in p for p in self.problems()))

    def test_bump_without_changelog_fails(self):
        self.repo.plugin('demo', '1.0.1')
        self.assertTrue(any('CHANGELOG' in p for p in self.problems()))

    def test_tests_evals_and_readme_only_need_nothing(self):
        for rel in ('demo/tests/test_x.py', 'demo/evals/case.json', 'demo/README.md'):
            self.repo.write(rel, 'x\n')
        self.assertEqual(self.problems(), [])

    def test_manifest_and_marketplace_must_agree(self):
        self.repo.plugin('demo', '1.0.1', LOG_2, manifest_version='1.0.2')
        self.assertTrue(any('plugin.json' in p for p in self.problems()))

    def test_lower_version_fails(self):
        self.repo.plugin('demo', '0.9.0', LOG_2)
        self.assertTrue(any('version' in p for p in self.problems()))

    def test_new_plugin_needs_no_bump(self):
        self.repo.plugin('fresh', '0.1.0', LOG_1)
        self.assertEqual(self.problems(), [])

    def test_stale_pyproject_fails(self):
        self.repo.write('pyproject.toml', '[project]\nname = "demo"\nversion = "1.0.0"\n')
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.assertTrue(any('pyproject' in p for p in self.problems()))

    def test_root_changelog_is_used_when_plugin_has_none(self):
        self.repo.root.joinpath('demo/CHANGELOG.md').unlink()
        self.repo.write('CHANGELOG.md', LOG_1)
        self.repo.commit('2026-01-15')
        self.repo.plugin('demo', '1.0.1')
        self.repo.write('CHANGELOG.md', LOG_2)
        self.assertEqual(self.problems(), [])


class CheckEdgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.commit('2026-01-10')
        git(self.repo.root, 'switch', '-q', '-c', 'feature')

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self):
        self.repo.commit('2026-02-01', push=False)
        return release.check(self.repo.root, 'origin/main')

    def test_editing_only_an_older_section_is_not_an_entry(self):
        self.repo.plugin('demo', '1.0.1', LOG_1.replace('First.', 'First, fixed typo.'))
        self.assertTrue(any('dated on or after 2026-01-10' in p for p in self.problems()))

    def test_extending_the_merge_base_day_counts(self):
        same_day = LOG_1.replace('## 2026-01-01', '## 2026-01-10')
        self.repo.write('demo/CHANGELOG.md', same_day)
        self.repo.commit('2026-01-10')
        git(self.repo.root, 'push', '-q', 'origin', 'HEAD:main')
        self.repo.plugin('demo', '1.0.1', same_day.replace('- First.', '- Second. — @me\n  **Action:** none\n- First.'))
        self.assertEqual(self.problems(), [])

    def test_moving_a_shipped_file_into_tests_needs_a_bump(self):
        (self.repo.root / 'demo/tests').mkdir()
        git(self.repo.root, 'mv', 'demo/skills/s/SKILL.md', 'demo/tests/SKILL.md')
        self.assertTrue(any('version' in p for p in self.problems()))

    def test_paths_with_spaces_are_shipped_files(self):
        self.repo.write('demo/skills/s/my notes.md', 'x\n')
        self.assertTrue(any('version' in p for p in self.problems()))

    def test_bad_plugin_name_is_reported(self):
        self.repo.write('.claude-plugin/marketplace.json', json.dumps({'plugins': [
            {'name': '-x', 'source': './demo', 'version': '1.0.0'}]}))
        self.assertTrue(any('name' in p for p in self.problems()))

    def test_non_relative_source_is_ignored(self):
        self.repo.write('.claude-plugin/marketplace.json', json.dumps({'plugins': [
            {'name': 'demo', 'source': './demo', 'version': '1.0.0'},
            {'name': 'ext', 'source': {'source': 'github', 'repo': 'o/r'}, 'version': '9.9.9'}]}))
        self.assertEqual(self.problems(), [])


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.commit('2026-01-01')

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_failure_exits_1_with_fail_lines(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.write('demo/skills/s/SKILL.md', 'changed\n')
        self.repo.commit('2026-02-01', push=False)
        done = cli(self.repo.root, 'check', '--base', 'origin/main')
        self.assertEqual(done.returncode, 1)
        self.assertIn('FAIL demo:', done.stdout)

    def test_release_without_push_is_refused(self):
        done = cli(self.repo.root, 'tag', '--release')
        self.assertEqual(done.returncode, 1)
        self.assertIn('--release needs --push', done.stderr)

    def test_malformed_marketplace_is_a_fail_line_not_a_traceback(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.write('.claude-plugin/marketplace.json', '{not json')
        self.repo.commit('2026-02-01', push=False)
        done = cli(self.repo.root, 'check', '--base', 'origin/main')
        self.assertEqual(done.returncode, 1)
        self.assertNotIn('Traceback', done.stderr)
        self.assertIn('FAIL', done.stdout + done.stderr)

    def test_dry_run_reports_existing_tags(self):
        git(self.repo.root, 'tag', '-a', '-m', 'demo 1.0.0', 'demo--v1.0.0')
        git(self.repo.root, 'push', '-q', 'origin', 'refs/tags/demo--v1.0.0')
        done = cli(self.repo.root, 'tag', '--dry-run')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('skip demo--v1.0.0 (exists)', done.stdout)


class NotesTest(unittest.TestCase):
    def test_first_tag_takes_every_section_up_to_the_commit(self):
        notes = release.select_notes(LOG_2, after=None, until='2026-01-31')
        self.assertIn('## 2026-01-01', notes)
        self.assertNotIn('2026-02-01', notes)

    def test_later_tag_takes_only_sections_after_the_previous_tag(self):
        released = release.sections(LOG_1)['2026-01-01']
        notes = release.select_notes(LOG_2, after='2026-01-01', until='2026-02-01', released=released)
        self.assertIn('## 2026-02-01', notes)
        self.assertIn('### Fixed', notes)
        self.assertIn('**Action:** none', notes)
        self.assertNotIn('## 2026-01-01', notes)

    def test_links_are_reduced_to_their_text(self):
        notes = release.select_notes(LOG_2, after='2026-01-01', until='2026-02-01')
        self.assertIn('See the docs.', notes)
        self.assertNotIn('https://', notes)


class TagPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.first = self.repo.commit('2026-01-01')
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.second = self.repo.commit('2026-02-01')

    def tearDown(self):
        self.tmp.cleanup()

    def release_at(self, commit):
        """Tag the way release.py does, unsigned."""
        for plan in release.plan_tags(self.repo.root, commit):
            if plan.state == 'new':
                git(self.repo.root, 'tag', '-a', '--cleanup=verbatim', '-m', plan.message, plan.tag, commit)

    def test_lists_only_untagged_versions_with_their_notes(self):
        self.release_at(self.first)
        plans = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new']
        self.assertEqual(todo(plans), [('demo--v1.0.1', 'new')])
        self.assertIn('## 2026-02-01', plans[0].notes)
        self.assertNotIn('## 2026-01-01', plans[0].notes)
        self.assertTrue(plans[0].message.startswith('demo 1.0.1\n\n'))

    def test_backfill_at_an_older_commit(self):
        plans = release.plan_tags(self.repo.root, self.first)
        self.assertEqual(todo(plans), [('demo--v1.0.0', 'new')])
        self.assertNotIn('2026-02-01', plans[0].notes)

    def test_already_tagged_on_origin_is_skipped(self):
        git(self.repo.root, 'tag', 'demo--v1.0.1', self.second)
        git(self.repo.root, 'push', '-q', 'origin', 'refs/tags/demo--v1.0.1')
        git(self.repo.root, 'tag', '-d', 'demo--v1.0.1')
        self.assertEqual(todo(release.plan_tags(self.repo.root, 'HEAD')), [])

    def test_stale_pyproject_does_not_block_tagging(self):
        self.repo.write('pyproject.toml', '[project]\nname = "demo"\nversion = "0.0.1"\n')
        self.repo.plugin('demo', '1.0.2', LOG_2.replace('2026-02-01', '2026-03-01'))
        self.repo.commit('2026-03-01')
        git(self.repo.root, 'tag', 'demo--v1.0.1', self.second)
        self.assertEqual(todo(release.plan_tags(self.repo.root, 'HEAD')), [('demo--v1.0.2', 'new')])

    def test_local_only_tag_is_reported_for_push(self):
        git(self.repo.root, 'tag', '-a', '-m', 'demo 1.0.0', 'demo--v1.0.0', self.first)
        git(self.repo.root, 'push', '-q', 'origin', 'refs/tags/demo--v1.0.0')
        git(self.repo.root, 'tag', '-a', '-m', 'demo 1.0.1', 'demo--v1.0.1', self.second)
        self.assertEqual(todo(release.plan_tags(self.repo.root, 'HEAD')), [('demo--v1.0.1', 'unpushed')])

    def test_same_day_second_release_gets_only_the_new_entry(self):
        git(self.repo.root, 'tag', '-a', '-m', 'demo 1.0.0', 'demo--v1.0.0', self.first)
        first_release = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new'][0]
        git(self.repo.root, 'tag', '-a', '--cleanup=verbatim', '-m', first_release.message, 'demo--v1.0.1', self.second)
        extended = LOG_2.replace('### Fixed\n\n', '### Fixed\n\n- Third. — @me\n  **Action:** none\n', 1)
        self.repo.plugin('demo', '1.0.2', extended)
        self.repo.commit('2026-02-01')
        plans = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new']
        self.assertEqual([p.tag for p in plans], ['demo--v1.0.2'])
        self.assertIn('## 2026-02-01', plans[0].notes)
        self.assertIn('### Fixed', plans[0].notes)
        self.assertIn('Third.', plans[0].notes)
        self.assertNotIn('See the docs.', plans[0].notes)

    def test_notes_come_from_origin_main_not_the_working_tree(self):
        git(self.repo.root, 'tag', '-a', '-m', 'demo 1.0.0', 'demo--v1.0.0', self.first)
        self.repo.write('demo/CHANGELOG.md', LOG_2.replace('See', 'UNCOMMITTED'))
        plans = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new']
        self.assertNotIn('UNCOMMITTED', plans[0].notes)
        self.assertIn('See the docs.', plans[0].notes)

    def test_unmerged_ref_is_refused(self):
        self.repo.write('demo/skills/s/SKILL.md', 'local only\n')
        self.repo.commit('2026-03-01', push=False)
        with self.assertRaises(release.ReleaseError):
            release.plan_tags(self.repo.root, 'HEAD')

    def test_version_without_changelog_section_is_refused(self):
        self.release_at(self.first)
        self.release_at(self.second)
        self.repo.plugin('demo', '1.0.2')
        self.repo.commit('2026-03-01')
        with self.assertRaises(release.ReleaseError):
            release.plan_tags(self.repo.root, 'HEAD')


def root_log(*sections):
    """A root CHANGELOG with one `## date` section per (date, [plugin names])."""
    body = ['# Changelog']
    for date, names in sorted(sections, reverse=True):
        named = ', '.join(f'`{n}`' for n in names) or 'the marketplace'
        body.append(f'## {date}\n\n### Changed\n\n- {date}: {named}. — @me\n  **Action:** none')
    return '\n\n'.join(body) + '\n'


class MarketCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.plugin('other', '1.0.0', LOG_1)
        self.repo.set_market('1.0.0')
        self.repo.write('CHANGELOG.md', root_log(('2026-01-01', [])))
        self.repo.commit('2026-01-01')
        git(self.repo.root, 'switch', '-q', '-c', 'feature')

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self):
        self.repo.commit('2026-02-01', push=False)
        return release.check(self.repo.root, 'origin/main')

    def release(self, market, *names):
        self.repo.set_market(market)
        self.repo.write('CHANGELOG.md', root_log(('2026-01-01', []), ('2026-02-01', list(names))))

    def test_plugin_patch_with_market_patch_passes(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.release('1.0.1', 'demo')
        self.assertEqual(self.problems(), [])

    def test_plugin_minor_with_market_patch_fails_naming_the_minimum(self):
        self.repo.plugin('demo', '1.1.0', LOG_2)
        self.release('1.0.1', 'demo')
        problems = self.problems()
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('minor', problems[0])
        self.assertIn('1.1.0', problems[0])

    def test_plugin_major_needs_market_major(self):
        self.repo.plugin('demo', '2.0.0', LOG_2)
        self.release('1.1.0', 'demo')
        self.assertIn('2.0.0', ' '.join(self.problems()))

    def test_new_plugin_needs_minor(self):
        self.repo.plugin('extra', '0.1.0', LOG_1)
        self.release('1.0.1', 'extra')
        self.assertIn('1.1.0', ' '.join(self.problems()))

    def test_new_plugin_with_minor_passes(self):
        self.repo.plugin('extra', '0.1.0', LOG_1)
        self.release('1.1.0', 'extra')
        self.assertEqual(self.problems(), [])

    def test_removed_plugin_needs_major(self):
        self.repo.remove('other')
        self.release('1.1.0', 'other')
        self.assertIn('2.0.0', ' '.join(self.problems()))

    def test_removed_plugin_with_major_passes(self):
        self.repo.remove('other')
        self.release('2.0.0', 'other')
        self.assertEqual(self.problems(), [])

    def test_plugin_bump_without_market_bump_fails(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.assertIn('1.0.1', ' '.join(self.problems()))

    def test_market_bump_without_changelog_section_fails(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.repo.set_market('1.0.1')
        self.assertIn('CHANGELOG.md', ' '.join(self.problems()))

    def test_section_must_name_every_changed_plugin(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.repo.plugin('other', '1.0.1', LOG_2)
        self.release('1.0.1', 'demo')
        problems = self.problems()
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('`other`', problems[0])

    def test_market_bump_alone_passes(self):
        self.repo.write('scripts/tool.py', 'print(1)\n')
        self.release('1.0.1')
        self.assertEqual(self.problems(), [])

    def test_lower_market_version_fails(self):
        self.release('0.9.0')
        self.assertIn('not above', ' '.join(self.problems()))

    def test_removing_the_market_version_fails(self):
        self.repo.set_market(None)
        self.assertIn('removed', ' '.join(self.problems()))

    def test_invalid_market_version_fails(self):
        self.release('1.0')
        self.assertIn('X.Y.Z', ' '.join(self.problems()))

    def test_non_string_version_is_a_problem_not_a_crash(self):
        self.release(1)
        self.assertIn('X.Y.Z', ' '.join(self.problems()))

    def test_name_must_be_in_a_new_entry_not_an_older_one_of_the_same_day(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.release('1.0.1', 'demo')
        self.repo.commit('2026-02-01')
        git(self.repo.root, 'switch', '-q', 'feature')
        git(self.repo.root, 'reset', '-q', '--hard', 'origin/main')
        self.repo.plugin('demo', '1.0.2', LOG_2.replace('### Fixed\n\n', '### Fixed\n\n- Again. — @me\n  **Action:** none\n', 1))
        self.repo.plugin('other', '1.0.1', LOG_2)
        self.repo.set_market('1.0.2')
        log = (self.repo.root / 'CHANGELOG.md').read_text()
        self.repo.write('CHANGELOG.md', log.replace('### Changed\n\n', '### Changed\n\n- Bump `other`. — @me\n  **Action:** none\n', 1))
        problems = self.problems()
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('`demo`', problems[0])
        self.assertNotIn('`other`', problems[0])

    def test_invalid_version_on_base_fails(self):
        self.repo.set_market('1.0')
        self.repo.commit('2026-01-01')
        git(self.repo.root, 'switch', '-q', 'feature')
        git(self.repo.root, 'reset', '-q', '--hard', 'origin/main')
        self.release('0.0.1')
        self.assertIn('base', ' '.join(self.problems()))


class MarketBootstrapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.commit('2026-01-01')
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.set_market('1.0.0')

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self):
        self.repo.commit('2026-02-01', push=False)
        return release.check(self.repo.root, 'origin/main')

    def test_bootstrap_with_changelog_passes(self):
        self.repo.write('CHANGELOG.md', root_log(('2026-02-01', [])))
        self.assertEqual(self.problems(), [])

    def test_bootstrap_without_changelog_fails(self):
        self.assertIn('CHANGELOG.md', ' '.join(self.problems()))

    def test_bootstrap_with_plugin_changes_needs_no_names(self):
        self.repo.plugin('demo', '1.1.0', LOG_2)
        self.repo.plugin('extra', '0.1.0', LOG_1)
        self.repo.write('CHANGELOG.md', root_log(('2026-02-01', [])))
        self.assertEqual(self.problems(), [])

    def test_top_level_version_is_the_marketplace_version(self):
        data = json.loads((self.repo.root / '.claude-plugin/marketplace.json').read_text())
        del data['metadata']
        data['version'] = '1.0.0'
        self.repo.write('.claude-plugin/marketplace.json', json.dumps(data))
        self.assertIn('CHANGELOG.md', ' '.join(self.problems()))
        self.assertEqual(release.market_at(self.repo.root, 'HEAD'), ('devops', '1.0.0'))


class PluginModeGuardTest(unittest.TestCase):
    """A root CHANGELOG.md alone must not switch a marketplace without a version to marketplace mode."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.write('CHANGELOG.md', root_log(('2026-01-01', [])))
        self.repo.commit('2026-01-01')

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_has_no_marketplace_lines(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.repo.commit('2026-02-01', push=False)
        self.assertEqual(release.check(self.repo.root, 'origin/main'), [])

    def test_tag_plans_plugin_tags_only(self):
        self.assertEqual(todo(release.plan_tags(self.repo.root, 'HEAD')), [('demo--v1.0.0', 'new')])


class MarketTagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.plugin('vulnerability-triage-brocards', '1.0.0', LOG_1)
        self.repo.set_market('1.0.0')
        self.repo.write('CHANGELOG.md', root_log(('2026-01-01', [])))
        self.first = self.repo.commit('2026-01-01')
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.repo.set_market('1.0.1')
        self.repo.write('CHANGELOG.md', root_log(('2026-01-01', []), ('2026-02-01', ['demo'])))
        self.second = self.repo.commit('2026-02-01')

    def tearDown(self):
        self.tmp.cleanup()

    def tag(self, name, commit, message='m'):
        git(self.repo.root, 'tag', '-a', '--cleanup=verbatim', '-m', message, name, commit)

    def test_plans_only_the_marketplace_tag(self):
        plans = release.plan_tags(self.repo.root, 'HEAD')
        self.assertEqual(todo(plans), [('v1.0.1', 'new')])
        self.assertTrue(plans[0].message.startswith('devops 1.0.1\n\n'))
        self.assertIn('## 2026-01-01', plans[0].notes)
        self.assertIn('`demo`', plans[0].notes)

    def test_notes_start_after_the_previous_marketplace_tag(self):
        first = release.plan_tags(self.repo.root, self.first)[0]
        self.tag('v1.0.0', self.first, first.message)
        plans = release.plan_tags(self.repo.root, 'HEAD')
        self.assertEqual(todo(plans), [('v1.0.1', 'new')])
        self.assertIn('## 2026-02-01', plans[0].notes)
        self.assertNotIn('## 2026-01-01', plans[0].notes)

    def test_plugin_tags_starting_with_v_are_not_previous_tags(self):
        self.tag('vulnerability-triage-brocards--v1.0.0', self.first)
        plans = release.plan_tags(self.repo.root, 'HEAD')
        self.assertEqual(todo(plans), [('v1.0.1', 'new')])
        self.assertIn('## 2026-01-01', plans[0].notes)

    def test_same_day_second_release_gets_only_the_new_entry(self):
        self.tag('v1.0.1', self.second, release.plan_tags(self.repo.root, 'HEAD')[0].message)
        self.repo.plugin('demo', '1.0.2', LOG_2)
        self.repo.set_market('1.0.2')
        log = (self.repo.root / 'CHANGELOG.md').read_text()
        self.repo.write('CHANGELOG.md', log.replace('### Changed\n\n', '### Changed\n\n- Later `demo`. — @me\n  **Action:** none\n', 1))
        self.repo.commit('2026-02-01')
        plans = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new']
        self.assertEqual([p.tag for p in plans], ['v1.0.2'])
        self.assertIn('Later `demo`.', plans[0].notes)
        self.assertNotIn('2026-02-01: `demo`.', plans[0].notes)
        self.assertNotIn('## 2026-01-01', plans[0].notes)

    def test_tag_on_origin_is_skipped(self):
        self.tag('v1.0.1', self.second)
        git(self.repo.root, 'push', '-q', 'origin', 'refs/tags/v1.0.1')
        self.assertEqual(todo(release.plan_tags(self.repo.root, 'HEAD')), [])

    def test_disagreeing_plugin_versions_are_refused(self):
        self.repo.plugin('demo', '1.0.2', LOG_2, manifest_version='1.0.3')
        self.repo.commit('2026-03-01')
        with self.assertRaises(release.ReleaseError):
            release.plan_tags(self.repo.root, 'HEAD')

    def test_dry_run_cli_prints_the_marketplace_tag(self):
        done = cli(self.repo.root, 'tag', '--dry-run')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('--- v1.0.1 at', done.stdout)
        self.assertNotIn('--v', done.stdout.replace('--- v1.0.1', ''))


class SinglePluginMarketTest(unittest.TestCase):
    """A one-plugin marketplace with a version: the plugin CHANGELOG serves the marketplace."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.plugin('demo', '1.0.0', LOG_1)
        self.repo.set_market('1.0.0')
        self.first = self.repo.commit('2026-01-01')

    def tearDown(self):
        self.tmp.cleanup()

    def bump(self):
        self.repo.plugin('demo', '1.0.1', LOG_2)
        self.repo.set_market('1.0.1')

    def test_check_uses_the_plugin_changelog_and_needs_no_name(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.bump()
        self.repo.commit('2026-02-01', push=False)
        self.assertEqual(release.check(self.repo.root, 'origin/main'), [])

    def test_check_still_needs_a_changelog_section(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.write('demo/skills/s/SKILL.md', 'changed\n')
        self.repo.plugin('demo', '1.0.1')
        self.repo.set_market('1.0.1')
        self.repo.commit('2026-02-01', push=False)
        self.assertIn('marketplace: version changed', ' '.join(release.check(self.repo.root, 'origin/main')))

    def test_two_plugins_without_root_changelog_fail(self):
        git(self.repo.root, 'switch', '-q', '-c', 'feature')
        self.repo.plugin('other', '0.1.0', LOG_2)
        self.repo.set_market('1.1.0')
        self.repo.commit('2026-02-01', push=False)
        self.assertIn('CHANGELOG.md has no new', ' '.join(release.check(self.repo.root, 'origin/main')))

    def test_tag_plans_v_version_with_plugin_changelog_notes(self):
        self.bump()
        self.repo.commit('2026-02-01')
        git(self.repo.root, 'tag', '-a', '--cleanup=verbatim', '-m',
            release.plan_tags(self.repo.root, self.first)[0].message, 'v1.0.0', self.first)
        plans = [p for p in release.plan_tags(self.repo.root, 'HEAD') if p.state == 'new']
        self.assertEqual([p.tag for p in plans], ['v1.0.1'])
        self.assertIn('## 2026-02-01', plans[0].notes)
        self.assertNotIn('## 2026-01-01', plans[0].notes)


if __name__ == '__main__':
    unittest.main()
