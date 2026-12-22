"""Unit tests for scripts/media_ops.py."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import media_ops  # noqa: E402


class MediaOpsTests(unittest.TestCase):
    def _run_cli(self, op: str, payload: dict | None = None, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        args = [sys.executable, "-u", str(SCRIPTS_DIR / "media_ops.py"), "--op", op]
        if payload is not None:
            args.extend(["--payload", json.dumps(payload)])
        merged_env = dict(os.environ)
        if env:
            merged_env.update(env)
        return subprocess.run(args, cwd=str(REPO_ROOT), env=merged_env, capture_output=True, text=True, check=False)

    def test_no_desktop_backend_import_in_subprocess(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, media_ops; "
                "leaked = [m for m in ('prefs_store', 'settings_schema', 'command_runner', 'subprocess', 'palette_sinks') if m in sys.modules]; "
                "assert not leaked, f'eager imports leaked: {leaked}'",
            ],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_cli_invalid_op_and_payload_errors(self):
        res = self._run_cli("unknownOp", {})
        self.assertEqual(res.returncode, 1)
        data = json.loads(res.stdout.strip())
        self.assertFalse(data["ok"])
        self.assertIn("Unsupported operation", data["message"])

        proc = subprocess.run(
            [sys.executable, "-u", str(SCRIPTS_DIR / "media_ops.py"), "--op", "wallpaperScan", "--payload", "[]"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(json.loads(proc.stdout.strip())["ok"])

    def test_wallpaper_scan_happy_and_invalid_folder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            img = pathlib.Path(tmpdir) / "test.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            res = self._run_cli("wallpaperScan", {"folder": tmpdir})
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            data = json.loads(res.stdout.strip())
            self.assertTrue(data["ok"])
            self.assertEqual(data["message"], "Wallpaper library refreshed")
            self.assertEqual(data["library"]["folder"], str(pathlib.Path(tmpdir).resolve()))

        bad = self._run_cli("wallpaperScan", {"folder": "relative/path"})
        self.assertEqual(bad.returncode, 1)
        self.assertFalse(json.loads(bad.stdout.strip())["ok"])

    def test_gowall_save_boundary_and_exclusive_write(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            cache_dir = tmp / "cache"
            gowall_job = cache_dir / "lme-shell" / "gowall" / "session-1" / "job-1"
            gowall_job.mkdir(parents=True)
            preview = gowall_job / "0-img.png"
            preview.write_bytes(b"\x89PNG\r\n\x1a\npayload")

            outside = tmp / "outside.png"
            outside.write_bytes(b"\x89PNG\r\n\x1a\n")

            dest = tmp / "saved.png"
            env = {"XDG_CACHE_HOME": str(cache_dir)}

            # Outside cache boundary must fail
            bad = self._run_cli("gowallSave", {"path": str(outside), "destination": str(dest)}, env=env)
            self.assertEqual(bad.returncode, 1)
            self.assertFalse(json.loads(bad.stdout.strip())["ok"])
            self.assertFalse(dest.exists())

            # Non-.png destination must fail
            bad_ext = self._run_cli("gowallSave", {"path": str(preview), "destination": str(tmp / "saved.jpg")}, env=env)
            self.assertEqual(bad_ext.returncode, 1)
            self.assertFalse(json.loads(bad_ext.stdout.strip())["ok"])

            # Happy path
            ok = self._run_cli("gowallSave", {"path": str(preview), "destination": str(dest)}, env=env)
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            data = json.loads(ok.stdout.strip())
            self.assertTrue(data["ok"])
            self.assertEqual(dest.read_bytes(), b"\x89PNG\r\n\x1a\npayload")

            # Existing destination must fail (exclusive 'xb')
            dup = self._run_cli("gowallSave", {"path": str(preview), "destination": str(dest)}, env=env)
            self.assertEqual(dup.returncode, 1)
            self.assertFalse(json.loads(dup.stdout.strip())["ok"])

    def test_palette_apply_validates_preview_and_updates_prefs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = pathlib.Path(tmpdir) / "config"
            cfg.mkdir()
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state")}):
                colors = {
                    "background": "#111111", "panel": "#121212", "surface": "#131313",
                    "text": "#eeeeee", "muted": "#aaaaaa", "border": "#333333",
                    "green": "#00ff00", "yellow": "#ffff00", "purple": "#ff00ff",
                    "pink": "#ff88cc", "cyan": "#00ffff", "red": "#ff0000",
                    "primaryContainer": "#222222", "secondaryContainer": "#232323",
                    "tertiaryContainer": "#242424", "surfaceContainer": "#252525",
                    "surfaceContainerHigh": "#262626", "onPrimary": "#ffffff",
                    "accent": "#3366ff",
                }
                prefs = media_ops.Preferences()
                preview = {
                    "path": "/tmp/wall.png",
                    "paletteScheme": prefs.values["paletteScheme"],
                    "paletteMode": prefs.values["paletteMode"],
                    "paletteContrast": prefs.values["paletteContrast"],
                    "colors": colors,
                }
                res = media_ops.dispatch("paletteApply", {"path": "/tmp/wall.png", "preview": preview})
                self.assertTrue(res["ok"])
                self.assertEqual(res["preferences"]["accent"], "#3366ff")
                self.assertEqual(res["preferences"]["paletteSource"], "wallpaper")
                self.assertIn("paletteSinks", res)

                # Mismatched path must fail
                with self.assertRaises(ValueError):
                    media_ops.dispatch("paletteApply", {"path": "/tmp/other.png", "preview": preview})

    def test_gowall_apply_validates_boundary_and_applies(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            cache_dir = tmp / "cache"
            data_dir = tmp / "data"
            cfg_dir = tmp / "config"
            gowall_job = cache_dir / "lme-shell" / "gowall" / "session-1" / "job-1"
            gowall_job.mkdir(parents=True)
            preview = gowall_job / "0-img.png"
            preview.write_bytes(b"\x89PNG\r\n\x1a\n")

            with mock.patch.dict(os.environ, {
                "XDG_CACHE_HOME": str(cache_dir),
                "XDG_DATA_HOME": str(data_dir),
                "XDG_CONFIG_HOME": str(cfg_dir),
            }):
                with mock.patch.object(media_ops.Wallpapers, "apply", return_value="Wallpaper updated") as apply_mock:
                    res = media_ops.dispatch("gowallApply", {"path": str(preview), "output": ""})
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["message"], "Wallpaper updated")
                    apply_mock.assert_called_once()
                    applied_path = pathlib.Path(apply_mock.call_args[0][0])
                    self.assertTrue(applied_path.is_file())
                    self.assertTrue(applied_path.resolve().is_relative_to((data_dir / "lme-shell/wallpapers").resolve()))

    def test_appearance_save_apply_delete_and_palette_preset_reset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = pathlib.Path(tmpdir) / "config"
            state = pathlib.Path(tmpdir) / "state"
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(state)}):
                preset_res = media_ops.dispatch("palettePreset", {"id": "lme-dracula"})
                self.assertTrue(preset_res["ok"])
                self.assertEqual(preset_res["preferences"]["paletteSource"], "preset")

                save_res = media_ops.dispatch("appearanceSave", {"name": "Work"})
                self.assertEqual(save_res["message"], "Appearance profile saved")
                self.assertTrue(any(p["name"] == "Work" for p in save_res["preferences"]["appearanceProfiles"]))

                reset_res = media_ops.dispatch("paletteReset", {})
                self.assertEqual(reset_res["message"], "Dracula palette restored; element overrides preserved")
                self.assertEqual(reset_res["preferences"]["paletteSource"], "dracula")

                apply_res = media_ops.dispatch("appearanceApply", {"name": "Work"})
                self.assertEqual(apply_res["message"], "Appearance profile applied")
                self.assertEqual(apply_res["preferences"]["paletteSource"], "preset")

                del_res = media_ops.dispatch("appearanceDelete", {"name": "Work"})
                self.assertEqual(del_res["message"], "Appearance profile deleted")
                self.assertFalse(any(p["name"] == "Work" for p in del_res["preferences"]["appearanceProfiles"]))

                with self.assertRaises(ValueError):
                    media_ops.dispatch("appearanceDelete", {"name": "Dracula"})

    def test_settings_export_and_import_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            cfg = tmp / "config"
            state = tmp / "state"
            export_path = tmp / "export.json"
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(state)}):
                exp = media_ops.dispatch("settingsExport", {"path": str(export_path), "kind": "backup"})
                self.assertTrue(exp["ok"])
                self.assertTrue(export_path.is_file())
                imp = media_ops.dispatch("settingsImport", {"path": str(export_path)})
                self.assertTrue(imp["ok"])
                self.assertIn("Imported settings.", imp["message"])

    def test_palette_sink_status_and_synchronous_kitty_sync(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            cfg = tmp / "config"
            state = tmp / "state"
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(state)}):
                media_ops.palette_sinks._config = None
                st0 = media_ops.dispatch("paletteSinkStatus", {})
                self.assertFalse(st0["paletteSinks"]["kitty"]["enabled"])

                media_ops.dispatch("palettePreset", {"id": "lme-dracula"})
                sync_res = media_ops.dispatch("paletteSinkSync", {"enabled": True, "include": True})
                self.assertTrue(sync_res["ok"])
                self.assertTrue(sync_res["paletteSinks"]["kitty"]["enabled"])
                self.assertEqual(sync_res["paletteSinks"]["kitty"]["file"], "written")
                self.assertTrue((cfg / "kitty" / "lme-palette.conf").is_file())
                self.assertIn("include lme-palette.conf", (cfg / "kitty" / "kitty.conf").read_text(encoding="utf-8"))

                media_ops.palette_sinks._config = None
                st1 = media_ops.dispatch("paletteSinkStatus", {})
                self.assertTrue(st1["paletteSinks"]["kitty"]["enabled"])
                self.assertEqual(st1["paletteSinks"]["kitty"]["include"], "present")
                self.assertEqual(st1["paletteSinks"]["kitty"]["file"], "written")

                undo_res = media_ops.dispatch("paletteSinkUndo", {})
                self.assertTrue(undo_res["ok"])
                self.assertFalse(undo_res["paletteSinks"]["kitty"]["enabled"])
                self.assertFalse((cfg / "kitty" / "lme-palette.conf").exists())

    def test_wallpaper_transitions_cover_all_awww_modes(self):
        import wallpaper

        expected = {
            "none", "simple", "fade", "left", "right", "top", "bottom",
            "wipe", "wave", "grow", "center", "any", "outer", "random",
        }
        self.assertEqual(set(wallpaper.TRANSITIONS), expected)
        for mode in sorted(expected):
            self.assertEqual(wallpaper.validate("wallpaperTransition", mode), mode)
        with self.assertRaises(ValueError):
            wallpaper.validate("wallpaperTransition", "bogus-transition")


if __name__ == "__main__":
    unittest.main()
