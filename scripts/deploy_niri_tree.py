"""Bounded KDL include graph and staged niri validation, preserving logical bases.

Callers: scripts/deploy_niri.py/deploy.py. Parses/validates niri config include graph in staged context.
INVARIANT: bounded traversal and staged validation preserve logical include bases; supports backup/rollback safety chain.
REL: scripts/deploy_niri.py::plan; scripts/deploy_state.py – staged artifacts before publication.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

# shortcut: ordinary niri KDL only; use a full KDL library for v2 multiline strings or custom typed properties.
TOKEN = re.compile(r'(?P<space>[^\S\n]+)|(?P<line>\n)|(?P<continuation>\\\r?\n)|(?P<comment>//[^\n]*)|(?P<block>/\*)|(?P<disabled>/-)|(?P<raw>r?#+"|r")|(?P<string>")|(?P<mark>[{};=()])|(?P<word>[^\s{};=()"]+)')


def tokens(text, *, positions=False):
    result, offset, line = [], 0, 1
    while offset < len(text):
        match = TOKEN.match(text, offset)
        if not match:
            raise ValueError(f'Invalid KDL near line {line}')
        kind, value, begin = match.lastgroup, match.group(), line
        end = match.end()
        if kind == 'block':
            depth = 1
            while depth:
                marker = re.compile(r'/\*|\*/').search(text, end)
                if not marker:
                    raise ValueError(f'Unclosed comment at line {begin}')
                depth += 1 if marker.group() == '/*' else -1
                end = marker.end()
        elif kind == 'raw':
            closing = '"' + ('#' * value.count('#'))
            finish = text.find(closing, end)
            if finish < 0:
                raise ValueError(f'Unclosed raw string at line {begin}')
            value, end, kind = text[end:finish], finish + len(closing), 'string'
        elif kind == 'string':
            finish = end
            while finish < len(text):
                if text[finish] == '\\':
                    finish += 2
                    continue
                if text[finish] == '"':
                    break
                finish += 1
            if finish == len(text):
                raise ValueError(f'Unclosed string at line {begin}')
            literal = text[offset:finish + 1]
            literal = re.sub(
                r'\\(?:u\{([0-9a-fA-F]{1,6})\}|.)',
                lambda m: json.dumps(chr(int(m[1], 16)))[1:-1] if m[1] else ' ' if m[0] == r'\s' else m[0],
                literal,
            )
            try:
                value = json.loads(literal)
            except (ValueError, UnicodeError):
                raise ValueError(f'Invalid string at line {begin}') from None
            end = finish + 1
        line += text[offset:end].count('\n')
        if kind not in {'space', 'comment', 'block', 'continuation'}:
            result.append((value, kind, begin, offset, end) if positions else (value, kind, begin))
        offset = end
    return result


def nodes(text, *, positions=False):
    stream, index = tokens(text, positions=positions), 0

    def parse(children=False, depth=0):
        nonlocal index
        if depth > 32:
            raise ValueError('KDL nesting is too deep')
        output = []
        while index < len(stream):
            value, kind, line = stream[index][:3]
            if kind == 'line' or value == ';':
                index += 1
                continue
            if kind == 'mark' and value == '}':
                if not children:
                    raise ValueError(f'Unexpected closing brace at line {line}')
                index += 1
                return output
            disabled = kind == 'disabled'
            if disabled:
                index += 1
                if index >= len(stream):
                    raise ValueError('Missing disabled node')
                value, kind, line = stream[index][:3]
            if kind not in {'word', 'string'}:
                raise ValueError(f'Missing node name at line {line}')
            node = {'name': value, 'args': [], 'props': {}, 'children': [], 'line': line, 'disabled': disabled}
            if positions:
                node.update(offset=stream[index][3], argument_spans=[])
            index += 1
            skip = False
            while index < len(stream):
                value, kind, _ = stream[index][:3]
                if kind == 'line' or (kind == 'mark' and value in ';}'):
                    if value != '}':
                        index += 1
                    break
                if kind == 'mark' and value == '{':
                    index += 1
                    nested = parse(True, depth + 1)
                    if not skip:
                        node['children'] = nested
                    break
                if kind == 'disabled':
                    skip = True
                    index += 1
                    continue
                if kind == 'mark' and value == '(':
                    while index < len(stream) and stream[index][0] != ')':
                        index += 1
                    if index == len(stream):
                        raise ValueError('Unclosed type annotation')
                    index += 1
                    continue
                if index + 1 < len(stream) and stream[index + 1][0:2] == ('=', 'mark'):
                    key = value
                    index += 2
                    if index >= len(stream) or stream[index][1] not in {'word', 'string'}:
                        raise ValueError('Missing property value')
                    if not skip:
                        node['props'][key] = stream[index][0]
                elif not skip:
                    node['args'].append(value)
                    if positions:
                        node['argument_spans'].append(stream[index][3:5])
                skip = False
                index += 1
            output.append(node)
        if children:
            raise ValueError('Unclosed KDL block')
        return output

    return parse()


def included(path, node):
    value = Path(node['args'][0]).expanduser()
    return Path(os.path.abspath(value if value.is_absolute() else path.parent/value))


def graph(root, skip=lambda path: False):
    documents, bases = {}, {}
    total = 0
    def visit(path, depth=0):
        nonlocal total
        resolved = path.resolve()
        parent_resolved = path.parent.resolve()
        if resolved in documents:
            if bases[resolved] != parent_resolved: raise ValueError(f'Ambiguous relative include base: {path}')
            return
        if depth > 12 or len(documents) >= 32: raise ValueError('Niri include limit reached')
        text = path.read_bytes().decode('utf-8')
        total += len(text.encode())
        if len(text.encode()) > 512*1024 or total > 2*1024*1024: raise ValueError('Niri config exceeds size limit')
        document = nodes(text, positions=True)
        documents[resolved] = (path, text, document); bases[resolved] = parent_resolved
        for node in document:
            if node['disabled'] or node['name'] != 'include' or not node['args']: continue
            child = included(path, node)
            if skip(child): continue
            optional = node['props'].get('optional') == 'true'
            try:
                child_exists = child.exists()
            except OSError:
                if optional: continue
                raise
            if not child_exists and optional: continue
            visit(child, depth+1)
    if root.exists(): visit(root)
    return documents


def replace(text, edits):
    for start, end, value in sorted(edits, reverse=True): text = text[:start]+value+text[end:]
    return text


def validate(root, changes, binary='niri'):
    """Adjacent staging preserves other relative paths (e.g. xkb files)."""
    temporary, documents = {}, {}
    def visit(path, depth=0):
        key = path.resolve()
        if key in documents: return
        if depth > 12 or len(documents) >= 32: raise ValueError('Niri staged include limit reached')
        text = changes[key].decode() if key in changes else path.read_bytes().decode('utf-8')
        document = nodes(text, positions=True)
        documents[key] = (path, text, document)
        for node in document:
            if node['disabled'] or node['name'] != 'include' or not node['args']: continue
            child = included(path, node)
            optional = node['props'].get('optional') == 'true'
            try:
                child_key = child.resolve()
                child_exists = child.exists()
            except (OSError, RuntimeError):
                if optional: continue
                raise
            if child_key not in changes and not child_exists and optional: continue
            visit(child, depth+1)
    import json
    try:
        visit(root)
        for key, (path, _, _) in documents.items():
            if path.parent.is_symlink() and not path.parent.exists():
                raise ValueError(f'Dangling symlink directory: {path.parent}')
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, raw = tempfile.mkstemp(prefix='.lme-validate-', suffix='.kdl', dir=path.parent)
            os.close(fd); temporary[key] = Path(raw)
        for key, (path, text, document) in documents.items():
            edits = []
            for node in document:
                if node['disabled'] or node['name'] != 'include' or not node['args']: continue
                child = included(path, node).resolve()
                if child in temporary:
                    begin, end = node['argument_spans'][0]
                    edits.append((begin, end, json.dumps(str(temporary[child]), ensure_ascii=False)))
            temporary[key].write_text(replace(text, edits))
        result = subprocess.run([str(binary), 'validate', '--config', str(temporary[root.resolve()])],
                                capture_output=True, text=True, timeout=30)
        if result.returncode: raise ValueError('Staged niri validation failed:\n'+result.stdout+result.stderr)
    finally:
        for path in temporary.values(): path.unlink(missing_ok=True)
