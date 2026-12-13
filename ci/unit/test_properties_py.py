"""Deterministic stdlib property-based fuzz tests covering core Python invariants (1-5, 7, 14).

Zero third-party dependencies (stdlib `random.Random` with fixed seeds) so tests run
identically offline and in CI while catching boundary/invariant regressions across
hundreds of randomized inputs.
"""
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
for rel in ("scripts", "scripts/perf"):
    p = str(REPO_ROOT / rel)
    if p not in sys.path:
        sys.path.insert(0, p)

import analyze  # noqa: E402
from command_runner import CommandError  # noqa: E402
import idle_control  # noqa: E402
import prefs_store  # noqa: E402
import vpn_app_sync  # noqa: E402
import vpn_control  # noqa: E402
import vpn_presets  # noqa: E402

SAMPLE_CA = "-----BEGIN CERTIFICATE-----\nMIIFakeCaCert==\n-----END CERTIFICATE-----"


class TestPythonPropertyInvariants(unittest.TestCase):
    # Invariant 1: VPN iface validation & OVPN sanitizer
    def test_prop_vpn_iface_and_ovpn_sanitizer(self):
        rng = random.Random(2026121401)
        valid_re = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,14}$")
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:- \n\t;/&|`$()\"'\\"
        for _ in range(200):
            s = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 24)))
            stripped = s.strip()
            if valid_re.fullmatch(stripped):
                self.assertEqual(vpn_control.validate_iface(s), stripped)
            else:
                with self.assertRaises(ValueError):
                    vpn_control.validate_iface(s)

        forbidden = [
            "script-security 2",
            "up /bin/sh",
            "down /bin/sh",
            "plugin /tmp/x.so",
            "http-proxy 198.51.100.1 8080",
            "socks-proxy 198.51.100.1 1080",
            "dhcp-option DNS 9.9.9.9",
            "redirect-gateway def1",
            "log /tmp/x.log",
            "status /tmp/s.log",
        ]
        for _ in range(40):
            picked = rng.sample(forbidden, k=rng.randint(1, len(forbidden)))
            injected = [rng.choice([line, line.upper(), "  " + line]) for line in picked]
            raw = "\n".join([
                "client", "dev tun", "proto udp", "remote 203.0.113.10 1194",
                *injected, f"<ca>\n{SAMPLE_CA}\n</ca>",
            ])
            cleaned = vpn_presets.sanitize_ovpn_text(raw)
            for line in cleaned.splitlines():
                tok = line.strip().split(None, 1)[0].lower() if line.strip() else ""
                self.assertNotIn(tok, vpn_presets._FORBIDDEN_OVPN_DIRECTIVES)
            self.assertIn("route-nopull", cleaned)

    # Invariant 2: VPN multi-slice bijection (cgroup <-> fwmark <-> table <-> DNS DNAT <-> masquerade)
    def test_prop_vpn_multi_slice_bijection(self):
        rng = random.Random(2026121402)
        keys = ["us", "fr", "jp", "de", "nl", "sg", "ca", "gb", "se", "ch"]
        for _ in range(50):
            count = rng.randint(1, 8)
            chosen_keys = rng.sample(keys, k=count)
            specs = []
            for idx, key in enumerate(chosen_keys):
                iface = f"tun{idx}" if idx % 2 == 0 else f"wg{idx}"
                dns = f"10.{rng.randint(1, 250)}.{rng.randint(0, 250)}.{rng.randint(1, 254)}"
                specs.append(f"{key}:{iface}@{dns}")
            slots = vpn_control.parse_slot_specs(specs)
            self.assertEqual(len(slots), count)
            self.assertEqual(len({s["fwmark"] for s in slots}), count)
            self.assertEqual(len({s["table"] for s in slots}), count)
            self.assertEqual(len({s["prio"] for s in slots}), count)
            uid = rng.randint(1000, 60000)
            nft = vpn_control.build_multi_split_nft(slots, uid, block_ipv6=True)
            for s in slots:
                mark_hex = f"0x{s['fwmark']:x}"
                slice_path = f"user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-lme_vpn_c_{s['key']}.slice"
                self.assertIn(f'socket cgroupv2 level 5 "{slice_path}" meta mark set {mark_hex}', nft)
                self.assertIn(f'dnat ip to {s["dns"]}:53', nft)
                self.assertIn(f'meta mark {mark_hex} oifname "{s["iface"]}" masquerade', nft)

    # Invariant 3: VPN unprivileged status boolean formula & fail-closed reconcile preservation
    def test_prop_vpn_status_and_reconcile_invariants(self):
        rng = random.Random(2026121403)
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            for _ in range(40):
                mode = rng.choice(["off", "inclusive", "vpn-only"])
                ip_present = rng.choice([True, False])
                has_mark = rng.choice([True, False])
                vpn_control._write_state({"appSplitMode": mode, "killSwitchMode": "off"}, path=state_path)
                rules = "4800:\tfrom all fwmark 0x1e100 lookup 51830\n" if has_mark else "0:\tfrom all lookup local\n"
                fake_proc = subprocess.CompletedProcess(["ip", "rule", "show"], 0, rules, "")
                with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                     mock.patch.object(os, "geteuid", return_value=1000), \
                     mock.patch.object(vpn_control.shutil, "which", return_value="/usr/sbin/ip" if ip_present else None), \
                     mock.patch.object(vpn_control, "_run", return_value=fake_proc), \
                     mock.patch.object(vpn_control, "trusted_helper", return_value=True):
                    st = vpn_control._status()
                expected = (mode != "off") and ip_present and has_mark
                self.assertEqual(st["appSplitActive"], expected)

    # Invariant 4: VPN process tree & Chromium NetworkService exact targeting
    def test_prop_vpn_process_tree_and_network_service_selection(self):
        rng = random.Random(2026121404)
        target_slice = "app-lme_vpn_c_fr.slice"
        for _ in range(40):
            procs = {10: {"ppid": 1, "comm": "steam", "cmdline": ["/usr/bin/steam"], "cgroup": "0::/user.slice"}}
            expected_stale = set()
            next_pid = 100
            for _ in range(rng.randint(2, 12)):
                pid = next_pid
                next_pid += 1
                parent = rng.choice([10, 1])
                is_netsvc = rng.choice([True, False])
                in_target = rng.choice([True, False])
                cmdline = ["/proc/self/exe", "--utility-sub-type=network.mojom.NetworkService"] if is_netsvc else ["/proc/self/exe", "--type=renderer"]
                cgroup = f"0::/.../{target_slice}/app.scope" if in_target else "0::/.../app-direct.scope"
                procs[pid] = {"ppid": parent, "comm": "helper", "cmdline": cmdline, "cgroup": cgroup}
                if parent == 10 and is_netsvc and not in_target:
                    expected_stale.add(pid)
            matched = vpn_app_sync.find_matching_pids("steam", procs)
            stale = set(vpn_app_sync.find_stale_network_service_pids(matched, procs, target_slice))
            self.assertEqual(stale, expected_stale)

    # Invariant 5: Idle/suspend settle window strictly bounded by deadline
    def test_prop_idle_post_lock_settle_bounds(self):
        rng = random.Random(2026121405)
        for _ in range(50):
            now = rng.uniform(0.0, 1000.0)
            deadline = now + rng.uniform(-2.0, 3.0)
            duration = rng.uniform(0.05, 1.0)
            slept = []
            with mock.patch("idle_control.time.monotonic", return_value=now), \
                 mock.patch("idle_control.time.sleep", side_effect=slept.append):
                idle_control.wait_post_lock_settle(deadline=deadline, duration=duration)
            if deadline <= now:
                self.assertEqual(slept, [])
            else:
                self.assertEqual(len(slept), 1)
                self.assertGreater(slept[0], 0.0)
                self.assertLessEqual(slept[0], duration + 1e-9)
                self.assertLessEqual(now + slept[0], deadline + 1e-9)

    # Invariant 7: Prefs store durability (unknown key preservation, corrupt refusal, NaN/inf rejection)
    def test_prop_prefs_store_durability_and_validation(self):
        rng = random.Random(2026121407)
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "settings.json"
            for idx in range(25):
                unknown_key = f"futureCustomKey_{idx}_{rng.randint(10, 99)}"
                unknown_val = rng.choice(["keep-me", rng.randint(1, 999), [1, 2]])
                path.write_text(json.dumps({unknown_key: unknown_val, "nightLightTemperature": 4000}), encoding="utf-8")
                prefs = prefs_store.Preferences(path=path)
                new_val = rng.choice(range(2500, 6001, 100))
                prefs.update({"nightLightTemperature": new_val})
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["nightLightTemperature"], new_val)
                self.assertEqual(saved[unknown_key], unknown_val)

            corrupt_bytes = b"{not valid json \x00\xff"
            path.write_bytes(corrupt_bytes)
            with self.assertRaises(CommandError):
                prefs_store.Preferences(path=path).update({"nightLightTemperature": 4200})
            self.assertEqual(path.read_bytes(), corrupt_bytes)

            for bad_num in (math.nan, math.inf, -math.inf, 10**300):
                with self.assertRaises(ValueError):
                    prefs_store.validate_preference("nightLightTemperature", bad_num)

    # Invariant 14: Perf budget scaling & A/B regression filter
    def test_prop_perf_budget_and_ab_regression_filter(self):
        rng = random.Random(2026121414)
        for _ in range(40):
            hz = rng.choice([30.0, 60.0, 75.0, 90.0, 120.0, 144.0, 165.0, 240.0, 360.0])
            budget = analyze.frame_budget({"screen": {"refresh_hz": hz}})
            self.assertAlmostEqual(budget, round(1000.0 / hz, 2), places=2)
            # Gaps cleanly within 1x budget must yield 0 over_16.6 frames
            good_events = [SimpleNamespace(epoch=i * budget, kind="F", text="bar") for i in range(1, 8)]
            g_good = analyze.frame_gaps(good_events, since_ms=0.0, budget_ms=budget)
            self.assertEqual(g_good["bar"]["over_16.6"], 0)
            # Gaps slightly over 2x budget (cleanly within FRAME_TOLERANCE_MS) must be flagged as over_16.6
            late_gap = 2 * budget + 0.25
            bad_events = [SimpleNamespace(epoch=i * late_gap, kind="F", text="bar") for i in range(1, 6)]
            g_bad = analyze.frame_gaps(bad_events, since_ms=0.0, budget_ms=budget)
            self.assertEqual(g_bad["bar"]["over_16.6"], 4)

            freeze_delta = rng.randint(1, 5)
            steps_delta = rng.randint(1, 5)
            small_ms_delta = rng.uniform(0.1, 1.5)
            a = {"metrics": {"s1.fast.freeze_reps": 0, "s3.failed_steps": 0, "s4.close_ms.p95": 10.0, "s1.fast.reps": 10}}
            b = {"metrics": {"s1.fast.freeze_reps": freeze_delta, "s3.failed_steps": steps_delta,
                             "s4.close_ms.p95": 10.0 + small_ms_delta, "s1.fast.reps": 25}}
            keys = [row[0] for row in analyze.ab_regressions(a, b)]
            self.assertIn("s1.fast.freeze_reps", keys)
            self.assertIn("s3.failed_steps", keys)
            self.assertNotIn("s1.fast.reps", keys)
            self.assertNotIn("s4.close_ms.p95", keys)


if __name__ == "__main__":
    unittest.main()
