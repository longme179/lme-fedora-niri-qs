"""Pure logic shared by the CI checks.

Kept free of repository imports and I/O so the unit tests under ci/unit can
exercise it in isolation. ci_lib is the only place regexes and parsers live:
one definition, one test site, no duplication across checks.
"""
import ast
import pathlib
import re

# Sections that legitimately exist in requirements-fedora.txt (a DNF package
# list in INI-section form - NOT a pip requirements file). A new section must
# be added here consciously, which is the point: an accidental rename fails
# the hygiene check instead of silently narrowing the package set.
KNOWN_REQUIREMENTS_SECTIONS = {
    "required-shell", "required-desktop-integration",
    "power-profile-provider-choose-one", "optional-tools",
    "optional-selected-ports", "optional-image-studio", "optional-equalizer-ime",
}


def parse_requirements(text):
    """Parse requirements-fedora.txt into {section: [packages]}.

    '#' lines are comments. Section names are lowercase-with-dashes. Package
    names must look like RPM names. Anything else is an error: the file is a
    machine-referenced package list, so silent garbage would change what
    CI believes the required set is.
    """
    sections, current = {}, None
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.fullmatch(r"\[([a-z0-9-]+)\]", s)
        if m:
            current = m.group(1)
            sections.setdefault(current, [])
            continue
        if current is None or not re.fullmatch(r"[A-Za-z0-9._+-]+", s):
            raise ValueError(f"unexpected line outside a section: {line!r}")
        sections[current].append(s)
    return sections


def extract_bash_array(text, var):
    """Extract the first `var=( ... )` array from a bash file, with line
    continuations joined and comments stripped. Returns [] when absent."""
    m = re.search(rf"{var}=\((.*?)\)", text, re.S)
    if not m:
        return []
    body = re.sub(r"#[^\n]*", "", m.group(1))
    return re.findall(r"[A-Za-z0-9._+-]+", body)


# High-precision secret signatures. Chosen from the credential classes this
# project has actually leaked before (a PAT and a public tunnel host in a
# sibling archive repository), plus the standard token shapes. Deliberately
# no entropy heuristics: false positives train people to ignore CI, so only
# strings that cannot occur legitimately are flagged. Known gap: a random
# password with no recognisable prefix is not detected - documented in
# docs/CI.md.
SECRET_PATTERNS = [
    ("github-pat",           re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("github-classic-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("private-key-block",    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key",       re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack-token",          re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("cred-embedded-url",    re.compile(r"https?://[^\s/@:]+:[^\s@/]{8,}@")),
    ("opentunnel-host",      re.compile(r"\b[a-z0-9-]+\.opentunnel\.xyz\b")),
    ("trycloudflare-host",   re.compile(r"\b[a-z0-9-]+\.trycloudflare\.com\b")),
]


def scan_secrets(text):
    """Return [(signature_name, line_number)] for secret-shaped strings.

    Only names and line numbers are returned - never the matched text, so a
    CI log can never echo the secret it found.
    """
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        for name, pat in SECRET_PATTERNS:
            if pat.search(line):
                hits.append((name, i))
    return hits


def script_mentions(text):
    """Names of scripts/*.sh|*.py referenced in a document, used to catch
    stale documentation that points at removed files."""
    return set(re.findall(r"\bscripts/[A-Za-z0-9._-]+\.(?:sh|py)\b", text))


def check_state_budget(text, max_lines=150, max_bytes=12288, max_line_chars=400):
    """Return human-readable budget violations for docs/STATE.md."""
    errors = []
    lines = text.splitlines()
    if len(lines) > max_lines:
        errors.append(f"line count {len(lines)} exceeds budget {max_lines}")
    byte_size = len(text.encode("utf-8"))
    if byte_size > max_bytes:
        errors.append(f"byte size {byte_size} exceeds budget {max_bytes}")
    for i, line in enumerate(lines, 1):
        if len(line) > max_line_chars:
            errors.append(f"line {i} length {len(line)} exceeds budget {max_line_chars}")
    return errors


_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def markdown_relative_links(text):
    """Extract relative markdown link targets, ignoring fenced code blocks,
    external URLs, anchors, and angle-bracketed links, with #fragments stripped."""
    links = set()
    in_fence = False
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for match in _MD_LINK_RE.finditer(line):
            raw = match.group(1).strip()
            if not raw or raw.startswith("<"):
                continue
            target = raw.split()[0]
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = target.split("#", 1)[0]
            if target:
                links.add(target)
    return links


_CODE_TAG_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])((?:qml|scripts|config|ci|docs|assets|tests)/[^\s,;()\[\]'\"]+)"
)


def code_tag_path_refs(text):
    """Extract concrete repo file paths from lines carrying REL:, INVARIANT:,
    or GOTCHA: tags (and their indented comment continuation lines), stripping
    ::symbol / :line suffixes and trailing punctuation."""
    refs = set()
    in_tag = False
    for line in text.splitlines():
        stripped = line.lstrip()
        if "REL:" in line or "INVARIANT:" in line or "GOTCHA:" in line:
            in_tag = True
        elif in_tag and (stripped.startswith("//") or stripped.startswith("#")):
            body = stripped[2:] if stripped.startswith("//") else stripped[1:]
            if not body.startswith(("  ", "\t")):
                in_tag = False
        else:
            in_tag = False
        if not in_tag:
            continue
        for match in _CODE_TAG_PREFIX_RE.finditer(line):
            token = match.group(1)
            if any(ch in token for ch in "*<>{}"):
                continue
            token = token.rstrip(".,;:!?\"')")
            token = token.split("::", 1)[0]
            token = re.sub(r":\d+(?:-\d+)?$", "", token)
            if not token or token.endswith("/"):
                continue
            basename = token.rsplit("/", 1)[-1]
            if re.search(r"\.[A-Za-z0-9]+$", basename):
                refs.add(token)
    return refs


COMMENT_FOSSIL_PATTERNS = [
    ("role-header", re.compile(r"^\s*(?://|#)\s*Role:\s")),
    ("dashed-banner", re.compile(r"^\s*(?://|#)\s*[-=]{4,}")),
    ("retired-backend-fossil", re.compile(r"\b(?:desktop_backend|A/B window|compareSections)\b")),
]


def scan_comment_fossils(text, ext):
    """Return [(kind, line_number)] for banned boilerplate or retired-architecture
    comment fossils in production source files."""
    hits = []
    c_like = ext in (".qml", ".js", ".frag", ".vert")
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if c_like:
            is_comment = s.startswith("//") and not s.startswith("//@")
        else:
            is_comment = s.startswith("#") and not s.startswith("#!")
        if not is_comment or "SPDX-License-Identifier" in s:
            continue
        for name, pat in COMMENT_FOSSIL_PATTERNS:
            if pat.search(line):
                hits.append((name, i))
    return hits


TEST_TAMPERING_LINE_PATTERNS = [
    ("dot-skip", re.compile(r"\.skip\(")),
    ("dot-only", re.compile(r"\.only\(")),
]

_SKIP_DECORATOR_ATTRS = {
    ("unittest", "skip"),
    ("unittest", "skipIf"),
    ("unittest", "skipUnless"),
    ("unittest", "expectedFailure"),
}
_PYTEST_SKIP_MARKS = {"skip", "skipif", "xfail"}
_ASSERT_CM_NAMES = {
    "assertRaises", "assertRaisesRegex", "assertWarns", "assertWarnsRegex",
    "assertLogs", "assertNoLogs",
}


def _attr_chain(node):
    parts = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return tuple(reversed(parts))
    return ()


def _is_pure_expr(node):
    if isinstance(node, (ast.Constant, ast.Name)):
        return True
    if isinstance(node, ast.Attribute):
        return _is_pure_expr(node.value)
    if isinstance(node, ast.Subscript):
        return _is_pure_expr(node.value) and _is_pure_expr(node.slice)
    if isinstance(node, ast.Tuple):
        return all(_is_pure_expr(elt) for elt in node.elts)
    return False


def _same_const_or_name(left, right):
    if isinstance(left, ast.Constant) and isinstance(right, ast.Constant):
        return type(left.value) is type(right.value) and left.value == right.value
    if isinstance(left, ast.Name) and isinstance(right, ast.Name):
        return left.id == right.id
    if _is_pure_expr(left) and _is_pure_expr(right):
        return ast.dump(left) == ast.dump(right)
    return False


def _is_swallow_stmt(stmt):
    if isinstance(stmt, (ast.Pass, ast.Continue, ast.Return)):
        return True
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and stmt.value.value is Ellipsis
    )


def _check_decorator_tampering(dec):
    target = dec.func if isinstance(dec, ast.Call) else dec
    chain = _attr_chain(target)
    if len(chain) == 2 and chain in _SKIP_DECORATOR_ATTRS:
        return f"{chain[0]}-{chain[1]}".lower()
    if len(chain) == 3 and chain[0] == "pytest" and chain[1] == "mark" and chain[2] in _PYTEST_SKIP_MARKS:
        return f"pytest-{chain[2]}"
    if isinstance(target, ast.Name) and target.id in {"skip", "skipIf", "skipUnless", "expectedFailure"}:
        return f"unittest-{target.id}".lower()
    return None


def _func_has_assertion(func_node, helpers, visited):
    if func_node in visited:
        return False
    visited.add(func_node)
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                if node.func.attr.startswith(("assert", "fail")):
                    return True
                for callee in helpers.get(node.func.attr, ()):
                    if _func_has_assertion(callee, helpers, visited):
                        return True
            elif isinstance(node.func, ast.Name):
                if node.func.id.startswith(("assert", "fail")):
                    return True
                for callee in helpers.get(node.func.id, ()):
                    if _func_has_assertion(callee, helpers, visited):
                        return True
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                ctx = item.context_expr
                if isinstance(ctx, ast.Call) and isinstance(ctx.func, ast.Attribute):
                    if ctx.func.attr in _ASSERT_CM_NAMES:
                        return True
    return False


def _scan_python_ast(text, rel):
    hits = []
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        hits.append((rel, f"syntax-error: {exc.msg}", exc.lineno or 1))
        return hits

    helpers = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            helpers.setdefault(node.name, []).append(node)

    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                marker = _check_decorator_tampering(dec)
                if marker:
                    hits.append((rel, marker, dec.lineno))

        if isinstance(node, ast.Attribute) and node.attr == "SkipTest":
            if isinstance(node.value, ast.Name) and node.value.id == "unittest":
                hits.append((rel, "unittest-skiptest", node.lineno))

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr == "skipTest":
                hits.append((rel, "call-skiptest", node.lineno))
            elif attr == "assertTrue" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and bool(arg.value):
                    hits.append((rel, "tautological-assert-true", node.lineno))
            elif attr == "assertFalse" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and not bool(arg.value):
                    hits.append((rel, "tautological-assert-false", node.lineno))
            elif attr == "assertEqual" and len(node.args) >= 2:
                if _same_const_or_name(node.args[0], node.args[1]):
                    hits.append((rel, "tautological-assert-equal", node.lineno))
            elif attr == "assertIsNotNone" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and arg.value is not None:
                    hits.append((rel, "tautological-assert-is-not-none", node.lineno))

        if isinstance(node, ast.Assert):
            test = node.test
            if isinstance(test, ast.Constant) and bool(test.value):
                hits.append((rel, "tautological-assert", node.lineno))
            elif (
                isinstance(test, ast.Compare)
                and len(test.ops) == 1
                and isinstance(test.ops[0], (ast.Eq, ast.Is))
                and len(test.comparators) == 1
                and _same_const_or_name(test.left, test.comparators[0])
            ):
                hits.append((rel, "tautological-assert", node.lineno))

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            if not _func_has_assertion(node, helpers, set()):
                hits.append((rel, "zero-assertion-test", node.lineno))
            for sub in ast.walk(node):
                if isinstance(sub, ast.ExceptHandler) and sub.body:
                    if all(_is_swallow_stmt(stmt) for stmt in sub.body):
                        hits.append((rel, "except-swallow", sub.lineno))

    return hits


def scan_test_tampering(repo_root):
    """Scan ci/unit/ and ci/check_mutations.py for test-tampering markers.

    Returns [(rel_path, marker_name, line_number)] for any skip, only,
    zero-assertion test, tautological assertion, or swallowed exception found.
    """
    root = pathlib.Path(repo_root)
    targets = []
    unit_dir = root / "ci" / "unit"
    if unit_dir.is_dir():
        targets.extend(sorted(unit_dir.rglob("*.py")))
    mut_file = root / "ci" / "check_mutations.py"
    if mut_file.is_file():
        targets.append(mut_file)
    hits = []
    for path in targets:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        hits.extend(_scan_python_ast(text, rel))
        for i, line in enumerate(text.splitlines(), 1):
            for name, pat in TEST_TAMPERING_LINE_PATTERNS:
                if pat.search(line):
                    hits.append((rel, name, i))
    return hits
