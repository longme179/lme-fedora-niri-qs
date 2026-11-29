"""Unit tests for the CI helpers' pure logic.

The repository's own tests/ working set is intentionally not shipped
(gitignored, local-only), so these tests are self-contained: they exercise
exactly the functions the checks rely on, with no repository fixture needed.
"""
import pathlib
import sys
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


if __name__ == '__main__':
    unittest.main()
