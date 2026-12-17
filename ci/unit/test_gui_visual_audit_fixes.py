"""Regression tests for the GUI visual display audit (G01-G14 + P2 visual polish)."""
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


class TestGuiVisualAuditFixes(unittest.TestCase):
    def test_g01_modal_viewport_expansion_and_glass_state_tracking(self):
        gs = _read("qml/services/GlassState.qml")
        self.assertIn("property var modalPopups:", gs)
        self.assertIn("function watchModal(", gs)
        self.assertIn("function hasModalFor(", gs)

        mp = _read("qml/components/MotionPopup.qml")
        self.assertIn("GlassState.watchModal(root, hostWindow, root.modal && root.mounted)", mp)
        self.assertIn("Component.onDestruction: GlassState.watchModal(root, null, false)", mp)

        sh = _read("shell.qml")
        self.assertIn("if (!ShellState.liquidBlurEnabled || GlassState.hasModalFor(overlay)) return Qt.rect(0, 0, w, h);", sh)

    def test_g02_g11_dropdown_flip_and_light_glass_contrast(self):
        combo = _read("qml/components/LiquidComboBox.qml")
        self.assertIn("openUp = spaceBelow < estH && spaceAbove > spaceBelow", combo)
        self.assertIn("y: openUp ? -height - 6 : root.height + 6", combo)
        self.assertIn("margins: 8", combo)
        self.assertIn("Theme.liquidGlass ? Theme.buttonText : Theme.fieldText", combo)

        fp = _read("qml/components/FontPicker.qml")
        self.assertIn("openUp = spaceBelow < 340 && spaceAbove > spaceBelow", fp)
        self.assertIn("y: openUp ? -height - 6 : root.height + 6", fp)
        self.assertIn("Theme.alpha(Theme.readableOn(option.selectionColor), 0.72)", fp)

    def test_g03_g04_g05_shell_z_order_exclusive_zone_and_bar_free_centering(self):
        sh = _read("shell.qml")
        self.assertIn(
            "exclusiveZone: Theme.barHeight + (Theme.barBottom ? Theme.barTopMargin : Theme.barTopMargin - Theme.barWindowTopMargin)",
            sh,
        )
        self.assertIn("PopupBackdrop { z: -2;", sh)
        self.assertIn("MouseArea { z: -1; anchors.fill: parent; onClicked: ShellState.closePanels() }", sh)
        self.assertIn("ShellState.activityOpen ? .13 :", sh)
        self.assertIn("visible: !root.preview && !ShellState.authenticationActive && overlay.surfaceLive && ShellState.liquidBlurEnabled", sh)
        self.assertIn("mask: bar.inputMask", sh)
        # Centered vertical positioning stays clear of panelTopMargin in both viewport and panelLoader
        self.assertEqual(sh.count("Theme.panelTopMargin + ("), 2)

        bar = _read("qml/panels/Bar.qml")
        self.assertIn("readonly property Region inputMask:", bar)

    def test_g06_narrow_surface_tooltips_suppressed_with_accessibility_preserved(self):
        ib = _read("qml/components/IconButton.qml")
        self.assertIn("property bool showTooltip: true", ib)
        self.assertIn("ToolTip.visible: showTooltip && hovered && tooltip.length > 0", ib)
        self.assertIn("Accessible.name: tooltip || text || glyph", ib)
        for rel in (
            "qml/bar/ActionBarButton.qml",
            "qml/bar/EqualizerButton.qml",
            "qml/bar/WallpaperButton.qml",
            "qml/components/NotificationCard.qml",
        ):
            self.assertIn("showTooltip: false", _read(rel), f"Missing showTooltip: false in {rel}")

    def test_g07_g08_g09_panel_layout_and_intro_fixes(self):
        cd = _read("qml/panels/ControlDashboard.qml")
        self.assertIn("capture: ShellState.preferences.recordingEnabled !== false ? captureModule : null", cd)
        self.assertIn("visible: active && (!item || (item as Item).visible)", cd)

        eq = _read("qml/panels/EqualizerPanel.qml")
        m = re.search(r"function playAudioIntro\(\) \{[\s\S]{0,260}\}", eq)
        self.assertIsNotNone(m)
        self.assertIn("introBalance = 0; introFlags = 0; introDynamics = 0;", m.group(0))

        ov = _read("qml/panels/Overview.qml")
        self.assertIn('name: "chevron-down"; Layout.preferredWidth: 12; Layout.preferredHeight: 12', ov)
        self.assertIn("elide: Text.ElideRight; text: (workspaceCard.modelData.name", ov)

        cb = _read("qml/panels/ClipboardPanel.qml")
        self.assertIn('name: "clipboard"; color: Theme.accent; Layout.preferredWidth: 36; Layout.preferredHeight: 36', cb)

        lp = _read("qml/panels/LaunchpadEditor.qml")
        self.assertIn("visible: root.matches.length > 0;", lp)

        qn = _read("qml/panels/QuickNotes.qml")
        self.assertIn("elide: Text.ElideRight", qn)

    def test_g10_g12_g13_g14_theme_alpha_cards_colorpicker_and_shaders(self):
        theme = _read("qml/theme/Theme.qml")
        self.assertIn("function alpha(color, opacity) { const c = Qt.color(color); return Qt.rgba(c.r, c.g, c.b, opacity * c.a); }", theme)

        nc = _read("qml/components/NotificationCard.qml")
        self.assertIn('color: Theme.liquidGlass ? "transparent" : Theme.alpha(Theme.notificationFill, Theme.notificationOpacity)', nc)
        self.assertIn("border.width: Theme.liquidGlass ? (entry.urgency === 2 ? 1 : 0) : Theme.notificationBorderWidth", nc)

        cp = _read("qml/components/ColorPicker.qml")
        self.assertGreaterEqual(cp.count("RowLayout {\n                Layout.fillWidth: true; spacing: 8"), 2)

        for shader_rel in ("qml/components/shaders/liquid-blob.frag", "qml/components/shaders/liquid-glass.frag"):
            src = _read(shader_rel)
            self.assertIn("premul = clamp(premul, vec3(0.0), vec3(surfA));", src)
            frag_path = REPO_ROOT / shader_rel
            qsb_path = REPO_ROOT / (shader_rel + ".qsb")
            self.assertTrue(qsb_path.is_file())
            self.assertGreaterEqual(qsb_path.stat().st_mtime, frag_path.stat().st_mtime - 1.0)
        blob = _read("qml/components/shaders/liquid-blob.frag")
        self.assertIn("vec3 rgb = borderColor.rgb * bA + fillPremul * (1.0 - bA);", blob)

    def test_p2_polish_invariants(self):
        self.assertIn("regions: [glassBlur, ...GlassState.popupsFor(root)]", _read("qml/auth/AuthenticationWindow.qml"))
        self.assertIn("visible: opacity > 0", _read("qml/features/lock/LockSurface.qml"))
        self.assertIn("opacity: enabled ? 1 : 0.4", _read("qml/components/ExpressiveField.qml"))
        self.assertIn("xScale: root.vertical ? 1.0 : root.liftMagnify", _read("qml/components/StretchIndicator.qml"))
        self.assertIn("color: parent.now ? Theme.onPrimary : Theme.muted", _read("qml/panels/DesktopCard.qml"))
        eq_bands = _read("qml/components/EqualizerBands.qml")
        self.assertIn("GraphicsInfo.api !== GraphicsInfo.Software", eq_bands)
        self.assertIn(", 8, 24)", eq_bands)
        self.assertNotIn("opacity: enabled ? 1 : 0.35", _read("qml/components/EqualizerBalance.qml"))


if __name__ == "__main__":
    unittest.main()
