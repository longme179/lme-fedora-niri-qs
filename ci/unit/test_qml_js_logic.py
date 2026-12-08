"""Real-boundary unit tests for pure-JS QML logic modules executed via Node.js."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
NODE = shutil.which("node")


def _strip_qml_js_header(source):
    """Strip QML `.pragma library` and ES module import/export syntax for Node vm."""
    lines = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(".pragma "):
            continue
        if re.match(r"^(import|export)\b", stripped):
            line = re.sub(r"^\s*export\s+(default\s+)?", "", line)
            if stripped.startswith("import "):
                continue
        lines.append(line)
    return "\n".join(lines)


def _run_node(js_rel_path, expr_js):
    """Load a real QML .js module in Node.js vm and evaluate `expr_js` returning JSON."""
    if not NODE:
        raise RuntimeError("node binary is required to run QML JS logic tests")
    js_path = REPO_ROOT / js_rel_path
    cleaned = _strip_qml_js_header(js_path.read_text(encoding="utf-8"))
    harness = (
        "const vm = require('vm');\n"
        f"const src = {json.dumps(cleaned)};\n"
        "const ctx = { Math, Number, String, Array, Object, Set, JSON, Date, Error, RegExp, parseInt };\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(src, ctx);\n"
        f"const __out = vm.runInContext({json.dumps(expr_js)}, ctx);\n"
        "process.stdout.write(JSON.stringify(__out === undefined ? null : __out));\n"
    )
    proc = subprocess.run([NODE, "-e", harness], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"Node failed for {js_rel_path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


class TestLauncherSearchJs(unittest.TestCase):
    MOD = "qml/services/LauncherSearch.js"

    def test_ranking_exact_prefix_substring_keyword_and_typo(self):
        apps = [
            {"id": "a", "name": "Termite", "genericName": "", "comment": "", "keywords": []},
            {"id": "b", "name": "Terminal", "genericName": "", "comment": "", "keywords": []},
            {"id": "c", "name": "MyTerm", "genericName": "", "comment": "", "keywords": []},
            {"id": "d", "name": "Kitty", "genericName": "Terminal emulator", "comment": "", "keywords": []},
            {"id": "e", "name": "Term", "genericName": "", "comment": "", "keywords": []},
        ]
        res = _run_node(self.MOD, f"apps('term', {json.dumps(apps)}, {{}}).map(a => a.id)")
        self.assertEqual(res, ["e", "b", "a", "c", "d"])

    def test_multi_term_filtering_and_empty_usage_sort(self):
        apps = [
            {"id": "fx", "name": "Firefox", "genericName": "Web Browser", "comment": "", "keywords": ["net"]},
            {"id": "kt", "name": "Kitty", "genericName": "Terminal", "comment": "", "keywords": []},
        ]
        res = _run_node(self.MOD, f"apps('fire web', {json.dumps(apps)}, {{}}).map(a => a.id)")
        self.assertEqual(res, ["fx"])
        empty_res = _run_node(
            self.MOD,
            f"apps('', {json.dumps(apps)}, {{kt: {{score: 10, last: 5}}, fx: {{score: 1, last: 9}}}}).map(a => a.id)",
        )
        self.assertEqual(empty_res, ["kt", "fx"])

    def test_typo_tolerance_and_non_match(self):
        apps = [{"id": "fx", "name": "Firefox", "genericName": "", "comment": "", "keywords": []}]
        hit = _run_node(self.MOD, f"apps('firefpx', {json.dumps(apps)}, {{}}).map(a => a.id)")
        self.assertEqual(hit, ["fx"])
        miss = _run_node(self.MOD, f"apps('zzzzzz', {json.dumps(apps)}, {{}})")
        self.assertEqual(miss, [])


class TestKeybindsKdlJs(unittest.TestCase):
    MOD = "qml/services/KeybindsKdl.js"

    def test_parses_nodes_props_children_disabled_and_raw_strings(self):
        kdl = (
            '// line comment\n'
            'binds {\n'
            '    Mod+T hotkey-overlay-title="Terminal\\s1" { spawn "kitty"; }\n'
            '    /-Mod+Q { close-window; }\n'
            '    Mod+R { spawn (str)r#"echo "hi""#; }\n'
            '    /* nested /* block */ comment */\n'
            '    Mod+U { spawn "\\u{41}BC"; }\n'
            '}\n'
        )
        parsed = _run_node(self.MOD, f"nodes({json.dumps(kdl)})")
        self.assertEqual(len(parsed), 1)
        binds = parsed[0]
        self.assertEqual(binds["name"], "binds")
        self.assertEqual(len(binds["children"]), 4)
        self.assertEqual(binds["children"][0]["props"]["hotkey-overlay-title"], "Terminal 1")
        self.assertFalse(binds["children"][0]["disabled"])
        self.assertTrue(binds["children"][1]["disabled"])
        self.assertEqual(binds["children"][2]["children"][0]["args"], ['echo "hi"'])
        self.assertEqual(binds["children"][3]["children"][0]["args"], ["ABC"])

    def test_errors_on_unclosed_string_and_deep_nesting(self):
        err_str = _run_node(
            self.MOD,
            "(() => { try { nodes('a \"unclosed'); return ''; } catch (e) { return String(e); } })()",
        )
        self.assertIn("Unclosed string at line 1", err_str)
        deep = "{ ".join(["n"] * 35) + " }" * 34
        err_depth = _run_node(
            self.MOD,
            f"(() => {{ try {{ nodes({json.dumps(deep)}); return ''; }} catch (e) {{ return String(e); }} }})()",
        )
        self.assertEqual(err_depth, "KDL nesting is too deep")


class TestDigestJs(unittest.TestCase):
    MOD = "qml/services/Digest.js"

    def test_sha256_and_pyjson_parity_with_python_stdlib(self):
        sample = {"z": 1, "a": "café \n", "flag": True, "arr": [None, False, 42]}
        py_json = json.dumps(sample, sort_keys=True, ensure_ascii=True)
        py_hash = hashlib.sha256(py_json.encode("utf-8")).hexdigest()
        js_json = _run_node(self.MOD, f"pyJson({json.dumps(sample)})")
        js_hash = _run_node(self.MOD, f"sha256hex(pyJson({json.dumps(sample)}))")
        self.assertEqual(js_json, py_json)
        self.assertEqual(js_hash, py_hash)


class TestActionPendingJs(unittest.TestCase):
    MOD = "qml/services/ActionPending.js"

    def test_sent_received_negotiation_and_settled(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  let s = initial();"
            "  s = sent(s, 'wifiToggle');"
            "  s = sent(s, 'mute');"
            "  const bad = received(s, {acknowledged: -1, active: []});"
            "  const neg = received(s, {acknowledged: 1, active: ['bgTask']});"
            "  const after = settled(neg.state, 'mute');"
            "  return {badInvalid: bad.invalid, negInvalid: neg.invalid, "
            "          negPending: neg.state.pending, afterPending: after.pending, afterLocal: after.local};"
            "})()",
        )
        self.assertTrue(res["badInvalid"])
        self.assertFalse(res["negInvalid"])
        self.assertEqual(res["negPending"], {"bgTask": True, "mute": True})
        self.assertEqual(res["afterPending"], {"bgTask": True})
        self.assertEqual(res["afterLocal"], {})


class TestControlGridLogicJs(unittest.TestCase):
    MOD = "qml/components/ControlGridLogic.js"

    def test_pack_move_swap_and_collision_rejection(self):
        tiles = [{"id": "wifi", "cols": 2}, {"id": "bt", "cols": 1}, {"id": "mute", "cols": 1}]
        res = _run_node(
            self.MOD,
            f"(() => {{"
            f"  const tiles = {json.dumps(tiles)};"
            f"  const packed = pack(tiles, 2);"
            f"  const swapped = move(packed, tiles, 'bt', 1, 1, 2, 3);"
            f"  const blocked = move(packed, tiles, 'wifi', 0, 1, 2, 3);"
            f"  const oob = move(packed, tiles, 'wifi', 1, 0, 2, 3);"
            f"  return {{packed, swapped, blocked, oob}};"
            f"}})()",
        )
        self.assertEqual(res["packed"], [{"id": "wifi", "col": 0, "row": 0}, {"id": "bt", "col": 0, "row": 1}, {"id": "mute", "col": 1, "row": 1}])
        self.assertEqual(res["swapped"], [{"id": "wifi", "col": 0, "row": 0}, {"id": "bt", "col": 1, "row": 1}, {"id": "mute", "col": 0, "row": 1}])
        self.assertIsNone(res["blocked"])
        self.assertIsNone(res["oob"])


class TestDemoSnapshotJs(unittest.TestCase):
    MOD = "qml/services/DemoSnapshot.js"

    def test_apply_volume_wifi_and_calculator(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const s0 = initial();"
            "  const v1 = apply(s0, 'volume', {delta: 10});"
            "  const v2 = apply(v1.snapshot, 'volume', {value: 200});"
            "  const w1 = apply(v2.snapshot, 'wifiToggle', {});"
            "  const cOk = apply(w1.snapshot, 'calculate', {expression: '2 + 3 * 4'});"
            "  const cBad = apply(w1.snapshot, 'calculate', {expression: 'bad_expr'});"
            "  return {"
            "    v1: v1.snapshot.system.audio.volume,"
            "    v2: v2.snapshot.system.audio.volume,"
            "    wifiEnabled: w1.snapshot.system.network.enabled,"
            "    wifiConnected: w1.snapshot.system.network.connected,"
            "    calcOk: cOk.snapshot.calculator,"
            "    calcBadOk: cBad.result.ok"
            "  };"
            "})()",
        )
        self.assertEqual(res["v1"], 52)
        self.assertEqual(res["v2"], 100)
        self.assertFalse(res["wifiEnabled"])
        self.assertFalse(res["wifiConnected"])
        self.assertEqual(res["calcOk"]["result"], "14")
        self.assertFalse(res["calcBadOk"])


if __name__ == "__main__":
    unittest.main()
