"""Offline real-boundary unit tests for scripts/vpn_presets.py."""
import base64
import json
import pathlib
import sys
import tempfile
import unittest

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parents[2] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import prefs_store  # noqa: E402
import vpn_presets  # noqa: E402

SAMPLE_CA = "-----BEGIN CERTIFICATE-----\nMIIFakeCaCert==\n-----END CERTIFICATE-----"
SAMPLE_CERT = "-----BEGIN CERTIFICATE-----\nMIIFakeClientCert==\n-----END CERTIFICATE-----"
SAMPLE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIFakeClientKey==\n-----END " + "RSA PRIVATE KEY-----"

MALICIOUS_OVPN = f"""client
dev tun
proto udp
remote 203.0.113.50 1194
cipher AES-128-CBC
auth SHA1
script-security 2
up /bin/sh -c "touch /tmp/pwned"
down /usr/bin/curl http://evil.invalid
plugin /tmp/evil.so
tls-verify /bin/true
setenv EVIL 1
redirect-gateway def1 bypass-dhcp
route 0.0.0.0 0.0.0.0
nobind
persist-key
persist-tun
<ca>
{SAMPLE_CA}
</ca>
<cert>
{SAMPLE_CERT}
</cert>
<key>
{SAMPLE_KEY}
</key>
"""


class TestSanitizeOvpn(unittest.TestCase):
    def test_strips_dangerous_and_route_hijack_directives(self):
        clean = vpn_presets.sanitize_ovpn_text(MALICIOUS_OVPN)
        for forbidden in (
            "script-security",
            "/bin/sh",
            "up ",
            "down ",
            "plugin ",
            "tls-verify",
            "setenv",
            "redirect-gateway",
            "route 0.0.0.0",
        ):
            self.assertNotIn(forbidden, clean)
        self.assertIn("remote 203.0.113.50 1194", clean)
        self.assertIn("route-nopull", clean)
        self.assertIn("data-ciphers-fallback AES-128-CBC", clean)
        self.assertIn(SAMPLE_CA, clean)
        self.assertIn(SAMPLE_CERT, clean)
        self.assertIn(SAMPLE_KEY, clean)

    def test_rejects_missing_remote_or_ca(self):
        with self.assertRaises(ValueError):
            vpn_presets.sanitize_ovpn_text("client\ndev tun\n")
        with self.assertRaises(ValueError):
            vpn_presets.sanitize_ovpn_text("client\ndev tun\nremote 198.51.100.1 1194\n")


class TestVpnGateCsvParser(unittest.TestCase):
    def test_parses_groups_and_ranks_relays(self):
        b64_ok = base64.b64encode(MALICIOUS_OVPN.encode("utf-8")).decode("ascii")
        csv_text = "\n".join([
            "*vpn_servers",
            "#HostName,IP,Score,Ping,Speed,CountryLong,CountryShort,NumVpnSessions,Uptime,TotalUsers,TotalTraffic,LogType,Operator,Message,OpenVPN_ConfigData_Base64",
            f"jp-slow,198.51.100.1,100000,45,50000000,Japan,JP,20,1000,10,100,2weeks,Uni,,{b64_ok}",
            f"jp-fast,198.51.100.2,2900000,9,227000000,Japan,JP,90,4000,50,500,2weeks,Uni,,{b64_ok}",
            f"us-good,198.51.100.3,800000,35,120000000,United States,US,15,2000,30,300,2weeks,Vol,,{b64_ok}",
            "broken-row,198.51.100.4,500,10,1000,Germany,DE,1,1,1,1,2weeks,Vol,,",
            "*",
        ])
        parsed = vpn_presets.parse_vpngate_csv(csv_text)
        self.assertEqual(len(parsed["relays"]), 3)
        self.assertEqual(parsed["relays"][0]["hostname"], "jp-fast")
        self.assertEqual(parsed["relays"][0]["countryCode"], "JP")
        self.assertEqual(parsed["relays"][0]["pingMs"], 9)
        self.assertGreater(parsed["relays"][0]["speedMbps"], 200)
        by_cc = {c["countryCode"]: c for c in parsed["countries"]}
        self.assertIn("JP", by_cc)
        self.assertIn("US", by_cc)
        self.assertNotIn("DE", by_cc)
        self.assertEqual(by_cc["JP"]["bestHost"], "jp-fast")
        self.assertEqual(by_cc["JP"]["relayCount"], 2)

    def test_select_vpngate_candidate_excludes_previous_dead_host(self):
        relays = [
            {"hostname": "dead-host-1", "countryCode": "TH", "score": 900, "_b64": ""},
            {"hostname": "live-host-2", "countryCode": "TH", "score": 800, "_b64": ""},
        ]
        chosen = vpn_presets.select_vpngate_candidate(relays, exclude_host="dead-host-1", probe=lambda _r: True)
        self.assertEqual(chosen["hostname"], "live-host-2")
        # If probe rejects first live host, falls through to reachable one.
        chosen2 = vpn_presets.select_vpngate_candidate(
            relays,
            exclude_host="",
            probe=lambda r: r["hostname"] == "live-host-2",
        )
        self.assertEqual(chosen2["hostname"], "live-host-2")


class TestRiseupParserAndBuilder(unittest.TestCase):
    SAMPLE_EIP = {
        "locations": {
            "Amsterdam": {"country_code": "NL", "name": "Amsterdam"},
            "Paris": {"country_code": "FR", "name": "Paris"},
        },
        "gateways": [
            {
                "host": "vpn01-ams.riseup.net",
                "ip_address": "198.51.100.10",
                "location": "Amsterdam",
                "capabilities": {
                    "transport": [
                        {"type": "openvpn", "ports": ["1194", "80"], "protocols": ["udp", "tcp"]},
                        {"type": "obfs4", "ports": ["9443"], "protocols": ["tcp"]},
                    ]
                },
            },
            {
                "host": "vpn01-par.riseup.net",
                "ip_address": "198.51.100.20",
                "location": "Paris",
                "capabilities": {
                    "transport": [
                        {"type": "openvpn", "ports": ["53"], "protocols": ["udp"]},
                    ]
                },
            },
        ],
        "openvpn_configuration": {
            "auth": "SHA512",
            "cipher": "AES-256-GCM",
            "data-ciphers": "AES-256-GCM",
            "tls-version-min": "1.2",
        },
    }

    def test_parses_locations_and_builds_sanitized_ovpn(self):
        parsed = vpn_presets.parse_riseup_eip(self.SAMPLE_EIP)
        self.assertEqual(len(parsed["locations"]), 2)
        ams = next(loc for loc in parsed["locations"] if loc["countryCode"] == "NL")
        self.assertEqual(ams["location"], "Amsterdam")
        self.assertEqual(ams["ip"], "198.51.100.10")
        self.assertEqual(ams["port"], 1194)
        self.assertEqual(ams["proto"], "udp")

        combined_cert = f"{SAMPLE_KEY}\n{SAMPLE_CERT}\n"
        ovpn = vpn_presets.build_riseup_ovpn(ams, SAMPLE_CA, combined_cert)
        self.assertIn("remote 198.51.100.10 1194 udp", ovpn)
        self.assertIn("cipher AES-256-GCM", ovpn)
        self.assertIn("auth SHA512", ovpn)
        self.assertIn("route-nopull", ovpn)
        self.assertIn("<ca>", ovpn)
        self.assertIn("<cert>", ovpn)
        self.assertIn("<key>", ovpn)


class TestCountryInferenceAndFolderScan(unittest.TestCase):
    def test_infers_country_codes_from_common_filenames(self):
        self.assertEqual(vpn_presets.infer_country_from_name("jp-tyo-wg-001.conf"), "JP")
        self.assertEqual(vpn_presets.infer_country_from_name("US-FREE#12.ovpn"), "US")
        self.assertEqual(vpn_presets.infer_country_from_name("de_frankfurt.conf"), "DE")
        self.assertEqual(vpn_presets.infer_country_from_name("singapore-01.conf"), "SG")
        self.assertEqual(vpn_presets.infer_country_from_name("amsterdam-nl.ovpn"), "NL")
        self.assertEqual(vpn_presets.infer_country_from_name("custom-office.conf"), "")

    def test_scans_folder_and_never_leaks_private_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "jp-wg01.conf").write_text(
                "[Interface]\nPrivateKey = SUPER_SECRET_KEY\nAddress = 10.0.0.2/32\n[Peer]\nEndpoint = 198.51.100.5:51820\n",
                encoding="utf-8",
            )
            (root / "nl-ams.ovpn").write_text(MALICIOUS_OVPN, encoding="utf-8")
            (root / "notes.txt").write_text("ignored", encoding="utf-8")

            scan = vpn_presets.scan_config_folder(root)
            self.assertEqual(len(scan["files"]), 2)
            serialized = json.dumps(scan)
            self.assertNotIn("SUPER_SECRET_KEY", serialized)
            self.assertNotIn("MIIFakeClientKey", serialized)
            by_name = {item["file"]: item for item in scan["files"]}
            self.assertEqual(by_name["jp-wg01.conf"]["countryCode"], "JP")
            self.assertEqual(by_name["jp-wg01.conf"]["kind"], "wireguard")
            self.assertEqual(by_name["nl-ams.ovpn"]["countryCode"], "NL")
            self.assertEqual(by_name["nl-ams.ovpn"]["kind"], "openvpn")

    def test_inclusive_nm_modify_args_enforces_never_default(self):
        argv = vpn_presets.build_inclusive_nm_modify_args("11111111-1111-4111-8111-111111111111", "lme-riseup-nl")
        self.assertIn("ipv4.never-default", argv)
        idx = argv.index("ipv4.never-default")
        self.assertEqual(argv[idx + 1], "yes")
        self.assertIn("ipv6.method", argv)
        self.assertEqual(argv[argv.index("ipv6.method") + 1], "disabled")
        self.assertIn("connection.autoconnect", argv)
        self.assertEqual(argv[argv.index("connection.autoconnect") + 1], "no")


class TestVpnPreferencesValidation(unittest.TestCase):
    def test_validates_inclusive_mode_presets_and_app_routes(self):
        self.assertEqual(prefs_store.validate_preference("vpnSplitMode", "inclusive"), "inclusive")
        self.assertEqual(prefs_store.validate_preference("vpnSplitMode", "vpn-only"), "vpn-only")
        self.assertEqual(prefs_store.validate_preference("vpnDefaultCountry", "JP"), "jp")
        self.assertTrue(prefs_store.validate_preference("vpnSplitFailClosed", True))

        presets = prefs_store.validate_preference(
            "vpnCountryPresets",
            [{
                "id": "riseup-nl-1",
                "countryCode": "nl",
                "countryName": "Netherlands",
                "label": "Amsterdam, NL",
                "source": "riseup",
                "profileUuid": "11111111-1111-4111-8111-111111111111",
                "pinned": True,
            }],
        )
        self.assertEqual(presets[0]["countryCode"], "NL")

        routes = prefs_store.validate_preference(
            "vpnAppRoutes",
            {"firefox.desktop": {"enabled": True, "country": "JP"}},
        )
        self.assertEqual(routes["firefox.desktop"], {"enabled": True, "country": "jp"})

        with self.assertRaises(ValueError):
            prefs_store.validate_preference("vpnSplitMode", "bogus")
        with self.assertRaises(ValueError):
            prefs_store.validate_preference("vpnAppRoutes", {"bad id!": {"enabled": True, "country": "jp"}})
        with self.assertRaises(ValueError):
            prefs_store.validate_preference("vpnCountryPresets", [{"id": "x", "source": "evil"}])

    def test_ovpn_sanitizer_strips_proxy_and_riseup_rejects_injected_fields(self):
        ovpn = (
            f"client\ndev tun\nremote 203.0.113.5 1194\n"
            f"http-proxy 198.51.100.1 8080\nsocks-proxy 198.51.100.1 1080\n"
            f"dhcp-option DNS 9.9.9.9\nlog /tmp/pwn.log\n<ca>\n{SAMPLE_CA}\n</ca>\n"
        )
        cleaned = vpn_presets.sanitize_ovpn_text(ovpn)
        for forbidden in ("http-proxy", "socks-proxy", "dhcp-option", "log /tmp/pwn.log"):
            self.assertNotIn(forbidden, cleaned)
        with self.assertRaises(ValueError):
            vpn_presets.build_riseup_ovpn(
                {"ip": "203.0.113.5\nhttp-proxy 198.51.100.1 8080", "port": 1194, "proto": "udp"},
                SAMPLE_CA,
                SAMPLE_CERT + "\n" + SAMPLE_KEY,
            )
        with self.assertRaises(ValueError):
            vpn_presets.build_riseup_ovpn(
                {"ip": "203.0.113.5", "port": 1194, "proto": "udp"},
                SAMPLE_CA,
                SAMPLE_CERT + "\n" + SAMPLE_KEY,
                openvpn_cfg={"cipher": "AES-256-GCM\nremote 198.51.100.1 1194"},
            )


if __name__ == "__main__":
    unittest.main()
