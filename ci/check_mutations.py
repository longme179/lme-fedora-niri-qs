"""Stdlib-only mutation gate: proves unit tests kill realistic bugs in temp copies.

Never mutates the working tree. Copies target files into a TemporaryDirectory,
applies 6 realistic mutants across ci/ci_lib.py and pure-JS QML modules, runs
the corresponding unit test suite, and requires a 100% kill rate.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

MUTANTS = [
    {
        "name": "ci_lib.scan_secrets_noop",
        "file": "ci/ci_lib.py",
        "old": "    for i, line in enumerate(text.splitlines(), 1):",
        "new": "    if True:\n        return []\n    for i, line in enumerate(text.splitlines(), 1):",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "ci_lib.check_state_budget_skip_lines",
        "file": "ci/ci_lib.py",
        "old": "    if len(lines) > max_lines:\n        errors.append(f\"line count {len(lines)} exceeds budget {max_lines}\")",
        "new": "    if False and len(lines) > max_lines:\n        errors.append(f\"line count {len(lines)} exceeds budget {max_lines}\")",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "ci_lib.scan_test_tampering_noop",
        "file": "ci/ci_lib.py",
        "old": "    hits = []\n    for path in targets:",
        "new": "    hits = []\n    return hits\n    for path in targets:",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "LauncherSearch.js_break_prefix_score",
        "file": "qml/services/LauncherSearch.js",
        "old": "    if (name.startsWith(term)) return 85;",
        "new": "    if (name.startsWith(term)) return 50;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "KeybindsKdl.js_ignore_disabled_nodes",
        "file": "qml/services/KeybindsKdl.js",
        "old": "            const disabled = kind === \"disabled\";",
        "new": "            const disabled = false;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "ActionPending.js_drop_local_unacknowledged",
        "file": "qml/services/ActionPending.js",
        "old": "        if (state.local[action] > metadata.acknowledged) {",
        "new": "        if (false && state.local[action] > metadata.acknowledged) {",
        "test": "ci/unit/test_qml_js_logic.py",
    },
]

COPY_PATHS = [
    "ci/ci_lib.py",
    "ci/unit",
    "qml/services/ActionPending.js",
    "qml/services/DemoSnapshot.js",
    "qml/services/Digest.js",
    "qml/services/KeybindsKdl.js",
    "qml/services/LauncherSearch.js",
    "qml/components/ControlGridLogic.js",
]


def _copy_sandbox(dst_root):
    for rel in COPY_PATHS:
        src = REPO_ROOT / rel
        dst = dst_root / rel
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def main():
    killed = 0
    for mutant in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _copy_sandbox(root)
            target = root / mutant["file"]
            text = target.read_text(encoding="utf-8")
            if mutant["old"] not in text:
                print(f"ERROR: mutant anchor not found for {mutant['name']} in {mutant['file']}")
                return 2
            target.write_text(text.replace(mutant["old"], mutant["new"], 1), encoding="utf-8")

            env = os.environ.copy()
            env["PYTHONPATH"] = str(root / "ci")
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", mutant["test"]],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                killed += 1
                print(f"KILLED: {mutant['name']}")
            else:
                print(f"SURVIVED: {mutant['name']}")

    total = len(MUTANTS)
    print(f"Mutation score: {killed}/{total} killed")
    return 0 if killed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
