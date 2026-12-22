#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anti-tampering PR integrity gate.

Compares a PR's head against its base git ref and rejects:
  1. Deleted/renamed behavioral `test_*` functions or decreased behavioral
     assertion counts in `ci/unit/test_*.py` (pure source-text `read_text()`
     grep tests, tests migrated intact across files, and tests targeting
     production modules deleted in the same PR may be cleaned up).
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
import re
import subprocess
import sys

_NON_CODE_RECEIVERS = frozenset({
    "self", "re", "os", "sys", "pathlib", "Path", "json", "ast",
    "REPO_ROOT", "src", "text", "body", "block", "lines",
})
_STRING_AND_PATH_METHODS = (
    "assert", "fail", "strip", "lstrip", "rstrip", "split", "rsplit",
    "splitlines", "replace", "index", "rindex", "find", "rfind", "count",
    "startswith", "endswith", "lower", "upper", "join", "format", "group",
    "groups", "append", "extend", "add", "update", "get", "items", "keys",
    "values", "exists", "is_file", "is_dir", "stat", "relative_to",
)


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


def _is_source_grep_test(func_node: ast.AST) -> bool:
    """Return True if func_node only greps static file text without executing code under test."""
    reads_source = False
    executes_code = False
    match_vars: set[str] = set()
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            f = node.value.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "re":
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        match_vars.add(target.id)
        elif isinstance(node, ast.For) and isinstance(node.iter, ast.Call):
            f = node.iter.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "re":
                if isinstance(node.target, ast.Name):
                    match_vars.add(node.target.id)
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in ("_read",):
                reads_source = True
            elif func.id in (
                "_load", "_load_module", "_run_node", "_run_node_js",
                "_run_node_eval", "_node_json",
            ):
                executes_code = True
        elif isinstance(func, ast.Attribute):
            attr = func.attr
            if attr == "read_text":
                reads_source = True
            elif attr in ("run", "Popen", "check_output", "check_call", "TemporaryDirectory", "patch", "object"):
                executes_code = True
            elif (
                isinstance(func.value, ast.Name)
                and func.value.id not in _NON_CODE_RECEIVERS
                and func.value.id not in match_vars
                and not attr.startswith(_STRING_AND_PATH_METHODS)
            ):
                executes_code = True
    return reads_source and not executes_code


def collect_test_info(source: str, filename: str = "<string>") -> dict[str, dict]:
    """Return {qualname: {name, assertions, source_grep, segment}} for all `def test_*`."""
    tree = ast.parse(source, filename=filename)
    info: dict[str, dict] = {}

    def visit(node: ast.AST, prefix: list[str], class_header: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                hdr_parts = []
                for stmt in child.body:
                    if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        seg = ast.get_source_segment(source, stmt)
                        if seg:
                            hdr_parts.append(seg)
                visit(child, [*prefix, child.name], "\n".join(hdr_parts))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if child.name.startswith("test_"):
                    qualname = ".".join([*prefix, child.name])
                    info[qualname] = {
                        "name": child.name,
                        "assertions": _count_assertions_in_func(child),
                        "source_grep": _is_source_grep_test(child),
                        "segment": ast.get_source_segment(source, child) or "",
                        "class_header": class_header,
                    }
                visit(child, [*prefix, child.name], class_header)

    visit(tree, [])
    return info


def collect_test_assertions(source: str, filename: str = "<string>") -> dict[str, int]:
    """Return {qualname: assertion_count} for all `def test_*` in source."""
    return {k: v["assertions"] for k, v in collect_test_info(source, filename).items()}


def _deleted_aliases_in_file(file_source: str, deleted_paths: set[str], deleted_stems: set[str]) -> set[str]:
    """Return local module names imported from deleted files/stems in file_source."""
    aliases: set[str] = set()
    if not deleted_stems:
        return aliases
    try:
        tree = ast.parse(file_source)
    except SyntaxError:
        return aliases
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                stem = alias.name.split(".")[-1]
                if stem in deleted_stems:
                    aliases.add(alias.asname or stem)
        elif isinstance(node, ast.ImportFrom) and node.module:
            stem = node.module.split(".")[-1]
            if stem in deleted_stems:
                for alias in node.names:
                    aliases.add(alias.asname or alias.name)
    for rel in deleted_paths:
        if rel in file_source:
            aliases.add(rel)
    return aliases


def _targets_deleted_code(
    segment: str,
    file_source: str,
    deleted_paths: set[str],
    deleted_stems: set[str],
) -> bool:
    if not deleted_paths:
        return False
    for rel in deleted_paths:
        name = pathlib.PurePosixPath(rel).name
        if rel in segment or f'"{name}"' in segment or f"'{name}'" in segment:
            return True
    aliases = _deleted_aliases_in_file(file_source, deleted_paths, deleted_stems)
    for alias in aliases:
        if "/" in alias:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", segment):
            return True
    return False


def _file_targets_deleted_code(file_source: str, deleted_paths: set[str], deleted_stems: set[str]) -> bool:
    if not deleted_paths:
        return False
    for rel in deleted_paths:
        if rel in file_source:
            return True
    return bool(_deleted_aliases_in_file(file_source, deleted_paths, deleted_stems))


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


def _is_unit_test(relpath: str) -> bool:
    p = pathlib.PurePosixPath(relpath)
    return p.parent == pathlib.PurePosixPath("ci/unit") and p.name.startswith("test_") and p.suffix == ".py"


def check_integrity(repo: pathlib.Path, base: str, head: str = "HEAD") -> tuple[int, list[str]]:
    if not _verify_ref(repo, base):
        return 3, [f"FATAL: unusable base git ref {base!r}"]
    if not _verify_ref(repo, head):
        return 3, [f"FATAL: unusable head git ref {head!r}"]

    diff_res = _git(repo, "diff", "--name-status", "--no-renames", f"{base}...{head}")
    if diff_res.returncode != 0:
        return 3, [f"FATAL: git diff {base}...{head} failed: {diff_res.stderr.strip()}"]

    entries: list[tuple[str, str]] = []
    for line in diff_res.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 1)
        if len(parts) == 2:
            entries.append((parts[0].strip(), parts[1].strip()))

    deleted_code_paths = {rel for st, rel in entries if st == "D" and not _is_unit_test(rel)}
    deleted_stems = {pathlib.PurePosixPath(rel).stem for rel in deleted_code_paths if rel.endswith(".py")}

    # Track behavioral tests added in other ci/unit/test_*.py files so cross-file migrations pass.
    added_behavioral: dict[str, int] = {}
    for st, rel in entries:
        if not _is_unit_test(rel) or st not in ("A", "M"):
            continue
        head_info = collect_test_info(_git_show(repo, head, rel), f"{head}:{rel}")
        base_names = (
            {v["name"] for v in collect_test_info(_git_show(repo, base, rel), f"{base}:{rel}").values()}
            if st == "M"
            else set()
        )
        for info in head_info.values():
            if not info["source_grep"] and info["name"] not in base_names:
                added_behavioral[info["name"]] = max(added_behavioral.get(info["name"], 0), info["assertions"])

    violations: list[str] = []
    for status, relpath in entries:
        # 1. Modified/deleted ci/unit/test_*.py
        if _is_unit_test(relpath):
            if status == "D":
                base_src = _git_show(repo, base, relpath)
                base_info = collect_test_info(base_src, f"{base}:{relpath}")
                behavioral = {q: v for q, v in base_info.items() if not v["source_grep"]}
                if not behavioral:
                    continue
                if _file_targets_deleted_code(base_src, deleted_code_paths, deleted_stems):
                    continue
                unmigrated = [
                    q for q, v in behavioral.items()
                    if added_behavioral.get(v["name"], -1) < v["assertions"]
                ]
                if unmigrated:
                    violations.append(f"{relpath}: test-file-deleted (deleted test file)")
                continue
            if status == "M":
                base_src = _git_show(repo, base, relpath)
                head_src = _git_show(repo, head, relpath)
                base_info = collect_test_info(base_src, f"{base}:{relpath}")
                head_info = collect_test_info(head_src, f"{head}:{relpath}")
                base_behavioral = {q: v for q, v in base_info.items() if not v["source_grep"]}
                missing = []
                exempt_base_assertions = 0
                for q, v in sorted(base_behavioral.items()):
                    if q in head_info:
                        continue
                    if _targets_deleted_code(v["segment"] + "\n" + v.get("class_header", ""), base_src, deleted_code_paths, deleted_stems):
                        exempt_base_assertions += v["assertions"]
                        continue
                    if added_behavioral.get(v["name"], -1) >= v["assertions"]:
                        exempt_base_assertions += v["assertions"]
                        continue
                    missing.append(q)
                if missing:
                    violations.append(
                        f"{relpath}: test-deleted-or-renamed (missing from head: {', '.join(missing)})"
                    )
                # Compare behavioral assertions on surviving non-retired tests.
                base_total = 0
                head_total = 0
                for q, v in base_behavioral.items():
                    if q not in head_info:
                        if q in missing:
                            base_total += v["assertions"]
                        continue
                    if _targets_deleted_code(v["segment"] + "\n" + v.get("class_header", ""), base_src, deleted_code_paths, deleted_stems):
                        continue
                    base_total += v["assertions"]
                    head_total += head_info[q]["assertions"]
                for q, v in head_info.items():
                    if q not in base_behavioral and not v["source_grep"]:
                        head_total += v["assertions"]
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
