"""Unit tests for scripts/check_architecture.py and scripts/perf/probe_patch.py."""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


class TestArchitectureCheck(unittest.TestCase):
    SCRIPT = REPO_ROOT / "scripts" / "check_architecture.py"

    def test_clean_repo_passes(self):
        proc = subprocess.run(
            [sys.executable, str(self.SCRIPT)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("checks passed", proc.stdout)

    def test_detects_cycle_and_forbidden_layer_import_in_temp_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in ("config", "qml", "scripts"):
                shutil.copytree(REPO_ROOT / rel, root / rel)

            # 1. Inject a cycle between two shared JS modules.
            sys_merge = root / "qml" / "services" / "SystemMerge.js"
            night_light = root / "qml" / "services" / "NightLightModel.js"
            sys_merge.write_text(
                '.import "NightLightModel.js" as NL\n' + sys_merge.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            night_light.write_text(
                '.import "SystemMerge.js" as SM\n' + night_light.read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            # 2. Inject a forbidden cross-feature import (activity -> launcher).
            activity_btn = root / "qml" / "bar" / "ActivityButton.qml"
            activity_btn.write_text(
                activity_btn.read_text(encoding="utf-8")
                + '\nimport "../panels/Launcher.qml" as ForbiddenLauncher\n',
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(root / "scripts" / "check_architecture.py")],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("New cycle edge:", proc.stderr)
            self.assertIn("Forbidden dependency:", proc.stderr)


class TestProbePatch(unittest.TestCase):
    SCRIPT = REPO_ROOT / "scripts" / "perf" / "probe_patch.py"

    def test_apply_check_and_corrupted_anchor_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            shutil.copytree(REPO_ROOT / "qml", root / "qml")
            shutil.copytree(REPO_ROOT / "scripts" / "perf", root / "scripts" / "perf")
            shutil.copy2(REPO_ROOT / "shell.qml", root / "shell.qml")
            probe_script = root / "scripts" / "perf" / "probe_patch.py"

            apply_proc = subprocess.run(
                [sys.executable, str(probe_script), "--src", str(root)],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(apply_proc.returncode, 0, apply_proc.stderr)
            self.assertIn("52 edits applied", apply_proc.stdout)

            check_proc = subprocess.run(
                [sys.executable, str(probe_script), "--src", str(root), "--check"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(check_proc.returncode, 0, check_proc.stderr)
            self.assertIn("edits verified", check_proc.stdout)

            # Corrupt an already-applied probe anchor and verify --check fails loudly.
            qmldir = root / "qml" / "services" / "qmldir"
            qmldir.write_text(
                qmldir.read_text(encoding="utf-8").replace("singleton Probe 1.0 Probe.qml\n", ""),
                encoding="utf-8",
            )
            corrupt_proc = subprocess.run(
                [sys.executable, str(probe_script), "--src", str(root), "--check"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(corrupt_proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
