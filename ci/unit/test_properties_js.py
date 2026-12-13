"""Deterministic Node.js property-based fuzz tests covering QML-JS invariants (6, 8-13).

Zero npm dependencies: uses a seeded PRNG (mulberry32) inside stock `node` to fuzz the
real QML `.js` library modules directly.
"""
import json
import pathlib
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

PRNG_PREAMBLE = """
function mulberry32(seed) {
  let a = seed >>> 0;
  return function() {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function randInt(rng, lo, hi) { return lo + Math.floor(rng() * (hi - lo + 1)); }
"""


def _run_js_prop(module_relpath: str, body: str) -> dict:
    path = REPO_ROOT / module_relpath
    src = path.read_text(encoding="utf-8")
    lines = [
        line for line in src.splitlines()
        if not line.strip().startswith(".pragma") and not line.strip().startswith(".import")
    ]
    script = PRNG_PREAMBLE + "\n" + "\n".join(lines) + "\nconst __out = (" + body + "); console.log(JSON.stringify(__out));\n"
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"node failed for {module_relpath}: {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


class TestQmlJsPropertyInvariants(unittest.TestCase):
    # Invariant 6: ActionPending state machine convergence
    def test_prop_action_pending_convergence(self):
        res = _run_js_prop(
            "qml/services/ActionPending.js",
            """(() => {
              const rng = mulberry32(2026121406);
              const actions = ["volume", "wifi", "vpn", "setting", "powerProfile"];
              let state = initial();
              let ok = true;
              for (let i = 0; i < 80; i++) {
                const act = actions[randInt(rng, 0, actions.length - 1)];
                state = sent(state, act);
                if (!state.pending[act]) ok = false;
                if (rng() < 0.6) {
                  state = settled(state, act);
                  if (state.pending[act]) ok = false;
                }
              }
              for (const act of actions) state = settled(state, act);
              return {ok, remaining: Object.keys(state.pending).length, serial: state.serial};
            })()""",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["remaining"], 0)
        self.assertEqual(res["serial"], 80)

    # Invariant 8: ControlGridLogic bounds & non-overlap
    def test_prop_control_grid_logic_bounds_and_uniqueness(self):
        res = _run_js_prop(
            "qml/components/ControlGridLogic.js",
            """(() => {
              const rng = mulberry32(2026121408);
              const ids = ["wifi", "bluetooth", "audio", "vpn", "power", "night", "dnd", "mic"];
              let ok = true;
              for (let t = 0; t < 60; t++) {
                const cols = 4;
                const rows = 6;
                const tiles = ids.slice(0, randInt(rng, 2, ids.length)).map(id => ({id, cols: randInt(rng, 1, 2)}));
                const layout = pack(tiles, cols);
                const moved = move(layout, tiles, tiles[0].id, randInt(rng, -2, 6), randInt(rng, -2, 6), cols, rows);
                if (moved !== null) {
                  if (!Array.isArray(moved) || moved.length !== layout.length) { ok = false; break; }
                  const widths = {};
                  tiles.forEach(tile => widths[tile.id] = tile.cols);
                  const seen = new Set();
                  for (const it of moved) {
                    if (it.col < 0 || it.row < 0 || it.row >= rows || it.col + widths[it.id] > cols || seen.has(it.id)) { ok = false; break; }
                    seen.add(it.id);
                  }
                }
              }
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])

    # Invariant 9: Digest order-independence & determinism
    def test_prop_digest_key_order_independence(self):
        res = _run_js_prop(
            "qml/services/Digest.js",
            """(() => {
              const rng = mulberry32(2026121409);
              let ok = true;
              for (let t = 0; t < 80; t++) {
                const keys = ["alpha", "beta", "gamma", "delta", "eps"];
                const vals = keys.map(() => randInt(rng, -50, 50));
                const a = {}, b = {};
                keys.forEach((k, i) => { a[k] = vals[i]; });
                const perm = keys.slice().sort(() => rng() - 0.5);
                perm.forEach(k => { b[k] = a[k]; });
                if (pyJson(a) !== pyJson(b) || sha256hex(pyJson(a)) !== sha256hex(pyJson(b))) { ok = false; break; }
              }
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])

    # Invariant 10: SystemMerge cache invalidation & null-safety
    def test_prop_system_merge_reactivity_and_null_safety(self):
        res = _run_js_prop(
            "qml/services/SystemMerge.js",
            """(() => {
              const rng = mulberry32(2026121410);
              let ok = true;
              for (let t = 0; t < 80; t++) {
                const temp = randInt(rng, 25, 95);
                const bright = {available: true, percent: randInt(rng, 1, 100)};
                const base1 = {audio: {volume: randInt(rng, 0, 100)}, tempC: temp, brightness: bright};
                const m1 = merge({}, base1, (b, s) => s);
                const m1Same = merge({}, base1, (b, s) => s);
                if (m1 !== m1Same) { ok = false; break; }
                const base2 = Object.assign({}, base1, {tempC: temp + 1});
                const m2 = merge({}, base2, (b, s) => s);
                if (m2 === m1 || m2.tempC !== temp + 1) { ok = false; break; }
                const mNull = merge(null, null, () => ({}));
                if (typeof mNull !== "object" || mNull === null) { ok = false; break; }
              }
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])

    # Invariant 11: LauncherSearch prefix dominance & special-char safety
    def test_prop_launcher_search_prefix_and_special_chars(self):
        res = _run_js_prop(
            "qml/services/LauncherSearch.js",
            """(() => {
              const rng = mulberry32(2026121411);
              const appList = [
                {id: "firefox.desktop", name: "Firefox", comment: "Web browser", categories: ["Network"]},
                {id: "firetools.desktop", name: "Firetools", comment: "Sandbox", categories: ["Utility"]},
                {id: "steam.desktop", name: "Steam", comment: "Games", categories: ["Game"]},
                {id: "code.desktop", name: "VS Code", comment: "Editor", categories: ["Development"]},
              ];
              const specials = ["[", "]", "(", ")", "*", "+", "?", "\\\\", "^", "$", "fire", "st", ""];
              let ok = true;
              for (let t = 0; t < 50; t++) {
                const q = specials[randInt(rng, 0, specials.length - 1)] + specials[randInt(rng, 0, specials.length - 1)];
                const ranked = apps(q, appList, {});
                if (!Array.isArray(ranked)) { ok = false; break; }
              }
              const fireRes = apps("firefox", appList, {});
              if (!fireRes.length || fireRes[0].id !== "firefox.desktop") ok = false;
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])

    # Invariant 12: DisplayModel raw current_mode index preservation across malformed prefixes
    def test_prop_display_model_current_mode_index_invariance(self):
        res = _run_js_prop(
            "qml/services/DisplayModel.js",
            """(() => {
              const rng = mulberry32(2026121412);
              let ok = true;
              for (let t = 0; t < 80; t++) {
                const len = randInt(rng, 1, 8);
                const modes = [];
                for (let i = 0; i < len; i++) {
                  if (rng() < 0.35) {
                    modes.push(rng() < 0.5 ? null : {width: -1, height: 1080, refresh_rate: 60000});
                  } else {
                    modes.push({width: 1280 + i * 160, height: 720 + i * 90, refresh_rate: 60000 + i * 12000});
                  }
                }
                const curIdx = randInt(rng, -1, len + 1);
                const out = normalizedOutputs({"DP-1": {make: "M", model: "X", current_mode: curIdx, modes}});
                if (!out || out.length !== 1) { ok = false; break; }
                const rawCur = (curIdx >= 0 && curIdx < len) ? modes[curIdx] : null;
                const expectedValid = rawCur && rawCur.width > 0 && rawCur.height > 0 && rawCur.refresh_rate > 0;
                if (expectedValid) {
                  if (!out[0].enabled || !out[0].current || out[0].current.width !== rawCur.width || out[0].current.refresh !== rawCur.refresh_rate) {
                    ok = false; break;
                  }
                } else {
                  if (out[0].enabled || out[0].current !== null) { ok = false; break; }
                }
              }
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])

    # Invariant 13: NightLightModel midnight-wrap continuity across all [0, 1440) minutes
    def test_prop_night_light_midnight_wrap_continuity(self):
        res = _run_js_prop(
            "qml/services/NightLightModel.js",
            """(() => {
              const rng = mulberry32(2026121413);
              const fmt = m => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
              let ok = true;
              for (let t = 0; t < 80; t++) {
                const startM = randInt(rng, 0, 1439);
                const endM = randInt(rng, 0, 1439);
                if (startM === endM) continue;
                const min = randInt(rng, 0, 1439);
                const prefs = {
                  nightLightEnabled: true,
                  nightLightMode: "schedule",
                  nightLightStart: fmt(startM),
                  nightLightEnd: fmt(endM),
                  nightLightTemperature: 3500
                };
                const d = new Date(2026, 5, 21, Math.floor(min / 60), min % 60);
                const [active] = desiredState(prefs, null, d);
                const expected = startM < endM ? (startM <= min && min < endM) : (min >= startM || min < endM);
                if (active !== expected) { ok = false; break; }
              }
              return {ok};
            })()""",
        )
        self.assertTrue(res["ok"])


if __name__ == "__main__":
    unittest.main()
