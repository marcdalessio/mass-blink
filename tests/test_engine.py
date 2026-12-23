import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from mass_blink import MODES, compare, evaluate_gate


class BlinkTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.target = self.image("target.png")

    def tearDown(self):
        self.directory.cleanup()

    def image(self, name, rectangles=(), size=(256, 256), color="white"):
        result = Image.new("RGB", size, color)
        draw = ImageDraw.Draw(result)
        for rect, fill in rectangles:
            draw.rectangle(rect, fill=fill)
        path = self.root / name
        result.save(path)
        return path

    def test_exact_and_tolerant_comparison(self):
        close = self.image("close.png", color=(252, 253, 254))
        result = compare(self.target, close)
        self.assertEqual(result.metrics["score"], 0)
        self.assertEqual(result.regions, [])
        self.assertGreater(len(result.patches), 900)
        self.assertGreater(compare(self.target, close, tolerance=0).metrics["score"], 0)

    def test_tolerance_boundary_includes_rgb_and_gradient(self):
        target = self.image("boundary-target.png", color=(123, 123, 123), size=(64, 64))
        close = self.image("boundary-close.png", [((32, 0, 63, 63), (128, 128, 128))],
                           color=(118, 118, 118), size=(64, 64))
        old = self.image("boundary-old.png", color=(129, 129, 129), size=(64, 64))
        result = compare(target, close, tolerance=5)
        self.assertEqual(result.metrics["score"], 0)
        self.assertEqual(result.metrics["changed_fraction"], 0)
        self.assertEqual(result.metrics["appearance"], 0)
        self.assertEqual(result.metrics["edge"], 0)
        report = evaluate_gate(compare(target, old, tolerance=5), result, target_score=0)
        self.assertTrue(report["accepted"])
        self.assertEqual(report["status"], "finished")
        black = self.image("black.png", color="black")
        self.assertEqual(compare(self.target, black, tolerance=254.999999).metrics["changed_fraction"], 1)

    def test_localizes_and_masks(self):
        changed = self.image("changed.png", [((16, 16, 31, 31), "black")])
        result = compare(self.target, changed)
        x, y, w, h = result.regions[0]["box"]
        self.assertLessEqual(x, 24)
        self.assertGreater(x + w, 24)
        self.assertLessEqual(y, 24)
        self.assertGreater(y + h, 24)
        self.assertGreater(result.metrics["edge"], 0)
        masked = compare(self.target, changed, ignore=[(16, 16, 16, 16)])
        self.assertEqual(masked.metrics["score"], 0)

    def test_gate_protects_local_regions(self):
        before = self.image("before.png", [((0, 0, 127, 127), "gray")])
        good = self.image("good.png", [((0, 0, 31, 31), "gray")])
        bad = self.image("bad.png", [((200, 200, 215, 215), "black")])
        initial = compare(self.target, before)
        accepted = evaluate_gate(initial, compare(self.target, good))
        rejected = evaluate_gate(initial, compare(self.target, bad))
        self.assertTrue(accepted["accepted"])
        self.assertGreater(rejected["improvement"], 0)
        self.assertFalse(rejected["accepted"])
        self.assertFalse(rejected["checks"]["local_regression_limit"])

    def test_gate_checks_reference_and_settings(self):
        shifted = self.image("shifted.png", color="blue")
        result = compare(self.target, shifted)
        with self.assertRaises(ValueError):
            evaluate_gate(result, compare(shifted, self.target))
        with self.assertRaises(ValueError):
            evaluate_gate(result, compare(self.target, shifted, tolerance=21))

    def test_size_and_mask_validation(self):
        other = self.image("different.png", size=(10, 10))
        with self.assertRaises(ValueError):
            compare(self.target, other)
        with self.assertRaises(ValueError):
            compare(self.target, self.target, ignore=[(0, 0, 256, 256)])

    def test_cli_writes_artifacts_and_exit_status(self):
        changed = self.image("changed.png", [((16, 16, 31, 31), "black")])
        out = self.root / "report"
        completed = subprocess.run(
            [sys.executable, "-m", "mass_blink", "compare", str(self.target), str(changed),
             "--out", str(out), "--max-score", "0", "--blink", "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 1, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(json.loads((out / "report.json").read_text()), report)
        self.assertFalse(report["passed"])
        for name in ("heatmap.png", "regions.png", "blink.gif"):
            self.assertTrue((out / name).is_file())

    def test_all_modes_are_zero_for_identical_images_and_masked_changes(self):
        painted = self.image("painted.png", [((20, 20, 45, 50), "red")])
        mask = self.root / "mask.png"
        image = Image.new("L", (256, 256), 255)
        ImageDraw.Draw(image).rectangle((20, 20, 45, 50), fill=0)
        image.save(mask)
        for mode in MODES:
            with self.subTest(mode=mode):
                same = compare(painted, painted, mode=mode)
                self.assertEqual(same.metrics["score"], 0)
                masked = compare(self.target, painted, mode=mode, mask=mask)
                self.assertEqual(masked.metrics["score"], 0)
                self.assertEqual(masked.regions, [])

    def test_lighting_and_composition_respond_differently_to_exposure(self):
        dark = self.image("dark.png", color=(85, 85, 85))
        bright = self.image("bright.png", color=(110, 110, 110))
        self.assertGreater(compare(dark, bright, mode="lighting").metrics["score"], 0)
        for mode in ("structure", "composition", "color", "detail"):
            with self.subTest(mode=mode):
                self.assertEqual(compare(dark, bright, mode=mode).metrics["score"], 0)

    def test_detail_mode_responds_to_high_frequency_texture(self):
        uniform = self.image("uniform.png", color=(128, 128, 128))
        texture = self.root / "texture.png"
        image = Image.new("RGB", (256, 256), (128, 128, 128))
        draw = ImageDraw.Draw(image)
        for y in range(0, 256, 2):
            draw.line((0, y, 255, y), fill=(152, 152, 152))
        for y in range(1, 256, 2):
            draw.line((0, y, 255, y), fill=(104, 104, 104))
        image.save(texture)
        self.assertGreater(compare(uniform, texture, mode="detail").metrics["score"], 0.03)
        self.assertLess(compare(uniform, texture, mode="composition").metrics["score"], 0.01)

    def test_structure_mode_reports_local_shape_change(self):
        before = self.image("shape-before.png", [((60, 60, 120, 120), "black")])
        after = self.image("shape-after.png", [((75, 60, 135, 120), "black")])
        result = compare(before, after, mode="structure")
        self.assertGreater(result.metrics["score"], 0)
        self.assertIn("contour_contrast", result.metrics["mode_components"])
        self.assertTrue(result.regions)
        self.assertIn(result.regions[0]["signal"], ("contour_contrast", "regional_form"))
        with self.assertRaises(ValueError):
            evaluate_gate(result, compare(before, after, mode="lighting"))

    def test_mask_validation_and_mode_alias(self):
        other = self.image("small-mask.png", size=(10, 10))
        with self.assertRaises(ValueError):
            compare(self.target, self.target, mask=other)
        self.assertEqual(compare(self.target, self.target, mode="colour").settings["mode"], "color")


if __name__ == "__main__":
    unittest.main()
