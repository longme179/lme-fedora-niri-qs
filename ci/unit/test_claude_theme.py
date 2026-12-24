"""Unit tests for the Claude editorial surface theme catalog and WCAG contrast."""
import json
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _luminance(hex_color: str) -> float:
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


class ClaudeThemeCatalogTests(unittest.TestCase):
    def test_claude_theme_tokens_complete_valid_and_contrasting(self):
        theme_path = REPO_ROOT / "config/claude-theme.json"
        self.assertTrue(theme_path.is_file(), "config/claude-theme.json must exist")
        doc = json.loads(theme_path.read_text(encoding="utf-8"))
        self.assertEqual(doc.get("version"), 1)
        self.assertIn("light", doc)
        self.assertIn("dark", doc)

        token_catalog = json.loads((REPO_ROOT / "config/theme-tokens.json").read_text(encoding="utf-8"))
        required_tokens = {
            token
            for group in token_catalog["colors"]
            for token in group["tokens"]
        } | {"accent"}

        for mode in ("light", "dark"):
            palette = doc[mode]
            self.assertIsInstance(palette, dict)
            missing = required_tokens - set(palette.keys())
            self.assertEqual(missing, set(), f"Missing tokens in claude-theme.{mode}: {sorted(missing)}")
            for key, value in palette.items():
                self.assertIsInstance(value, str, f"{mode}.{key} must be a hex string")
                self.assertRegex(value, HEX_RE, f"{mode}.{key}={value!r} must be #RRGGBB")

            self.assertGreaterEqual(_contrast(palette["text"], palette["panel"]), 10.0, f"{mode} text on panel")
            self.assertGreaterEqual(_contrast(palette["text"], palette["cardFill"]), 9.0, f"{mode} text on cardFill")
            self.assertGreaterEqual(_contrast(palette["text"], palette["primaryContainer"]), 7.0, f"{mode} text on primaryContainer")
            self.assertGreaterEqual(_contrast(palette["muted"], palette["panel"]), 4.5, f"{mode} muted on panel")
            self.assertGreaterEqual(_contrast(palette["workspaceText"], palette["workspaceActive"]), 10.0, f"{mode} workspace")
            self.assertGreaterEqual(_contrast(palette["onPrimary"], palette["accent"]), 3.0, f"{mode} onPrimary on accent")
            self.assertGreaterEqual(_contrast(palette["buttonText"], palette["buttonFill"]), 9.0, f"{mode} buttonText")

        self.assertEqual(doc["light"]["background"].lower(), "#faf9f5")
        self.assertEqual(doc["light"]["accent"].lower(), "#cc785c")
        self.assertEqual(doc["dark"]["background"].lower(), "#181715")
        self.assertEqual(doc["dark"]["accent"].lower(), "#cc785c")
        self.assertGreater(_luminance(doc["light"]["panel"]), 0.85)
        self.assertLess(_luminance(doc["dark"]["panel"]), 0.05)


if __name__ == "__main__":
    unittest.main()
