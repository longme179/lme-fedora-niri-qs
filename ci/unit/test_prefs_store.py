"""Unit tests for the standalone preferences store and CLI."""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import prefs_store  # noqa: E402
import storage  # noqa: E402
from command_runner import CommandError  # noqa: E402
from desktop_features import DRACULA_PROFILE, PALETTE_CATALOG, THEME_SCHEMA  # noqa: E402
from settings_transfer import RETIRED_PERSISTENCE  # noqa: E402


class PrefsStoreTests(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-u", str(SCRIPTS_DIR / "prefs_store.py"), *args],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_standalone_no_desktop_backend_import(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import prefs_store; assert 'desktop_backend' not in sys.modules",
            ],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_atomic_write_permissions_and_unknown_preservation(self):
        retired_key = sorted(RETIRED_PERSISTENCE)[0]
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            settings_path.write_text(
                json.dumps({"accent": "#112233", "customVendorFlag": {"a": 1}, retired_key: True}),
                encoding="utf-8",
            )
            prefs = prefs_store.Preferences(settings_path)
            self.assertEqual(prefs._unknown, {"customVendorFlag": {"a": 1}})
            self.assertNotIn(retired_key, prefs._unknown)

            backup_path = prefs.update({"fontSize": 16}, backup=True)
            self.assertIsNotNone(backup_path)
            self.assertTrue(backup_path.is_file())
            backup_doc = json.loads(backup_path.read_text(encoding="utf-8"))
            self.assertEqual(backup_doc["schema"], 1)
            self.assertEqual(backup_doc["kind"], "backup")
            self.assertEqual(backup_doc["settings"]["customVendorFlag"], {"a": 1})
            self.assertEqual(backup_doc["settings"]["accent"], "#112233")

            mode = stat.S_IMODE(settings_path.stat().st_mode)
            self.assertEqual(mode, 0o600)
            written = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(written["fontSize"], 16)
            self.assertEqual(written["accent"], "#112233")
            self.assertEqual(written["customVendorFlag"], {"a": 1})
            self.assertNotIn(retired_key, written)

    def test_corrupt_json_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            corrupt_bytes = b"{not-valid-json\n"
            settings_path.write_bytes(corrupt_bytes)
            prefs = prefs_store.Preferences(settings_path)
            self.assertTrue(prefs._corrupt)
            with self.assertRaises(CommandError):
                prefs.update({"fontSize": 15})
            self.assertEqual(settings_path.read_bytes(), corrupt_bytes)

    def test_lock_contention_timeout(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            lock_path = settings_path.with_suffix(".lock")
            original_bytes = json.dumps({"fontSize": 14}).encode("utf-8")
            settings_path.write_bytes(original_bytes)

            holder_code = (
                "import fcntl, sys, time\n"
                "f = open(sys.argv[1], 'w')\n"
                "fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                "print('locked', flush=True)\n"
                "sys.stdin.read()\n"
            )
            holder = subprocess.Popen(
                [sys.executable, "-c", holder_code, str(lock_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                self.assertEqual(holder.stdout.readline().strip(), "locked")
                prefs = prefs_store.Preferences(settings_path)
                with mock.patch.object(
                    prefs_store,
                    "acquire_exclusive",
                    lambda stream, path: storage.acquire_exclusive(stream, path, timeout=0.05),
                ):
                    with self.assertRaises(CommandError):
                        prefs.update({"fontSize": 18})
                self.assertEqual(settings_path.read_bytes(), original_bytes)
            finally:
                for stream in (holder.stdin, holder.stdout, holder.stderr):
                    if stream:
                        stream.close()
                holder.wait(timeout=5)

    def test_concurrent_multiprocess_writes_no_lost_merge(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            writer_a_updates = [
                {"fontSize": 15},
                {"barHeight": 44},
                {"barEdge": "bottom"},
                {"density": "compact"},
                {"animations": False},
                {"accent": "#abcdef"},
            ]
            writer_b_updates = [
                {"barBorderWidth": 2},
                {"barFontSize": 15},
                {"weatherUnit": "fahrenheit"},
                {"recordingFps": 60},
                {"recordingBitrate": 8000},
                {"desktopShapeCount": 5},
            ]
            worker_code = (
                "import json, pathlib, sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "from prefs_store import Preferences\n"
                "p = Preferences(pathlib.Path(sys.argv[2]))\n"
                "for patch in json.loads(sys.argv[3]):\n"
                "    p.update(patch)\n"
            )
            proc_a = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(SCRIPTS_DIR), str(settings_path), json.dumps(writer_a_updates)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            proc_b = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(SCRIPTS_DIR), str(settings_path), json.dumps(writer_b_updates)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            out_a, err_a = proc_a.communicate(timeout=15)
            out_b, err_b = proc_b.communicate(timeout=15)
            self.assertEqual(proc_a.returncode, 0, msg=err_a or out_a)
            self.assertEqual(proc_b.returncode, 0, msg=err_b or out_b)

            final = json.loads(settings_path.read_text(encoding="utf-8"))
            for patch in writer_a_updates + writer_b_updates:
                for key, expected in patch.items():
                    self.assertEqual(final[key], expected)

    def test_token_merges(self):
        theme_key = next(iter(THEME_SCHEMA["colors"][0]["tokens"]))
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            wallpaper_file = pathlib.Path(tmpdir) / "wall.png"
            wallpaper_file.write_bytes(b"png")
            prefs = prefs_store.Preferences(settings_path)

            prefs.set("themeOverrides", "#123456", token=theme_key)
            self.assertEqual(prefs.values["themeOverrides"][theme_key], "#123456")

            prefs.set("liquidGlass", 0.8, token="opacity")
            self.assertEqual(prefs.values["liquidGlass"]["opacity"], 0.8)

            prefs.set(
                "desktopWidgets",
                {
                    "type": "clock",
                    "output": "DP-1",
                    "x": 0.1,
                    "y": 0.2,
                    "width": 240,
                    "height": 200,
                    "enabled": True,
                    "interactive": False,
                },
                token="clk1",
            )
            self.assertEqual(prefs.values["desktopWidgets"]["clk1"]["type"], "clock")
            prefs.set("desktopWidgets", {"width": 300}, token="clk1")
            self.assertEqual(prefs.values["desktopWidgets"]["clk1"]["width"], 300)
            self.assertEqual(prefs.values["desktopWidgets"]["clk1"]["type"], "clock")

            entry = {"name": "Term", "command": "foot", "kind": "command", "terminal": False, "cwd": ""}
            prefs.set("launchpadEntries", entry, token="term")
            self.assertEqual(prefs.values["launchpadEntries"]["term"]["name"], "Term")
            prefs.set("launchpadEntries", None, token="term")
            self.assertNotIn("term", prefs.values["launchpadEntries"])

            prefs.set("wallpaperOutputs", str(wallpaper_file), token="DP-1")
            self.assertEqual(prefs.values["wallpaperOutputs"]["DP-1"], str(wallpaper_file))
            with self.assertRaises(ValueError):
                prefs.set("wallpaperOutputs", str(wallpaper_file), token="")

    def test_cli_modes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"

            # --read on missing file returns defaults without creating the file
            res = self._run_cli("--path", str(settings_path), "--read")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["defaults"], prefs_store.DEFAULT_PREFERENCES)
            self.assertEqual(body["preferences"], prefs_store.DEFAULT_PREFERENCES)
            self.assertFalse(settings_path.exists())

            # --set updates file and returns merged preferences
            res = self._run_cli("--path", str(settings_path), "--set", json.dumps({"fontSize": 16, "accent": "#112233"}))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["message"], "Settings updated")
            self.assertEqual(body["preferences"]["fontSize"], 16)
            self.assertEqual(body["preferences"]["accent"], "#112233")

            # --read on existing file merges over defaults
            res = self._run_cli("--path", str(settings_path), "--read")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["preferences"]["fontSize"], 16)
            self.assertEqual(body["preferences"]["barHeight"], prefs_store.DEFAULT_PREFERENCES["barHeight"])

            # --key / --value
            res = self._run_cli("--path", str(settings_path), "--key", "barHeight", "--value", "48")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["message"], "Preferences saved")
            self.assertEqual(body["preferences"]["barHeight"], 48)

            # --key / --value / --token
            res = self._run_cli("--path", str(settings_path), "--key", "liquidGlass", "--value", "0.75", "--token", "opacity")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["preferences"]["liquidGlass"]["opacity"], 0.75)

            # --key wallpaper rejected
            res = self._run_cli("--path", str(settings_path), "--key", "wallpaper", "--value", '""')
            self.assertEqual(res.returncode, 1)
            body = json.loads(res.stdout)
            self.assertFalse(body["ok"])
            self.assertEqual(body["message"], "Use the wallpaper action to change wallpaper")

            # invalid JSON / key / value exit 1
            for bad_args in (
                ("--path", str(settings_path), "--set", "{bad"),
                ("--path", str(settings_path), "--key", "fontSize", "--value", "{bad"),
                ("--path", str(settings_path), "--key", "unknownPrefKey", "--value", "1"),
                ("--path", str(settings_path), "--key", "fontSize", "--value", "999"),
            ):
                res = self._run_cli(*bad_args)
                self.assertEqual(res.returncode, 1, msg=f"Expected exit 1 for {bad_args}")
                self.assertFalse(json.loads(res.stdout)["ok"])

            # --read on corrupt JSON exits 1
            settings_path.write_text("{corrupt", encoding="utf-8")
            res = self._run_cli("--path", str(settings_path), "--read")
            self.assertEqual(res.returncode, 1)
            body = json.loads(res.stdout)
            self.assertFalse(body["ok"])
            self.assertEqual(
                body["message"],
                "settings.json could not be read; it was left unchanged. Repair it before changing settings.",
            )

    def test_read_ensure_creates_missing_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            nested_dir = pathlib.Path(tmpdir) / "nested"
            settings_path = nested_dir / "settings.json"

            res = self._run_cli("--path", str(settings_path), "--read", "--ensure")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["preferences"], prefs_store.DEFAULT_PREFERENCES)
            self.assertEqual(settings_path.read_text(encoding="utf-8"), "{}\n")
            self.assertEqual(stat.S_IMODE(nested_dir.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(settings_path.stat().st_mode), 0o600)

            existing = json.dumps({"fontSize": 18})
            settings_path.write_text(existing, encoding="utf-8")
            res = self._run_cli("--path", str(settings_path), "--read", "--ensure")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertEqual(body["preferences"]["fontSize"], 18)
            self.assertEqual(settings_path.read_text(encoding="utf-8"), existing)

    def test_cli_ops(self):
        preset = next(p for p in PALETTE_CATALOG if p["id"] != "dracula")
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            export_path = pathlib.Path(tmpdir) / "exported.json"

            # Set custom accent then save profile
            res = self._run_cli("--path", str(settings_path), "--key", "accent", "--value", '"#123456"')
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            res = self._run_cli(
                "--path", str(settings_path), "--op", "appearanceSave",
                "--payload", json.dumps({"name": "Ocean"}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["message"], "Appearance profile saved")
            self.assertTrue(any(p["name"] == "Ocean" for p in body["preferences"]["appearanceProfiles"]))

            # palettePreset updates palette & accent
            res = self._run_cli(
                "--path", str(settings_path), "--op", "palettePreset",
                "--payload", json.dumps({"id": preset["id"]}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["preferences"]["palettePreset"], preset["id"])
            self.assertEqual(body["preferences"]["paletteSource"], "preset")
            self.assertEqual(body["preferences"]["accent"], preset["colors"]["accent"].lower())

            # paletteReset restores Dracula
            res = self._run_cli("--path", str(settings_path), "--op", "paletteReset")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["preferences"]["paletteSource"], "dracula")
            self.assertEqual(body["preferences"]["accent"], DRACULA_PROFILE["accent"])

            # appearanceApply restores Ocean's accent
            res = self._run_cli(
                "--path", str(settings_path), "--op", "appearanceApply",
                "--payload", json.dumps({"name": "Ocean"}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["message"], "Appearance profile applied")
            self.assertEqual(body["preferences"]["accent"], "#123456")

            # settingsExport & settingsImport
            res = self._run_cli(
                "--path", str(settings_path), "--op", "settingsExport",
                "--payload", json.dumps({"path": str(export_path), "kind": "preset"}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue(export_path.is_file())

            res = self._run_cli("--path", str(settings_path), "--key", "fontSize", "--value", "19")
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            res = self._run_cli(
                "--path", str(settings_path), "--op", "settingsImport",
                "--payload", json.dumps({"path": str(export_path)}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertIn("Imported settings. Previous settings:", body["message"])
            self.assertEqual(body["preferences"]["fontSize"], prefs_store.DEFAULT_PREFERENCES["fontSize"])

            # appearanceDelete removes Ocean, rejects Dracula
            res = self._run_cli(
                "--path", str(settings_path), "--op", "appearanceDelete",
                "--payload", json.dumps({"name": "Ocean"}),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            body = json.loads(res.stdout)
            self.assertTrue(body["ok"])
            self.assertEqual(body["message"], "Appearance profile deleted")
            self.assertFalse(any(p["name"] == "Ocean" for p in body["preferences"]["appearanceProfiles"]))

            res = self._run_cli(
                "--path", str(settings_path), "--op", "appearanceDelete",
                "--payload", json.dumps({"name": "Dracula"}),
            )
            self.assertEqual(res.returncode, 1)
            self.assertFalse(json.loads(res.stdout)["ok"])

            # Unknown op exits 1
            res = self._run_cli("--path", str(settings_path), "--op", "notAnOp")
            self.assertEqual(res.returncode, 1)
            self.assertFalse(json.loads(res.stdout)["ok"])

    def test_palette_op_ignores_kitty_sink_errors(self):
        preset = next(p for p in PALETTE_CATALOG if p["id"] != "dracula")
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            prefs = prefs_store.Preferences(settings_path)
            prefs.update({"paletteSinkKitty": True})
            with mock.patch("palette_sinks.run_apply_now", side_effect=RuntimeError("kitty missing")):
                msg = prefs_store._run_op(prefs, "palettePreset", {"id": preset["id"]})
            self.assertIn("palette applied", msg)
            self.assertEqual(prefs.values["palettePreset"], preset["id"])


if __name__ == "__main__":
    unittest.main()
