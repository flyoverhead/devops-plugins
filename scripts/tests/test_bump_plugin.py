import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bump_plugin import bump  # noqa: E402


class BumpTest(unittest.TestCase):
    def test_bump_updates_both_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / '.claude-plugin').mkdir()
            (root / 'demo/.claude-plugin').mkdir(parents=True)
            (root / '.claude-plugin/marketplace.json').write_text(json.dumps(
                {'plugins': [{'name': 'demo', 'version': '1.0.0', 'description': 'a — b'}]}, indent=2) + '\n')
            (root / 'demo/.claude-plugin/plugin.json').write_text(json.dumps({'name': 'demo', 'version': '1.0.0'}))
            bump(root, 'demo', '2.0.0')
            self.assertEqual(json.loads((root / 'demo/.claude-plugin/plugin.json').read_text())['version'], '2.0.0')
            market = (root / '.claude-plugin/marketplace.json').read_text()
            self.assertEqual(json.loads(market)['plugins'][0]['version'], '2.0.0')
            self.assertIn('\\u2014', market)

    def test_bump_syncs_matching_pyproject_only(self):
        for project, expected in (('demo', '2.0.0'), ('other', '1.0.0')):
            with tempfile.TemporaryDirectory() as d:
                root = Path(d)
                (root / '.claude-plugin').mkdir()
                (root / 'demo/.claude-plugin').mkdir(parents=True)
                (root / '.claude-plugin/marketplace.json').write_text(
                    '{"plugins": [{"name": "demo", "version": "1.0.0"}]}')
                (root / 'demo/.claude-plugin/plugin.json').write_text('{"name": "demo", "version": "1.0.0"}')
                (root / 'pyproject.toml').write_text(
                    f'[project]\nname = "{project}"\nversion = "1.0.0"\n\n[tool.x]\nversion = "9.9.9"\n')
                bump(root, 'demo', '2.0.0')
                text = (root / 'pyproject.toml').read_text()
                self.assertIn(f'name = "{project}"\nversion = "{expected}"\n', text, project)
                self.assertIn('[tool.x]\nversion = "9.9.9"\n', text)

    def market_with(self, root, plugins, version):
        (root / '.claude-plugin').mkdir()
        data = {'plugins': [{'name': n, 'source': f'./{n}', 'version': '1.0.0'} for n in plugins]}
        if version:
            data['metadata'] = {'version': version}
        (root / '.claude-plugin/marketplace.json').write_text(json.dumps(data))
        for n in plugins:
            (root / n / '.claude-plugin').mkdir(parents=True)
            (root / n / '.claude-plugin/plugin.json').write_text(json.dumps({'name': n, 'version': '1.0.0'}))

    def market_version(self, root):
        return json.loads((root / '.claude-plugin/marketplace.json').read_text()).get('metadata', {}).get('version')

    def test_single_plugin_marketplace_version_follows_the_plugin(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.market_with(root, ['demo'], '1.0.0')
            bump(root, 'demo', '1.1.0')
            self.assertEqual(self.market_version(root), '1.1.0')

    def test_multi_plugin_marketplace_version_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.market_with(root, ['demo', 'other'], '1.0.0')
            bump(root, 'demo', '1.1.0')
            self.assertEqual(self.market_version(root), '1.0.0')

    def test_external_plugins_do_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.market_with(root, ['demo'], '1.0.0')
            path = root / '.claude-plugin/marketplace.json'
            data = json.loads(path.read_text())
            data['plugins'].append({'name': 'ext', 'source': {'source': 'github', 'repo': 'o/r'}, 'version': '2.0.0'})
            path.write_text(json.dumps(data))
            bump(root, 'demo', '1.1.0')
            self.assertEqual(self.market_version(root), '1.1.0')

    def test_marketplace_version_is_not_added(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.market_with(root, ['demo'], None)
            bump(root, 'demo', '1.1.0')
            self.assertIsNone(self.market_version(root))

    def make(self, root, pyproject=None):
        (root / '.claude-plugin').mkdir()
        (root / 'demo/.claude-plugin').mkdir(parents=True)
        (root / '.claude-plugin/marketplace.json').write_text('{"plugins": [{"name": "demo", "version": "1.0.0"}]}')
        (root / 'demo/.claude-plugin/plugin.json').write_text('{"name": "demo", "version": "1.0.0"}')
        if pyproject is not None:
            (root / 'pyproject.toml').write_text(pyproject)

    def test_bump_pyproject_header_with_comment(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.make(root, '[project]  # metadata\nname = "demo"\nversion = "1.0.0"\n')
            bump(root, 'demo', '1.1.0')
            self.assertIn('version = "1.1.0"', (root / 'pyproject.toml').read_text())

    def test_bump_pyproject_without_replaceable_version_exits(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.make(root, '[project]\nname = "demo"\ndynamic = ["version"]\n')
            with self.assertRaises(SystemExit):
                bump(root, 'demo', '1.1.0')

    def test_bump_without_pyproject_needs_no_tomllib(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.make(root)
            code = ('import sys; sys.modules["tomllib"] = None; sys.path.insert(0, sys.argv[1]); '
                    'from bump_plugin import bump; from pathlib import Path; bump(Path(sys.argv[2]), "demo", "1.2.0")')
            scripts = Path(__file__).resolve().parent.parent
            done = subprocess.run([sys.executable, '-c', code, str(scripts), str(root)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_bump_unknown_plugin(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / '.claude-plugin').mkdir()
            (root / '.claude-plugin/marketplace.json').write_text('{"plugins": []}\n')
            with self.assertRaises(SystemExit):
                bump(root, 'nope', '1.0.0')

    def test_bump_preserves_key_order(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / '.claude-plugin').mkdir()
            (root / 'demo/.claude-plugin').mkdir(parents=True)
            market = {'name': 'm', 'plugins': [{'name': 'demo', 'source': './demo', 'version': '1.0.0', 'description': 'x'}]}
            manifest = {'name': 'demo', 'version': '1.0.0', 'description': 'x', 'author': {'name': 'a'}}
            (root / '.claude-plugin/marketplace.json').write_text(json.dumps(market))
            (root / 'demo/.claude-plugin/plugin.json').write_text(json.dumps(manifest))
            bump(root, 'demo', '1.1.0')
            written = json.loads((root / 'demo/.claude-plugin/plugin.json').read_text())
            self.assertEqual(list(written), ['name', 'version', 'description', 'author'])
            written = json.loads((root / '.claude-plugin/marketplace.json').read_text())
            self.assertEqual(list(written), ['name', 'plugins'])
            self.assertEqual(list(written['plugins'][0]), ['name', 'source', 'version', 'description'])

    def test_invalid_version_exits_before_writing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / '.claude-plugin').mkdir()
            (root / 'demo/.claude-plugin').mkdir(parents=True)
            market = '{"plugins": [{"name": "demo", "version": "1.0.0"}]}'
            (root / '.claude-plugin/marketplace.json').write_text(market)
            (root / 'demo/.claude-plugin/plugin.json').write_text('{"name": "demo", "version": "1.0.0"}')
            for bad in ('1.0', 'v1.0.0', '1.0.0-rc1', '01.0.0', '', 'latest'):
                with self.assertRaises(SystemExit, msg=bad):
                    bump(root, 'demo', bad)
            self.assertEqual((root / '.claude-plugin/marketplace.json').read_text(), market)

    def test_cli_invalid_version_returns_1(self):
        script = Path(__file__).resolve().parent.parent / 'bump_plugin.py'
        result = subprocess.run([sys.executable, str(script), 'ansible', '1.0'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('invalid version', result.stderr)


if __name__ == '__main__':
    unittest.main()
