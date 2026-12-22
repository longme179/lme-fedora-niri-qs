#!/usr/bin/env bash
# Repository hygiene:
#   1. every tracked *.json parses;
#   2. workflow YAML parses;
#   3. no secret signature in tracked text files (line numbers reported,
#      never content);
#   4. no hardcoded personal home paths in code surfaces (docs may carry
#      examples by design);
#   5. requirements-fedora.txt keeps its INI-section structure and every
#      documented required package appears in the install-fedora.sh required
#      array (drift gate, one direction - install-fedora.sh legitimately
#      requires flameshot while requirements lists it under optional-tools);
#   6. scripts/*.sh|*.py mentioned in AGENTS.md and docs/ actually exist.
set -euo pipefail
python3 - <<'EOF'
import json, pathlib, re, subprocess, sys
sys.path.insert(0, 'ci')
import ci_lib

tracked = [
    f for f in subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout.splitlines()
    if pathlib.Path(f).exists()
]
assert tracked, 'git ls-files returned nothing - not a git checkout?'

# 1. JSON
jfiles = [f for f in tracked if f.endswith('.json')]
assert jfiles, 'no JSON files tracked'
for f in jfiles:
    json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
print(f'OK: {len(jfiles)} JSON files parse')

# 2. Workflow YAML (PyYAML parses the file; the `on:` key becoming boolean
#    True is a PyYAML 1.1 quirk and irrelevant to "does it parse").
import yaml
yfiles = [f for f in tracked if f.startswith('.github/workflows/') and f.endswith(('.yml', '.yaml'))]
assert yfiles, 'no workflow files tracked'
for f in yfiles:
    yaml.safe_load(pathlib.Path(f).read_text(encoding='utf-8'))
print(f'OK: {len(yfiles)} workflow YAML files parse')

# 3. Secret signatures in tracked text files.
hits = []
for f in tracked:
    raw = pathlib.Path(f).read_bytes()
    if len(raw) > 2_000_000 or b'\0' in raw[:4096]:
        continue  # binary or oversized - the scanner is for text
    found = ci_lib.scan_secrets(raw.decode('utf-8', errors='replace'))
    if found:
        hits.append((f, found))
assert not hits, f'secret signatures found: {hits}'

# 4. Hardcoded personal home paths in code surfaces and top-level markdown/QML files.
for f in tracked:
    if not (f.startswith(('scripts/', 'qml/', 'config/', 'ci/', '.github/', '.agents/')) or ('/' not in f and f.endswith(('.md', '.qml')))):
        continue
    text = pathlib.Path(f).read_text(encoding='utf-8', errors='replace')
    for m in re.finditer(r'(?<![A-Za-z0-9_./-])(?:/home/[A-Za-z0-9_-][A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_-][A-Za-z0-9_.-]+)', text):
        assert False, f'hardcoded home path {m.group(0)!r} in {f}'

# 5. requirements structure + drift gate.
req = ci_lib.parse_requirements(pathlib.Path('requirements-fedora.txt').read_text(encoding='utf-8'))
unknown = set(req) - ci_lib.KNOWN_REQUIREMENTS_SECTIONS
assert not unknown, f'unknown sections (extend KNOWN_REQUIREMENTS_SECTIONS if intentional): {unknown}'
for sec, pkgs in req.items():
    dup = {p for p in pkgs if pkgs.count(p) > 1}
    assert not dup, f'duplicate package(s) within [{sec}]: {sorted(dup)}'
required = set(req['required-shell']) | set(req['required-desktop-integration'])
inst = pathlib.Path('scripts/install-fedora.sh').read_text(encoding='utf-8')
array = set(ci_lib.extract_bash_array(inst, 'packages'))
missing = required - array
assert not missing, \
    f'packages required by requirements-fedora.txt missing from install-fedora.sh: {sorted(missing)}'
print(f'OK: requirements valid ({len(required)} required packages, no drift)')

# 6. Documented script references exist.
# Only "living" documents are checked - those whose job is to describe the
# CURRENT repository (AGENTS.md, README, CHANGELOG, the how-to docs).
# Historical plan/log/map documents (docs/*PLAN*, MIGRATION_LOG,
# WORKSPACE_MAP, ...) legitimately reference scripts that were planned,
# renamed or removed, so a blanket scan would flag intentional history.
# The curated list below is the honest boundary; it is a limit, recorded in
# docs/CI.md.
LIVING_DOCS = ['AGENTS.md', 'README.md', 'THIRD_PARTY.md',
               'docs/INDEX.md', 'docs/WORKSPACE_MAP.md',
               'docs/STATE.md', 'docs/INSTALL.md', 'docs/DEPLOYMENT.md',
               'docs/CONFIGURATION.md', 'docs/TROUBLESHOOTING.md',
               'docs/RELEASE_CHECKLIST.md', 'docs/CI.md', 'docs/MOTION.md',
               'docs/GLASS.md', 'docs/VALIDATION.md', 'docs/ARCHITECTURE.md'] + sorted(
                   f for f in tracked if re.fullmatch(r'\.agents/skills/[^/]+/SKILL\.md', f)
               )
mentions = set()
for doc in LIVING_DOCS:
    p = pathlib.Path(doc)
    if p.exists():
        mentions |= ci_lib.script_mentions(p.read_text(encoding='utf-8', errors='replace'))
missing = {m for m in mentions if not pathlib.Path(m).exists()}
assert not missing, f'stale script references (mentioned but absent): {sorted(missing)}'
print(f'OK: {len(mentions)} documented script references all exist')

# 7. docs/STATE.md budget check.
state_path = pathlib.Path('docs/STATE.md')
if state_path.exists():
    budget_errors = ci_lib.check_state_budget(state_path.read_text(encoding='utf-8', errors='replace'))
    assert not budget_errors, f'docs/STATE.md budget exceeded: {budget_errors}'
    print('OK: docs/STATE.md within budget')

# 8. Relative markdown links in living docs resolve.
broken_links = []
for doc in LIVING_DOCS:
    p = pathlib.Path(doc)
    if not p.exists():
        continue
    for target in sorted(ci_lib.markdown_relative_links(p.read_text(encoding='utf-8', errors='replace'))):
        if not (p.parent / target).exists():
            broken_links.append((doc, target))
assert not broken_links, f'broken relative markdown links: {broken_links}'
print('OK: living doc relative links resolve')

# 9. Concrete file paths in REL:/INVARIANT:/GOTCHA: tags exist on disk.
tag_refs = set()
for f in tracked:
    if f.endswith(('.qml', '.js', '.py', '.sh')):
        tag_refs |= ci_lib.code_tag_path_refs(pathlib.Path(f).read_text(encoding='utf-8', errors='replace'))
missing_refs = sorted(ref for ref in tag_refs if not pathlib.Path(ref).exists())
assert not missing_refs, f'stale REL/INVARIANT/GOTCHA path refs: {missing_refs}'
print(f'OK: {len(tag_refs)} code tag path references all exist')

# 10. Anti-tampering scan in ci/unit/ and ci/check_mutations.py.
tamper_hits = ci_lib.scan_test_tampering('.')
assert not tamper_hits, f'test-tampering markers found: {tamper_hits}'
print('OK: no test-tampering markers in ci/unit/ or ci/check_mutations.py')

# 11. Comment-fossil guard in production source surfaces.
fossil_hits = []
for f in tracked:
    if not (f in ('shell.qml', 'settings.qml', 'settings-demo.qml', 'deploy.sh') or f.startswith(('qml/', 'scripts/'))):
        continue
    p = pathlib.Path(f)
    if p.suffix not in ('.qml', '.js', '.py', '.sh', '.frag', '.vert'):
        continue
    found = ci_lib.scan_comment_fossils(p.read_text(encoding='utf-8', errors='replace'), p.suffix)
    if found:
        fossil_hits.append((f, found))
assert not fossil_hits, f'banned comment fossils found: {fossil_hits}'
print('OK: no banned comment fossils in production sources')
EOF
echo "repo-hygiene: PASS"
