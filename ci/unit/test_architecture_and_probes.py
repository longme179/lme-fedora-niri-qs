"""Unit tests for scripts/check_architecture.py."""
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

    def test_feature_folder_auto_ownership_and_cross_feature_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel in ("config", "qml", "scripts"):
                shutil.copytree(REPO_ROOT / rel, root / rel)

            feat_dir = root / "qml" / "features" / "demo_auto"
            feat_dir.mkdir(parents=True)
            (feat_dir / "DemoCard.qml").write_text(
                'import QtQuick\nimport "../../components"\nItem {}\n',
                encoding="utf-8",
            )
            ok_proc = subprocess.run(
                [sys.executable, str(root / "scripts" / "check_architecture.py")],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)

            (feat_dir / "DemoCard.qml").write_text(
                'import QtQuick\nimport "../../panels/Launcher.qml" as Bad\nItem {}\n',
                encoding="utf-8",
            )
            bad_proc = subprocess.run(
                [sys.executable, str(root / "scripts" / "check_architecture.py")],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_proc.returncode, 0)
            self.assertIn("Forbidden dependency:", bad_proc.stderr)


if __name__ == "__main__":
    unittest.main()
