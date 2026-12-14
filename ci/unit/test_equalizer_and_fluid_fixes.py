"""Regression tests for EqualizerPanel scrolling and Fluid zero-flicker invariants."""
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


class EqualizerScrollTests(unittest.TestCase):
    def test_equalizer_panel_computes_real_chrome_and_scrolls_both_pages(self):
        src = (REPO_ROOT / "qml/panels/EqualizerPanel.qml").read_text(encoding="utf-8")

        # Must derive implicitHeight from actual ColumnLayout, never hardcoded + 144.
        self.assertIn("id: bodyCol", src)
        self.assertIn("implicitHeight: bodyCol.implicitHeight + 40", src)
        self.assertNotIn("+ 144", src)

        # Both Equalizer and Audio pages must live inside Flickables with vertical ScrollBars.
        self.assertIn("id: eqScroll", src)
        self.assertIn("id: audioScroll", src)
        self.assertGreaterEqual(src.count("Flickable {"), 2)
        self.assertGreaterEqual(src.count("ScrollBar.vertical: ScrollBar"), 2)

        # Views inside pager must fill pager height and must not conflict anchors.left with x.
        self.assertIn("height: pager.height", src)
        self.assertNotIn("anchors.left: parent.left\n                width: pager.width", src)


class FluidZeroFlickerTests(unittest.TestCase):
    def test_overlay_viewport_does_not_reset_on_morph_settle(self):
        shell = (REPO_ROOT / "shell.qml").read_text(encoding="utf-8")
        # Must not clear morphEnvelopeWidth inside onResizeRunningChanged (causes Wayland settle jump).
        m = re.search(r"onResizeRunningChanged:\s*\{[^}]*\}", shell, re.DOTALL)
        self.assertIsNotNone(m)
        self.assertNotIn("morphEnvelopeWidth = 0", m.group(0))
        # Must keep surfaceLive tied to activityIsland.mounted && !activityIsland.dormant.
        self.assertIn("activityIsland.mounted && !activityIsland.dormant", shell)
        # panelBlur must bind to PanelStage.blurSurface for continuous morph shell blur.
        self.assertIn("blurSurface", shell)

    def test_surface_blur_region_keeps_fallback_when_strips_empty(self):
        blur = (REPO_ROOT / "qml/components/SurfaceBlurRegion.qml").read_text(encoding="utf-8")
        self.assertIn("useStripRegions", blur)
        self.assertIn("strips.length > 0", blur)
        self.assertIn("active && !useStripRegions", blur)

    def test_page_host_freezes_outgoing_size_and_panel_stage_uses_single_morph_shell(self):
        host = (REPO_ROOT / "qml/components/PageHost.qml").read_text(encoding="utf-8")
        stage = (REPO_ROOT / "qml/panels/PanelStage.qml").read_text(encoding="utf-8")
        self.assertIn("frozenWidth", host)
        self.assertIn("frozenHeight", host)
        self.assertIn("suppressChildBackdrop", host)
        self.assertIn("id: morphShell", stage)
        self.assertIn("blurSurface", stage)
        self.assertIn("suppressChildBackdrop:", stage)

    def test_slide_loader_latches_resize_morph_and_popup_elasticity_avoids_fbo_on_resize(self):
        slide = (REPO_ROOT / "qml/components/SlideLoader.qml").read_text(encoding="utf-8")
        elastic = (REPO_ROOT / "qml/components/PopupElasticity.qml").read_text(encoding="utf-8")
        # Latched gate prevents mid-bounce snapTo(target) when progress dips below 0.99.
        self.assertIn("property bool resizeMorphReady:", slide)
        self.assertIn("root.springResizeActive && root.resizeMorphReady", slide)
        self.assertIn("property bool suppressRevealScale:", slide)
        # Resize elasticity must not toggle FBO layer.enabled (rendering tracks primary shape only).
        self.assertIn("resizeHorizontal", elastic)
        self.assertNotIn("resizeElasticity && (resizeShape.running", elastic)

    def test_activity_island_and_bar_handoffs_avoid_loader_blank_frame(self):
        island = (REPO_ROOT / "qml/panels/ActivityIsland.qml").read_text(encoding="utf-8")
        bar = (REPO_ROOT / "qml/panels/Bar.qml").read_text(encoding="utf-8")
        blob = (REPO_ROOT / "qml/components/LiquidBlobSurface.qml").read_text(encoding="utf-8")
        glass_mat = (REPO_ROOT / "qml/components/GlassMaterial.qml").read_text(encoding="utf-8")

        self.assertIn("readonly property bool ready:", blob)
        self.assertIn("property bool visualHidden:", glass_mat)
        self.assertIn("suppressRevealScale: Theme.liquidBlend", island)
        self.assertIn("allowElasticity: !Theme.liquidBlend", island)
        self.assertIn("dropletBlob.ready", island)
        self.assertNotIn("visible: mounted && (!dormant || warmupActive)", island)
        self.assertIn("_bridgeLatched", bar)
        self.assertIn("barBlob.ready", bar)


if __name__ == "__main__":
    unittest.main()
