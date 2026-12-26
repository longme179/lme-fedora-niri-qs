"""Real-boundary unit tests for pure-JS QML logic modules executed via Node.js."""
import atexit
import functools
import hashlib
import json
import os
import pathlib
import re
import select
import shutil
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
NODE = shutil.which("node")


def _parse_js_imports(source):
    """Extract QML `.import "Rel.js" as Alias` and ES relative `import` statements."""
    imports = []
    body_lines = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(".pragma "):
            continue
        qml_imp = re.match(r'^\.import\s+"([^"]+\.js)"\s+as\s+([A-Za-z_$][\w$]*)\s*;?$', stripped)
        if qml_imp:
            imports.append(("namespace", qml_imp.group(1), qml_imp.group(2)))
            continue
        es_ns = re.match(r'^import\s+\*\s+as\s+([A-Za-z_$][\w$]*)\s+from\s+["\']([^"\']+\.js)["\']\s*;?$', stripped)
        if es_ns:
            imports.append(("namespace", es_ns.group(2), es_ns.group(1)))
            continue
        es_def = re.match(r'^import\s+([A-Za-z_$][\w$]*)\s+from\s+["\']([^"\']+\.js)["\']\s*;?$', stripped)
        if es_def:
            imports.append(("namespace", es_def.group(2), es_def.group(1)))
            continue
        es_named = re.match(r'^import\s+\{([^}]+)\}\s+from\s+["\']([^"\']+\.js)["\']\s*;?$', stripped)
        if es_named:
            names = [part.strip().split()[-1] for part in es_named.group(1).split(",") if part.strip()]
            imports.append(("named", es_named.group(2), names))
            continue
        if re.match(r"^(import|export)\b", stripped):
            line = re.sub(r"^\s*export\s+(default\s+)?", "", line)
            if stripped.startswith("import "):
                continue
        body_lines.append(line)
    return imports, "\n".join(body_lines)


@functools.lru_cache(maxsize=64)
def _collect_js_bundle(js_rel_path):
    """Recursively collect cleaned JS source and import graph for `js_rel_path`."""
    # Keep normalized overlay paths without resolving symlinks out of mutation sandboxes.
    entry = pathlib.Path(os.path.normpath(str(REPO_ROOT / js_rel_path)))
    modules = {}

    def visit(path):
        key = str(path)
        if key in modules:
            return
        modules[key] = None  # cycle guard
        raw = path.read_text(encoding="utf-8")
        imports, cleaned = _parse_js_imports(raw)
        resolved_imports = []
        for kind, rel, binding in imports:
            dep = pathlib.Path(os.path.normpath(str(path.parent / rel)))
            if not dep.is_file():
                raise FileNotFoundError(f"Missing JS import {rel} from {path}")
            visit(dep)
            resolved_imports.append((kind, str(dep), binding))
        modules[key] = {"src": cleaned, "imports": resolved_imports}

    visit(entry)
    return str(entry), modules


_NODE_WORKER_SCRIPT = (
    "const vm = require('vm');\n"
    "const readline = require('readline');\n"
    "function makeGlobals() {\n"
    "  return { Math, Number, String, Array, Object, Set, Map, JSON, Date, Error, RegExp,\n"
    "           parseInt, parseFloat, isFinite, isNaN, encodeURIComponent, decodeURIComponent };\n"
    "}\n"
    "function evalJob(job) {\n"
    "  const modules = job.modules;\n"
    "  const loaded = {};\n"
    "  function loadModule(key) {\n"
    "    if (loaded[key]) return loaded[key];\n"
    "    const mod = modules[key];\n"
    "    const ctx = makeGlobals();\n"
    "    loaded[key] = ctx;\n"
    "    for (const [kind, depKey, binding] of mod.imports) {\n"
    "      const depCtx = loadModule(depKey);\n"
    "      if (kind === 'namespace') ctx[binding] = depCtx;\n"
    "      else if (kind === 'named') for (const name of binding) ctx[name] = depCtx[name];\n"
    "    }\n"
    "    vm.createContext(ctx);\n"
    "    vm.runInContext(mod.src, ctx);\n"
    "    return ctx;\n"
    "  }\n"
    "  const ctx = loadModule(job.entry);\n"
    "  const out = vm.runInContext(job.expr, ctx);\n"
    "  return out === undefined ? null : out;\n"
    "}\n"
    "const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n"
    "rl.on('line', line => {\n"
    "  if (!line) return;\n"
    "  try {\n"
    "    const value = evalJob(JSON.parse(line));\n"
    "    process.stdout.write(JSON.stringify({ ok: true, value }) + '\\n');\n"
    "  } catch (err) {\n"
    "    process.stdout.write(JSON.stringify({ ok: false, error: String(err && err.stack || err) }) + '\\n');\n"
    "  }\n"
    "});\n"
)

_NODE_WORKER = None


def _close_node_worker():
    global _NODE_WORKER
    proc = _NODE_WORKER
    _NODE_WORKER = None
    if proc is None:
        return
    try:
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=2)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=1)
        except Exception:
            pass
    finally:
        for stream in (proc.stdout, proc.stderr):
            if stream:
                try:
                    stream.close()
                except Exception:
                    pass


atexit.register(_close_node_worker)


def _get_node_worker():
    global _NODE_WORKER
    if _NODE_WORKER is None or _NODE_WORKER.poll() is not None:
        _close_node_worker()
        _NODE_WORKER = subprocess.Popen(
            [NODE, "-e", _NODE_WORKER_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
    return _NODE_WORKER


def _run_node(js_rel_path, expr_js):
    """Load a real QML .js module (with recursive imports) in a persistent Node.js vm worker."""
    if not NODE:
        raise RuntimeError("node binary is required to run QML JS logic tests")
    entry_key, modules = _collect_js_bundle(js_rel_path)
    worker = _get_node_worker()
    worker.stdin.write(json.dumps({"entry": entry_key, "modules": modules, "expr": expr_js}) + "\n")
    worker.stdin.flush()
    ready, _, _ = select.select([worker.stdout], [], [], 15)
    if not ready:
        _close_node_worker()
        raise AssertionError(f"Node worker timed out after 15s for {js_rel_path}")
    line = worker.stdout.readline()
    if not line:
        err = worker.stderr.read().strip() if worker.stderr else "node worker exited unexpectedly"
        _close_node_worker()
        raise AssertionError(f"Node failed for {js_rel_path}: {err}")
    reply = json.loads(line)
    if not reply.get("ok"):
        raise AssertionError(f"Node failed for {js_rel_path}: {reply.get('error', '')}")
    return reply["value"]


def _run_node_batch(js_rel_path, cases):
    """Evaluate a dict of `{case_name: expr_js}` in a single Node.js invocation."""
    pairs = ", ".join(f"{json.dumps(k)}: ({expr})" for k, expr in cases.items())
    return _run_node(js_rel_path, f"({{ {pairs} }})")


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
            "  const s0 = initial();"
            "  const s1 = sent(s0, 'wifiToggle');"
            "  const s2 = sent(s1, 'mute');"
            "  const s3 = sent(s2, 'mute');"
            "  const stale = settled(s3, 'mute', s2.serial);"
            "  const afterMute = settled(stale, 'mute', s3.serial);"
            "  const afterUnknown = settled(afterMute, 'nonexistent', 999);"
            "  const afterAll = settled(afterUnknown, 'wifiToggle');"
            "  let exhaustErr = '';"
            "  try { sent({serial: Number.MAX_SAFE_INTEGER, local: {}, pending: {}}, 'mute'); }"
            "  catch (e) { exhaustErr = String(e.message || e); }"
            "  return {"
            "    initState: s0,"
            "    serials: [s1.serial, s2.serial, s3.serial],"
            "    s0Untouched: Object.keys(s0.pending).length === 0,"
            "    s3Pending: s3.pending,"
            "    staleKeptMute: stale === s3 && !!stale.pending.mute,"
            "    afterMutePending: afterMute.pending,"
            "    afterMuteLocal: afterMute.local,"
            "    unknownSameRef: afterUnknown === afterMute,"
            "    afterAllPending: afterAll.pending,"
            "    afterAllLocal: afterAll.local,"
            "    exhaustErr"
            "  };"
            "})()",
        )
        self.assertEqual(res["initState"], {"serial": 0, "local": {}, "pending": {}})
        self.assertEqual(res["serials"], [1, 2, 3])
        self.assertTrue(res["s0Untouched"])
        self.assertEqual(res["s3Pending"], {"wifiToggle": True, "mute": True})
        self.assertTrue(res["staleKeptMute"])
        self.assertEqual(res["afterMutePending"], {"wifiToggle": True})
        self.assertEqual(res["afterMuteLocal"], {"wifiToggle": 1})
        self.assertTrue(res["unknownSameRef"])
        self.assertEqual(res["afterAllPending"], {})
        self.assertEqual(res["afterAllLocal"], {})
        self.assertIn("counter exhausted", res["exhaustErr"])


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
            "  const cQuery = apply(w1.snapshot, 'calculate', {query: '2 + 3 * 4'});"
            "  const cBad = apply(w1.snapshot, 'calculate', {expression: 'bad_expr'});"
            "  const lRes = apply(w1.snapshot, 'launch', {});"
            "  return {"
            "    v1: v1.snapshot.system.audio.volume,"
            "    v2: v2.snapshot.system.audio.volume,"
            "    wifiEnabled: w1.snapshot.system.network.enabled,"
            "    wifiConnected: w1.snapshot.system.network.connected,"
            "    calcOk: cOk.snapshot.calculator,"
            "    calcQuery: cQuery.snapshot.calculator,"
            "    calcBadOk: cBad.result.ok,"
            "    launchResult: lRes.result"
            "  };"
            "})()",
        )
        self.assertEqual(res["v1"], 52)
        self.assertEqual(res["v2"], 100)
        self.assertFalse(res["wifiEnabled"])
        self.assertFalse(res["wifiConnected"])
        self.assertEqual(res["calcOk"]["result"], "14")
        self.assertEqual(res["calcQuery"]["result"], "14")
        self.assertFalse(res["calcBadOk"])
        self.assertTrue(res["launchResult"]["ok"])
        self.assertEqual(res["launchResult"]["message"], "Demo mode: launch")

    def test_vpn_initial_and_apply_actions(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const s0 = initial();"
            "  const c1 = apply(s0, 'vpnConnect', {uuid: '22222222-2222-4222-8222-222222222222', allowMultiple: false});"
            "  const c2 = apply(c1.snapshot, 'vpnConnect', {uuid: '11111111-1111-4111-8111-111111111111', allowMultiple: true});"
            "  const dAll = apply(c2.snapshot, 'vpnDisconnectAll', {});"
            "  const sp = apply(dAll.snapshot, 'vpnApplySplit', {"
            "    uuid: '22222222-2222-4222-8222-222222222222', mode: 'split',"
            "    cidrs: ['10.8.0.0/24'], domains: ['lab.local'], blockIpv6: true"
            "  });"
            "  const tsOff = apply(sp.snapshot, 'vpnTailscaleToggle', {up: false});"
            "  const tsExit = apply(tsOff.snapshot, 'vpnTailscaleExitNode', {nodeId: 'node-1', allowLan: false, acceptRoutes: true});"
            "  const ks = apply(tsExit.snapshot, 'vpnKillSwitch', {mode: 'strict'});"
            "  const appOn = apply(ks.snapshot, 'vpnAppSplitApply', {mode: 'bypass'});"
            "  const appOff = apply(appOn.snapshot, 'vpnAppSplitClear', {});"
            "  const wg = apply(appOff.snapshot, 'vpnWgStats', {iface: 'wg-work'});"
            "  return {"
            "    initVpn: {ready: s0.vpn.ready, activeCount: s0.vpn.activeCount, activeNames: s0.vpn.activeNames, profiles: s0.vpn.profiles.length, ks: s0.vpn.killSwitchActive},"
            "    c1Names: c1.snapshot.vpn.activeNames,"
            "    c2Count: c2.snapshot.vpn.activeCount,"
            "    dAllCount: dAll.snapshot.vpn.activeCount,"
            "    ovpnSplit: sp.snapshot.vpn.profiles[1].split,"
            "    tsOff: {running: tsOff.snapshot.vpn.tailscale.running, state: tsOff.snapshot.vpn.tailscale.backendState},"
            "    tsExit: {id: tsExit.snapshot.vpn.tailscale.exitNodeId, allowLan: tsExit.snapshot.vpn.tailscale.allowLan, node1Active: tsExit.snapshot.vpn.tailscale.exitNodes[0].active},"
            "    ks: {active: ks.snapshot.vpn.killSwitchActive, mode: ks.snapshot.vpn.killSwitchMode},"
            "    appSplitOn: appOn.snapshot.vpn.appSplitActive,"
            "    appSplitOff: appOff.snapshot.vpn.appSplitActive,"
            "    wgStats: wg.snapshot.vpn.wgStats"
            "  };"
            "})()",
        )
        self.assertEqual(res["initVpn"], {"ready": True, "activeCount": 1, "activeNames": ["wg-work"], "profiles": 2, "ks": False})
        self.assertEqual(res["c1Names"], ["ovpn-lab"])
        self.assertEqual(res["c2Count"], 2)
        self.assertEqual(res["dAllCount"], 0)
        self.assertEqual(res["ovpnSplit"], {"mode": "split", "cidrs": ["10.8.0.0/24"], "domains": ["lab.local"], "blockIpv6": True})
        self.assertEqual(res["tsOff"], {"running": False, "state": "Stopped"})
        self.assertEqual(res["tsExit"], {"id": "node-1", "allowLan": False, "node1Active": True})
        self.assertEqual(res["ks"], {"active": True, "mode": "strict"})
        self.assertTrue(res["appSplitOn"])
        self.assertFalse(res["appSplitOff"])
        self.assertEqual(res["wgStats"], {"interface": "wg-work", "listenPort": 51820, "peers": []})


class TestNightLightModelJs(unittest.TestCase):
    MOD = "qml/services/NightLightModel.js"

    def test_clock_solar_and_desired_state_wrapping(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return String(e); } };"
            "  const now23 = new Date(2026, 5, 21, 23, 30);"
            "  const now02 = new Date(2026, 5, 21, 2, 0);"
            "  const now12 = new Date(2026, 5, 21, 12, 0);"
            "  const now06 = new Date(2026, 5, 21, 6, 0);"
            "  const prefsWrap = {nightLightEnabled: true, nightLightMode: 'schedule', nightLightStart: '22:00', nightLightEnd: '06:00'};"
            "  const prefsDay = {nightLightEnabled: true, nightLightMode: 'schedule', nightLightStart: '08:00', nightLightEnd: '18:00'};"
            "  const prefsSunset = {nightLightEnabled: true, nightLightMode: 'sunset', nightLightStart: '20:00', nightLightEnd: '06:00'};"
            "  const times = solarTimes(now12, 51.5074, -0.1278);"
            "  const sunsetState = desiredState(prefsSunset, {latitude: 51.5074, longitude: -0.1278}, now12);"
            "  return {"
            "    m0: clockMinutes('00:00'),"
            "    mMax: clockMinutes('23:59'),"
            "    badTime: catchMsg(() => clockMinutes('24:00')),"
            "    badLat: catchMsg(() => solarTimes(now12, 91, 0)),"
            "    polarErr: catchMsg(() => solarTimes(new Date(2026, 5, 21, 12, 0), 89, 0)),"
            "    solarOrdered: times.length === 2 && times[0].getTime() < times[1].getTime(),"
            "    wrap23: desiredState(prefsWrap, null, now23)[0],"
            "    wrap02: desiredState(prefsWrap, null, now02)[0],"
            "    wrap12: desiredState(prefsWrap, null, now12)[0],"
            "    wrap06: desiredState(prefsWrap, null, now06)[0],"
            "    day12: desiredState(prefsDay, null, now12)[0],"
            "    manualOff: desiredState({nightLightEnabled: false, nightLightMode: 'manual', nightLightStart: '00:00', nightLightEnd: '01:00'}, null, now12)[0],"
            "    noPlaceErr: catchMsg(() => desiredState(prefsSunset, null, now12)),"
            "    sunsetHasTimes: /^\\d\\d:\\d\\d$/.test(sunsetState[1]) && /^\\d\\d:\\d\\d$/.test(sunsetState[2])"
            "  };"
            "})()",
        )
        self.assertEqual(res["m0"], 0)
        self.assertEqual(res["mMax"], 1439)
        self.assertEqual(res["badTime"], "Use a time in HH:MM format")
        self.assertEqual(res["badLat"], "Invalid sunset coordinates")
        self.assertIn("No sunrise or sunset today", res["polarErr"])
        self.assertTrue(res["solarOrdered"])
        self.assertTrue(res["wrap23"])
        self.assertTrue(res["wrap02"])
        self.assertFalse(res["wrap12"])
        self.assertFalse(res["wrap06"])
        self.assertTrue(res["day12"])
        self.assertFalse(res["manualOff"])
        self.assertIn("Waiting for location", res["noPlaceErr"])
        self.assertTrue(res["sunsetHasTimes"])


class TestNetworkPlansJs(unittest.TestCase):
    MOD = "qml/services/NetworkPlans.js"

    def test_selection_hotspot_plan_tokens_and_bus_epoch(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return String(e); } };"
            "  const srv = 'a'.repeat(64);"
            "  const uWifi = '11111111-1111-1111-1111-111111111111';"
            "  const uAp = '22222222-2222-2222-2222-222222222222';"
            "  const uWg = '33333333-3333-3333-3333-333333333333';"
            "  const devW = '/org/freedesktop/NetworkManager/Devices/1';"
            "  const devE = '/org/freedesktop/NetworkManager/Devices/2';"
            "  const actPath = '/org/freedesktop/NetworkManager/ActiveConnection/5';"
            "  const model = {"
            "    serverId: srv,"
            "    devices: ["
            "      {id: devW, interface: 'wlan0', kind: 'wifi', state: 100, connected: true, managed: true, ap: true, radio: true, activePath: actPath, activeUuid: uWifi, connection: 'Home', carrier: null},"
            "      {id: devE, interface: 'eth0', kind: 'ethernet', state: 20, connected: false, managed: true, ap: false, radio: true, activePath: '', activeUuid: '', connection: '', carrier: false}"
            "    ],"
            "    profiles: ["
            "      {uuid: uWifi, name: 'Home', kind: 'wifi', compatible: [devW], settings: {}},"
            "      {uuid: uAp, name: 'Hotspot', kind: 'hotspot', mode: 'ap', security: 'wpa-psk', compatible: [devW], settings: {'ipv4.method': 'shared'}},"
            "      {uuid: uWg, name: 'VPN', kind: 'wireguard', interface: 'wg0', compatible: ['virtual/' + uWg], settings: {}}"
            "    ],"
            "    active: [{uuid: uWifi, deviceId: devW, interface: 'wlan0', path: actPath, state: 'activated'}]"
            "  };"
            "  const apReq = {uuid: uAp, serverId: srv, deviceId: devW};"
            "  const hp = hotspotPlan(model, apReq);"
            "  validate('networkHotspotStart', {uuid: uAp, serverId: srv, deviceId: devW, confirmed: true, planToken: hp.token});"
            "  const startPlan = planChange('networkHotspotStart', {uuid: uAp, serverId: srv, deviceId: devW, confirmed: true, planToken: hp.token}, model);"
            "  const wgPlan = planChange('networkConnect', {uuid: uWg, serverId: srv, deviceId: 'virtual/' + uWg}, model);"
            "  const alreadyPlan = planChange('networkConnect', {uuid: uWifi, serverId: srv, deviceId: devW}, model);"
            "  const downPlan = planChange('networkDisconnect', {uuid: uWifi, serverId: srv, deviceId: devW, activePath: actPath}, model);"
            "  return {"
            "    tokenLen: hp.token.length,"
            "    disconnectWifi: hp.disconnectWifi,"
            "    startArgs: startPlan.args,"
            "    wgArgs: wgPlan.args,"
            "    already: alreadyPlan.already,"
            "    downArgs: downPlan.args,"
            "    staleTokenErr: catchMsg(() => planChange('networkHotspotStart', {uuid: uAp, serverId: srv, deviceId: devW, confirmed: true, planToken: 'b'.repeat(64)}, model)),"
            "    unconfirmedErr: catchMsg(() => validate('networkHotspotStart', {uuid: uAp, serverId: srv, deviceId: devW, confirmed: false, planToken: hp.token})),"
            "    busOwner: busIdentity('{\"type\":\"s\",\"data\":[\":1.42\"]}'),"
            "    epochLen: epochId('0123456789abcdef0123456789abcdef', ':1.42').length,"
            "    badEpochErr: catchMsg(() => epochId('bad', ':1.42'))"
            "  };"
            "})()",
        )
        self.assertEqual(res["tokenLen"], 64)
        self.assertTrue(res["disconnectWifi"])
        self.assertEqual(res["startArgs"], ["connection", "up", "uuid", "22222222-2222-2222-2222-222222222222", "ifname", "wlan0"])
        self.assertEqual(res["wgArgs"], ["connection", "up", "uuid", "33333333-3333-3333-3333-333333333333"])
        self.assertTrue(res["already"])
        self.assertEqual(res["downArgs"], ["connection", "down", "apath", "/org/freedesktop/NetworkManager/ActiveConnection/5"])
        self.assertIn("review a fresh warning", res["staleTokenErr"])
        self.assertIn("confirm the hotspot warning", res["unconfirmedErr"])
        self.assertEqual(res["busOwner"], ":1.42")
        self.assertEqual(res["epochLen"], 64)
        self.assertEqual(res["badEpochErr"], "NetworkManager identity is unavailable")


class TestNetworkModelJs(unittest.TestCase):
    MOD = "qml/services/NetworkModel.js"

    def test_nmcli_parsing_safe_error_and_inventory(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return String(e); } };"
            "  const u1 = '11111111-1111-1111-1111-111111111111';"
            "  const devRaw = ["
            "    'GENERAL.DEVICE:wlan0',"
            "    'GENERAL.DBUS-PATH:/org/freedesktop/NetworkManager/Devices/1',"
            "    'GENERAL.TYPE:wifi',"
            "    'GENERAL.STATE:100 (connected)',"
            "    'GENERAL.NM-MANAGED:yes',"
            "    'GENERAL.CON-UUID:' + u1,"
            "    'GENERAL.CON-PATH:/org/freedesktop/NetworkManager/ActiveConnection/1',"
            "    'GENERAL.CONNECTION:My\\\\:Net',"
            "    'WIFI-PROPERTIES.AP:yes',"
            "    'CONNECTIONS.AVAILABLE-CONNECTIONS[1]:' + u1 + ' | MyNet',"
            "    'IP4.ADDRESS[1]:192.168.1.10/24'"
            "  ].join('\\n');"
            "  const listRaw = u1 + ':802-11-wireless:My\\\\:Net:wlan0:activated:/org/freedesktop/NetworkManager/ActiveConnection/1:--\\n';"
            "  const detailRaw = ["
            "    'connection.uuid:' + u1,"
            "    'connection.id:MyNet',"
            "    'connection.type:802-11-wireless',"
            "    '802-11-wireless.mode:ap',"
            "    '802-11-wireless-security.key-mgmt:wpa-psk',"
            "    'ipv4.method:shared'"
            "  ].join('\\n');"
            "  const rows = connections(listRaw);"
            "  const inv = inventory('s'.repeat(64), devRaw, rows, detailRaw, 'enabled:enabled\\n');"
            "  return {"
            "    split: splitNmcli('a\\\\:b:c\\\\'),"
            "    kvLegacy: keyValue('k:v\\\\:al'),"
            "    kvModern: keyValue('k:v:al'),"
            "    errSecret: safeError('No password provided'),"
            "    errAuth: safeError('Not authorized to control networking'),"
            "    errTimeout: safeError('Operation timed out'),"
            "    badUuid: catchMsg(() => uuid('not-a-uuid')),"
            "    badPath: catchMsg(() => path('/bad/path', 'Devices')),"
            "    devCount: inv.devices.length,"
            "    profKind: inv.profiles[0].kind,"
            "    activeCount: inv.active.length,"
            "    compatLen: inv.profiles[0].compatible.length"
            "  };"
            "})()",
        )
        self.assertEqual(res["split"], ["a:b", "c\\"])
        self.assertEqual(res["kvLegacy"], ["k", "v:al"])
        self.assertEqual(res["kvModern"], ["k", "v:al"])
        self.assertIn("credentials", res["errSecret"])
        self.assertIn("denied permission", res["errAuth"])
        self.assertIn("timed out", res["errTimeout"])
        self.assertEqual(res["badUuid"], "Invalid saved connection UUID")
        self.assertEqual(res["badPath"], "Invalid NetworkManager object identity")
        self.assertEqual(res["devCount"], 1)
        self.assertEqual(res["profKind"], "hotspot")
        self.assertEqual(res["activeCount"], 1)
        self.assertEqual(res["compatLen"], 1)


class TestAudioDeviceModelJs(unittest.TestCase):
    MOD = "qml/services/AudioDeviceModel.js"

    def test_normalize_selection_route_plan_and_bounds(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return String(e); } };"
            "  const info = {server_string: 'unix:/run/user/1000/pulse/native', cookie: 'abcd:1234', server_name: 'PulseAudio (on PipeWire)'};"
            "  const cards = [{index: 1, name: 'alsa_card.pci', properties: {'object.serial': 10, 'device.description': 'Built-in Audio'}, profiles: {off: {description: 'Off', available: true}, stereo: {description: 'Stereo', available: true}, broken: {description: 'Broken', available: 'no'}}, active_profile: 'stereo'}];"
            "  const sinks = [{index: 2, name: 'sink.stereo', card: 1, description: 'Speakers', properties: {'object.serial': '20'}, ports: [{name: 'analog', description: 'Analog', availability: 'yes'}], active_port: 'analog'}];"
            "  const sources = [];"
            "  const streams = [{index: 5, sink: 2, properties: {'object.serial': 50, 'application.name': 'Firefox', 'media.name': 'Music'}}];"
            "  const m = normalize(info, cards, sinks, sources, streams);"
            "  const selProf = selection(m, 'audioProfile', {serverId: m.serverId, cardId: m.cards[0].id, profile: 'off'});"
            "  const selRoute = selection(m, 'audioRoute', {serverId: m.serverId, streamId: m.streams[0].id, sinkId: m.sinks[0].id});"
            "  const unavailErr = catchMsg(() => selection(m, 'audioProfile', {serverId: m.serverId, cardId: m.cards[0].id, profile: 'broken'}));"
            "  const overErr = catchMsg(() => normalize(info, new Array(129).fill({}), [], [], []));"
            "  const pwObjects = ["
            "    {type: 'PipeWire:Interface:Core', info: {cookie: 0xabcd1234}},"
            "    {type: 'PipeWire:Interface:Node', id: 77, info: {props: {'object.serial': 50, 'media.class': 'Stream/Output/Audio'}}},"
            "    {type: 'PipeWire:Interface:Node', id: 88, info: {props: {'object.serial': 20, 'media.class': 'Audio/Sink'}}}"
            "  ];"
            "  const rp = routePlan(info, pwObjects, '50', '20');"
            "  const obsTrue = observed([{index: 5, sink: 2, properties: {'object.serial': 50}}], {group: 'streams', id: m.streams[0].id, argv: ['move-sink-input', '5', '2']});"
            "  return {"
            "    sidLen: m.serverId.length,"
            "    cardId: m.sinks[0].cardId === m.cards[0].id,"
            "    sinkId: m.streams[0].sinkId === m.sinks[0].id,"
            "    profArgv: selProf.argv,"
            "    routeArgv: selRoute.argv,"
            "    unavailErr,"
            "    overErr,"
            "    rp,"
            "    obsTrue"
            "  };"
            "})()",
        )
        self.assertEqual(res["sidLen"], 64)
        self.assertTrue(res["cardId"])
        self.assertTrue(res["sinkId"])
        self.assertEqual(res["profArgv"], ["set-card-profile", "1", "off"])
        self.assertEqual(res["routeArgv"], ["move-sink-input", "5", "2"])
        self.assertEqual(res["unavailErr"], "This audio option is unavailable")
        self.assertIn("exceeds 128", res["overErr"])
        self.assertEqual(res["rp"], [77, "20"])
        self.assertTrue(res["obsTrue"])


class TestDisplayModelJs(unittest.TestCase):
    MOD = "qml/services/DisplayModel.js"

    def test_normalized_outputs_and_mode_formatting(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const raw = {"
            "    'eDP-1': {make: 'BOE', model: 'Panel', current_mode: 0, modes: [{width: 1920, height: 1080, refresh_rate: 59999.7 ? 60000 : 60000}, {width: -1, height: 1080, refresh_rate: 60000}], logical: {scale: 1.5, x: 0, y: 0, width: 1280, height: 720}},"
            "    'DP-1': {make: 'Dell', model: '', current_mode: null, modes: [{width: 2560, height: 1440, refresh_rate: 144002}]}"
            "  };"
            "  const out = normalizedOutputs(raw);"
            "  return {"
            "    nullOut: normalizedOutputs(null),"
            "    arrOut: normalizedOutputs([]),"
            "    g60: gFormat(59.99999),"
            "    g144: gFormat(144.0002),"
            "    names: out.map(o => o.name),"
            "    dpEnabled: out[0].enabled,"
            "    dpLabel: out[0].modes[0].label,"
            "    edpEnabled: out[1].enabled,"
            "    edpDesc: out[1].description,"
            "    edpModes: out[1].modes.length,"
            "    dpScale: out[0].scale"
            "  };"
            "})()",
        )
        self.assertIsNone(res["nullOut"])
        self.assertIsNone(res["arrOut"])
        self.assertEqual(res["g60"], "60")
        self.assertEqual(res["g144"], "144")
        self.assertEqual(res["names"], ["DP-1", "eDP-1"])
        self.assertFalse(res["dpEnabled"])
        self.assertEqual(res["dpLabel"], "2560 × 1440 · 144.002 Hz")
        self.assertTrue(res["edpEnabled"])
        self.assertEqual(res["edpDesc"], "BOE Panel")
        self.assertEqual(res["edpModes"], 1)
        self.assertEqual(res["dpScale"], 1)

    def test_current_mode_index_survives_malformed_prefix(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const raw = {"
            "    'DP-2': {"
            "      make: 'LG', model: 'OLED', current_mode: 1,"
            "      modes: [{width: 0, height: 1080, refresh_rate: 60000}, {width: 2560, height: 1440, refresh_rate: 120000}],"
            "      logical: {scale: 1, x: 0, y: 0, width: 2560, height: 1440}"
            "    }"
            "  };"
            "  const out = normalizedOutputs(raw);"
            "  return {enabled: out[0].enabled, cur: out[0].current, count: out[0].modes.length};"
            "})()",
        )
        self.assertTrue(res["enabled"])
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["cur"]["width"], 2560)
        self.assertEqual(res["cur"]["refresh"], 120000)


class TestNiriModelJs(unittest.TestCase):
    MOD = "qml/services/NiriModel.js"

    def test_state_machine_and_malformed_event_invalidation(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const rBad = fromReads('nope', []);"
            "  const rGood = fromReads([{id: 2, idx: 2, output: 'eDP-1'}, {id: 1, idx: 1, output: 'DP-1'}], [{id: 10, is_focused: false}]);"
            "  let s = initial();"
            "  s = connect(s);"
            "  const beforeSeed = snapshot(s);"
            "  s = seed(s, rGood);"
            "  s = applyLine(s, JSON.stringify({ConfigLoaded: {}}));"
            "  const validAfterIgnored = s.valid;"
            "  s = feed(s, JSON.stringify({WorkspaceActivated: {id: 1, focused: true}}) + '\\n' + JSON.stringify({WindowOpenedOrChanged: {window: {id: 11, is_focused: true}}}) + '\\n');"
            "  const snap = snapshot(s);"
            "  const sBadJson = applyLine(Object.assign({}, s), '{bad json');"
            "  const sUnknown = applyLine(Object.assign({}, s), JSON.stringify({MysteryEvent: {}}));"
            "  const sClosed = close(Object.assign({}, s));"
            "  return {"
            "    badAvail: rBad.available,"
            "    sortedOutputs: rGood.workspaces.map(w => w.output),"
            "    beforeSeed,"
            "    validAfterIgnored,"
            "    focusedWs: snap.workspaces.find(w => w.id === 1).is_focused,"
            "    winIds: snap.windows.map(w => w.id),"
            "    win10Focused: snap.windows.find(w => w.id === 10).is_focused,"
            "    badJsonValid: sBadJson.valid,"
            "    unknownValid: sUnknown.valid,"
            "    closedStreaming: sClosed.streaming || sClosed.valid"
            "  };"
            "})()",
        )
        self.assertFalse(res["badAvail"])
        self.assertEqual(res["sortedOutputs"], ["DP-1", "eDP-1"])
        self.assertIsNone(res["beforeSeed"])
        self.assertTrue(res["validAfterIgnored"])
        self.assertTrue(res["focusedWs"])
        self.assertEqual(res["winIds"], [10, 11])
        self.assertFalse(res["win10Focused"])
        self.assertFalse(res["badJsonValid"])
        self.assertFalse(res["unknownValid"])
        self.assertFalse(res["closedStreaming"])

    def test_niri_model_resolve_screen_behavior(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const s0 = { name: 'eDP-1' };"
            "  const s1 = { name: 'DP-2' };"
            "  const dead = { name: 'HDMI-A-1' };"
            "  const screens = [s0, s1];"
            "  const wsDp2 = [{ id: 1, output: 'eDP-1', is_active: true, is_focused: false }, { id: 2, output: 'DP-2', is_active: true, is_focused: true }];"
            "  const wsNone = [{ id: 1, output: 'eDP-1', is_active: true, is_focused: false }];"
            "  const wsUnknown = [{ id: 3, output: 'DP-9', is_active: true, is_focused: true }];"
            "  return {"
            "    focusedDp2: focusedOutput(wsDp2),"
            "    focusedNone: focusedOutput(wsNone),"
            "    focusedInvalid: focusedOutput(null),"
            "    preferLive: resolveScreen(screens, s0, wsDp2) === s0,"
            "    preferNullFollowsFocused: resolveScreen(screens, null, wsDp2) === s1,"
            "    preferDeadFollowsFocused: resolveScreen(screens, dead, wsDp2) === s1,"
            "    noFocusedFallsBackZero: resolveScreen(screens, null, wsNone) === s0,"
            "    unknownOutputFallsBackZero: resolveScreen(screens, null, wsUnknown) === s0,"
            "    emptyScreensNull: resolveScreen([], s0, wsDp2) === null,"
            "    nullScreensNull: resolveScreen(null, s0, wsDp2) === null"
            "  };"
            "})()",
        )
        self.assertEqual(res["focusedDp2"], "DP-2")
        self.assertEqual(res["focusedNone"], "")
        self.assertEqual(res["focusedInvalid"], "")
        self.assertTrue(res["preferLive"])
        self.assertTrue(res["preferNullFollowsFocused"])
        self.assertTrue(res["preferDeadFollowsFocused"])
        self.assertTrue(res["noFocusedFallsBackZero"])
        self.assertTrue(res["unknownOutputFallsBackZero"])
        self.assertTrue(res["emptyScreensNull"])
        self.assertTrue(res["nullScreensNull"])


class TestKeybindsModelJs(unittest.TestCase):
    MOD = "qml/services/KeybindsModel.js"

    def test_include_chain_ordering_limits_and_errors(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const files = {"
            "    '/home/u/.config/niri/config.kdl': 'binds { Mod+A { spawn \"a\"; } }\\ninclude \"sub/inc.kdl\"\\n/-include \"skip.kdl\"\\nbinds { Mod+C hotkey-overlay-title=\"Third\" { close-window; } }',"
            "    '/home/u/.config/niri/sub/inc.kdl': 'binds { Mod+B { spawn \"b\"; } }\\ninclude \"../config.kdl\"\\ninclude \"missing.kdl\"'"
            "  };"
            "  let st = start('~/.config/niri/config.kdl', '/home/u');"
            "  while (true) {"
            "    const p = nextRead(st);"
            "    if (!p) break;"
            "    if (p in files) st = ingest(st, files[p]);"
            "    else st = ingestError(st, 'ENOENT');"
            "  }"
            "  const done = finish(st);"
            "  let rootErr = start('/missing/config.kdl', '/home/u');"
            "  rootErr = ingestError(rootErr, 'ENOENT');"
            "  const rootDone = finish(rootErr);"
            "  return {"
            "    keys: done.bindings.map(b => b.key),"
            "    titles: done.bindings.map(b => b.title),"
            "    errors: done.errors,"
            "    rootErrors: rootDone.errors"
            "  };"
            "})()",
        )
        self.assertEqual(res["keys"], ["Mod+A", "Mod+B", "Mod+C"])
        self.assertEqual(res["titles"], ["spawn a", "spawn b", "Third"])
        self.assertEqual(res["errors"], ["missing.kdl: File could not be read"])
        self.assertTrue(res["rootErrors"][0].startswith("Niri config not found"))


class TestNativeCacheJs(unittest.TestCase):
    MOD = "qml/services/NativeCache.js"

    def test_reference_caching_window_icons_and_network_dedupe(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  let fontCalls = 0, iconCalls = 0;"
            "  const f1 = cachedFontFamilies(() => { fontCalls++; return ['Inter']; });"
            "  const f2 = cachedFontFamilies(() => { fontCalls++; return ['Mono']; });"
            "  const s1 = stable('k', {a: 1});"
            "  const s2 = stable('k', {a: 1});"
            "  const s3 = stable('k', {a: 2});"
            "  const i1 = cachedAppIcon('firefox', k => { iconCalls++; return '/icons/' + k; });"
            "  const i2 = cachedAppIcon('firefox', k => { iconCalls++; return '/other/' + k; });"
            "  const apps = [{id: 'org.mozilla.firefox.desktop', icon: 'fx'}];"
            "  const wi = cachedWindowIcon('org.mozilla.firefox', apps, x => 'resolved:' + x);"
            "  const n1 = dedupeNetwork({available: true, enabled: true, connected: true, wifiConnected: true, ssid: 'Home', device: 'wlan0', strength: 70, networks: [], saved: []});"
            "  const n2 = dedupeNetwork({available: true, enabled: true, connected: true, wifiConnected: true, ssid: 'Home', device: 'wlan0', strength: 75, networks: [], saved: []});"
            "  const n3 = dedupeNetwork({available: true, enabled: true, connected: true, wifiConnected: true, ssid: 'Home', device: 'wlan0', strength: 90, networks: [], saved: []});"
            "  return {"
            "    fontCalls, fSame: f1 === f2,"
            "    stableSame: s1 === s2, stableUpdated: s1 !== s3 && s3.a === 2,"
            "    iconCalls, i1, iSame: i1 === i2,"
            "    wi,"
            "    netJitterDeduped: n1 === n2,"
            "    netBigChange: n1 !== n3 && n3.strength === 90"
            "  };"
            "})()",
        )
        self.assertEqual(res["fontCalls"], 1)
        self.assertTrue(res["fSame"])
        self.assertTrue(res["stableSame"])
        self.assertTrue(res["stableUpdated"])
        self.assertEqual(res["iconCalls"], 1)
        self.assertEqual(res["i1"], "/icons/firefox")
        self.assertTrue(res["iSame"])
        self.assertEqual(res["wi"], "resolved:fx")
        self.assertTrue(res["netJitterDeduped"])
        self.assertTrue(res["netBigChange"])


class TestPeripheralIdentityJs(unittest.TestCase):
    MOD = "qml/services/PeripheralIdentity.js"

    def test_percentage_identity_and_kind(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  p0: percentage(0), p100: percentage(100), pNeg: percentage(-1), pOver: percentage(101), pStr: percentage('50'),"
            "  idDash: identity('aa-bb-cc-dd-ee-ff', 'fb'), idUnder: identity('11_22_33_44_55_66', 'fb'), idBad: identity('bad', 'fb'),"
            "  kHead: kind('Sony Headphones'), kEar: kind('Pixel Earbuds'), kMouse: kind('MX Mouse'), kKb: kind('Keychron Keyboard'), kOther: kind('Gamepad')"
            "}))()",
        )
        self.assertEqual(res["p0"], 0)
        self.assertEqual(res["p100"], 100)
        self.assertIsNone(res["pNeg"])
        self.assertIsNone(res["pOver"])
        self.assertIsNone(res["pStr"])
        self.assertEqual(res["idDash"], "bluetooth:AA:BB:CC:DD:EE:FF")
        self.assertEqual(res["idUnder"], "bluetooth:11:22:33:44:55:66")
        self.assertEqual(res["idBad"], "fb")
        self.assertEqual(res["kHead"], "headphones")
        self.assertEqual(res["kEar"], "headphones")
        self.assertEqual(res["kMouse"], "mouse")
        self.assertEqual(res["kKb"], "keyboard")
        self.assertEqual(res["kOther"], "device")


class TestWallpaperModelJs(unittest.TestCase):
    MOD = "qml/services/WallpaperModel.js"

    def test_query_args_plan_and_advance_choices(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return e.message || String(e); } };"
            "  const qOut = Array.from(queryOutputs('eDP-1: 1920x1080, scale: 1\\nns: DP-1: 2560x1440, currently displaying: image: /w/a.png'));"
            "  const qImg = queryImages('ns: DP-1: 2560x1440, currently displaying: image: /w/a.png');"
            "  const prefs = {animations: true, wallpaperTransition: 'fade', wallpaperResize: 'crop', wallpaperFilter: 'Lanczos3', wallpaperFillColor: '#112233', wallpaperTransitionFps: 60, wallpaperTransitionDuration: 1, wallpaperTransitionAngle: 45, wallpaperTransitionPosition: 'center', wallpaperTransitionBezier: '.5,0,.5,1', wallpaperTransitionWave: '20,20', wallpaper: '/w/a.png', wallpaperOutputs: {'DP-1': '/w/b.png'}, wallpaperPlaylistEnabled: true, wallpaperPlaylist: ['/w/a.png', '/w/b.png', '/w/c.png'], wallpaperPlaylistInterval: 300};"
            "  const argsFade = imageArguments('/w/a.png', prefs, true);"
            "  const argsNoAnim = imageArguments('/w/a.png', prefs, false);"
            "  const st0 = {connected: null, applied: {}, signature: null, cursor: null, deadline: null, remaining: null, wasPaused: false, retryAt: 0};"
            "  const p1 = plan(st0, prefs, ['eDP-1', 'DP-1'], 1000, false);"
            "  p1.state.applied['DP-1'] = '/w/b.png';"
            "  const pPaused = plan(p1.state, prefs, ['eDP-1', 'DP-1'], 1100, true);"
            "  const pAdvance = plan(p1.state, prefs, ['eDP-1', 'DP-1'], 1400, false);"
            "  const adv = advanceChoices(prefs, 'eDP-1', ['eDP-1', '/w/b.png', '/w/a.png'], '/w/a.png', false);"
            "  return {"
            "    qOut, qImg, argsFadeHasDur: argsFade.includes('--transition-duration'), argsNoAnimNone: argsNoAnim[3],"
            "    restoreJob: p1.job, pausedRemaining: pPaused.state.remaining, advanceJob: pAdvance.job,"
            "    advChoices: adv.choices,"
            "    badOutErr: catchMsg(() => outputName('bad/name', false)),"
            "    emptyListErr: catchMsg(() => advanceChoices({wallpaperPlaylist: []}, 'eDP-1', null, '', false))"
            "  };"
            "})()",
        )
        self.assertEqual(res["qOut"], ["eDP-1", "DP-1"])
        self.assertEqual(res["qImg"], {"DP-1": "/w/a.png"})
        self.assertTrue(res["argsFadeHasDur"])
        self.assertEqual(res["argsNoAnimNone"], "none")
        self.assertEqual(res["restoreJob"], {"kind": "restore", "outputs": ["DP-1"]})
        self.assertEqual(res["pausedRemaining"], 200)
        self.assertEqual(res["advanceJob"], {"kind": "advance", "output": ""})
        self.assertEqual(res["advChoices"], ["/w/c.png", "/w/b.png"])
        self.assertEqual(res["badOutErr"], "Choose a valid display name")
        self.assertEqual(res["emptyListErr"], "The playlist has no available images")

    def test_transitions_match_python_awww_catalog(self):
        import wallpaper

        res = _run_node(self.MOD, "TRANSITIONS.slice()")
        self.assertEqual(set(res), set(wallpaper.TRANSITIONS))
        self.assertIn("center", res)
        self.assertIn("any", res)
        self.assertIn("none", res)


class TestWeatherModelJs(unittest.TestCase):
    MOD = "qml/services/WeatherModel.js"

    def test_location_search_and_forecast_normalization(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return e.message || String(e); } };"
            "  const loc = location({name: '  Paris ', country: 'FR', latitude: 48.8566141, longitude: 2.3522219});"
            "  const badLoc = location({name: 'Paris', latitude: 95, longitude: 0});"
            "  const det = detectLocation({success: true, city: 'Tokyo', country: 'JP', latitude: 35.6762, longitude: 139.6503});"
            "  const search = normalizeSearch({results: [{name: 'Portland', admin1: 'Oregon', country: 'US', latitude: 45.5, longitude: -122.6}]});"
            "  const fc = normalizeForecast({current: {temperature_2m: 20, weather_code: 0}, daily: {time: ['2026-01-01'], temperature_2m_min: [10], temperature_2m_max: [22], precipitation_probability_max: [5]}}, 'fahrenheit', 123);"
            "  return {"
            "    loc, badLoc, detCity: det.name, searchName: search[0].name,"
            "    fcCond: fc.condition, fcUnit: fc.unit, fcWindUnit: fc.windUnit, fcDays: fc.daily.length,"
            "    badDetectErr: catchMsg(() => detectLocation({success: false})),"
            "    noTempErr: catchMsg(() => normalizeForecast({current: {}}, 'celsius', 0))"
            "  };"
            "})()",
        )
        self.assertEqual(res["loc"], {"name": "Paris", "country": "FR", "latitude": 48.856614, "longitude": 2.352222})
        self.assertIsNone(res["badLoc"])
        self.assertEqual(res["detCity"], "Tokyo")
        self.assertEqual(res["searchName"], "Portland, Oregon")
        self.assertEqual(res["fcCond"], "Clear sky")
        self.assertEqual(res["fcUnit"], "°F")
        self.assertEqual(res["fcWindUnit"], "mph")
        self.assertEqual(res["fcDays"], 1)
        self.assertIn("Automatic location is unavailable", res["badDetectErr"])
        self.assertEqual(res["noTempErr"], "The weather service returned no valid temperature.")


class TestLyricsModelJs(unittest.TestCase):
    MOD = "qml/services/LyricsModel.js"

    def test_lrc_parse_utf8_bytes_track_and_slug(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const catchMsg = fn => { try { fn(); return ''; } catch (e) { return e.message || String(e); } };"
            "  const lrc = '\\ufeff[offset:+500]\\n[00:10.50]Line A\\n[00:10.50]Trans A\\n[00:05.00]Intro';"
            "  const parsed = parse(lrc);"
            "  const plainRes = result('Just plain\\n[ar:Artist]\\ntext', 'local', false);"
            "  const instRes = result('', 'local', true);"
            "  const tr = track({title: ' Song ', artist: 'Artist', duration: 180.4, online: true});"
            "  const slug = cacheSlug({title: 'A/B', artist: 'C', album: 'D', duration: 10});"
            "  return {"
            "    bytesAscii: byteLength('abc'), bytesEmoji: byteLength('🎵'),"
            "    synced: parsed.synced, times: parsed.lines.map(l => l.time), firstGrouped: parsed.lines[1].text,"
            "    plainStatus: plainRes.status, plainText: plainRes.plain,"
            "    instStatus: instRes.status,"
            "    trackDur: tr.duration, trackTitle: tr.title,"
            "    slug,"
            "    badDurErr: catchMsg(() => track({duration: 90000}))"
            "  };"
            "})()",
        )
        self.assertEqual(res["bytesAscii"], 3)
        self.assertEqual(res["bytesEmoji"], 4)
        self.assertTrue(res["synced"])
        self.assertEqual(res["times"], [4.5, 10])
        self.assertEqual(res["firstGrouped"], "Line A\nTrans A")
        self.assertEqual(res["plainStatus"], "ready")
        self.assertEqual(res["plainText"], "Just plain\ntext")
        self.assertEqual(res["instStatus"], "instrumental")
        self.assertEqual(res["trackDur"], 180)
        self.assertEqual(res["trackTitle"], "Song")
        self.assertEqual(res["slug"], "A%2FB~C~D~10")
        self.assertEqual(res["badDurErr"], "Invalid duration")


class TestEqualizerModelJs(unittest.TestCase):
    MOD = "qml/services/EqualizerModel.js"

    def test_normalize_daemon_line_validators_and_saved_view(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const def = defaultState();"
            "  const line = 'set 5 7 5 2 1 0 0 0 1 2 0.25 1 0 balanced 0 1';"
            "  const parsed = stateFromDaemonLine(line);"
            "  const args = daemonSetArgs(parsed);"
            "  const sv = savedView(def, parsed);"
            "  return {"
            "    normValid: normalize(def) !== null,"
            "    normOutOfRange: normalize(Object.assign({}, def, {b1: 13})),"
            "    bandErr: bandError(11),"
            "    gainErr: gainError(-13),"
            "    balErr: balanceError(2),"
            "    flagErr: flagError('yes'),"
            "    dynErr: dynamicsError('turbo'),"
            "    preset: parsed.preset,"
            "    mono: parsed.mono,"
            "    dyneq: parsed.dyneq,"
            "    argsPrefix: args.slice(0, 5),"
            "    svPreset: sv.preset,"
            "    svDyn: sv.dynamics,"
            "    badLine: stateFromDaemonLine('set 1 2')"
            "  };"
            "})()",
        )
        self.assertTrue(res["normValid"])
        self.assertIsNone(res["normOutOfRange"])
        self.assertNotEqual(res["bandErr"], "")
        self.assertNotEqual(res["gainErr"], "")
        self.assertNotEqual(res["balErr"], "")
        self.assertNotEqual(res["flagErr"], "")
        self.assertNotEqual(res["dynErr"], "")
        self.assertEqual(res["preset"], "Bass")
        self.assertTrue(res["mono"])
        self.assertTrue(res["dyneq"])
        self.assertEqual(res["argsPrefix"], ["serpantinum-audio", "ctl", "set", "5", "7"])
        self.assertEqual(res["svPreset"], "Flat")
        self.assertEqual(res["svDyn"], "balanced")
        self.assertIsNone(res["badLine"])


class TestGlassNestingJs(unittest.TestCase):
    MOD = "qml/components/GlassNesting.js"

    def test_nest_level_counts_glass_strata_and_stops_at_boundary(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const root = {parent: null, children: []};"
            "  const outerGlass = {isGlassFill: true, allowed: true};"
            "  const innerGlass = {isGlassFill: true, allowed: true};"
            "  const disallowed = {isGlassFill: true, allowed: false};"
            "  const mid = {parent: root, children: [innerGlass, disallowed]};"
            "  const leaf = {parent: mid, children: []};"
            "  const carrier = {parent: mid, children: [leaf]};"
            "  mid.children.push(carrier);"
            "  root.children.push(outerGlass, mid);"
            "  return {"
            "    toNull: nestLevel(leaf, null),"
            "    toRoot: nestLevel(leaf, root),"
            "    toMid: nestLevel(leaf, mid)"
            "  };"
            "})()",
        )
        self.assertEqual(res["toNull"], 2)
        self.assertEqual(res["toRoot"], 1)
        self.assertEqual(res["toMid"], 0)

    def test_glass_nesting_find_parking_hosts_js_behavior(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const win = { children: [] };"
            "  const slide = { parent: win, isSlideLoader: true, dormant: false };"
            "  const pageSlot = { parent: slide, isPageHostSlot: true, pageParked: true };"
            "  const innerSlide = { parent: pageSlot, isSlideLoader: true, dormant: false };"
            "  const leaf = { parent: innerSlide };"
            "  const res1 = findParkingHosts(leaf, win);"
            "  const plainLeaf = { parent: win };"
            "  const res2 = findParkingHosts(plainLeaf, win);"
            "  return {"
            "    foundPage: res1.page === pageSlot,"
            "    foundSlide: res1.slide === innerSlide,"
            "    plainPageNull: res2.page === null,"
            "    plainSlideNull: res2.slide === null"
            "  };"
            "})()",
        )
        self.assertEqual(
            res,
            {"foundPage": True, "foundSlide": True, "plainPageNull": True, "plainSlideNull": True},
        )


class TestJellyGeometryJs(unittest.TestCase):
    MOD = "qml/components/JellyGeometry.js"

    def test_vertex_warp_outline_and_scanline_strips(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const id = warp({x: 50, y: 50}, 100, 100, 0, true, false);"
            "  const pts = outline(100, 80, [16, 16, 16, 16]);"
            "  const bands = strips(pts, 100, 80);"
            "  const empty = strips([], 100, 80);"
            "  const stretched = vertex(0.5, 0, 0.5, true, false);"
            "  const bounded = vertex(0.5, 0, 0.5, true, true);"
            "  return {"
            "    idX: Math.round(id.x), idY: Math.round(id.y),"
            "    ptsLen: pts.length,"
            "    bandsLen: bands.length,"
            "    bandsInBounds: bands.every(b => b.x >= 0 && b.y >= 0 && b.x + b.width <= 100 && b.y + b.height <= 80 && b.width > 0 && b.height > 0),"
            "    empty,"
            "    boundedSmaller: bounded.x < stretched.x"
            "  };"
            "})()",
        )
        self.assertEqual(res["idX"], 50)
        self.assertEqual(res["idY"], 50)
        self.assertGreater(res["ptsLen"], 40)
        self.assertGreater(res["bandsLen"], 0)
        self.assertTrue(res["bandsInBounds"])
        self.assertEqual(res["empty"], [])
        self.assertTrue(res["boundedSmaller"])

    def test_flat_warp_and_strips_match_legacy_exact_output(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  function mapped(pt, m) { return { x: m[0] + pt.x * m[2] + pt.y * m[4], y: m[1] + pt.x * m[3] + pt.y * m[5] }; }"
            "  const cases = ["
            "    { w: 420, h: 560, radii: [24, 24, 24, 24], strain: 0.35, horiz: true, bounded: false, m0: [0, 0, 1, 0, 0, 1], fm: [40, 28, 0.98, 0, 0, 0.98] },"
            "    { w: 380, h: 640, radii: [20, 12, 24, 16], strain: -0.42, horiz: false, bounded: true, m0: [12, -8, 1, 0, 0, 1], fm: [120, 60, 1, 0, 0, 1] },"
            "    { w: 300, h: 200, radii: [28, 28, 28, 28], strain: 0.0, horiz: true, bounded: false, m0: [0, 0, 1, 0, 0, 1], fm: [-20, 15, 1, 0, 0, 1] },"
            "    { w: 500, h: 400, radii: [0, 24, 0, 24], strain: 0.25, horiz: false, bounded: false, m0: [5, 5, 1, 0, 0, 1], fm: [1600, 700, 1, 0, 0, 1] }"
            "  ];"
            "  let allMatch = true, maxCoordDiff = 0; const details = [];"
            "  const scratch = new Float64Array(512);"
            "  for (const c of cases) {"
            "    const legacyOutline = outline(c.w, c.h, c.radii);"
            "    const flatOutline = outlineFlat(c.w, c.h, c.radii);"
            "    if (flatOutline.length !== legacyOutline.length * 2) { allMatch = false; details.push('len'); }"
            "    for (let i = 0; i < legacyOutline.length; ++i) {"
            "      maxCoordDiff = Math.max(maxCoordDiff, Math.abs(flatOutline[i * 2] - legacyOutline[i].x), Math.abs(flatOutline[i * 2 + 1] - legacyOutline[i].y));"
            "    }"
            "    const legacyWarped = legacyOutline.map(pt => mapped(warp(mapped(pt, c.m0), c.w, c.h, c.strain, c.horiz, c.bounded), c.fm));"
            "    const legacyBands = strips(legacyWarped, 1920, 1080);"
            "    const count = warpContourFlat(flatOutline, [c.m0], [[c.strain, c.horiz, c.bounded, c.w, c.h]], c.fm, scratch);"
            "    const flatBands = stripsFlat(scratch, count, 1920, 1080);"
            "    if (JSON.stringify(legacyBands) !== JSON.stringify(flatBands)) { allMatch = false; details.push({ l: legacyBands.length, f: flatBands.length }); }"
            "  }"
            "  const k1 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2000, true, false, 400, 500]], [100.1, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);"
            "  const k2 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2004, true, false, 400, 500]], [100.2, 50.2, 1.0001, 0, 0, 1.0], 1920, 1080);"
            "  const k3 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2150, true, false, 400, 500]], [100.1, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);"
            "  const k4 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2000, true, false, 400, 500]], [102.0, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);"
            "  return { allMatch, maxCoordDiff, details, subpixelSameKey: k1 === k2, strainChangesKey: k1 !== k3, translateChangesKey: k1 !== k4 };"
            "})()",
        )
        self.assertTrue(res["allMatch"], f"Strip mismatch: {res['details']}")
        self.assertLess(res["maxCoordDiff"], 1e-12)
        self.assertTrue(res["subpixelSameKey"])
        self.assertTrue(res["strainChangesKey"])
        self.assertTrue(res["translateChangesKey"])


class TestShellIconPathsJs(unittest.TestCase):
    MOD = "qml/components/ShellIconPaths.js"

    def test_icon_lookup_and_fallbacks(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  power: icon('power'),"
            "  weatherSun: icon('weather-sun'),"
            "  weatherUnknown: icon('weather-hail-mystery'),"
            "  shield: icon('shield'),"
            "  shieldCheck: icon('shield-check'),"
            "  shieldAlert: icon('shield-alert'),"
            "  fallback: icon('nonexistent-icon'),"
            "  empty: icon('')"
            "}))()",
        )
        self.assertTrue(len(res["power"]["stroke"]) > 0)
        self.assertTrue(len(res["weatherSun"]["stroke"]) > 0)
        self.assertNotEqual(res["weatherUnknown"]["stroke"], res["fallback"]["stroke"])
        self.assertIn("M 6.5 16.5", res["weatherUnknown"]["stroke"])
        self.assertTrue(len(res["shield"]["stroke"]) > 0)
        self.assertEqual(res["shield"]["fill"], "")
        self.assertNotEqual(res["shield"]["stroke"], res["fallback"]["stroke"])
        self.assertTrue(len(res["shieldCheck"]["stroke"]) > 0)
        self.assertNotEqual(res["shieldCheck"]["stroke"], res["shield"]["stroke"])
        self.assertTrue(len(res["shieldAlert"]["stroke"]) > 0)
        self.assertTrue(len(res["shieldAlert"]["fill"]) > 0)
        self.assertEqual(res["fallback"], res["empty"])
        self.assertIn("M 5 17", res["fallback"]["stroke"])


class TestFontCatalogJs(unittest.TestCase):
    MOD = "qml/services/FontCatalog.js"

    def test_clean_families_defaults_installed_and_subweight_detection(self):
        raw = [
            ".Hidden Font",
            "Cantarell",
            "Cantarell Extra Bold",
            "Cantarell Light",
            "Roboto",
            "Roboto Black",
            "JetBrainsMono Nerd Font Mono",
            "JetBrainsMono Nerd Font Mono ExtraBold",
            "Adwaita Mono",
            "Inter Variable",
        ]
        res = _run_node(
            self.MOD,
            f"(() => {{"
            f"  const raw = {json.dumps(raw)};"
            f"  return {{"
            f"    cleaned: cleanFamilies(raw),"
            f"    monoFedora: defaultMono(raw),"
            f"    monoFallback: defaultMono(['Cantarell']),"
            f"    bodyHit: defaultBody(raw),"
            f"    bodyFallback: defaultBody(['Adwaita Mono']),"
            f"    instExact: isInstalled('cantarell', raw),"
            f"    instMissing: isInstalled('NonExistentFont', raw),"
            f"    instGeneric: isInstalled('monospace', raw),"
            f"    subHit: subWeightReplacement('Cantarell Extra Bold', raw),"
            f"    subMiss: subWeightReplacement('Cantarell', raw),"
            f"  }};"
            f"}})()",
        )
        self.assertEqual(
            res["cleaned"],
            ["Adwaita Mono", "Cantarell", "Inter Variable", "JetBrainsMono Nerd Font Mono", "Roboto"],
        )
        self.assertEqual(res["monoFedora"], "JetBrainsMono Nerd Font Mono")
        self.assertEqual(res["monoFallback"], "monospace")
        self.assertEqual(res["bodyHit"], "Roboto")
        self.assertEqual(res["bodyFallback"], "sans-serif")
        self.assertTrue(res["instExact"])
        self.assertFalse(res["instMissing"])
        self.assertTrue(res["instGeneric"])
        self.assertEqual(res["subHit"], "Cantarell")
        self.assertEqual(res["subMiss"], "")

    def test_editorial_serif_and_sans_priority_and_fallbacks(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  serifCopernicus: defaultEditorialSerif(['FreeSerif', 'Copernicus', 'Aptos Serif']),"
            "  serifNewsreader: defaultEditorialSerif(['Aptos Serif', 'Newsreader']),"
            "  serifSource4Var: defaultEditorialSerif(['Source Serif 4', 'Source Serif 4 Variable', 'Literata']),"
            "  serifSource4: defaultEditorialSerif(['Literata', 'Source Serif 4', 'Noto Serif']),"
            "  serifLiterata: defaultEditorialSerif(['Aptos Serif', 'Noto Serif', 'Literata']),"
            "  serifNotoOverAptos: defaultEditorialSerif(['Aptos Serif', 'Noto Serif']),"
            "  serifAptos: defaultEditorialSerif(['FreeSerif', 'Aptos Serif', 'Inter']),"
            "  serifFallback: defaultEditorialSerif(['Inter', 'Roboto']),"
            "  sansStyrene: defaultEditorialSans(['Roboto', 'Inter', 'StyreneB']),"
            "  sansInter: defaultEditorialSans(['Roboto', 'Inter Variable', 'Cantarell']),"
            "  sansFallback: defaultEditorialSans(['Aptos Serif']),"
            "}))()",
        )
        self.assertEqual(res["serifCopernicus"], "Copernicus")
        self.assertEqual(res["serifNewsreader"], "Newsreader")
        self.assertEqual(res["serifSource4Var"], "Source Serif 4 Variable")
        self.assertEqual(res["serifSource4"], "Source Serif 4")
        self.assertEqual(res["serifLiterata"], "Literata")
        self.assertEqual(res["serifNotoOverAptos"], "Noto Serif")
        self.assertEqual(res["serifAptos"], "Aptos Serif")
        self.assertEqual(res["serifFallback"], "serif")
        self.assertEqual(res["sansStyrene"], "StyreneB")
        self.assertEqual(res["sansInter"], "Inter Variable")
        self.assertEqual(res["sansFallback"], "sans-serif")


class TestVpnModelJs(unittest.TestCase):
    MOD = "qml/services/VpnModel.js"

    def test_inspect_config_text_wireguard_and_openvpn_secret_redaction(self):
        wg_conf = (
            "[Interface]\n"
            "PrivateKey = WG_SUPER_SECRET_PRIVATE_KEY\n"
            "Address = 10.42.0.2/24\n"
            "DNS = 10.42.0.1, 1.1.1.1\n"
            "ListenPort = 51820\n"
            "MTU = 1420\n"
            "[Peer]\n"
            "PublicKey = pubkey1234\n"
            "PresharedKey = WG_SUPER_SECRET_PSK\n"
            "Endpoint = vpn.example.com:51820\n"
            "AllowedIPs = 10.42.0.0/16, 192.168.50.0/24\n"
        )
        ovpn_conf = (
            "client\n"
            "dev tun\n"
            "proto udp\n"
            "remote vpn.example.com 1194 udp\n"
            "data-ciphers AES-256-GCM\n"
            "dhcp-option DNS 10.8.0.1\n"
            "secret ta.key\n"
            "<key>\n"
            "OVPN_PRIVATE_KEY_MATERIAL\n"
            "</key>\n"
            "<cert>\n"
            "OVPN_CERT_MATERIAL\n"
            "</cert>\n"
        )
        res = _run_node(
            self.MOD,
            f"(() => ({{"
            f"  wgOk: inspectConfigText('/tmp/wg-work.conf', {json.dumps(wg_conf)}),"
            f"  wgTooLong: inspectConfigText('/tmp/too-long-interface.conf', {json.dumps(wg_conf)}),"
            f"  wgNoIface: inspectConfigText('wg0.conf', '[Peer]\\nEndpoint = 1.2.3.4:51820\\n'),"
            f"  ovpnOk: inspectConfigText('office-vpn.ovpn', {json.dumps(ovpn_conf)}),"
            f"  ovpnNoRemote: inspectConfigText('bad.ovpn', 'client\\ndev tun\\n'),"
            f"  badExt: inspectConfigText('profile.txt', 'hello')"
            f"}}))()",
        )
        wg_ok = res["wgOk"]
        self.assertTrue(wg_ok["valid"])
        self.assertEqual(wg_ok["kind"], "wireguard")
        self.assertEqual(wg_ok["name"], "wg-work")
        self.assertEqual(wg_ok["endpoint"], "vpn.example.com:51820")
        self.assertEqual(wg_ok["allowedIps"], ["10.42.0.0/16", "192.168.50.0/24"])
        self.assertEqual(wg_ok["dns"], ["10.42.0.1", "1.1.1.1"])
        self.assertEqual(wg_ok["listenPort"], "51820")
        self.assertEqual(wg_ok["mtu"], "1420")
        self.assertNotIn("WG_SUPER_SECRET_PRIVATE_KEY", json.dumps(wg_ok))
        self.assertNotIn("WG_SUPER_SECRET_PSK", json.dumps(wg_ok))

        self.assertFalse(res["wgTooLong"]["valid"])
        self.assertEqual(res["wgTooLong"]["kind"], "wireguard")
        self.assertIn("15", res["wgTooLong"]["error"])
        self.assertFalse(res["wgNoIface"]["valid"])

        ovpn_ok = res["ovpnOk"]
        self.assertTrue(ovpn_ok["valid"])
        self.assertEqual(ovpn_ok["kind"], "openvpn")
        self.assertEqual(ovpn_ok["remote"], ["vpn.example.com 1194 udp"])
        self.assertEqual(ovpn_ok["proto"], "udp")
        self.assertEqual(ovpn_ok["dev"], "tun")
        self.assertEqual(ovpn_ok["cipher"], "AES-256-GCM")
        self.assertEqual(ovpn_ok["dns"], ["10.8.0.1"])
        self.assertNotIn("OVPN_PRIVATE_KEY_MATERIAL", json.dumps(ovpn_ok))
        self.assertNotIn("OVPN_CERT_MATERIAL", json.dumps(ovpn_ok))
        self.assertNotIn("ta.key", json.dumps(ovpn_ok))

        self.assertFalse(res["ovpnNoRemote"]["valid"])
        self.assertFalse(res["badExt"]["valid"])

    def test_cidr_domain_split_config_and_ipv6_leak(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const fullIgnore = {active: true, settings: {'ipv4.never-default': 'no', 'ipv6.method': 'ignore'}};"
            "  const fullDisabled = {active: true, settings: {'ipv4.never-default': 'no', 'ipv6.method': 'disabled'}};"
            "  const splitAuto = {active: true, settings: {'ipv4.never-default': 'yes', 'ipv4.routes': '10.42.0.0/16, bad/cidr', 'ipv4.dns-search': '~Corp.Internal, ~.', 'ipv6.method': 'auto'}};"
            "  return {"
            "    v4Ok: validateCidr('10.42.0.0/16'),"
            "    v6Ok: validateCidr('FD00:1::/64'),"
            "    badOctet: validateCidr('999.1.1.1/24'),"
            "    badPrefix: validateCidr('10.0.0.1/33'),"
            "    domOk: validateDomain('~Corp.Internal'),"
            "    domRoot: validateDomain('.'),"
            "    domBad: validateDomain('bad domain!'),"
            "    splitParsed: parseSplitConfig(splitAuto),"
            "    leakActiveIgnore: detectIpv6Leak(fullIgnore, true),"
            "    leakInactiveIgnore: detectIpv6Leak(fullIgnore, false),"
            "    leakDisabled: detectIpv6Leak(fullDisabled, true),"
            "    leakSplit: detectIpv6Leak(splitAuto, true)"
            "  };"
            "})()",
        )
        self.assertEqual(res["v4Ok"], {"valid": True, "value": "10.42.0.0/16", "family": "ipv4", "error": ""})
        self.assertEqual(res["v6Ok"], {"valid": True, "value": "fd00:1::/64", "family": "ipv6", "error": ""})
        self.assertFalse(res["badOctet"]["valid"])
        self.assertFalse(res["badPrefix"]["valid"])
        self.assertEqual(res["domOk"], {"valid": True, "value": "corp.internal", "error": ""})
        self.assertEqual(res["domRoot"], {"valid": True, "value": ".", "error": ""})
        self.assertFalse(res["domBad"]["valid"])
        self.assertEqual(
            res["splitParsed"],
            {"mode": "split", "cidrs": ["10.42.0.0/16"], "domains": ["corp.internal"], "blockIpv6": False},
        )
        self.assertTrue(res["leakActiveIgnore"])
        self.assertFalse(res["leakInactiveIgnore"])
        self.assertFalse(res["leakDisabled"])
        self.assertFalse(res["leakSplit"])

    def test_parse_tailscale_status(self):
        payload = json.dumps({
            "BackendState": "Running",
            "Self": {"DNSName": "fedora.tailnet.ts.net.", "TailscaleIPs": ["100.64.0.10"]},
            "MagicDNSSuffix": "tailnet.ts.net",
            "AcceptRoutes": True,
            "ExitNodeStatus": {"ID": "node-1", "LANAccess": True},
            "Peer": {
                "p1": {"ID": "node-1", "DNSName": "exit-sgp.tailnet.ts.net.", "TailscaleIPs": ["100.64.0.2"], "Online": True, "ExitNode": True, "ExitNodeOption": True},
                "p2": {"ID": "node-2", "HostName": "exit-nyc", "TailscaleIPs": ["100.64.0.3"], "Online": False, "ExitNode": False, "ExitNodeOption": True},
                "p3": {"ID": "node-3", "HostName": "laptop", "TailscaleIPs": ["100.64.0.4"], "Online": True},
            },
        })
        res = _run_node(
            self.MOD,
            f"(() => ({{"
            f"  ok: parseTailscaleStatus({json.dumps(payload)}),"
            f"  empty: parseTailscaleStatus(''),"
            f"  bad: parseTailscaleStatus('{{not-json')"
            f"}}))()",
        )
        ok = res["ok"]
        self.assertTrue(ok["installed"])
        self.assertTrue(ok["running"])
        self.assertEqual(ok["selfName"], "fedora.tailnet.ts.net")
        self.assertEqual(ok["selfIps"], ["100.64.0.10"])
        self.assertEqual(ok["magicDns"], "tailnet.ts.net")
        self.assertEqual(ok["exitNodeId"], "node-1")
        self.assertTrue(ok["allowLan"])
        self.assertTrue(ok["acceptRoutes"])
        self.assertEqual(ok["peerCount"], 3)
        self.assertEqual(len(ok["exitNodes"]), 2)
        self.assertTrue(ok["exitNodes"][0]["active"])
        self.assertFalse(ok["exitNodes"][1]["active"])

        for bad in (res["empty"], res["bad"]):
            self.assertFalse(bad["installed"])
            self.assertFalse(bad["running"])
            self.assertEqual(bad["backendState"], "Stopped")
            self.assertEqual(bad["peerCount"], 0)
            self.assertEqual(bad["exitNodes"], [])

    def test_multi_country_helpers_and_app_slice_resolution(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  flagJp: countryFlag('jp'),"
            "  flagBad: countryFlag('???'),"
            "  norm: normalizeSlotKey('country:NL'),"
            "  inferJp: inferCountryCode('jp-tyo-wg-001.conf'),"
            "  inferUs: inferCountryCode('US-FREE#12.ovpn'),"
            "  inferCustom: inferCountryCode('custom-office.conf'),"
            "  sliceJp: resolveAppSlice('firefox.desktop', 'inclusive', {'firefox.desktop': {enabled: true, country: 'jp'}}, []),"
            "  sliceOff: resolveAppSlice('firefox.desktop', 'inclusive', {'firefox.desktop': {enabled: false, country: 'jp'}}, ['firefox.desktop']),"
            "  sliceLegacy: resolveAppSlice('steam.desktop', 'inclusive', {}, ['steam.desktop']),"
            "  sliceBypass: resolveAppSlice('steam.desktop', 'bypass', {}, ['steam.desktop']),"
            "  slots: buildActiveCountrySlots("
            "    [{uuid: 'u-jp', name: 'lme-vpngate-jp', interface: 'tun0', dns: []}, {uuid: 'u-nl', name: 'lme-riseup-nl', interface: 'tun1', dns: ['10.42.0.1']}, {uuid: 'u-bad', name: 'lme-bad-de', interface: 'wlo1', dns: []}],"
            "    [{profileUuid: 'u-jp', countryCode: 'JP', label: 'Japan'}, {profileUuid: 'u-nl', countryCode: 'NL', label: 'Netherlands'}, {profileUuid: 'u-bad', countryCode: 'DE', label: 'Germany'}],"
            "    'nl'"
            "  ),"
            "  resolvedTun: resolveTunnelInterface("
            "    {kind: 'vpn', interface: 'wlo1', activeIp4: ['10.42.0.53/21']},"
            "    {wlo1: {ip4: ['192.168.1.207/24']}, tun0: {ip4: ['10.42.0.53/21']}},"
            "    {}"
            "  )"
            "}))()",
        )
        self.assertEqual(res["flagJp"], "🇯🇵")
        self.assertEqual(res["flagBad"], "🌐")
        self.assertEqual(res["norm"], "nl")
        self.assertEqual(res["inferJp"], "JP")
        self.assertEqual(res["inferUs"], "US")
        self.assertEqual(res["inferCustom"], "")
        self.assertEqual(res["sliceJp"], "app-lme_vpn_c_jp.slice")
        self.assertEqual(res["sliceOff"], "")
        self.assertEqual(res["sliceLegacy"], "app-lme_vpn_c_default.slice")
        self.assertEqual(res["sliceBypass"], "app-lme_vpn_bypass.slice")
        self.assertEqual(res["resolvedTun"], "tun0")
        by_key = {s["key"]: s for s in res["slots"]}
        self.assertEqual(by_key["jp"]["iface"], "tun0")
        self.assertEqual(by_key["nl"]["iface"], "tun1")
        self.assertEqual(by_key["nl"]["dns"], "10.42.0.1")
        self.assertEqual(by_key["default"]["iface"], "tun1")
        self.assertNotIn("de", by_key)


class TestVpnPlansJs(unittest.TestCase):
    MOD = "qml/services/VpnPlans.js"

    def test_connect_disconnect_split_tailscale_and_helper_plans(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  single: connectArgs('uuid-target', ['uuid-a', 'uuid-target', 'uuid-b'], false),"
            "  multi: connectArgs('uuid-target', ['uuid-a'], true),"
            "  discUuid: disconnectArgs('11111111-1111-4111-8111-111111111111'),"
            "  discApath: disconnectArgs('/org/freedesktop/NetworkManager/ActiveConnection/9'),"
            "  splitFull: splitModifyArgs('u1', 'wireguard', {mode: 'full', blockIpv6: true}),"
            "  splitCustom: splitModifyArgs('u1', 'wireguard', {mode: 'split', cidrs: ['10.42.0.0/16', 'fd00::/64', 'bad'], domains: ['corp.internal', '~lab.local', '.'], blockIpv6: false}),"
            "  tsUp: tailscaleToggleArgs(true),"
            "  tsDown: tailscaleToggleArgs(false),"
            "  tsExit: tailscaleExitNodeArgs('node-1', true, false),"
            "  helper: helperCommand('killswitch-on', ['--iface', 'wg0']),"
            "  helperSplitFull: helperCommand('split-apply', {mode: 'bypass', uid: 1000, iface: 'wg0'}),"
            "  helperSplitMin: helperCommand('split-apply', {mode: 'vpn-only', uid: 0, iface: ''}),"
            "  helperKsEp: helperCommand('killswitch-on', {iface: 'wg0', allowLan: false, allowTailscale: true, endpointIp: '203.0.113.10', endpointPort: 51820}),"
            "  helperKsNoEp: helperCommand('killswitch-on', {iface: 'wg0', endpointIp: '', endpointPort: 0})"
            "}))()",
        )
        self.assertEqual(res["single"]["disconnectUuids"], ["uuid-a", "uuid-b"])
        self.assertEqual(
            res["single"]["commands"],
            [
                ["nmcli", "connection", "down", "uuid", "uuid-a"],
                ["nmcli", "connection", "down", "uuid", "uuid-b"],
                ["nmcli", "connection", "up", "uuid", "uuid-target"],
            ],
        )
        self.assertEqual(res["multi"]["disconnectUuids"], [])
        self.assertEqual(res["multi"]["commands"], [["nmcli", "connection", "up", "uuid", "uuid-target"]])

        self.assertEqual(res["discUuid"], ["nmcli", "connection", "down", "uuid", "11111111-1111-4111-8111-111111111111"])
        self.assertEqual(res["discApath"], ["nmcli", "connection", "down", "apath", "/org/freedesktop/NetworkManager/ActiveConnection/9"])

        self.assertEqual(
            res["splitFull"],
            [
                "nmcli", "connection", "modify", "uuid", "u1",
                "ipv4.never-default", "no", "ipv4.routes", "", "ipv4.dns-search", "~.",
                "ipv4.dns-priority", "-50", "ipv6.method", "disabled",
            ],
        )
        self.assertEqual(
            res["splitCustom"],
            [
                "nmcli", "connection", "modify", "uuid", "u1",
                "ipv4.never-default", "yes", "ipv4.routes", "10.42.0.0/16",
                "ipv4.dns-search", "~corp.internal,~lab.local",
                "ipv4.dns-priority", "50", "ipv6.method", "auto",
            ],
        )
        self.assertEqual(res["tsUp"], ["tailscale", "up"])
        self.assertEqual(res["tsDown"], ["tailscale", "down"])
        self.assertEqual(
            res["tsExit"],
            ["tailscale", "set", "--exit-node=node-1", "--exit-node-allow-lan-access=true", "--accept-routes=false"],
        )
        self.assertEqual(
            res["helper"],
            ["pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn", "killswitch-on", "--iface", "wg0"],
        )
        self.assertEqual(
            res["helperSplitFull"],
            [
                "pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn",
                "split-apply", "--mode", "bypass", "--uid", "1000", "--iface", "wg0",
            ],
        )
        self.assertEqual(
            res["helperSplitMin"],
            [
                "pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn",
                "split-apply", "--mode", "vpn-only",
            ],
        )
        self.assertEqual(
            res["helperKsEp"],
            [
                "pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn",
                "killswitch-on", "--iface", "wg0", "--no-allow-lan", "--allow-tailscale",
                "--endpoint-ip", "203.0.113.10", "--endpoint-port", "51820",
            ],
        )
        self.assertEqual(
            res["helperKsNoEp"],
            [
                "pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn",
                "killswitch-on", "--iface", "wg0",
            ],
        )

    def test_helper_install_command_resolves_and_quotes_checkout_path(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  plain: helperInstallCommand('/opt/clones/lme-fedora-niri-qs/scripts/install-vpn-helper.sh'),"
            "  spaces: helperInstallCommand('/opt/My Repos/lme shell/scripts/install-vpn-helper.sh'),"
            "  quote: helperInstallCommand(\"/opt/bob's shell/scripts/install-vpn-helper.sh\"),"
            "  empty: helperInstallCommand(''),"
            "}))()",
        )
        self.assertEqual(
            res["plain"],
            "sudo bash /opt/clones/lme-fedora-niri-qs/scripts/install-vpn-helper.sh --install",
        )
        self.assertEqual(
            res["spaces"],
            "sudo bash '/opt/My Repos/lme shell/scripts/install-vpn-helper.sh' --install",
        )
        self.assertEqual(
            res["quote"],
            "sudo bash '/opt/bob'\\''s shell/scripts/install-vpn-helper.sh' --install",
        )
        self.assertEqual(
            res["empty"],
            "sudo bash scripts/install-vpn-helper.sh --install",
        )

    def test_multi_country_helper_and_preset_commands(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  multi: helperCommand('multi-split-apply', {slots: [{key: 'jp', iface: 'tun0'}, {key: 'nl', iface: 'tun1', dns: '10.42.0.1'}], uid: 1000, failClosed: true, blockIpv6: true}),"
            "  rec: helperCommand('reconcile', {uid: 1000}),"
            "  sync: appSyncCommand('/opt/shell/scripts/vpn_app_sync.py', '/opt/shell/scripts/lme-vpn-run', 'inclusive', {'steam.desktop': {enabled: true, country: 'nl'}}),"
            "  fetch: presetCommand('/opt/shell/scripts/vpn_presets.py', 'fetch', {provider: 'vpngate', limit: 25}),"
            "  imp: presetCommand('/opt/shell/scripts/vpn_presets.py', 'import-preset', {provider: 'riseup', country: 'NL', location: 'Amsterdam', excludeHost: 'dead-1'}),"
            "  harden: inclusiveHardenArgs('11111111-1111-4111-8111-111111111111')"
            "}))()",
        )
        self.assertEqual(
            res["multi"],
            [
                "pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn",
                "multi-split-apply", "--slot", "jp:tun0", "--slot", "nl:tun1@10.42.0.1",
                "--uid", "1000", "--fail-closed", "--block-ipv6",
            ],
        )
        self.assertEqual(
            res["sync"][:5],
            ["python3", "/opt/shell/scripts/vpn_app_sync.py", "sync", "--mode", "inclusive"],
        )
        self.assertEqual(
            res["fetch"],
            ["python3", "/opt/shell/scripts/vpn_presets.py", "fetch", "--provider", "vpngate", "--limit", "25"],
        )
        self.assertEqual(
            res["rec"],
            ["pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-vpn", "reconcile", "--uid", "1000"],
        )
        self.assertEqual(
            res["imp"],
            ["python3", "/opt/shell/scripts/vpn_presets.py", "import-preset", "--provider", "riseup", "--country", "NL", "--exclude-host", "dead-1", "--location", "Amsterdam"],
        )
        self.assertEqual(
            res["harden"],
            [
                "nmcli", "connection", "modify", "uuid", "11111111-1111-4111-8111-111111111111",
                "ipv4.never-default", "yes", "ipv4.dns-priority", "50",
                "ipv6.method", "disabled", "connection.autoconnect", "no",
            ],
        )


class TestThemeLogicJs(unittest.TestCase):
    MOD = "qml/theme/ThemeLogic.js"

    def test_typography_motion_corners_and_palette_helpers(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  title: tokenTitle('surfaceContainerHigh'),"
            "  eqSame: settingsEqual({a: [1, {b: 2}]}, {a: [1, {b: 2}]}),"
            "  eqDiff: settingsEqual({a: 1}, {a: 2}),"
            "  sizeDefault: fontSizeValue(null, {}, 'barFontSize'),"
            "  sizeCustom: fontSizeValue(null, {barFontSize: 22}, 'barFontSize'),"
            "  weightAuto: fontWeightValue(null, {}, 'emphasisFontWeight', 600),"
            "  weightCustom: fontWeightValue(null, {emphasisFontWeight: 500}, 'emphasisFontWeight', 600),"
            "  weightBad: fontWeightPref(null, {emphasisFontWeight: 450}, 'emphasisFontWeight'),"
            "  cornerClaude: barCornerRadius({topLeft: -1}, 'topLeft', 40, true),"
            "  cornerSmoked: barCornerRadius({topLeft: -1}, 'topLeft', 40, false),"
            "  cornerExplicit: barCornerRadius({topLeft: 12}, 'topLeft', 40, false),"
            "  curve: motionCurve([0.38, 1, 0.22, 1, 1, 1], 0.5, 0.4),"
            "  stiff: springStiffness({springStiffnessScale: 1}, 1, true),"
            "  damp: Math.round(springDamping({springStiffnessScale: 1, springDampingBase: 0.86, springDampingBounce: 0.22}, 1, 0.35, true) * 100) / 100,"
            "  pal: filterPaletteOverrides({background: '#112233', text: 'bad', extra: '#ffffff'}),"
            "  glass: mergeGlassDefaults({opacity: {default: 0.65}, tint: {default: '#000'}}, {opacity: 0.8})"
            "}))()",
        )
        self.assertEqual(res["title"], "Surface Container High")
        self.assertTrue(res["eqSame"])
        self.assertFalse(res["eqDiff"])
        self.assertEqual(res["sizeDefault"], 13)
        self.assertEqual(res["sizeCustom"], 22)
        self.assertEqual(res["weightAuto"], 600)
        self.assertEqual(res["weightCustom"], 500)
        self.assertEqual(res["weightBad"], 0)
        self.assertEqual(res["cornerClaude"], 10)
        self.assertEqual(res["cornerSmoked"], 20)
        self.assertEqual(res["cornerExplicit"], 12)
        self.assertAlmostEqual(res["curve"][1], 1.2)
        self.assertEqual(res["stiff"], 560)
        self.assertGreater(res["damp"], 30)
        self.assertEqual(res["pal"], {"background": "#112233"})
        self.assertEqual(res["glass"], {"opacity": 0.8, "tint": "#000"})

    def test_vpn_model_shared_ui_helpers(self):
        res = _run_node(
            "qml/services/VpnModel.js",
            "(() => ({"
            "  b0: formatBytes(512),"
            "  kb: formatBytes(2048),"
            "  mb: formatBytes(5 * 1024 * 1024),"
            "  gb: formatBytes(2 * 1024 * 1024 * 1024),"
            "  profHit: profileForUuid([{uuid: 'u1', name: 'wg0'}], 'u1').name,"
            "  profMiss: profileForUuid([{uuid: 'u1'}], 'u2'),"
            "  slotHit: activeSlotForCountry([{key: 'jp', iface: 'tun0'}], 'JP').iface,"
            "  slotMiss: activeSlotForCountry([{key: 'jp', iface: 'tun0'}], 'US')"
            "}))()",
        )
        self.assertEqual(res["b0"], "512 B")
        self.assertEqual(res["kb"], "2.0 KiB")
        self.assertEqual(res["mb"], "5.0 MiB")
        self.assertEqual(res["gb"], "2.00 GiB")
        self.assertEqual(res["profHit"], "wg0")
        self.assertIsNone(res["profMiss"])
        self.assertEqual(res["slotHit"], "tun0")
        self.assertIsNone(res["slotMiss"])


class TestWifiModelJs(unittest.TestCase):
    MOD = "qml/services/WifiModel.js"

    def test_partition_saved_nearby_and_nmcli_parsers(self):
        nm_saved = (
            "11111111-1111-4111-8111-111111111101:Home\\:5G:802-11-wireless\n"
            "11111111-1111-4111-8111-111111111102:Wired:802-3-ethernet\n"
            "11111111-1111-4111-8111-111111111103:Cafe:wifi\n"
            "bad-uuid:Broken:wifi\n"
        )
        nm_dev = "IP4.ADDRESS[1]:192.168.1.50/24\nIP4.GATEWAY:192.168.1.1\n"
        res = _run_node(
            self.MOD,
            f"(() => {{"
            f"  const saved = parseSavedWifiProfiles({json.dumps(nm_saved)});"
            f"  const details = parseActiveWifiDetails({json.dumps(nm_dev)});"
            f"  const nets = ["
            f"    {{ssid: 'Neighbor', strength: 90, connected: false, saved: false}},"
            f"    {{ssid: 'Home:5G', strength: 70, connected: false, saved: false}},"
            f"    {{ssid: 'Office', strength: 82, connected: true, saved: true, savedUuid: '22222222-2222-4222-8222-222222222201'}},"
            f"  ];"
            f"  return {{"
            f"    saved,"
            f"    details,"
            f"    all: partitionNetworks(nets, saved, ''),"
            f"    filtered: partitionNetworks(nets, saved, 'home'),"
            f"  }};"
            f"}})()",
        )
        self.assertEqual([p["name"] for p in res["saved"]], ["Cafe", "Home:5G"])
        self.assertEqual(res["details"], {"ip4": "192.168.1.50/24", "gateway4": "192.168.1.1"})
        self.assertEqual(res["all"]["connected"]["ssid"], "Office")
        self.assertEqual([n["ssid"] for n in res["all"]["savedNearby"]], ["Home:5G"])
        self.assertTrue(res["all"]["savedNearby"][0]["saved"])
        self.assertEqual(res["all"]["savedNearby"][0]["savedUuid"], "11111111-1111-4111-8111-111111111101")
        self.assertEqual([n["ssid"] for n in res["all"]["available"]], ["Neighbor"])
        self.assertEqual([n["name"] for n in res["all"]["otherSaved"]], ["Cafe"])
        self.assertEqual([n["ssid"] for n in res["filtered"]["savedNearby"]], ["Home:5G"])
        self.assertEqual(res["filtered"]["available"], [])
        self.assertEqual(res["filtered"]["otherSaved"], [])

    def test_duplicate_saved_profile_same_name_remains_in_other_saved(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const saved = ["
            "    {uuid: '11111111-1111-4111-8111-111111111101', name: 'Office'},"
            "    {uuid: '11111111-1111-4111-8111-111111111102', name: 'Office'}"
            "  ];"
            "  const nets = [{ssid: 'Office', strength: 80, connected: false, saved: true, savedUuid: '11111111-1111-4111-8111-111111111101'}];"
            "  return partitionNetworks(nets, saved, '');"
            "})()",
        )
        self.assertEqual([n["savedUuid"] for n in res["savedNearby"]], ["11111111-1111-4111-8111-111111111101"])
        self.assertEqual([n["uuid"] for n in res["otherSaved"]], ["11111111-1111-4111-8111-111111111102"])

    def test_group_bluetooth_devices_merges_battery_and_sorts(self):
        res = _run_node(
            "qml/services/PeripheralIdentity.js",
            "(() => groupBluetoothDevices(["
            "  {path: '/org/bluez/hci0/dev_1', id: 'bluetooth:1', name: 'Mouse', paired: true, connected: false, percentage: null},"
            "  {path: '/org/bluez/hci0/dev_2', id: 'bluetooth:2', name: 'Speaker', paired: false, connected: false, percentage: null},"
            "  {path: '/org/bluez/hci0/dev_3', id: 'bluetooth:3', name: 'Headphones', paired: true, connected: true, percentage: null}"
            "], [{id: 'bluetooth:3', percentage: 64.4}]))()",
        )
        self.assertEqual([d["name"] for d in res["connected"]], ["Headphones"])
        self.assertEqual(res["connected"][0]["percentage"], 64)
        self.assertEqual([d["name"] for d in res["paired"]], ["Mouse"])
        self.assertEqual([d["name"] for d in res["available"]], ["Speaker"])


class TestLauncherCommandsJs(unittest.TestCase):
    MOD = "qml/services/LauncherCommands.js"

    def test_command_palette_build_and_filter(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const cmds = buildCommands({"
            "    preferences: {surfaceStyle: 'claude', claudeTheme: 'dark', nightLightEnabled: true},"
            "    system: {network: {enabled: true, wifiConnected: true, ssid: 'Home'}, bluetooth: {enabled: false}},"
            "    dnd: true, batterySaverActive: false, stayAwake: true"
            "  }, [{key: 'elements', title: 'Elements and fonts', icon: 'settings', description: 'Typography', keywords: 'font weight serif'}]);"
            "  return {"
            "    total: cmds.length,"
            "    allCount: filterCommands(cmds, '').length,"
            "    claude: filterCommands(cmds, 'claude dark').map(x => x.id),"
            "    settingsHit: filterCommands(cmds, 'serif weight').map(x => x.id),"
            "    dndDetail: cmds.find(x => x.id === 'cmd-dnd-toggle').detail,"
            "    wifiDetail: cmds.find(x => x.id === 'cmd-wifi-open').detail,"
            "    noHit: filterCommands(cmds, 'zzzznonexistent').length"
            "  };"
            "})()",
        )
        self.assertGreaterEqual(res["total"], 25)
        self.assertEqual(res["allCount"], res["total"])
        self.assertEqual(res["claude"], ["cmd-style-claude-dark"])
        self.assertEqual(res["settingsHit"], ["cmd-settings-elements"])
        self.assertIn("On", res["dndDetail"])
        self.assertIn("Home", res["wifiDetail"])
        self.assertEqual(res["noHit"], 0)

    def test_disabled_feature_panels_omitted_from_command_palette(self):
        res = _run_node(
            self.MOD,
            "(() => {"
            "  const all = buildCommands({}, []).map(c => c.id);"
            "  const disabled = buildCommands({vpnEnabled: false, clipboardEnabled: false}, []).map(c => c.id);"
            "  return {all, disabled};"
            "})()",
        )
        self.assertIn("cmd-vpn-open", res["all"])
        self.assertIn("cmd-clipboard-open", res["all"])
        self.assertNotIn("cmd-vpn-open", res["disabled"])
        self.assertNotIn("cmd-clipboard-open", res["disabled"])


class TestPowerModelJs(unittest.TestCase):
    MOD = "qml/services/PowerModel.js"

    def test_resolve_power_state_and_next_profile_precedence(self):
        res = _run_node(
            self.MOD,
            "(() => ({"
            "  unavail: resolvePowerState({synced: false, profile: 'balanced', hasPerformance: false, updatedAt: 0}, {available: false, profile: '', profiles: [], updatedAt: 0}),"
            "  probeOnly: resolvePowerState({synced: false, profile: 'balanced', hasPerformance: false, updatedAt: 0}, {available: true, profile: 'power-saver', profiles: ['power-saver', 'balanced', 'performance'], degraded: '', updatedAt: 100}),"
            "  newerProbeWins: resolvePowerState({synced: true, profile: 'power-saver', hasPerformance: true, updatedAt: 100}, {available: true, profile: 'performance', profiles: ['power-saver', 'balanced', 'performance'], degraded: '', updatedAt: 200}),"
            "  newerDbusWins: resolvePowerState({synced: true, profile: 'balanced', hasPerformance: true, degraded: 'high-temperature', updatedAt: 300}, {available: true, profile: 'performance', profiles: ['power-saver', 'balanced', 'performance'], degraded: '', updatedAt: 200}),"
            "  nextNormal: nextProfile('power-saver', ['power-saver', 'balanced', 'performance']),"
            "  nextWrap: nextProfile('performance', ['power-saver', 'balanced', 'performance']),"
            "  nextMissingCurrent: nextProfile('performance', ['power-saver', 'balanced']),"
            "  badEnum: enumToProfile(99)"
            "}))()",
        )
        self.assertEqual(res["unavail"], {"available": False, "profile": "", "profiles": [], "degraded": ""})
        self.assertEqual(res["probeOnly"]["profile"], "power-saver")
        self.assertEqual(res["probeOnly"]["profiles"], ["power-saver", "balanced", "performance"])
        self.assertEqual(res["newerProbeWins"]["profile"], "performance")
        self.assertEqual(res["newerDbusWins"]["profile"], "balanced")
        self.assertEqual(res["newerDbusWins"]["degraded"], "high-temperature")
        self.assertEqual(res["nextNormal"], "balanced")
        self.assertEqual(res["nextWrap"], "power-saver")
        self.assertEqual(res["nextMissingCurrent"], "balanced")
        self.assertEqual(res["badEnum"], "")


if __name__ == "__main__":
    unittest.main()
