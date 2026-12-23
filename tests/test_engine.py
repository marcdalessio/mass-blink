import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from mass_blink import compare, evaluate_gate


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


if __name__ == "__main__":
    unittest.main()
