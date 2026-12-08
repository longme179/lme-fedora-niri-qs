"""Unit tests for the qmllint debt ratchet (CPU plan P5).

The ratchet is a pure fingerprint + counter comparison, so every rule is
provable without qmllint itself: new finding -> red, fixed finding -> green,
total-count-down-with-one-new -> red, version change -> refuse to compare,
inline suppression outside the allowlist -> red.
"""
import json
import pathlib
import sys
import tempfile
import unittest
import unittest.mock  # noqa: F401  (patch used in Qt5 refusal cases)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import ci.qml_ratchet as ratchet  # noqa: E402


class TestNormalization(unittest.TestCase):
    def test_line_numbers_and_names_are_stripped(self):
        self.assertEqual(ratchet.normalized("at line 42, column 7: 'foo' is not a type"),
                         ratchet.normalized("at line 1042: 'bar' is not a type"))
        self.assertEqual(ratchet.normalized("3 items"), ratchet.normalized("99 items"))
        # Quoted names normalize to the same token on purpose: a rename must not
        # read as debt paid nor debt added. The message wording stays in the clear.
        self.assertEqual(ratchet.normalized("UnqualifiedAccess of name 'foo'"),
                        ratchet.normalized("UnqualifiedAccess of name 'bar'"))
        self.assertNotEqual(ratchet.normalized("UnqualifiedAccess of name 'X'"),
                            ratchet.normalized("UnqualifiedAccess of another 'X'"))

    def test_fingerprint_contains_category_and_file(self):
        fp = ratchet.fingerprint("warning", "qml/bar/Bar.qml", "some message")
        self.assertIn("warning", fp)
        self.assertIn("qml/bar/Bar.qml", fp)


class Baseline:
    """A baseline file + a current scan dict, built without running qmllint."""

    @staticmethod
    def scan_with(findings, version="6.11.2", inlines=None):
        return {"version": version, "files": 3, "findings": dict(findings),
                "categories": {}, "inline_disallowlist": inlines or {}}

    @staticmethod
    def write(path, data):
        pathlib.Path(path).write_text(json.dumps(data))


class TestRatchetCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="qml-ratchet-")
        self.baseline = pathlib.Path(self.tmp) / "baseline.json"
        base_findings = {"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3,
                         "info|qml/b.qml|Quick.LayoutsPositioning": 2}
        Baseline.write(self.baseline, Baseline.scan_with(base_findings))

    def check(self, current):
        import contextlib, io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            return ratchet.check(self.baseline, current), out.getvalue()

    def test_identical_scan_is_green(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3,
                                      "info|qml/b.qml|Quick.LayoutsPositioning": 2})
        code, text = self.check(current)
        self.assertEqual(code, 0)
        self.assertIn("new 0", text)

    def test_new_finding_is_red(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3,
                                      "info|qml/b.qml|Quick.LayoutsPositioning": 2,
                                      "info|qml/c.qml|StalePropertyRead": 1})
        code, text = self.check(current)
        self.assertEqual(code, 1)
        self.assertIn("NEW: info|qml/c.qml", text)

    def test_fewer_total_but_one_new_is_still_red(self):
        # 2 + 1 = 3 findings vs 5 in the baseline: the total went DOWN, but a new
        # fingerprint appeared — the ratchet must still fail (no netting).
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 2,
                                      "info|qml/c.qml|StalePropertyRead": 1})
        code, _ = self.check(current)
        self.assertEqual(code, 1)

    def test_fixed_finding_is_green_and_reported(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3})
        code, text = self.check(current)
        self.assertEqual(code, 0)
        self.assertIn("fixed: info|qml/b.qml", text)

    def test_multiplicity_must_be_paid_back_per_finding(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 4,
                                       "info|qml/b.qml|Quick.LayoutsPositioning": 2})
        code, text = self.check(current)
        self.assertEqual(code, 1)   # one more occurrence of an existing fingerprint is new debt

    def test_version_change_refuses_to_compare(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3,
                                      "info|qml/b.qml|Quick.LayoutsPositioning": 2}, version="6.12.0")
        code, text = self.check(current)
        self.assertEqual(code, 3)

    def test_inline_suppression_outside_allowlist_is_red(self):
        current = Baseline.scan_with({"info|qml/a.qml|UnqualifiedAccess of name 'X'": 3,
                                      "info|qml/b.qml|Quick.LayoutsPositioning": 2},
                                     inlines={"qml/panels/NewPanel.qml": ["// qmllint disable unqualified"]})
        code, text = self.check(current)
        self.assertEqual(code, 1)
        self.assertIn("inline suppression", text)

    def test_missing_baseline_is_not_a_silent_pass(self):
        code, _ = self.check(Baseline.scan_with({}))
        self.baseline.unlink()
        code, _ = self.check(Baseline.scan_with({}))
        self.assertEqual(code, 3)




class TestQt5Refusal(unittest.TestCase):
    def test_qt5_binary_is_refused(self):
        # "qmllint 1.0" is the Qt5-era binary (syntax-check only, observed on the
        # calibration host); it must never produce a baseline.
        import subprocess
        with unittest.mock.patch.object(subprocess, "run",
                                        return_value=subprocess.CompletedProcess([], 0, stdout="qmllint 1.0\n")):
            with self.assertRaises(SystemExit) as caught:
                ratchet.qmllint_version("/usr/bin/qmllint")
            self.assertIn("not the Qt 6 tool", str(caught.exception))

    def test_qt6_binary_is_accepted(self):
        import subprocess
        with unittest.mock.patch.object(subprocess, "run",
                                        return_value=subprocess.CompletedProcess([], 0, stdout="qmllint 6.11.2\n")):
            self.assertEqual(ratchet.qmllint_version("/usr/lib64/qt6/bin/qmllint"), "6.11.2")


class TestExtractWarningsAndScan(unittest.TestCase):
    def test_qt6_dict_schema_zero_warnings(self):
        report = {"files": [{"filename": "qml/bar/Bar.qml", "success": True, "warnings": []}], "revision": 3}
        self.assertEqual(ratchet.extract_warnings(report), [])

    def test_qt6_dict_schema_multiple_warnings(self):
        report = {
            "files": [
                {"filename": "qml/a.qml", "warnings": [{"type": "info", "message": "w1"}, {"type": "warning", "message": "w2"}]},
                {"filename": "qml/b.qml", "warnings": [{"type": "info", "message": "w3"}]},
            ],
            "revision": 3,
        }
        self.assertEqual(len(ratchet.extract_warnings(report)), 3)

    def test_legacy_list_schema_fallback(self):
        report = [{"type": "info", "message": "legacy"}]
        self.assertEqual(ratchet.extract_warnings(report), report)

    def test_unexpected_shape_raises(self):
        with self.assertRaises(ValueError):
            ratchet.extract_warnings({"unexpected": True})

    def test_scan_passes_dash_after_json_and_extracts_findings(self):
        import subprocess
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="qml-scan-"))
        (tmp / "shell.qml").write_text("import QtQuick\nItem {}\n")
        seen_cmds = []

        def fake_run(cmd, **kwargs):
            seen_cmds.append(cmd)
            if "--version" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="qmllint 6.11.2\n", stderr="")
            payload = json.dumps({"files": [{"filename": "shell.qml", "warnings": [{"type": "info", "message": "Unqualified at line 2"}]}]})
            return subprocess.CompletedProcess(cmd, 0, stdout=payload, stderr="")

        with unittest.mock.patch.object(subprocess, "run", side_effect=fake_run):
            result = ratchet.scan(tmp, "/usr/lib64/qt6/bin/qmllint", "/usr/lib64/qt6/qml")
        self.assertTrue(seen_cmds)
        scan_cmd = seen_cmds[0]
        self.assertEqual(scan_cmd[:4], ["/usr/lib64/qt6/bin/qmllint", "--json", "-", "-I"])
        self.assertEqual(result["categories"], {"info": 1})
        self.assertEqual(sum(result["findings"].values()), 1)


if __name__ == "__main__":
    unittest.main()
