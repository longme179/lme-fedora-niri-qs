"""Pure logic shared by the CI checks.

Kept free of repository imports and I/O so the unit tests under ci/unit can
exercise it in isolation. ci_lib is the only place regexes and parsers live:
one definition, one test site, no duplication across checks.
"""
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
    r"(?<![A-Za-z0-9_./-])((?:qml|scripts|config|ci|docs|assets)/[^\s,;()\[\]'\"]+)"
)


def code_tag_path_refs(text):
    """Extract concrete repo file paths from lines carrying REL:, INVARIANT:,
    or GOTCHA: tags, stripping ::symbol / :line suffixes and trailing punctuation."""
    refs = set()
    for line in text.splitlines():
        if not ("REL:" in line or "INVARIANT:" in line or "GOTCHA:" in line):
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


TEST_TAMPERING_PATTERNS = [
    ("unittest-skip", re.compile(r"@unittest\.skip\b")),
    ("pytest-skip", re.compile(r"@pytest\.mark\.skip\b")),
    ("unittest-skiptest", re.compile(r"\bunittest\.SkipTest\b")),
    ("dot-skip", re.compile(r"\.skip\(")),
    ("dot-only", re.compile(r"\.only\(")),
    ("tautological-true", re.compile(r"\bassertTrue\(\s*True\s*\)")),
    ("tautological-equal-1", re.compile(r"\bassertEqual\(\s*1\s*,\s*1\s*\)")),
]


def scan_test_tampering(repo_root):
    """Scan ci/unit/ and ci/check_mutations.py for test-tampering markers.

    Returns [(rel_path, marker_name, line_number)] for any skip, only, or
    tautological assertion markers found.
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
        for i, line in enumerate(text.splitlines(), 1):
            for name, pat in TEST_TAMPERING_PATTERNS:
                if pat.search(line):
                    hits.append((rel, name, i))
    return hits
