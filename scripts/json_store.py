#!/usr/bin/env python3
"""Bounded atomic JSON document writer (Quickshell 0.3.2 has no file-write API)."""
# SPDX-License-Identifier: AGPL-3.0-or-later
# REL: qml/services/EqualizerState.qml, scripts/storage.py::write_json
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

LIMIT = 262144


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="The document to replace atomically")
    args = parser.parse_args()
    raw = sys.stdin.buffer.readline(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Document is too large")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        raw += sys.stdin.buffer.read(LIMIT + 1 - len(raw))
        if len(raw) > LIMIT:
            raise ValueError("Document is too large")
        value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("A JSON object is required")
    target = Path(args.path).expanduser()
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError("Refusing to write through symlink path")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(target.parent), delete=False) as stream:
            temporary = stream.name
            os.chmod(temporary, 0o600)
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        raise
    print("stored", flush=True)


if __name__ == "__main__":
    main()
