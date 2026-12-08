#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anti-tampering PR integrity gate.

Compares a PR's head against its base git ref and rejects:
  1. Deleted/renamed `test_*` functions or decreased assertion counts in
     `ci/unit/test_*.py`.
  2. Increases in `cycleEdges` or `legacyEdges` in `config/architecture.json`.
  3. Removed mutants or removal of the `killed == total` requirement in
     `ci/check_mutations.py`.
  4. New `disable` entries in `.qmllint.ini`.
  5. Deletion of `ci/qml_lint_baseline.json` or finding count inflation under
     an unchanged `version`.

Exit codes: 0 = pass, 1 = integrity violation, 3 = unusable git ref or input.
"""
import argparse
import ast
import json
import pathlib
import subprocess
import sys


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def _verify_ref(repo: pathlib.Path, ref: str) -> bool:
    res = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    return res.returncode == 0


def _git_show(repo: pathlib.Path, ref: str, path: str) -> str:
    res = _git(repo, "show", f"{ref}:{path}")
    if res.returncode != 0:
        raise RuntimeError(f"git show {ref}:{path} failed: {res.stderr.strip()}")
    return res.stdout


def _count_assertions_in_func(func_node: ast.AST) -> int:
    count = 0
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            count += 1
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr.startswith(("assert", "fail")):
                count += 1
            elif isinstance(node.func, ast.Name) and node.func.id.startswith(("assert", "fail")):
                count += 1
    return count


def collect_test_assertions(source: str, filename: str = "<string>") -> dict[str, int]:
    """Return {qualname: assertion_count} for all `def test_*` in source."""
    tree = ast.parse(source, filename=filename)
    counts: dict[str, int] = {}

    def visit(node: ast.AST, prefix: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, [*prefix, child.name])
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if child.name.startswith("test_"):
                    qualname = ".".join([*prefix, child.name])
                    counts[qualname] = _count_assertions_in_func(child)
                visit(child, [*prefix, child.name])

    visit(tree, [])
    return counts


def _extract_mutants_and_gate(source: str, filename: str) -> tuple[int, bool]:
    tree = ast.parse(source, filename=filename)
    mutant_count = None
    has_killed_eq_total = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "MUTANTS":
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        mutant_count = len(node.value.elts)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "MUTANTS":
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    mutant_count = len(node.value.elts)
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            if len(node.comparators) == 1:
                names = {
                    node.left.id if isinstance(node.left, ast.Name) else None,
                    node.comparators[0].id if isinstance(node.comparators[0], ast.Name) else None,
                }
                if names == {"killed", "total"}:
                    has_killed_eq_total = True

    if mutant_count is None:
        raise ValueError(f"MUTANTS list not found in {filename}")
    return mutant_count, has_killed_eq_total


def _parse_qmllint_disabled(text: str) -> set[str]:
    disabled: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "[")) or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if val.strip().lower() == "disable":
            disabled.add(key.strip())
    return disabled


def check_integrity(repo: pathlib.Path, base: str, head: str = "HEAD") -> tuple[int, list[str]]:
    if not _verify_ref(repo, base):
        return 3, [f"FATAL: unusable base git ref {base!r}"]
    if not _verify_ref(repo, head):
        return 3, [f"FATAL: unusable head git ref {head!r}"]

    diff_res = _git(repo, "diff", "--name-status", "--no-renames", f"{base}...{head}")
    if diff_res.returncode != 0:
        return 3, [f"FATAL: git diff {base}...{head} failed: {diff_res.stderr.strip()}"]

    violations: list[str] = []
    for line in diff_res.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        status, relpath = parts[0].strip(), parts[1].strip()
        p = pathlib.PurePosixPath(relpath)

        # 1. Modified/deleted ci/unit/test_*.py
        if p.parent == pathlib.PurePosixPath("ci/unit") and p.name.startswith("test_") and p.suffix == ".py":
            if status == "D":
                violations.append(f"{relpath}: test-file-deleted (deleted test file)")
                continue
            if status == "M":
                base_counts = collect_test_assertions(_git_show(repo, base, relpath), f"{base}:{relpath}")
                head_counts = collect_test_assertions(_git_show(repo, head, relpath), f"{head}:{relpath}")
                missing = sorted(set(base_counts) - set(head_counts))
                if missing:
                    violations.append(
                        f"{relpath}: test-deleted-or-renamed (missing from head: {', '.join(missing)})"
                    )
                base_total = sum(base_counts.values())
                head_total = sum(head_counts.values())
                if head_total < base_total:
                    violations.append(
                        f"{relpath}: assertion-count-decreased (base={base_total}, head={head_total})"
                    )

        # 2. config/architecture.json
        elif relpath == "config/architecture.json":
            if status == "D":
                violations.append("config/architecture.json: file-deleted")
                continue
            if status == "M":
                base_arch = json.loads(_git_show(repo, base, relpath))
                head_arch = json.loads(_git_show(repo, head, relpath))
                base_cycles = len(base_arch.get("cycleEdges", []))
                head_cycles = len(head_arch.get("cycleEdges", []))
                if head_cycles > base_cycles:
                    violations.append(
                        f"config/architecture.json: cycleEdges-increased (base={base_cycles}, head={head_cycles})"
                    )
                base_legacy = len(base_arch.get("legacyEdges", []))
                head_legacy = len(head_arch.get("legacyEdges", []))
                if head_legacy > base_legacy:
                    violations.append(
                        f"config/architecture.json: legacyEdges-increased (base={base_legacy}, head={head_legacy})"
                    )

        # 3. ci/check_mutations.py
        elif relpath == "ci/check_mutations.py":
            if status == "D":
                violations.append("ci/check_mutations.py: file-deleted")
                continue
            if status == "M":
                base_mutants, _ = _extract_mutants_and_gate(_git_show(repo, base, relpath), f"{base}:{relpath}")
                head_mutants, has_gate = _extract_mutants_and_gate(
                    _git_show(repo, head, relpath), f"{head}:{relpath}"
                )
                if head_mutants < base_mutants:
                    violations.append(
                        f"ci/check_mutations.py: mutants-decreased (base={base_mutants}, head={head_mutants})"
                    )
                if not has_gate:
                    violations.append("ci/check_mutations.py: killed-eq-total-removed")

        # 4. .qmllint.ini
        elif relpath == ".qmllint.ini":
            if status == "D":
                violations.append(".qmllint.ini: file-deleted")
                continue
            if status == "M":
                base_dis = _parse_qmllint_disabled(_git_show(repo, base, relpath))
                head_dis = _parse_qmllint_disabled(_git_show(repo, head, relpath))
                added = sorted(head_dis - base_dis)
                if added:
                    violations.append(f".qmllint.ini: new-disable-entries ({', '.join(added)})")

        # 5. ci/qml_lint_baseline.json
        elif relpath == "ci/qml_lint_baseline.json":
            if status == "D":
                violations.append("ci/qml_lint_baseline.json: file-deleted")
                continue
            if status == "M":
                base_bl = json.loads(_git_show(repo, base, relpath))
                head_bl = json.loads(_git_show(repo, head, relpath))
                if head_bl.get("version") == base_bl.get("version"):
                    base_findings = base_bl.get("findings", {})
                    head_findings = head_bl.get("findings", {})
                    for key, now_count in sorted(head_findings.items()):
                        prev_count = base_findings.get(key, 0)
                        if now_count > prev_count:
                            violations.append(
                                f"ci/qml_lint_baseline.json: finding-inflated ({key}: base={prev_count}, head={now_count})"
                            )

    return (1 if violations else 0), violations


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, help="base git ref (e.g. origin/main)")
    ap.add_argument("--head", default="HEAD", help="head git ref (default: HEAD)")
    ap.add_argument("--repo", type=pathlib.Path, default=pathlib.Path("."), help="git repository root")
    args = ap.parse_args()

    code, messages = check_integrity(args.repo, args.base, args.head)
    if code == 3:
        for msg in messages:
            print(msg, file=sys.stderr)
        return 3
    if code == 1:
        print("FAIL: PR integrity violations detected:", file=sys.stderr)
        for msg in messages:
            print(f"  - {msg}", file=sys.stderr)
        return 1
    print(f"OK: PR integrity checks passed ({args.base}...{args.head})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
