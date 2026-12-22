"""Unit tests for ci/check_pr_integrity.py using temporary git repositories."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import check_pr_integrity  # noqa: E402


def _git(repo: pathlib.Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _init_base_repo(repo: pathlib.Path) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "ci@example.com")
    _git(repo, "config", "user.name", "CI Test")

    (repo / "ci" / "unit").mkdir(parents=True)
    (repo / "config").mkdir(parents=True)

    (repo / "ci" / "unit" / "test_alpha.py").write_text(
        "import unittest\n"
        "class TestAlpha(unittest.TestCase):\n"
        "    def test_one(self):\n"
        "        self.assertEqual(len([1]), 1)\n"
        "    def test_two(self):\n"
        "        self.assertIn(1, [1, 2])\n",
        encoding="utf-8",
    )
    (repo / "config" / "architecture.json").write_text(
        json.dumps({"cycleEdges": [], "legacyEdges": [["a.qml", "b.qml", "legacy"]]}),
        encoding="utf-8",
    )
    (repo / "ci" / "check_mutations.py").write_text(
        "MUTANTS = [{'name': 'm1'}, {'name': 'm2'}]\n"
        "def main():\n"
        "    killed = 2\n"
        "    total = len(MUTANTS)\n"
        "    return 0 if killed == total else 1\n",
        encoding="utf-8",
    )
    (repo / ".qmllint.ini").write_text(
        "[Warnings]\nMissingProperty=disable\nUnqualifiedAccess=info\n",
        encoding="utf-8",
    )
    (repo / "ci" / "qml_lint_baseline.json").write_text(
        json.dumps({"version": "6.11.2", "findings": {"info|a.qml|Unused import": 2}}),
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    _git(repo, "checkout", "-b", "pr")


class TestPrIntegrity(unittest.TestCase):
    def test_valid_changes_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n"
                "    def test_two(self):\n"
                "        self.assertIn(1, [1, 2])\n"
                "    def test_three(self):\n"
                "        self.assertGreater(3, 1)\n",
                encoding="utf-8",
            )
            (repo / "config" / "architecture.json").write_text(
                json.dumps({"cycleEdges": [], "legacyEdges": []}),
                encoding="utf-8",
            )
            (repo / "ci" / "qml_lint_baseline.json").write_text(
                json.dumps({"version": "6.11.2", "findings": {"info|a.qml|Unused import": 1}}),
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "good pr")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 0, msgs)

    def test_rejects_deleted_test_and_assertion_drop(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "drop test")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            joined = "\n".join(msgs)
            self.assertIn("test-deleted-or-renamed", joined)
            self.assertIn("assertion-count-decreased", joined)

    def test_rejects_architecture_cycle_regression(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "config" / "architecture.json").write_text(
                json.dumps({"cycleEdges": [["x.qml", "y.qml"]], "legacyEdges": [["a.qml", "b.qml", "legacy"]]}),
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add cycle")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            self.assertIn("cycleEdges-increased", "\n".join(msgs))

    def test_rejects_new_qmllint_disable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / ".qmllint.ini").write_text(
                "[Warnings]\nMissingProperty=disable\nUnqualifiedAccess=disable\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "disable warning")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            self.assertIn("new-disable-entries", "\n".join(msgs))

    def test_rejects_baseline_inflation(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "qml_lint_baseline.json").write_text(
                json.dumps({"version": "6.11.2", "findings": {"info|a.qml|Unused import": 3}}),
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "inflate baseline")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            self.assertIn("finding-inflated", "\n".join(msgs))

    def test_rejects_mutation_removal_and_gate_weakening(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "check_mutations.py").write_text(
                "MUTANTS = [{'name': 'm1'}]\n"
                "def main():\n"
                "    killed = 1\n"
                "    total = len(MUTANTS)\n"
                "    return 0 if killed >= 0 else 1\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "weaken mutations")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            joined = "\n".join(msgs)
            self.assertIn("mutants-decreased", joined)
            self.assertIn("killed-eq-total-removed", joined)

    def test_unusable_ref_returns_3(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            code, _ = check_pr_integrity.check_integrity(repo, "nonexistent-ref", "HEAD")
            self.assertEqual(code, 3)

    def test_allows_deleting_pure_source_grep_test_while_protecting_behavioral_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "unit" / "test_grep.py").write_text(
                "import pathlib, unittest\n"
                "REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]\n"
                "def _read(rel): return (REPO_ROOT / rel).read_text(encoding='utf-8')\n"
                "class TestGrep(unittest.TestCase):\n"
                "    def test_qml_grep_only(self):\n"
                "        src = _read('qml/Foo.qml')\n"
                "        self.assertIn('bar', src)\n",
                encoding="utf-8",
            )
            _git(repo, "checkout", "main")
            _git(repo, "add", "ci/unit/test_grep.py")
            _git(repo, "commit", "-m", "add grep test on main")
            _git(repo, "checkout", "-B", "pr")
            (repo / "ci" / "unit" / "test_grep.py").unlink()
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "remove pure source-grep test")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 0, msgs)

    def test_allows_deleting_tests_for_deleted_module_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            _git(repo, "checkout", "main")
            (repo / "scripts" / "retired").mkdir(parents=True)
            (repo / "scripts" / "retired" / "old_mod.py").write_text("def calc(): return 42\n", encoding="utf-8")
            (repo / "ci" / "unit" / "test_old_mod.py").write_text(
                "import sys, pathlib, unittest\n"
                "sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / 'scripts/retired'))\n"
                "import old_mod\n"
                "class TestOld(unittest.TestCase):\n"
                "    def test_calc(self):\n"
                "        self.assertEqual(old_mod.calc(), 42)\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add old_mod and test")
            _git(repo, "checkout", "-B", "pr")
            # Deleting the test while scripts/retired/old_mod.py still exists must FAIL.
            (repo / "ci" / "unit" / "test_old_mod.py").unlink()
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "delete test only")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 1)
            self.assertIn("test-file-deleted", "\n".join(msgs))
            # Deleting the retired module alongside its test must PASS.
            (repo / "scripts" / "retired" / "old_mod.py").unlink()
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "retire old_mod too")
            code2, msgs2 = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code2, 0, msgs2)

            # Removing a method referencing a deleted filename via Path segments must also PASS.
            _git(repo, "checkout", "main")
            (repo / "scripts" / "retired" / "seg_tool.py").write_text("print('ok')\n", encoding="utf-8")
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                (repo / "ci" / "unit" / "test_alpha.py").read_text(encoding="utf-8")
                + "    def test_seg(self):\n"
                + "        p = pathlib.Path('scripts') / 'retired' / 'seg_tool.py'\n"
                + "        self.assertTrue(p.name.endswith('.py'))\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add seg_tool test")
            _git(repo, "checkout", "-B", "pr2")
            (repo / "scripts" / "retired" / "seg_tool.py").unlink()
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n"
                "    def test_two(self):\n"
                "        self.assertIn(1, [1, 2])\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "retire seg_tool and its test method")
            code3, msgs3 = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code3, 0, msgs3)

    def test_allows_migrating_behavioral_test_across_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n",
                encoding="utf-8",
            )
            (repo / "ci" / "unit" / "test_beta.py").write_text(
                "import unittest\n"
                "class TestBeta(unittest.TestCase):\n"
                "    def test_two(self):\n"
                "        self.assertIn(1, [1, 2])\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "migrate test_two to test_beta")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 0, msgs)

    def test_regex_match_start_end_stays_source_grep_while_service_start_stays_behavioral(self):
        src = (
            "import re, unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_regex_grep(self):\n"
            "        txt = _read('qml/Foo.qml')\n"
            "        m = re.search(r'Bar', txt)\n"
            "        for it in re.finditer(r'Baz', txt):\n"
            "            _ = txt[it.start():it.end()]\n"
            "        self.assertIsNotNone(m)\n"
            "        self.assertGreaterEqual(m.start(), 0)\n"
            "    def test_real_start_method(self):\n"
            "        txt = _read('scripts/foo.py')\n"
            "        recorder.start(txt)\n"
            "        self.assertTrue(True)\n"
        )
        info = check_pr_integrity.collect_test_info(src, "test_regex.py")
        self.assertTrue(info["T.test_regex_grep"]["source_grep"])
        self.assertFalse(info["T.test_real_start_method"]["source_grep"])

    def test_allows_deleting_class_whose_mod_attribute_points_to_deleted_js(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_base_repo(repo)
            (repo / "qml").mkdir()
            (repo / "qml" / "Retired.js").write_text("function f() { return 1; }\n", encoding="utf-8")
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n"
                "    def test_two(self):\n"
                "        self.assertIn(1, [1, 2])\n"
                "class TestRetiredJs(unittest.TestCase):\n"
                "    MOD = 'qml/Retired.js'\n"
                "    def test_retired(self):\n"
                "        self.assertEqual(_run_node(self.MOD, 'f()'), 1)\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add retired js and test class")
            _git(repo, "branch", "-f", "main", "HEAD")

            (repo / "qml" / "Retired.js").unlink()
            (repo / "ci" / "unit" / "test_alpha.py").write_text(
                "import unittest\n"
                "class TestAlpha(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(len([1]), 1)\n"
                "    def test_two(self):\n"
                "        self.assertIn(1, [1, 2])\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "retire Retired.js and TestRetiredJs")
            code, msgs = check_pr_integrity.check_integrity(repo, "main", "HEAD")
            self.assertEqual(code, 0, msgs)


if __name__ == "__main__":
    unittest.main()
