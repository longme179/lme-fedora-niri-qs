"""Unit tests for the CI helpers' pure logic.

The repository's own tests/ working set is intentionally not shipped
(gitignored, local-only), so these tests are self-contained: they exercise
exactly the functions the checks rely on, with no repository fixture needed.
"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import ci_lib  # noqa: E402


REQ = """# comment
[required-shell]
git
quickshell

[required-desktop-integration]
niri
"""


class TestParseRequirements(unittest.TestCase):
    def test_sections_comments_and_packages(self):
        r = ci_lib.parse_requirements(REQ)
        self.assertEqual(r['required-shell'], ['git', 'quickshell'])
        self.assertEqual(r['required-desktop-integration'], ['niri'])

    def test_stray_line_raises(self):
        with self.assertRaises(ValueError):
            ci_lib.parse_requirements('[a]\n??bad\n')

    def test_package_before_section_raises(self):
        with self.assertRaises(ValueError):
            ci_lib.parse_requirements('niri\n')


class TestSecrets(unittest.TestCase):
    # Fixture strings are assembled by concatenation on purpose: this file is
    # part of the repository the hygiene scanner walks, so it must not itself
    # contain literal secret-shaped strings. The scanner has no allowlist
    # mechanism - nothing can silence it - and the tests still exercise every
    # signature against assembled real matches.
    PAT = 'github_pat_' + 'A' * 36
    CLA = 'ghp_' + 'B' * 36
    KEY = '-----BEGIN RSA ' + 'PRIVATE KEY-----'
    AWS = 'AKIA' + 'IOSFODNN7EXAMPLE'
    SLACK = 'xoxb-' + '123-abc123456'
    URL = 'https://user:' + 'secretpw@' + 'example.com/repo'
    OTUN = 'abc.def.' + 'opentunnel.xyz'
    CFUN = 'ghi.jkl.' + 'trycloudflare.com'

    def test_every_signature_fires(self):
        text = '\n'.join([
            f'pat = {self.PAT}', f'tok = {self.CLA}', self.KEY, f'key = {self.AWS}',
            f'slack = {self.SLACK}', f'url = {self.URL}', f'host = {self.OTUN}', f'host = {self.CFUN}',
        ])
        names = {n for n, _ in ci_lib.scan_secrets(text)}
        self.assertEqual(names, {n for n, _ in ci_lib.SECRET_PATTERNS})

    def test_clean_text_has_no_hits(self):
        self.assertEqual(ci_lib.scan_secrets('just normal code = 1'), [])

    def test_hits_report_line_numbers_not_content(self):
        hits = ci_lib.scan_secrets(f'line one\nurl = {self.URL}')
        self.assertEqual(hits, [('cred-embedded-url', 2)])


class TestBashArray(unittest.TestCase):
    def test_multiline_array(self):
        inst = 'packages=(git niri quickshell\n python3 qt6-qtbase)\n'
        self.assertEqual(ci_lib.extract_bash_array(inst, 'packages'),
                         ['git', 'niri', 'quickshell', 'python3', 'qt6-qtbase'])

    def test_comments_stripped(self):
        inst = 'packages=(git # the vcs\n niri)\n'
        self.assertEqual(ci_lib.extract_bash_array(inst, 'packages'), ['git', 'niri'])

    def test_absent_variable(self):
        self.assertEqual(ci_lib.extract_bash_array('other=()', 'packages'), [])


class TestScriptMentions(unittest.TestCase):
    def test_collects_scripts_paths(self):
        text = 'Run scripts/check.sh and see scripts/deploy.py, then scripts/run-gates.sh.'
        self.assertEqual(ci_lib.script_mentions(text),
                         {'scripts/check.sh', 'scripts/deploy.py', 'scripts/run-gates.sh'})


class TestStateBudget(unittest.TestCase):
    def test_within_budget_passes(self):
        self.assertEqual(ci_lib.check_state_budget('line 1\nline 2\n'), [])

    def test_exceeds_lines_bytes_and_line_chars(self):
        long_line = 'x' * 401
        text = '\n'.join([long_line] + ['ok'] * 150)
        errors = ci_lib.check_state_budget(text, max_lines=150, max_bytes=100, max_line_chars=400)
        self.assertEqual(len(errors), 3)


class TestMarkdownRelativeLinks(unittest.TestCase):
    def test_filters_external_anchors_angles_and_fences(self):
        doc = (
            'See [Arch](docs/ARCHITECTURE.md#cycles) and [CI](CI.md).\n'
            'Ignore [web](https://example.com), [mail](mailto:a@b.c), '
            '[sec](#top), [raw](<docs/ignored.md>).\n'
            '```\n[fenced](docs/nope.md)\n```\n'
            'After [End](README.md).\n'
        )
        self.assertEqual(
            ci_lib.markdown_relative_links(doc),
            {'docs/ARCHITECTURE.md', 'CI.md', 'README.md'},
        )


class TestCodeTagPathRefs(unittest.TestCase):
    def test_extracts_concrete_paths_and_ignores_globs_and_dirs(self):
        src = (
            '# REL: scripts/check.sh, config/architecture.json::legacyEdges, qml/bar/Bar.qml:42.\n'
            '// INVARIANT: docs/CI.md and assets/icon.svg\n'
            '// GOTCHA: ignore qml/*.qml, docs/<name>.md, scripts/{a}.py, qml/services/\n'
            '# normal comment mentioning scripts/not_a_tag.py\n'
        )
        self.assertEqual(
            ci_lib.code_tag_path_refs(src),
            {'scripts/check.sh', 'config/architecture.json', 'qml/bar/Bar.qml', 'docs/CI.md', 'assets/icon.svg'},
        )


class TestScanTestTampering(unittest.TestCase):
    # Assemble marker strings via concatenation so this file never self-triggers.
    SKIP_UNITTEST = '@' + 'unittest.' + 'skip("wip")'
    SKIP_PYTEST = '@' + 'pytest.mark.' + 'skip(reason="x")'
    SKIP_TEST = 'raise unittest.' + 'SkipTest("x")'
    DOT_SKIP = 'describe.' + 'skip("suite", () => {})'
    DOT_ONLY = 'it.' + 'only("case", () => {})'
    TAUT_TRUE = 'self.assert' + 'True(True)'
    TAUT_EQ = 'self.assert' + 'Equal(1, 1)'

    def test_clean_repo_passes(self):
        repo_root = pathlib.Path(__file__).resolve().parents[2]
        self.assertEqual(ci_lib.scan_test_tampering(repo_root), [])

    def test_catches_tampering_markers_in_unit_and_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            unit_dir = root / 'ci' / 'unit'
            unit_dir.mkdir(parents=True)
            (unit_dir / 'test_sample.py').write_text(
                '\n'.join([
                    self.SKIP_UNITTEST,
                    self.SKIP_PYTEST,
                    self.SKIP_TEST,
                    self.DOT_SKIP,
                    self.DOT_ONLY,
                    self.TAUT_TRUE,
                    self.TAUT_EQ,
                ]),
                encoding='utf-8',
            )
            (root / 'ci' / 'check_mutations.py').write_text(self.TAUT_TRUE + '\n', encoding='utf-8')
            hits = ci_lib.scan_test_tampering(root)
            files = {rel for rel, _, _ in hits}
            self.assertEqual(files, {'ci/unit/test_sample.py', 'ci/check_mutations.py'})
            names = {name for _, name, _ in hits}
            self.assertEqual(names, {name for name, _ in ci_lib.TEST_TAMPERING_PATTERNS})


if __name__ == '__main__':
    unittest.main()
