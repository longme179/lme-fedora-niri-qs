"""Unit tests for PR-3 GPU shader optimizations, SDF shape replacement, overdraw/motion, and CI speedups."""
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


class TestPr3ShadersMotionAndCi(unittest.TestCase):
    def test_fragment_shaders_optimized_and_compiled(self):
        blob = _read("qml/components/shaders/liquid-blob.frag")
        self.assertIn("mergedSdf(p + e.xy) - dist", blob)
        self.assertIn("mergedSdf(p + e.yx) - dist", blob)
        self.assertNotIn("mergedSdf(p - e.xy)", blob)

        glass = _read("qml/components/shaders/liquid-glass.frag")
        optics = _read("qml/components/GlassOptics.qml")
        for dead in ("fillet", "earsOnly", "boxRect", "sdfPlane"):
            self.assertNotIn(dead, glass, f"Dead {dead} branch still in liquid-glass.frag")
            self.assertNotIn(dead, optics, f"Dead {dead} property still in GlassOptics.qml")

        eq = _read("qml/components/shaders/eq-lightning.frag")
        self.assertNotIn("vec2 pts[10];", eq)
        self.assertIn("bandPt(", eq)

        wave = _read("qml/components/shaders/wave-progress.frag")
        self.assertIn("px.x <= playX + AA", wave)
        # sdRoundBar call in main() must be guarded inside indeterminate < 0.5
        indet_idx = wave.index("ubuf.indeterminate < 0.5")
        bar_idx = wave.rindex("sdRoundBar(")
        self.assertGreater(bar_idx, indet_idx, "sdRoundBar must be computed only when indeterminate < 0.5")

        for name in (
            "liquid-blob.frag.qsb",
            "liquid-glass.frag.qsb",
            "eq-lightning.frag.qsb",
            "wave-progress.frag.qsb",
            "morph-shape.frag.qsb",
        ):
            qsb = REPO_ROOT / "qml/components/shaders" / name
            self.assertTrue(qsb.is_file() and qsb.stat().st_size > 0, f"Compiled shader missing: {name}")

    def test_shapes_canvas_replaced_by_gpu_sdf_and_rectangle_fallback(self):
        self.assertFalse((REPO_ROOT / "qml/components/shapes").exists(), "qml/components/shapes/ must be removed")
        morph_qml = _read("qml/components/MorphShape.qml")
        self.assertIn("morph-shape.frag.qsb", morph_qml)
        self.assertIn("GraphicsInfo.Software", morph_qml)
        self.assertNotIn("ShapeCanvas", morph_qml)

        morph_frag = _read("qml/components/shaders/morph-shape.frag")
        for token in ("sdCircle", "sdSquare", "sdFlower"):
            self.assertIn(token, morph_frag)

    def test_overdraw_lock_blur_and_render_thread_micro_motion(self):
        btn = _read("qml/components/LiquidButton.qml")
        glass_mat = _read("qml/components/GlassMaterial.qml")
        self.assertIn("skipWhenNested", glass_mat)
        self.assertIn("skipWhenNested: true", btn)
        self.assertIn("shaderActive", btn)
        self.assertNotIn("MotionValue", btn)
        self.assertIn("ScaleAnimator", btn)

        icon_btn = _read("qml/components/IconButton.qml")
        self.assertNotIn("MotionValue", icon_btn)
        self.assertIn("ScaleAnimator", icon_btn)

        slider = _read("qml/components/LiquidSlider.qml")
        self.assertNotIn("MotionValue", slider)

        sw = _read("qml/components/ExpressiveSwitch.qml")
        self.assertNotIn("MotionValue", sw)

        lock_wp = _read("qml/features/lock/LockWallpaper.qml")
        self.assertIn("active: root.blurEnabled", lock_wp)
        self.assertIn("visible: !root.blurEnabled", lock_wp)

    def test_ci_mutation_symlink_overlay_and_persistent_node_worker(self):
        mut_src = _read("ci/check_mutations.py")
        self.assertIn("os.symlink", mut_src)
        self.assertNotIn("shutil.copytree", mut_src)

        js_test_src = _read("ci/unit/test_qml_js_logic.py")
        self.assertIn("subprocess.Popen", js_test_src)


if __name__ == "__main__":
    unittest.main()
