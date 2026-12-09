"""Static contract tests for QML action dispatch, Settings routing, and ops registries."""
import ast
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _strip_js_comments(text: str) -> str:
    """Strip QML/JS // and /* */ comments while preserving string literals."""
    pattern = re.compile(
        r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|//[^\n]*|/\*.*?\*/',
        re.S,
    )
    return pattern.sub(lambda m: m.group(1) or "", text)


def _extract_brace_block(text: str, signature_re: str) -> str:
    """Return the body inside `{ ... }` following `signature_re`."""
    match = re.search(signature_re, text)
    if not match:
        raise AssertionError(f"Could not find block matching {signature_re!r}")
    start = text.find("{", match.end() - 1)
    if start < 0:
        raise AssertionError(f"Missing opening brace for {signature_re!r}")
    depth = 0
    for idx in range(start, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : idx]
    raise AssertionError(f"Unclosed block for {signature_re!r}")


def _extract_handled_actions(qml_path: pathlib.Path) -> set[str]:
    """Extract literal handled action names from a `*State.qml` service."""
    text = _strip_js_comments(qml_path.read_text(encoding="utf-8"))
    arr = re.search(r"handledActions\s*:\s*\[(.*?)\]", text, re.S)
    if arr:
        return set(re.findall(r'["\']([^"\']+)["\']', arr.group(1)))
    body = _extract_brace_block(text, r"function\s+handles\s*\([^)]*\)\s*\{")
    return set(re.findall(r'action\s*===\s*["\']([^"\']+)["\']', body))


def _extract_shellstate_routing() -> tuple[set[str], set[str]]:
    """Return `(live_handlers, settings_handlers)` routed by `qml/services/ShellState.qml`."""
    shell_path = REPO_ROOT / "qml" / "services" / "ShellState.qml"
    text = _strip_js_comments(shell_path.read_text(encoding="utf-8"))
    run_body = _extract_brace_block(text, r"function\s+run\s*\([^)]*\)\s*\{")
    inline_ops = set(re.findall(r'if\s*\(\s*action\s*===\s*["\']([^"\']+)["\']\s*\)', run_body))

    no_body = _extract_brace_block(text, r"function\s+nativeOwner\s*\([^)]*\)\s*\{")
    parts = re.split(r"if\s*\(\s*settingsApp\s*\)\s*return\s+null\s*;", no_body, maxsplit=1)
    if len(parts) != 2:
        raise AssertionError("Expected `if (settingsApp) return null;` guard in ShellState.nativeOwner")
    always_svcs = re.findall(r"if\s*\(\s*([A-Za-z0-9_]+)\.handles\(action\)", parts[0])
    live_svcs = re.findall(r"if\s*\(\s*([A-Za-z0-9_]+)\.handles\(action\)", parts[1])

    local_match = re.search(
        r"LocalOpsState\.handles\(action\)\s*&&\s*\(!settingsApp\s*\|\|([^)]+)\)",
        run_body,
    )
    if not local_match:
        raise AssertionError("Expected LocalOpsState settingsApp allowlist in ShellState.run")
    local_settings_ops = set(re.findall(r'action\s*===\s*["\']([^"\']+)["\']', local_match.group(1)))

    live_handlers = set(inline_ops)
    settings_handlers = set(inline_ops)

    for svc in ["StorageState", "MediaOpsState", "PlatformState"] + always_svcs:
        actions = _extract_handled_actions(REPO_ROOT / "qml" / "services" / f"{svc}.qml")
        live_handlers |= actions
        settings_handlers |= actions

    for svc in live_svcs:
        live_handlers |= _extract_handled_actions(REPO_ROOT / "qml" / "services" / f"{svc}.qml")

    local_actions = _extract_handled_actions(REPO_ROOT / "qml" / "services" / "LocalOpsState.qml")
    live_handlers |= local_actions
    settings_handlers |= (local_actions & local_settings_ops)
    return live_handlers, settings_handlers


def _extract_ui_actions() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Scan `*.qml` and `qml/**/*.qml` for literal UI-dispatched actions."""
    qml_files = sorted(REPO_ROOT.glob("*.qml")) + sorted((REPO_ROOT / "qml").rglob("*.qml"))
    live_ui: dict[str, list[str]] = {}
    settings_ui: dict[str, list[str]] = {}
    patterns = (
        re.compile(r'ShellState\.run\(\s*["\']([^"\']+)["\']'),
        re.compile(r'PowerButton\s*\{[^}]*\bactionName\s*:\s*["\']([^"\']+)["\']', re.S),
        re.compile(r'ControlSlider\s*\{[^}]*\baction\s*:\s*["\']([^"\']+)["\']', re.S),
    )
    for path in qml_files:
        rel = path.relative_to(REPO_ROOT).as_posix()
        text = _strip_js_comments(path.read_text(encoding="utf-8"))
        found: set[str] = set()
        for pat in patterns:
            found.update(pat.findall(text))
        if not found:
            continue
        target = settings_ui if rel.startswith("qml/settings/") else live_ui
        for action in sorted(found):
            target.setdefault(action, []).append(rel)
    return live_ui, settings_ui


def _ops_from_test(expr: ast.expr) -> set[str]:
    """Extract literal `op` comparisons from an active `if` condition."""
    if isinstance(expr, ast.Compare) and isinstance(expr.left, ast.Name) and expr.left.id == "op":
        ops: set[str] = set()
        for cmp_op, comp in zip(expr.ops, expr.comparators):
            if isinstance(cmp_op, ast.Eq) and isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                ops.add(comp.value)
            elif isinstance(cmp_op, ast.In) and isinstance(comp, (ast.Tuple, ast.List, ast.Set)):
                for elt in comp.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        ops.add(elt.value)
        return ops
    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.And):
        if any(isinstance(v, ast.Constant) and not v.value for v in expr.values):
            return set()
        ops = set()
        for val in expr.values:
            ops.update(_ops_from_test(val))
        return ops
    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.Or):
        ops = set()
        for val in expr.values:
            ops.update(_ops_from_test(val))
        return ops
    return set()


def _extract_python_ops(py_path: pathlib.Path) -> set[str]:
    """Extract literal `op` branches from `dispatch(op, payload)` in `scripts/*_ops.py`."""
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    ops: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "dispatch":
            for sub in ast.walk(node):
                if isinstance(sub, ast.If):
                    ops.update(_ops_from_test(sub.test))
    return ops


class TestActionDispatchContract(unittest.TestCase):
    def test_live_shell_ui_actions_have_handlers(self):
        live_handlers, _ = _extract_shellstate_routing()
        live_ui, _ = _extract_ui_actions()
        self.assertGreater(len(live_ui), 0, "Expected non-empty live-shell UI actions")
        orphans = {a: live_ui[a] for a in sorted(set(live_ui) - live_handlers)}
        self.assertEqual(orphans, {}, f"Orphan live-shell UI actions without handler: {orphans}")

    def test_settings_ui_actions_have_handlers_when_settings_app(self):
        _, settings_handlers = _extract_shellstate_routing()
        _, settings_ui = _extract_ui_actions()
        self.assertGreater(len(settings_ui), 0, "Expected non-empty Settings UI actions")
        orphans = {a: settings_ui[a] for a in sorted(set(settings_ui) - settings_handlers)}
        self.assertEqual(orphans, {}, f"Orphan Settings UI actions when settingsApp===true: {orphans}")

    def test_python_backed_services_match_ops_registries(self):
        specs = [
            ("qml/services/PlatformState.qml", "scripts/platform_ops.py", {"recordStart", "recordStop"}),
            ("qml/services/MediaOpsState.qml", "scripts/media_ops.py", set()),
            ("qml/services/LocalOpsState.qml", "scripts/local_ops.py", set()),
        ]
        for qml_rel, py_rel, qml_managed in specs:
            with self.subTest(service=qml_rel):
                qml_actions = _extract_handled_actions(REPO_ROOT / qml_rel)
                py_ops = _extract_python_ops(REPO_ROOT / py_rel)
                self.assertGreater(len(qml_actions), 0, f"No handledActions found in {qml_rel}")
                self.assertGreater(len(py_ops), 0, f"No dispatch ops found in {py_rel}")
                missing = sorted(qml_actions - py_ops - qml_managed)
                self.assertEqual(
                    missing,
                    [],
                    f"{qml_rel} routes actions missing from {py_rel} dispatch(): {missing}",
                )

    def test_zero_shellstate_backend_references_in_qml(self):
        qml_files = sorted(REPO_ROOT.glob("*.qml")) + sorted((REPO_ROOT / "qml").rglob("*.qml"))
        self.assertGreater(len(qml_files), 0, "Expected QML files to scan")
        hits = []
        pattern = re.compile(r"\bShellState\.backend\b")
        for path in qml_files:
            rel = path.relative_to(REPO_ROOT).as_posix()
            text = _strip_js_comments(path.read_text(encoding="utf-8"))
            for lineno, line in enumerate(text.splitlines(), 1):
                if pattern.search(line):
                    hits.append(f"{rel}:{lineno}")
        self.assertEqual(hits, [], f"Legacy ShellState.backend references remain: {hits}")
