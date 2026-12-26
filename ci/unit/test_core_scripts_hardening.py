"""Real-boundary unit tests for core scripts hardening and single-process clipboard supervisor."""
import base64
import fcntl
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import charge_control
import clipboard
import deploy_files
import deploy_state
import display_control
import display_layout
import feature_catalog
import shell_update
import sink_files

# Minimal valid 1x1 PNG.
_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ZkAAAAASUVORK5CYII="
)


def _git(cwd: pathlib.Path, *args: str) -> str:
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="LME Test",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="LME Test",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )
    proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=env, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"git {args} failed ({proc.returncode}): {proc.stderr}\n{proc.stdout}")
    return proc.stdout.strip()


class TestDisplayControlHardening(unittest.TestCase):
    def test_normalized_outputs_preserves_raw_current_mode_index(self):
        raw = {
            "eDP-1": {
                "make": "BOE",
                "model": "Panel",
                "modes": [
                    {"width": 0, "height": 1080, "refresh_rate": 60000},  # malformed, skipped
                    {"width": 1920, "height": 1080, "refresh_rate": 60000},
                    {"width": 1920, "height": 1080, "refresh_rate": 120000},
                ],
                "current_mode": 2,
                "logical": {"scale": 1.0, "x": 0, "y": 0, "width": 1920, "height": 1080},
            },
            "DP-1": {
                "make": "Dell",
                "model": "U2723QE",
                "modes": [
                    {"width": -1, "height": 1080, "refresh_rate": 60000},  # malformed, skipped
                    {"width": 2560, "height": 1440, "refresh_rate": 60000},
                    {"width": 3840, "height": 2160, "refresh_rate": 60000},
                ],
                "current_mode": 1,
                "logical": {"scale": 1.25, "x": 1920, "y": 0, "width": 2048, "height": 1152},
            },
        }
        outputs = {o["name"]: o for o in display_control.normalized_outputs(raw)}
        self.assertEqual(outputs["eDP-1"]["current"]["refresh"], 120000)
        self.assertEqual(outputs["DP-1"]["current"]["width"], 2560)
        self.assertTrue(outputs["eDP-1"]["enabled"])
        self.assertEqual(len(outputs["eDP-1"]["modes"]), 2)

    def test_decide_rejects_missing_or_non_numeric_deadline_and_watch_reverts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            ctrl = display_control.DisplayControl(runner=None, directory=root)
            old_sock = os.environ.get("NIRI_SOCKET")
            os.environ["NIRI_SOCKET"] = "/tmp/fake-niri.sock"
            try:
                for bad_state in (
                    {"token": "tok1", "status": "pending", "socket": "/tmp/fake-niri.sock", "layout": []},
                    {"token": "tok1", "status": "pending", "socket": "/tmp/fake-niri.sock", "deadline": "never", "layout": []},
                ):
                    ctrl.path.write_text(json.dumps(bad_state), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "expired"):
                        ctrl.decide("tok1", True)
            finally:
                if old_sock is None:
                    os.environ.pop("NIRI_SOCKET", None)
                else:
                    os.environ["NIRI_SOCKET"] = old_sock

            calls = []
            orig = [{"name": "eDP-1", "width": 1920, "height": 1080, "refresh": 60000, "scale": 1, "x": 0, "y": 0}]
            next_l = [{"name": "eDP-1", "width": 1920, "height": 1080, "refresh": 120000, "scale": 1, "x": 0, "y": 0}]
            preview_path = root / "preview.json"
            display_control.watch(
                preview_path,
                {"token": "t", "original": orig, "layout": next_l, "socket": "/tmp/fake-niri.sock"},
                lambda *args: calls.append(args),
                duration=0.05,
            )
            final = json.loads(preview_path.read_text(encoding="utf-8"))
            self.assertEqual(final["status"], "reverted")
            self.assertIn(("niri", "msg", "output", "eDP-1", "mode", "1920x1080@120.000"), calls)
            self.assertIn(("niri", "msg", "output", "eDP-1", "mode", "1920x1080@60.000"), calls)

    def test_display_layout_validation_bounds(self):
        with self.assertRaises(ValueError):
            display_layout.validate_layout([])
        with self.assertRaises(ValueError):
            display_layout.validate_layout(
                [{"name": "eDP-1", "width": 1920, "height": 1080, "refresh": 60000, "scale": 4.5, "x": 0, "y": 0}]
            )
        valid = display_layout.validate_layout(
            [{"name": "eDP-1", "width": 1920, "height": 1080, "refresh": 60000, "scale": 1.25, "x": 0, "y": 0}]
        )
        self.assertEqual(valid[0]["scale"], 1.25)


class TestChargeControlHardening(unittest.TestCase):
    def test_threshold_non_numeric_sysfs_and_priority_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = pathlib.Path(tmp) / "sys"
            bat = sysfs / "class/power_supply/BAT0"
            bat.mkdir(parents=True)
            (bat / "type").write_text("Battery\n", encoding="utf-8")
            thresh = bat / "charge_control_end_threshold"
            thresh.write_text("85\n", encoding="utf-8")
            (bat / "charge_types").write_text("[Standard] Long Life\n", encoding="utf-8")
            ideapad = sysfs / "bus/platform/devices/VPC2004:00"
            ideapad.mkdir(parents=True)
            (ideapad / "conservation_mode").write_text("0\n", encoding="utf-8")

            cc = charge_control.ChargeControl(sysfs=sysfs)
            st = cc.state()
            self.assertTrue(st["available"])
            self.assertEqual(st["kind"], "threshold")
            self.assertEqual(st["limitPercent"], 85)
            self.assertEqual(st["mode"], "conservation")

            # Transient non-numeric sysfs read after discovery must not raise ValueError.
            thresh.write_text("err\n", encoding="utf-8")
            bad = cc.state()
            self.assertFalse(bad["available"])
            self.assertIn("could not be read", bad["reason"])

            # Restore threshold and verify set_mode(100) + start threshold clamping.
            thresh.write_text("85\n", encoding="utf-8")
            start = bat / "charge_control_start_threshold"
            start.write_text("90\n", encoding="utf-8")
            res = cc.set_mode(85)
            self.assertEqual(res["limitPercent"], 85)
            self.assertEqual(start.read_text(encoding="utf-8").strip(), "80")

            # Charge-types fallback rolls back when firmware doesn't bracket requested mode.
            thresh.unlink()
            cc2 = charge_control.ChargeControl(sysfs=sysfs)
            st2 = cc2.state()
            self.assertEqual(st2["kind"], "charge-types")
            with self.assertRaises(ValueError):
                cc2.set_mode(85)
            self.assertEqual((bat / "charge_types").read_text(encoding="utf-8").strip(), "Standard")

            # trusted_helper rejects symlinks and non-root files.
            helper = pathlib.Path(tmp) / "helper"
            helper.write_text("#!/bin/sh\n", encoding="utf-8")
            link = pathlib.Path(tmp) / "helper-link"
            link.symlink_to(helper)
            self.assertFalse(charge_control.trusted_helper(helper, fresh=True))
            self.assertFalse(charge_control.trusted_helper(link, fresh=True))

    def test_ideapad_underscore_long_life_charge_types_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = pathlib.Path(tmp) / "sys"
            bat = sysfs / "class/power_supply/BAT1"
            bat.mkdir(parents=True)
            (bat / "type").write_text("Battery\n", encoding="utf-8")
            (bat / "charge_types").write_text("Fast Standard [Long_Life]\n", encoding="utf-8")

            cc = charge_control.ChargeControl(sysfs=sysfs)
            st = cc.state()
            self.assertTrue(st["available"])
            self.assertEqual(st["kind"], "charge-types")
            self.assertEqual(st["mode"], "conservation")

            (bat / "charge_types").write_text("[Fast] Standard Long_Life\n", encoding="utf-8")
            self.assertEqual(cc.state()["mode"], "max")


class TestDeployStateAndFilesHardening(unittest.TestCase):
    def test_transaction_rollback_and_missing_backup_preflight_prevents_partial_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            f1 = root / "first.txt"
            f2 = root / "second.txt"
            f1.write_text("orig-1\n", encoding="utf-8")
            f2.write_text("orig-2\n", encoding="utf-8")

            tx1 = deploy_state.Transaction(root / "journal-ok")
            tx1.write(f1, b"new-1\n")
            tx1.write(f2, b"new-2\n")
            tx1.finish()
            self.assertEqual(f1.read_text(encoding="utf-8"), "new-1\n")
            self.assertEqual(f2.read_text(encoding="utf-8"), "new-2\n")
            deploy_state.Transaction.rollback(root / "journal-ok")
            self.assertEqual(f1.read_text(encoding="utf-8"), "orig-1\n")
            self.assertEqual(f2.read_text(encoding="utf-8"), "orig-2\n")

            # Missing backup for entry 0 must fail pre-flight BEFORE mutating f2.
            tx2 = deploy_state.Transaction(root / "journal-corrupt")
            tx2.write(f1, b"v2-1\n")
            tx2.write(f2, b"v2-2\n")
            tx2.finish()
            (root / "journal-corrupt/0").unlink()
            with self.assertRaisesRegex(ValueError, "backup missing"):
                deploy_state.Transaction.rollback(root / "journal-corrupt")
            self.assertEqual(f2.read_text(encoding="utf-8"), "v2-2\n")

    def test_deploy_files_admit_and_desktop_exec_escaping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            repo = root / "repo"
            repo.mkdir()
            with self.assertRaises(ValueError):
                deploy_files.admit(repo / "inside.conf", repo)
            with self.assertRaises(ValueError):
                deploy_files.desktop_exec("/tmp/bad\npath")
            escaped = deploy_files.desktop_exec('/tmp/dir "$`%1')
            self.assertIn('\\\\"', escaped)
            self.assertIn("%%", escaped)
            self.assertIn("\\\\$", escaped)


class TestSinkFilesHardening(unittest.TestCase):
    def test_per_target_backups_and_symlink_restore_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            book = root / "state/sink-managed.json"
            k1 = root / "a/kitty.conf"
            k2 = root / "b/kitty.conf"
            k1.parent.mkdir(parents=True)
            k2.parent.mkdir(parents=True)
            k1.write_text("font_size 11\n", encoding="utf-8")
            k2.write_text("font_size 15\n", encoding="utf-8")

            edit = sink_files.ManagedEdit(book)
            self.assertEqual(edit.ensure_block(k1), "inserted")
            self.assertEqual(edit.ensure_block(k2), "inserted")
            self.assertEqual(edit.ensure_block(k1), "present")

            # Restoring k1 must restore k1's original content, never k2's.
            edit.restore_backup(k1)
            self.assertEqual(k1.read_text(encoding="utf-8"), "font_size 11\n")
            edit.restore_backup(k2)
            self.assertEqual(k2.read_text(encoding="utf-8"), "font_size 15\n")

            # Symlinked backup must be refused.
            secret = root / "secret.txt"
            secret.write_text("TOP_SECRET\n", encoding="utf-8")
            state = json.loads(book.read_text(encoding="utf-8"))
            bpath = pathlib.Path(state["paths"][str(k1.resolve())]["backup"])
            bpath.unlink()
            bpath.symlink_to(secret)
            with self.assertRaisesRegex(ValueError, "symlink"):
                edit.restore_backup(k1)
            self.assertEqual(k1.read_text(encoding="utf-8"), "font_size 11\n")

            # OwnedFile lifecycle.
            owned = sink_files.OwnedFile()
            pal = root / "lme-palette.conf"
            owned.write(pal, "foreground #ffffff\n")
            self.assertEqual(owned.read(pal), "foreground #ffffff\n")
            owned.remove(pal)
            self.assertIsNone(owned.read(pal))


class TestShellUpdateHardening(unittest.TestCase):
    def test_inspect_handles_symlink_lock_oserror_and_bare_remote_ff_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            remote = root / "remote.git"
            seed = root / "seed"
            work = root / "work"
            state_dir = root / "state"
            remote.mkdir()
            seed.mkdir()

            _git(remote, "init", "--bare", "-b", "main")
            _git(seed, "init", "-b", "main")
            (seed / "shell.qml").write_text("v1\n", encoding="utf-8")
            _git(seed, "add", "shell.qml")
            _git(seed, "commit", "-m", "init")
            _git(seed, "remote", "add", "origin", str(remote))
            _git(seed, "push", "-u", "origin", "main")
            _git(root, "clone", "--branch", "main", str(remote), str(work))

            updater = shell_update.ShellUpdate(work, state_dir=state_dir)
            # Dirty worktree must be rejected by local().
            (work / "dirty.txt").write_text("x\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Local changes"):
                updater.local()
            (work / "dirty.txt").unlink()

            # Push a new commit to remote and verify check + update.
            (seed / "shell.qml").write_text("v2\n", encoding="utf-8")
            _git(seed, "add", "shell.qml")
            _git(seed, "commit", "-m", "v2")
            _git(seed, "push", "origin", "main")

            checked = updater.perform("check")
            self.assertEqual(checked["stage"], "available")
            self.assertTrue(checked["canUpdate"])
            updated = updater.perform("update")
            self.assertEqual(updated["stage"], "updated")
            self.assertEqual((work / "shell.qml").read_text(encoding="utf-8"), "v2\n")

            # Symlinked lock while stage is busy must return blocked, not crash with OSError.
            updater.write(updater.state("updating", "busy"))
            target_file = root / "decoy.lock"
            target_file.write_text("", encoding="utf-8")
            if updater.lock_path.exists() or updater.lock_path.is_symlink():
                updater.lock_path.unlink()
            updater.lock_path.symlink_to(target_file)
            inspected = updater.inspect()
            self.assertEqual(inspected["stage"], "blocked")


class TestFeatureCatalogAdmission(unittest.TestCase):
    def test_real_catalog_passes_and_noncanonical_index_is_rejected(self):
        keys = feature_catalog.page_keys()
        self.assertIn("vpn", keys)
        self.assertIn("lock", keys)
        real_index_path = REPO_ROOT / "config/features.json"
        real_index = feature_catalog.document(real_index_path)
        self.assertEqual(real_index_path.read_text(encoding="utf-8"), feature_catalog.canonical_index(real_index))

        # Build a self-contained temporary repo executing scripts/feature_catalog.py --check
        # against canonical, non-canonical, and escaping-resource catalogs.
        with tempfile.TemporaryDirectory() as tmp:
            mini = pathlib.Path(tmp)
            (mini / "scripts").mkdir()
            (mini / "scripts" / "feature_catalog.py").write_text(
                (REPO_ROOT / "scripts" / "feature_catalog.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (mini / "config").mkdir()
            (mini / "qml").mkdir()
            (mini / "qml/DemoPage.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
            (mini / "config/demo.json").write_text(
                json.dumps(
                    {
                        "id": "demo",
                        "sources": ["qml/DemoPage.qml"],
                        "settingsPage": {"key": "demo", "title": "Demo", "icon": "settings", "entry": "qml/DemoPage.qml"},
                    }
                ),
                encoding="utf-8",
            )
            index_obj = {
                "version": 1,
                "features": [
                    {
                        "id": "demo",
                        "descriptor": "config/demo.json",
                        "enabled": True,
                        "startup": {"settingsPage": {"key": "demo", "title": "Demo", "icon": "settings", "entry": "qml/DemoPage.qml"}},
                    }
                ],
            }
            (mini / "config/features.json").write_text(feature_catalog.canonical_index(index_obj), encoding="utf-8")
            loaded = feature_catalog.load_catalog(mini)
            self.assertEqual(loaded["ids"]["settingsPage"], ["demo"])

            ok_proc = subprocess.run(
                [sys.executable, str(mini / "scripts/feature_catalog.py"), "--check"],
                cwd=mini,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)

            # Non-canonical formatting must fail --check.
            (mini / "config/features.json").write_text(json.dumps(index_obj, indent=2) + "\n", encoding="utf-8")
            bad_proc = subprocess.run(
                [sys.executable, str(mini / "scripts/feature_catalog.py"), "--check"],
                cwd=mini,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_proc.returncode, 0, "Non-canonical config/features.json must fail --check")
            self.assertIn("Noncanonical feature index", bad_proc.stderr)

            # Escaping resource path must be rejected by load_catalog.
            (mini / "config/demo.json").write_text(
                json.dumps({"id": "demo", "sources": ["../escape.qml"]}),
                encoding="utf-8",
            )
            (mini / "config/features.json").write_text(feature_catalog.canonical_index(index_obj), encoding="utf-8")
            with self.assertRaises(feature_catalog.CatalogError):
                feature_catalog.load_catalog(mini)


class TestSingleProcessClipboardWatch(unittest.TestCase):
    def test_clipboard_watch_both_captures_text_and_image_and_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            hist_dir = root / "hist"
            png_path = root / "tiny.png"
            png_path.write_bytes(_TINY_PNG)

            fake_wl_paste = bin_dir / "wl-paste"
            fake_wl_paste.write_text(
                "#!/usr/bin/env python3\n"
                "import os, signal, subprocess, sys, time\n"
                "kind = sys.argv[sys.argv.index('--type') + 1]\n"
                "watch_cmd = sys.argv[sys.argv.index('--watch') + 1:]\n"
                "env = dict(os.environ, CLIPBOARD_STATE='data')\n"
                "if kind == 'text':\n"
                "    subprocess.run(watch_cmd, input=b'hello single proc', env=env, check=True)\n"
                "else:\n"
                f"    data = open({str(png_path)!r}, 'rb').read()\n"
                "    subprocess.run(watch_cmd, input=data, env=env, check=True)\n"
                "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
                "while True:\n"
                "    time.sleep(0.05)\n",
                encoding="utf-8",
            )
            fake_wl_paste.chmod(0o755)
            fake_wl_copy = bin_dir / "wl-copy"
            fake_wl_copy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_wl_copy.chmod(0o755)

            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            env["XDG_CONFIG_HOME"] = str(root / "cfg")

            proc = subprocess.Popen(
                [
                    sys.executable, "-u",
                    str(SCRIPTS_DIR / "clipboard_watch.py"),
                    "--parent", str(os.getpid()),
                    "--kind", "both",
                    "--directory", str(hist_dir),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            lines = []
            try:
                deadline = time.monotonic() + 5.0
                while len(lines) < 2 and time.monotonic() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    lines.append(line.strip())

                # Both per-kind flock files must be held by the single supervisor.
                for k in ("text", "image"):
                    fd = os.open(hist_dir / f"capture-{k}.lock", os.O_WRONLY | os.O_CREAT, 0o600)
                    try:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finally:
                        os.close(fd)
            finally:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
                    raise
                finally:
                    if proc.stdout:
                        proc.stdout.close()
                    if proc.stderr:
                        proc.stderr.close()

            self.assertEqual(len(lines), 2, f"Expected 2 revision events, got {lines}")
            revs = sorted(json.loads(ln)["revision"] for ln in lines)
            self.assertEqual(revs, [1, 2])
            self.assertEqual(list(hist_dir.glob(".ingest-*.fifo")), [])

            hist = clipboard.History(hist_dir)
            try:
                kinds = {e["kind"] for e in hist.entries()}
                self.assertEqual(kinds, {"text", "image"})
            finally:
                hist.db.close()


if __name__ == "__main__":
    unittest.main()
