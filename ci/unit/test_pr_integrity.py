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


if __name__ == "__main__":
    unittest.main()
