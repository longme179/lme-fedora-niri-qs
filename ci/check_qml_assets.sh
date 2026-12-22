#!/usr/bin/env bash
# Every literal assets/... or config/... path referenced from QML or Python
# must resolve to a real path in the repository, and every relative QML
# directory import must point at a real directory or .js file (QML imports
# may load JavaScript libraries directly). A dangling reference is a runtime
# 404 the shell only shows as a blank image or a missing panel.
#
# Heuristic, declared honestly: only fully-literal quoted paths are checked.
# Dynamically composed paths (e.g. "assets/" + name) are out of reach of any
# static check - a real gap, listed in docs/CI.md.
set -euo pipefail
python3 - <<'EOF'
import pathlib, re

bad, n_refs, n_imports = [], 0, 0

qml_files = list(pathlib.Path('qml').rglob('*.qml')) + \
    [p for p in pathlib.Path('.').glob('*.qml') if p.parent == pathlib.Path('.')]
py_files = list(pathlib.Path('scripts').glob('*.py'))

def exists(rel):
    return pathlib.Path(rel).exists()

for f in qml_files + py_files:
    text = f.read_text(encoding='utf-8', errors='replace')
    for m in re.finditer(r'''["'](assets|config)/[A-Za-z0-9_./+-]+["']''', text):
        ref = m.group(0)[1:-1].split('?')[0]
        n_refs += 1
        if not exists(ref):
            bad.append((str(f), ref))
    if f.suffix == '.qml':
        for m in re.finditer(r'import\s+"([^"]+)"', text):
            imp = m.group(1)
            n_imports += 1
            target = (f.parent / imp).resolve()
            if not target.is_dir() and not (target.suffix == '.js' and target.is_file()):
                bad.append((str(f), imp))

shader_dir = pathlib.Path('qml/components/shaders')
shader_sources = sorted(p for p in shader_dir.iterdir() if p.suffix in ('.frag', '.vert')) if shader_dir.is_dir() else []
for src in shader_sources:
    qsb = src.with_suffix(src.suffix + '.qsb')
    if not qsb.is_file() or qsb.stat().st_size == 0:
        bad.append((str(src), f'missing or empty compiled shader {qsb.name}'))

assert not bad, f'dangling path references: {bad}'
print(f'OK: {n_refs} file references, {n_imports} directory/JS imports, and {len(shader_sources)} compiled shaders resolve')
EOF
