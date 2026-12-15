"""Real-boundary unit tests for scripts/vpn_control.py."""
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
SCRIPT_PATH = REPO_ROOT / "scripts" / "vpn_control.py"
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import vpn_control  # noqa: E402


class TestBuildKillswitchNft(unittest.TestCase):
    def test_valid_killswitch_rules_with_lan_tailscale_and_endpoint(self):
        script = vpn_control.build_killswitch_nft(
            "wg-work",
            endpoint_ip="203.0.113.10",
            endpoint_port=51820,
            endpoint_proto="udp",
            allow_lan=True,
            allow_tailscale=True,
        )
        self.assertIn("add table inet lme_vpn", script)
        self.assertIn("table inet lme_vpn {", script)
        self.assertIn("type filter hook output priority 0; policy drop;", script)
        self.assertIn('oifname "lo" accept', script)
        self.assertIn("ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } accept", script)
        self.assertIn("ip6 daddr { fc00::/7, fe80::/10 } accept", script)
        self.assertIn('oifname "tailscale0" accept', script)
        self.assertIn("ip daddr 100.64.0.0/10 accept", script)
        self.assertIn("ip daddr 203.0.113.10 udp dport 51820 accept", script)
        self.assertIn('oifname "wg-work" accept', script)

    def test_strict_mode_omits_lan_and_tailscale_and_supports_ipv6_endpoint(self):
        script = vpn_control.build_killswitch_nft(
            "tun0",
            endpoint_ip="2001:db8::1",
            endpoint_port=443,
            endpoint_proto="tcp",
            allow_lan=False,
            allow_tailscale=False,
        )
        self.assertNotIn("192.168.0.0/16", script)
        self.assertNotIn("tailscale0", script)
        self.assertIn("ip6 daddr 2001:db8::1 tcp dport 443 accept", script)
        self.assertIn('oifname "tun0" accept', script)

    def test_rejects_injection_and_invalid_inputs(self):
        for bad_iface in ("", "wg0; rm -rf /", "wg0\naccept", "too-long-iface-16", "-bad"):
            with self.assertRaises(ValueError):
                vpn_control.build_killswitch_nft(bad_iface)
        for bad_ip in ("203.0.113.10 accept", "not-an-ip", "999.999.999.999"):
            with self.assertRaises(ValueError):
                vpn_control.build_killswitch_nft("wg0", endpoint_ip=bad_ip)
        for bad_port in (-1, 65536, "51820;drop"):
            with self.assertRaises(ValueError):
                vpn_control.build_killswitch_nft("wg0", endpoint_port=bad_port)
        with self.assertRaises(ValueError):
            vpn_control.build_killswitch_nft("wg0", endpoint_proto="icmp")


class TestBuildAppSplitNft(unittest.TestCase):
    def test_valid_bypass_and_vpn_only_rules(self):
        bypass = vpn_control.build_app_split_nft("bypass", 1000)
        self.assertIn("table inet lme_vpn_split {", bypass)
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_bypass.slice" meta mark set 0x1e000',
            bypass,
        )
        vpn_only = vpn_control.build_app_split_nft("vpn-only", 1001)
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1001.slice/user@1001.service/app.slice/app-lme_vpn_vpn-only.slice" meta mark set 0x1e000',
            vpn_only,
        )

    def test_rejects_invalid_mode_uid_and_fwmark(self):
        for bad_mode in ("", "all", "bypass\naccept"):
            with self.assertRaises(ValueError):
                vpn_control.build_app_split_nft(bad_mode, 1000)
        for bad_uid in (-1, 2147483648, "1000", True):
            with self.assertRaises(ValueError):
                vpn_control.build_app_split_nft("bypass", bad_uid)
        for bad_mark in (0, -1, 0x100000000, "0x1e000"):
            with self.assertRaises(ValueError):
                vpn_control.build_app_split_nft("bypass", 1000, fwmark=bad_mark)


class TestParseWgDump(unittest.TestCase):
    def test_parses_peers_and_never_emits_secrets(self):
        dump = (
            "SECRET_PRIVATE_KEY_DO_NOT_LEAK\tPUBLIC_IFACE_KEY\t51820\toff\n"
            "PEER_PUB_KEY_1234567890\tSECRET_PSK_DO_NOT_LEAK\t203.0.113.5:51820\t10.42.0.0/16,192.168.1.0/24\t1700000000\t12345\t67890\t25\n"
            "PEER_PUB_KEY_SECOND\t(none)\t(none)\t(none)\t0\t0\t0\toff\n"
        )
        parsed = vpn_control.parse_wg_dump(dump, iface="wg-work")
        self.assertEqual(parsed["interface"], "wg-work")
        self.assertEqual(parsed["listenPort"], 51820)
        self.assertEqual(len(parsed["peers"]), 2)
        first, second = parsed["peers"]
        self.assertEqual(first["publicKeyPrefix"], "PEER_PUB_KEY")
        self.assertEqual(first["endpoint"], "203.0.113.5:51820")
        self.assertEqual(first["allowedIps"], ["10.42.0.0/16", "192.168.1.0/24"])
        self.assertEqual(first["latestHandshake"], 1700000000)
        self.assertEqual(first["rxBytes"], 12345)
        self.assertEqual(first["txBytes"], 67890)
        self.assertEqual(second["endpoint"], "")
        self.assertEqual(second["allowedIps"], [])
        serialized = json.dumps(parsed)
        self.assertNotIn("privateKey", serialized)
        self.assertNotIn("presharedKey", serialized)
        self.assertNotIn("SECRET_PRIVATE_KEY_DO_NOT_LEAK", serialized)
        self.assertNotIn("SECRET_PSK_DO_NOT_LEAK", serialized)

    def test_empty_dump_returns_empty_peers(self):
        self.assertEqual(
            vpn_control.parse_wg_dump("", iface="wg0"),
            {"interface": "wg0", "listenPort": 0, "peers": []},
        )


class TestTrustedHelper(unittest.TestCase):
    def test_refuses_missing_symlink_and_writable_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            missing = root / "missing-helper"
            self.assertFalse(vpn_control.trusted_helper(missing, fresh=True))

            target = root / "real-helper"
            target.write_text("#!/bin/sh\n", encoding="utf-8")
            os.chmod(target, 0o755)
            link = root / "symlink-helper"
            link.symlink_to(target)
            self.assertFalse(vpn_control.trusted_helper(link, fresh=True))

            os.chmod(target, 0o777)
            self.assertFalse(vpn_control.trusted_helper(target, fresh=True))

    def test_accepts_root_owned_0755_and_rejects_root_owned_group_writable(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper = pathlib.Path(tmp) / "lme-shell-vpn"
            helper.write_text("#!/usr/bin/python3\n", encoding="utf-8")
            root_safe = os.stat_result((stat.S_IFREG | 0o755, 0, 0, 1, 0, 0, 10, 0, 0, 0))
            root_dir = os.stat_result((stat.S_IFDIR | 0o755, 0, 0, 1, 0, 0, 0, 0, 0, 0))
            root_writable = os.stat_result((stat.S_IFREG | 0o775, 0, 0, 1, 0, 0, 10, 0, 0, 0))

            def fake_stat(self_path, *args, **kwargs):
                return root_safe if self_path == helper else root_dir

            with mock.patch.object(pathlib.Path, "stat", fake_stat):
                self.assertTrue(vpn_control.trusted_helper(helper, fresh=True))

            def fake_stat_writable(self_path, *args, **kwargs):
                return root_writable if self_path == helper else root_dir

            with mock.patch.object(pathlib.Path, "stat", fake_stat_writable):
                self.assertFalse(vpn_control.trusted_helper(helper, fresh=True))


class TestUplinkAndUidHelpers(unittest.TestCase):
    def test_select_uplink_route_picks_lowest_metric_physical_dev(self):
        routes = json.dumps([
            {"dst": "default", "dev": "lo", "metric": 1},
            {"dst": "default", "dev": "tailscale0", "metric": 5},
            {"dst": "default", "dev": "tun0", "metric": 10},
            {"dst": "default", "dev": "tap1", "metric": 15},
            {"dst": "default", "dev": "wg1", "metric": 20},
            {"dst": "default", "dev": "eth-vpn", "gateway": "10.9.0.1", "metric": 25},
            {"dst": "default", "dev": "wlan0", "gateway": "192.168.1.1", "metric": 600},
            {"dst": "default", "dev": "enp3s0", "gateway": "10.0.0.1", "metric": 100},
        ])
        self.assertEqual(
            vpn_control.select_uplink_route(routes, vpn_iface="eth-vpn"),
            {"dev": "enp3s0", "gateway": "10.0.0.1"},
        )
        self.assertIsNone(vpn_control.select_uplink_route("[]", vpn_iface="wg0"))
        self.assertIsNone(vpn_control.select_uplink_route("not-json", vpn_iface="wg0"))

    def test_resolve_uid_uses_pkexec_uid_and_rejects_root_without_explicit_zero(self):
        self.assertEqual(vpn_control.resolve_uid(None, env={"PKEXEC_UID": "1005"}), 1005)
        self.assertEqual(vpn_control.resolve_uid(0, env={}), 0)
        for bad_pkexec in ("0", "-1", "notanint"):
            with self.assertRaises(ValueError):
                vpn_control.resolve_uid(None, env={"PKEXEC_UID": bad_pkexec})
        with mock.patch.object(os, "getuid", return_value=0):
            with self.assertRaises(ValueError):
                vpn_control.resolve_uid(None, env={})
        with mock.patch.object(os, "getuid", return_value=1000):
            self.assertEqual(vpn_control.resolve_uid(None, env={}), 1000)

    def test_state_metadata_permissions_and_status_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp) / "lme-shell-vpn"
            state_path = state_dir / "state.json"
            vpn_control._write_state(
                {"killSwitchMode": "strict", "allowTailscale": False, "killSwitchIface": "wg0"},
                path=state_path,
            )
            vpn_control._write_state(
                {"appSplitMode": "bypass", "appSplitIface": "wg0"},
                path=state_path,
            )
            self.assertEqual(stat.S_IMODE(state_dir.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(state_path.stat().st_mode), 0o644)
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_table_exists", return_value=True), \
                 mock.patch.object(vpn_control, "trusted_helper", return_value=True):
                st = vpn_control._status()
            self.assertEqual(st["killSwitchMode"], "strict")
            self.assertFalse(st["allowTailscale"])
            self.assertEqual(st["appSplitMode"], "bypass")
            self.assertEqual(st["appSplitIface"], "wg0")


class TestVpnControlCliDryRun(unittest.TestCase):
    def _run_cli(self, *args, env=None):
        run_env = os.environ.copy()
        if env is not None:
            run_env.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            cwd=REPO_ROOT,
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_status_killswitch_on_and_split_apply_dry_run(self):
        st = self._run_cli("status")
        self.assertEqual(st.returncode, 0, st.stderr)
        st_data = json.loads(st.stdout)
        self.assertIn("helperPath", st_data)
        self.assertIsInstance(st_data["helperInstalled"], bool)
        self.assertIsInstance(st_data["killSwitchActive"], bool)
        self.assertIsInstance(st_data["appSplitActive"], bool)
        self.assertIn("killSwitchMode", st_data)
        self.assertIn("allowTailscale", st_data)
        self.assertIn("appSplitMode", st_data)
        self.assertIn("appSplitIface", st_data)

        ks = self._run_cli(
            "killswitch-on",
            "--iface", "wg0",
            "--endpoint-ip", "203.0.113.10",
            "--endpoint-port", "51820",
            "--dry-run",
        )
        self.assertEqual(ks.returncode, 0, ks.stderr)
        ks_data = json.loads(ks.stdout)
        self.assertTrue(ks_data["ok"])
        self.assertTrue(ks_data["dryRun"])
        self.assertEqual(ks_data["iface"], "wg0")
        self.assertIn("table inet lme_vpn {", ks_data["nft"])

        sp = self._run_cli("split-apply", "--mode", "bypass", "--iface", "wg0", "--uid", "1000", "--dry-run")
        self.assertEqual(sp.returncode, 0, sp.stderr)
        sp_data = json.loads(sp.stdout)
        self.assertTrue(sp_data["ok"])
        self.assertTrue(sp_data["dryRun"])
        self.assertEqual(sp_data["mode"], "bypass")
        self.assertEqual(sp_data["uid"], 1000)
        self.assertEqual(sp_data["iface"], "wg0")
        self.assertIn("0x1e000", sp_data["nft"])
        self.assertIn("socket cgroupv2 level 5", sp_data["nft"])
        self.assertEqual(sp_data["ip_rule"][:4], ["ip", "rule", "add", "prio"])
        self.assertEqual(sp_data["commands"][0][:4], ["ip", "rule", "add", "prio"])
        self.assertTrue(sp_data["routes"])
        self.assertIn("51822", sp_data["routes"][0])

        sp_pkexec = self._run_cli("split-apply", "--mode", "vpn-only", "--iface", "wg0", "--dry-run", env={"PKEXEC_UID": "1042"})
        self.assertEqual(sp_pkexec.returncode, 0, sp_pkexec.stderr)
        sp_pkexec_data = json.loads(sp_pkexec.stdout)
        self.assertEqual(sp_pkexec_data["uid"], 1042)
        self.assertEqual(sp_pkexec_data["routes"][0], ["ip", "route", "replace", "default", "dev", "wg0", "table", "51822"])

        sp_missing_iface = self._run_cli("split-apply", "--mode", "vpn-only", "--uid", "1000", "--dry-run")
        self.assertNotEqual(sp_missing_iface.returncode, 0)

        bad = self._run_cli("killswitch-on", "--iface", "wg0;bad", "--dry-run")
        self.assertNotEqual(bad.returncode, 0)


class TestMultiCountrySplit(unittest.TestCase):
    def _run_cli(self, *args, env=None):
        run_env = os.environ.copy()
        if env is not None:
            run_env.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            cwd=REPO_ROOT,
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_slot_key_and_spec_validation(self):
        self.assertEqual(vpn_control.validate_slot_key("jp"), "jp")
        self.assertEqual(vpn_control.validate_slot_key("default"), "default")
        self.assertEqual(vpn_control.validate_slot_key("us_west_1"), "us_west_1")
        for bad in ("", "JP", "../etc", "jp;rm", "0123456789abcdefg", "-jp"):
            with self.assertRaises(ValueError):
                vpn_control.validate_slot_key(bad)

        slots = vpn_control.parse_slot_specs(["jp:tun0", "nl:tun1@10.42.0.1", "default:wg0"])
        self.assertEqual(len(slots), 3)
        self.assertEqual(slots[0]["key"], "jp")
        self.assertEqual(slots[0]["iface"], "tun0")
        self.assertEqual(slots[0]["dns"], "1.1.1.1")
        self.assertEqual(slots[0]["fwmark"], 0x1e100)
        self.assertEqual(slots[0]["table"], 51830)
        self.assertEqual(slots[0]["prio"], 4800)
        self.assertEqual(slots[1]["dns"], "10.42.0.1")
        self.assertEqual(slots[2]["fwmark"], 0x1e102)
        self.assertEqual(slots[2]["table"], 51832)
        self.assertEqual(slots[2]["prio"], 4802)

        with self.assertRaises(ValueError):
            vpn_control.parse_slot_specs([])
        with self.assertRaises(ValueError):
            vpn_control.parse_slot_specs(["jp:tun0", "jp:tun1"])
        with self.assertRaises(ValueError):
            vpn_control.parse_slot_specs([f"c{i}:tun{i}" for i in range(17)])

    def test_build_multi_split_nft_and_routes_never_touch_main(self):
        slots = vpn_control.parse_slot_specs(["jp:tun0", "nl:tun1@10.42.0.1"])
        nft_script = vpn_control.build_multi_split_nft(slots, 1000, block_ipv6=True)
        self.assertIn("table inet lme_vpn_split {", nft_script)
        self.assertIn("chain output_nat {", nft_script)
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_c_jp.slice" ip daddr 127.0.0.53 udp dport 53 dnat ip to 1.1.1.1:53',
            nft_script,
        )
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_c_nl.slice" ip daddr 127.0.0.53 udp dport 53 dnat ip to 10.42.0.1:53',
            nft_script,
        )
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_c_jp.slice" meta mark set 0x1e100',
            nft_script,
        )
        self.assertIn(
            'socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_c_nl.slice" meta mark set 0x1e101',
            nft_script,
        )
        self.assertIn('meta mark 0x1e100 oifname "tun0" masquerade', nft_script)
        self.assertIn('meta mark 0x1e101 oifname "tun1" masquerade', nft_script)
        self.assertIn("meta nfproto ipv6 ip6 daddr != { ::1, fe80::/10, fc00::/7 } reject", nft_script)

        plan = vpn_control.build_multi_split_route_commands(slots, fail_closed=True)
        joined = "\n".join(" ".join(c) for c in plan["commands"])
        self.assertIn("ip route replace default dev tun0 table 51830", joined)
        self.assertIn("ip route replace default dev tun1 table 51831", joined)
        self.assertIn("ip route replace blackhole default metric 10000 table 51830", joined)
        self.assertIn("ip rule add prio 4800 fwmark 0x1e100 lookup 51830", joined)
        self.assertIn("ip rule add prio 4801 fwmark 0x1e101 lookup 51831", joined)
        self.assertIn("net.ipv4.conf.tun0.rp_filter=2", joined)
        self.assertIn("net.ipv4.conf.tun0.src_valid_mark=1", joined)
        self.assertIn("net.ipv4.conf.tun0.route_localnet=1", joined)
        self.assertNotIn("table main", joined)

    def test_cli_multi_split_dry_run_and_iface_down(self):
        res = self._run_cli(
            "multi-split-apply",
            "--slot", "jp:tun0",
            "--slot", "nl:tun1",
            "--uid", "1000",
            "--fail-closed",
            "--dry-run",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(data["dryRun"])
        self.assertEqual(len(data["slots"]), 2)
        self.assertIn('meta mark 0x1e100 oifname "tun0" masquerade', data["nft"])

        down = self._run_cli("split-iface-down", "--iface", "wlp0s20f3", "--dry-run")
        self.assertEqual(down.returncode, 0, down.stderr)
        down_data = json.loads(down.stdout)
        self.assertTrue(down_data["ok"])
        self.assertEqual(down_data["iface"], "wlp0s20f3")

    def test_iface_down_only_affects_matching_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            slots = vpn_control.parse_slot_specs(["jp:tun0", "nl:tun1"])
            vpn_control._write_state(
                {"appSplitMode": "inclusive", "appSplitSlots": slots, "appSplitFailClosed": False},
                path=state_path,
            )
            with mock.patch.object(vpn_control, "STATE_PATH", state_path):
                noop = vpn_control._iface_down("wlp0s20f3", dry_run=True)
                self.assertFalse(noop["matched"])
                hit = vpn_control._iface_down("tun0", dry_run=True)
                self.assertTrue(hit["matched"])
                self.assertEqual([s["key"] for s in hit["remainingSlots"]], ["nl"])
                self.assertEqual([s["key"] for s in hit["removedSlots"]], ["jp"])

    def test_ensure_slice_cgroups_creates_missing_dirs_and_rejects_missing_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            parent = root / "user.slice/user-1000.slice/user@1000.service/app.slice"
            parent.mkdir(parents=True)
            rel = "user.slice/user-1000.slice/user@1000.service/app.slice/app-lme_vpn_c_jp.slice"
            vpn_control._ensure_slice_cgroups([rel], cgroup_root=root)
            self.assertTrue((root / rel).is_dir())
            with self.assertRaises(RuntimeError):
                vpn_control._ensure_slice_cgroups(["missing/parent/app-lme_vpn_c_jp.slice"], cgroup_root=root)

    def test_reconcile_computes_slots_from_settings_and_nm_tunnels(self):
        settings = {
            "vpnSplitMode": "inclusive",
            "vpnDefaultCountry": "fr",
            "vpnSplitFailClosed": False,
            "vpnCountryPresets": [
                {"countryCode": "FR", "profileUuid": "b645e119-62ae-42fa-824d-bad9a75512de", "label": "Paris, FR"},
                {"countryCode": "TH", "profileUuid": "7557003c-c821-4fcb-a6aa-db03293c1729", "label": "Thailand"},
            ],
        }
        active_vpns = [
            {
                "uuid": "b645e119-62ae-42fa-824d-bad9a75512de",
                "name": "lme-riseup-fr-paris",
                "kind": "vpn",
                "interface": "wlo1",
                "activeIp4": ["10.42.0.97/21"],
                "activeDns": ["10.42.0.1"],
            }
        ]
        dev_ips = {
            "wlo1": ["10.52.59.171/24"],
            "tun0": ["10.42.0.97/21"],
        }
        specs = vpn_control.compute_reconcile_slot_specs(settings, active_vpns, dev_ips)
        self.assertEqual(specs, ["fr:tun0@10.42.0.1", "default:tun0@10.42.0.1"])

        off_specs = vpn_control.compute_reconcile_slot_specs({**settings, "vpnSplitMode": "off"}, active_vpns, dev_ips)
        self.assertEqual(off_specs, [])

    def test_unprivileged_status_uses_ip_rule_and_state_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            slots = vpn_control.parse_slot_specs(["fr:tun0@10.42.0.1"])
            vpn_control._write_state(
                {"appSplitMode": "inclusive", "appSplitSlots": slots, "killSwitchMode": "off"},
                path=state_path,
            )
            fake_rules = "0:\tfrom all lookup local\n4800:\tfrom all fwmark 0x1e100 lookup 51830\n"
            fake_proc = subprocess.CompletedProcess(["ip", "rule", "show"], 0, fake_rules, "")
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(os, "geteuid", return_value=1000), \
                 mock.patch.object(vpn_control.shutil, "which", return_value="/usr/sbin/ip"), \
                 mock.patch.object(vpn_control, "_run", return_value=fake_proc), \
                 mock.patch.object(vpn_control, "trusted_helper", return_value=True):
                st = vpn_control._status()
            self.assertTrue(st["appSplitActive"])
            self.assertEqual(st["appSplitMode"], "inclusive")

    def test_multi_split_rejects_physical_uplink_and_root_uid(self):
        for bad_spec in ("us:wlo1", "us:eth0", "us:enp3s0", "us:lo", "us:tailscale0"):
            with self.assertRaises(ValueError):
                vpn_control.parse_slot_specs([bad_spec])
        slots = vpn_control.parse_slot_specs(["fr:tun0@10.42.0.1"])
        with self.assertRaises(ValueError):
            vpn_control.build_multi_split_nft(slots, 0)

    def test_nmcli_terse_parser_handles_escaped_colons(self):
        line = r"uuid-1:vpn:Paris\: FR (Riseup):tun0:activated"
        parts = vpn_control._split_nmcli_terse(line)
        self.assertEqual(parts, ["uuid-1", "vpn", "Paris: FR (Riseup)", "tun0", "activated"])

    def test_reconcile_preserves_fail_closed_blackhole_when_vpn_drops(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            settings_path = pathlib.Path(tmp) / "settings.json"
            slots = vpn_control.parse_slot_specs(["fr:tun0@10.42.0.1"])
            vpn_control._write_state(
                {"appSplitMode": "inclusive", "appSplitSlots": slots, "appSplitFailClosed": True, "appSplitUid": 1000},
                path=state_path,
            )
            settings_path.write_text(json.dumps({
                "vpnSplitMode": "inclusive",
                "vpnSplitFailClosed": True,
                "vpnAppRoutes": {"steam.desktop": "fr"},
            }), encoding="utf-8")
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_query_live_nm_vpns_and_devs", return_value=([], {})), \
                 mock.patch.object(vpn_control, "_clear_split") as clear_mock:
                res = vpn_control._reconcile(cli_uid=1000, settings_path=str(settings_path), dry_run=True)
            self.assertEqual(res["action"], "preserved_fail_closed")
            clear_mock.assert_not_called()

    def test_reconcile_as_root_rejects_arbitrary_settings_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            evil = pathlib.Path(tmp) / "shadow.json"
            evil.write_text("{}", encoding="utf-8")
            fake_pw = mock.Mock(pw_dir=str(pathlib.Path(tmp) / "user_home"))
            with mock.patch.object(os, "geteuid", return_value=0), \
                 mock.patch.object(vpn_control.pwd, "getpwuid", return_value=fake_pw):
                with self.assertRaises(PermissionError):
                    vpn_control._read_user_settings_safe(1000, settings_path=str(evil))

    def test_read_user_settings_safe_handles_missing_passwd_uid(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = pathlib.Path(tmp) / "settings.json"
            cfg.write_text(json.dumps({"vpnSplitMode": "inclusive"}), encoding="utf-8")
            with mock.patch.object(vpn_control.pwd, "getpwuid", side_effect=KeyError(1000)):
                with mock.patch.object(os, "geteuid", return_value=1000):
                    self.assertEqual(
                        vpn_control._read_user_settings_safe(1000, settings_path=str(cfg)),
                        {"vpnSplitMode": "inclusive"},
                    )
                    self.assertEqual(vpn_control._read_user_settings_safe(1000), {})
                with mock.patch.object(os, "geteuid", return_value=0):
                    with self.assertRaises(PermissionError):
                        vpn_control._read_user_settings_safe(1000, settings_path=str(cfg))

    def test_clear_rules_and_flush_tables_use_ip_batch(self):
        calls = []

        def fake_run(argv, *, stdin_text=None):
            calls.append((argv, stdin_text or ""))
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(vpn_control.shutil, "which", return_value="/usr/sbin/ip"), \
             mock.patch.object(vpn_control, "_run", side_effect=fake_run):
            vpn_control._clear_ip_rule()
            vpn_control._flush_all_split_tables()

        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][0], ["/usr/sbin/ip", "-force", "-batch", "-"])
        self.assertIn("rule del prio 4790", calls[0][1])
        self.assertIn("rule del prio 4800", calls[0][1])
        self.assertEqual(calls[1][0], ["/usr/sbin/ip", "-force", "-batch", "-"])
        self.assertIn("route flush table 51830", calls[1][1])
        self.assertEqual(calls[2][0], ["/usr/sbin/ip", "-6", "-force", "-batch", "-"])


if __name__ == "__main__":
    unittest.main()
