"""Pure logic shared by the CI checks.

Kept free of repository imports and I/O so the unit tests under ci/unit can
exercise it in isolation. ci_lib is the only place regexes and parsers live:
one definition, one test site, no duplication across checks.
"""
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
