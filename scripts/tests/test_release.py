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
        self.write('.claude-plugin/marketplace.json', json.dumps({'plugins': [
            {'name': n, 'source': f'./{n}', 'version': v} for n, v in self.plugins.items()]}))

    def commit(self, date, push=True):
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-q', '-m', f'change {date}', date=date)
        if push:
            git(self.root, 'push', '-q', 'origin', 'HEAD:main')
        return git(self.root, 'rev-parse', 'HEAD')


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


class NotesTest(unittest.TestCase):
    def test_first_tag_takes_every_section_up_to_the_commit(self):
        notes = release.select_notes(LOG_2, after=None, until='2026-01-31')
        self.assertIn('## 2026-01-01', notes)
        self.assertNotIn('2026-02-01', notes)

    def test_later_tag_takes_only_sections_after_the_previous_tag(self):
        notes = release.select_notes(LOG_2, after='2026-01-01', until='2026-02-01')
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

    def test_lists_only_untagged_versions_with_their_notes(self):
        git(self.repo.root, 'tag', 'demo--v1.0.0', self.first)
        plans = release.plan_tags(self.repo.root, 'HEAD')
        self.assertEqual([p.tag for p in plans], ['demo--v1.0.1'])
        self.assertIn('## 2026-02-01', plans[0].notes)
        self.assertNotIn('## 2026-01-01', plans[0].notes)
        self.assertTrue(plans[0].message.startswith('demo 1.0.1\n\n'))

    def test_backfill_at_an_older_commit(self):
        plans = release.plan_tags(self.repo.root, self.first)
        self.assertEqual([p.tag for p in plans], ['demo--v1.0.0'])
        self.assertNotIn('2026-02-01', plans[0].notes)

    def test_already_tagged_on_origin_is_skipped(self):
        git(self.repo.root, 'tag', 'demo--v1.0.1', self.second)
        git(self.repo.root, 'push', '-q', 'origin', 'refs/tags/demo--v1.0.1')
        git(self.repo.root, 'tag', '-d', 'demo--v1.0.1')
        self.assertEqual(release.plan_tags(self.repo.root, 'HEAD'), [])

    def test_stale_pyproject_does_not_block_tagging(self):
        self.repo.write('pyproject.toml', '[project]\nname = "demo"\nversion = "0.0.1"\n')
        self.repo.plugin('demo', '1.0.2', LOG_2.replace('2026-02-01', '2026-03-01'))
        self.repo.commit('2026-03-01')
        git(self.repo.root, 'tag', 'demo--v1.0.1', self.second)
        self.assertEqual([p.tag for p in release.plan_tags(self.repo.root, 'HEAD')], ['demo--v1.0.2'])

    def test_unmerged_ref_is_refused(self):
        self.repo.write('demo/skills/s/SKILL.md', 'local only\n')
        self.repo.commit('2026-03-01', push=False)
        with self.assertRaises(release.ReleaseError):
            release.plan_tags(self.repo.root, 'HEAD')

    def test_version_without_changelog_section_is_refused(self):
        self.repo.plugin('demo', '1.0.2')
        self.repo.commit('2026-03-01')
        git(self.repo.root, 'tag', 'demo--v1.0.1', self.second)
        with self.assertRaises(release.ReleaseError):
            release.plan_tags(self.repo.root, 'HEAD')


if __name__ == '__main__':
    unittest.main()
