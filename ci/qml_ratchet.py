#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The qmllint debt ratchet: no new findings, ever; old debt only shrinks.

  qml_ratchet.py scan  --qmllint BIN --imports DIR [--root DIR] [--out FILE]
  qml_ratchet.py check --qmllint BIN --imports DIR [--root DIR] [--baseline FILE]

`scan` runs qmllint --json over every shipped QML file and writes the baseline
fingerprint file (or prints it with --print). `check` re-runs the same scan,
then compares fingerprints against the tracked baseline and FAILS on any
finding that is not in the baseline — even when the total count went down.

Fingerprint = category + relative path + symbol/property + normalized message
(line/column, numbers and quoted names stripped), with multiplicity kept:
the same finding twice must be paid back twice. The qmllint/Qt version is part
of the baseline header; a version change is a re-baselining PR, not a silent
rewrite (the check refuses to compare across versions).

The six `disable` categories of .qmllint.ini never appear in a run (qmllint
suppresses them outright), so the baseline tracks exactly the visible-but-
ungated `info` trail; the inline `// qmllint disable` comments are counted
separately with an allowlist, so a new suppression cannot hide debt either.

Exit codes: 0 = no new findings, 1 = new findings (red), 3 = unusable input
(bad JSON, version mismatch, missing baseline) — never a silent pass.
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "ci/qml_lint_baseline.json"
# The one shipped inline suppression; each entry needs a reason in docs/CI.md.
INLINE_ALLOWLIST = {"qml/services/BluetoothState.qml": ["signal-handler-parameters"]}

VERSION_RE = re.compile(r"qmllint (\S+)")
NUMBERS_RE = re.compile(r"\d+")
INLINE_DISABLE_RE = re.compile(r"qmllint\s+disable\b(.*)")


def _parse_inline_disable(line: str) -> list[str] | None:
    match = INLINE_DISABLE_RE.search(line)
    if not match:
        return None
    tail = match.group(1).split("*/", 1)[0].strip()
    return [tok for tok in re.split(r"[\s,]+", tail) if tok]


def find_inline_disallowlist(relpath: str, text: str) -> list[str]:
    allowed = set(INLINE_ALLOWLIST.get(relpath, []))
    stray = []
    for line in text.splitlines():
        tokens = _parse_inline_disable(line)
        if tokens is None:
            continue
        if not tokens or not set(tokens).issubset(allowed):
            stray.append(line.strip())
    return stray


def qmllint_version(binary: str) -> str:
    done = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30)
    match = VERSION_RE.search(done.stdout) or VERSION_RE.search(done.stderr)
    if not match:
        raise SystemExit(f"cannot read the qmllint version from {binary!r}: {done.stdout!r} {done.stderr!r}")
    version = match.group(1)
    # A Qt5-era qmllint reports "qmllint 1.0" (observed: qt5-qtdeclarative-devel
    # 5.15.18) and syntax-checks only — it would produce a 0-finding baseline that
    # gates nothing. Refuse it the same way fedora_qmllint.sh does.
    if not version.startswith("6."):
        raise SystemExit(f"{binary} is qmllint {version}, not the Qt 6 tool — refusing a fake-green baseline; "
                         "install qt6-qtdeclarative-devel (the real binary lives under /usr/lib64/qt6/bin)")
    return version


def normalized(message: str) -> str:
    """Line/column, numbers and quoted names out: stable across line shifts."""
    message = re.sub(r"line \d+(, column \d+)?", "line N", message)
    message = NUMBERS_RE.sub("#", message)
    message = re.sub(r"'[^']*'", "'X'", message)
    message = re.sub(r'"[^"]*"', '"X"', message)
    return message.strip()


def fingerprint(category: str, relpath: str, message: str) -> str:
    return f"{category}|{relpath}|{normalized(message)}"


def extract_warnings(report) -> list[dict]:
    """Normalize qmllint --json output across Qt 6.11+ dict and legacy list schemas."""
    if isinstance(report, list):
        if not all(isinstance(entry, dict) for entry in report):
            raise ValueError("unexpected qmllint --json list entry (expected objects)")
        return report
    if isinstance(report, dict) and isinstance(report.get("files"), list):
        warnings = []
        for file_entry in report["files"]:
            if not isinstance(file_entry, dict):
                raise ValueError("unexpected qmllint --json file entry (expected object)")
            file_warnings = file_entry.get("warnings")
            if file_warnings is None:
                continue
            if not isinstance(file_warnings, list) or not all(isinstance(w, dict) for w in file_warnings):
                raise ValueError("unexpected qmllint --json warnings field (expected list of objects)")
            warnings.extend(file_warnings)
        return warnings
    raise ValueError(f"unexpected qmllint --json report shape: {type(report).__name__}")


def _lint_file(root: Path, binary: str, imports: str, relpath: str) -> list[tuple[str, str]]:
    done = subprocess.run([binary, "--json", "-", "-I", imports, str(root / relpath)],
                           capture_output=True, text=True, timeout=120)
    if not done.stdout.strip():
        raise SystemExit(f"qmllint --json produced empty stdout for {relpath}: {done.stderr[:200]}")
    try:
        report = json.loads(done.stdout)
        entries = extract_warnings(report)
    except ValueError as err:
        raise SystemExit(f"qmllint --json produced invalid JSON for {relpath}: {err}: {(done.stderr or done.stdout)[:200]}")
    results = []
    for entry in entries:
        category = (entry.get("type") or "").lower() or "unknown"
        message = entry.get("message") or ""
        results.append((fingerprint(category, relpath, message), category))
    return results


def scan(root: Path, binary: str, imports: str) -> dict:
    """One qmllint --json pass over every shipped QML file."""
    files = sorted(str(p.relative_to(root)) for p in root.glob("qml/**/*.qml"))
    files += sorted(str(p.relative_to(root)) for p in root.glob("*.qml"))
    if not files:
        raise SystemExit("no QML files found — discovery is broken")
    findings = Counter()
    categories = Counter()
    max_workers = min(8, os.cpu_count() or 4)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        for file_results in executor.map(lambda rel: _lint_file(root, binary, imports, rel), files):
            for fp, category in file_results:
                findings[fp] += 1
                categories[category] += 1
    inlines = {}
    for relpath in files:
        stray = find_inline_disallowlist(relpath, (root / relpath).read_text(errors="replace"))
        if stray:
            inlines[relpath] = stray
    return {"version": qmllint_version(binary), "files": len(files), "findings": dict(findings),
            "categories": dict(categories), "inline_disallowlist": inlines}


def check(baseline_path: Path, current: dict) -> int:
    if not baseline_path.is_file():
        print(f"FATAL: baseline {baseline_path} is missing; run `scan` first", file=sys.stderr)
        return 3
    baseline = json.loads(baseline_path.read_text())
    if baseline.get("version") != current["version"]:
        print(f"FATAL: baseline was taken with qmllint {baseline.get('version')} but the run used "
              f"{current['version']}; re-baseline in its own PR (scan + review the diff)", file=sys.stderr)
        return 3
    base = Counter(baseline.get("findings", {}))
    now = Counter(current["findings"])
    new = now - base
    fixed = base - now
    print(f"qmllint debt ratchet: baseline {sum(base.values())} findings, "
          f"new {sum(new.values())}, fixed {sum(fixed.values())}")
    for name, count in sorted(new.items()):
        print(f"  NEW: {name} x{count}")
    for name in sorted(fixed):
        print(f"  fixed: {name}")
    if new:
        print(f"FAIL: {sum(new.values())} new qmllint finding(s); pay the debt or re-baseline with a reason")
        return 1
    if current["inline_disallowlist"]:
        for relpath, rules in current["inline_disallowlist"].items():
            for rule in rules:
                print(f"  NEW inline suppression: {relpath}: {rule}")
        print("FAIL: inline `// qmllint disable` outside the allowlist (ci/qml_ratchet.py INLINE_ALLOWLIST)")
        return 1
    print("OK: no new qmllint debt")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("scan", "check"))
    ap.add_argument("--qmllint", required=True)
    ap.add_argument("--imports", required=True)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    ap.add_argument("--out", type=Path, help="where scan writes the baseline (default: --baseline)")
    args = ap.parse_args()
    current = scan(args.root, args.qmllint, args.imports)
    if args.mode == "scan":
        target = args.out or args.baseline
        target.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n")
        print(f"baseline: {sum(current['findings'].values())} findings over {current['files']} files "
              f"(qmllint {current['version']}) -> {target}")
        return 0
    return check(args.baseline, current)


if __name__ == "__main__":
    sys.exit(main())
