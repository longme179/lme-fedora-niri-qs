"""Behavioral parity and constraint tests encoding invariants formerly held only in comments."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))


class TestEncodedConstraints(unittest.TestCase):
    def test_liquid_glass_snippet_matches_niri_kdl_blur_rules(self):
        import liquid_glass

        kdl = (REPO_ROOT / "config/niri/lme-shell.kdl").read_text(encoding="utf-8")
        marker = "// blur-section:"
        idx = kdl.index(marker)
        kdl_tail = kdl[idx:]
        snip = liquid_glass.snippet(liquid_glass.DEFAULTS)
        for required in (
            'match namespace="^lme-(bar|overlay|authentication|desktop|desktop-edit|notifications|osd|undo)$"',
            'match app-id="^lme-shell-settings$"',
            "draw-border-with-background false",
            "background-effect {",
            "xray false",
        ):
            self.assertIn(required, kdl_tail)
            self.assertIn(required, snip)

    def test_clipboard_preferences_defaults_and_bounds_match_config(self):
        import clipboard

        cfg_doc = json.loads((REPO_ROOT / "config/clipboard.json").read_text(encoding="utf-8"))
        prefs_spec = cfg_doc["preferences"]
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                defaults = clipboard.preferences()
                self.assertEqual(defaults["clipboardEnabled"], prefs_spec["clipboardEnabled"]["default"])
                self.assertEqual(defaults["clipboardImages"], prefs_spec["clipboardImages"]["default"])
                self.assertEqual(defaults["clipboardLimit"], prefs_spec["clipboardLimit"]["default"])

                cfg_file = pathlib.Path(tmp) / "lme-shell" / "settings.json"
                cfg_file.parent.mkdir(parents=True)
                cfg_file.write_text(json.dumps({"clipboardLimit": prefs_spec["clipboardLimit"]["min"] - 1}), encoding="utf-8")
                self.assertEqual(clipboard.preferences()["clipboardLimit"], prefs_spec["clipboardLimit"]["default"])
                cfg_file.write_text(json.dumps({"clipboardLimit": prefs_spec["clipboardLimit"]["max"] + 1}), encoding="utf-8")
                self.assertEqual(clipboard.preferences()["clipboardLimit"], prefs_spec["clipboardLimit"]["default"])
                cfg_file.write_text(json.dumps({"clipboardLimit": prefs_spec["clipboardLimit"]["max"]}), encoding="utf-8")
                self.assertEqual(clipboard.preferences()["clipboardLimit"], prefs_spec["clipboardLimit"]["max"])

    def test_shader_std140_ubo_uniforms_match_qml_properties(self):
        pairs = [
            ("qml/components/shaders/liquid-blob.frag", "qml/components/LiquidBlobSurface.qml"),
            ("qml/components/shaders/liquid-glass.frag", "qml/components/GlassOptics.qml"),
            ("qml/components/shaders/morph-shape.frag", "qml/components/MorphShape.qml"),
            ("qml/components/shaders/ripple.frag", "qml/components/LiquidFeedback.qml"),
            ("qml/components/shaders/wave-progress.frag", "qml/components/WaveProgress.qml"),
            ("qml/components/shaders/eq-lightning.frag", "qml/components/EqualizerBands.qml"),
        ]
        ubo_re = re.compile(r"layout\s*\([^)]*std140[^)]*\)\s*uniform\s+\w+\s*\{([^}]*)\}", re.S)
        field_re = re.compile(r"\b(?:float|vec2|vec3|vec4|mat4|int)\s+([A-Za-z_][A-Za-z0-9_]*)\s*;")
        for frag_rel, qml_rel in pairs:
            frag_src = (REPO_ROOT / frag_rel).read_text(encoding="utf-8")
            qml_src = (REPO_ROOT / qml_rel).read_text(encoding="utf-8")
            m = ubo_re.search(frag_src)
            self.assertIsNotNone(m, f"No std140 UBO block found in {frag_rel}")
            uniforms = [name for name in field_re.findall(m.group(1)) if name not in ("qt_Matrix", "qt_Opacity")]
            self.assertTrue(uniforms, f"No user uniforms parsed from {frag_rel}")
            for name in uniforms:
                self.assertRegex(
                    qml_src,
                    rf"\bproperty\s+\w+\s+{re.escape(name)}\b",
                    f"Uniform {name!r} from {frag_rel} missing property declaration in {qml_rel}",
                )

    def test_battery_saver_refuses_corrupt_state_and_flushes_before_hardware_apply(self):
        import battery_saver

        class FakeRunner:
            def available(self, _name):
                return False

            def run(self, *_args, **_kwargs):
                return ""

        with tempfile.TemporaryDirectory() as tmp:
            corrupt_path = pathlib.Path(tmp) / "corrupt.json"
            corrupt_path.write_text("{not valid json", encoding="utf-8")
            saver_corrupt = battery_saver.BatterySaver(
                FakeRunner(), corrupt_path,
                outputs=lambda: [],
                read_brightness=lambda: {"device": "intel_backlight", "current": 80, "maximum": 100},
                set_brightness=lambda *_a: None,
                read_profile=lambda: "balanced", profiles=lambda: ["balanced", "power-saver"],
                set_profile=lambda _v: None,
            )
            with self.assertRaises(ValueError):
                saver_corrupt.toggle(True, 40)

            state_path = pathlib.Path(tmp) / "battery-saver.json"
            events = []

            def set_brightness(*args):
                events.append(("brightness", args, state_path.is_file()))

            def set_profile(val):
                events.append(("profile", val, state_path.is_file()))

            saver = battery_saver.BatterySaver(
                FakeRunner(), state_path,
                outputs=lambda: [],
                read_brightness=lambda: {"device": "intel_backlight", "current": 85, "maximum": 100},
                set_brightness=set_brightness,
                read_profile=lambda: "balanced", profiles=lambda: ["balanced", "power-saver"],
                set_profile=set_profile,
            )
            res = saver.toggle(True, 40)
            self.assertTrue(res["active"])
            self.assertTrue(events, "Expected hardware apply calls")
            for kind, _val, existed_before in events:
                self.assertTrue(existed_before, f"State file was not persisted before {kind} hardware call")

    def test_wallpaper_library_skips_directory_symlinks(self):
        import desktop_features

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            wp_dir = root / "wallpapers"
            outside = root / "outside"
            wp_dir.mkdir()
            outside.mkdir()
            (wp_dir / "real.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (outside / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            os.symlink(outside, wp_dir / "linked-dir")
            lib = desktop_features.wallpaper_library(str(wp_dir))
            names = [pathlib.Path(e["path"]).name for e in lib["entries"]]
            self.assertIn("real.png", names)
            self.assertNotIn("secret.png", names)

    def test_display_control_deadline_uses_monotonic_clock(self):
        import display_control

        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "preview.json"
            layout = [{"name": "DP-1", "enabled": True, "width": 1920, "height": 1080, "refresh": 60000, "scale": 1.0, "x": 0, "y": 0}]
            payload = {"token": "tok1", "original": layout, "layout": layout, "socket": ""}
            mono_ticks = iter([100.0, 105.0, 110.0, 125.0])
            wall_ticks = iter([1_700_000_000.0, 1_700_000_000.0, 1_700_003_600.0, 1_700_003_600.0])
            polls = []

            def fake_sleep(_sec):
                polls.append(json.loads(state_path.read_text(encoding="utf-8"))["status"])

            with mock.patch.object(display_control.time, "monotonic", side_effect=lambda: next(mono_ticks, 125.0)), \
                 mock.patch.object(display_control.time, "time", side_effect=lambda: next(wall_ticks, 1_700_003_600.0)), \
                 mock.patch.object(display_control.time, "sleep", side_effect=fake_sleep):
                display_control.watch(state_path, payload, lambda *_a, **_kw: "", duration=20)
            self.assertEqual(polls, ["pending", "pending"])
            self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["status"], "reverted")

    def test_vpn_ovpn_sanitizer_and_js_inspector_never_leak_secrets(self):
        import vpn_presets

        secret_key = "SUPER_SECRET_PRIVATE_KEY_999"
        secret_psk = "SUPER_SECRET_PSK_888"
        wg_conf = f"[Interface]\nPrivateKey = {secret_key}\nAddress = 10.0.0.2/32\n[Peer]\nPublicKey = pub123\nPresharedKey = {secret_psk}\nEndpoint = 1.2.3.4:51820\n"
        ovpn_conf = f"client\ndev tun\nproto udp\nremote 1.2.3.4 1194\n<ca>\nCERTDATA\n</ca>\n<key>\n{secret_key}\n</key>\n"

        cleaned = vpn_presets.sanitize_ovpn_text(ovpn_conf)
        self.assertIn("remote 1.2.3.4 1194", cleaned)

        js_src = (REPO_ROOT / "qml/services/VpnModel.js").read_text(encoding="utf-8")
        js_src = re.sub(r"^\.(?:pragma|import)\b.*$", "", js_src, flags=re.M)
        script = (
            "const vm = require('vm');\n"
            f"const ctx = {{}};\n"
            f"vm.runInNewContext({json.dumps(js_src)} + '\\nthis.inspectConfigText = inspectConfigText;', ctx);\n"
            f"console.log(JSON.stringify({{wg: ctx.inspectConfigText('wg0.conf', {json.dumps(wg_conf)}), ovpn: ctx.inspectConfigText('a.ovpn', {json.dumps(ovpn_conf)})}}));\n"
        )
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        out = proc.stdout
        self.assertNotIn(secret_key, out)
        self.assertNotIn(secret_psk, out)
        parsed = json.loads(out)
        self.assertTrue(parsed["wg"]["valid"])
        self.assertTrue(parsed["ovpn"]["valid"])

    def test_qml_surfaces_use_theme_typography_tokens_not_raw_pixel_sizes(self):
        import desktop_features

        specs = desktop_features.FONT_SIZE_SPECS
        self.assertGreaterEqual(len(specs), 9)
        raw_px_re = re.compile(r"\bfont\.pixelSize\s*:\s*[0-9]+\b")
        offenders = []
        for path in sorted((REPO_ROOT / "qml").rglob("*.qml")):
            rel = path.relative_to(REPO_ROOT).as_posix()
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if raw_px_re.search(line):
                    offenders.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(
            offenders,
            [],
            "Hardcoded font.pixelSize literals bypass Settings typography scale:\n" + "\n".join(offenders[:20]),
        )

    def test_qml_surfaces_use_theme_font_weight_tokens_not_raw_weights(self):
        import desktop_features

        specs = desktop_features.FONT_WEIGHT_SPECS
        self.assertGreaterEqual(len(specs), 5)
        raw_weight_re = re.compile(
            r"\b(?:font\.weight\s*:\s*[^;}\n]*\bFont\.(?:Thin|ExtraLight|Light|Normal|Medium|DemiBold|Bold|ExtraBold|Black)\b|font\.bold\s*:\s*true\b)"
        )
        offenders = []
        for path in sorted((REPO_ROOT / "qml").rglob("*.qml")):
            if path.name in ("Theme.qml", "LabelText.qml"):
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if raw_weight_re.search(line):
                    offenders.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(
            offenders,
            [],
            "Hardcoded font.weight / font.bold literals bypass Settings weight controls:\n" + "\n".join(offenders[:20]),
        )


if __name__ == "__main__":
    unittest.main()
