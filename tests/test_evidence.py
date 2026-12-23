import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

from mass_blink import compare, evaluate_gate
from mass_blink.evidence import write_gate_evidence


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def image(self, name, rectangles=(), size=(32, 24), color=(100, 100, 100)):
        image = Image.new("RGB", size, color)
        for rectangle, fill in rectangles:
            ImageDraw.Draw(image).rectangle(rectangle, fill=fill)
        path = self.root / name
        image.save(path)
        return path

    def test_triptychs_show_changes_and_masked_context(self):
        target = self.image("target.png")
        before_path = self.image("before.png", [((0, 0, 0, 0), (160, 150, 140)),
                                               ((0, 1, 0, 1), "white")])
        after_path = self.image("after.png", [((31, 23, 31, 23), (70, 60, 50)),
                                             ((0, 1, 0, 1), "black")])
        options = dict(tolerance=0, ignore=[(0, 1, 1, 1)])
        before = compare(target, before_path, **options)
        after = compare(target, after_path, **options)
        report = evaluate_gate(before, after)
        evidence = write_gate_evidence(before, after, report, self.root)

        gain = evidence["gains"][0]
        loss = evidence["worsenings"][0]
        self.assertEqual(gain["path"], "evidence/gain-01.png")
        self.assertEqual(loss["path"], "evidence/worsening-01.png")
        self.assertEqual(gain["support_pixels"], 2)
        self.assertEqual(loss["support_pixels"], 3)
        np.testing.assert_allclose(gain["before_minus_target_mean_rgb"], [30, 25, 20])
        np.testing.assert_allclose(gain["after_minus_target_mean_rgb"], [0, 0, 0])
        np.testing.assert_allclose(loss["before_minus_target_mean_rgb"], [0, 0, 0])
        np.testing.assert_allclose(loss["after_minus_target_mean_rgb"], [-10, -40 / 3, -50 / 3])
        self.assertGreater(gain["before_minus_target_mean_lstar"], 0)
        self.assertEqual(gain["after_minus_target_mean_lstar"], 0)
        self.assertLess(loss["after_minus_target_mean_lstar"], 0)
        for key in evidence:
            self.assertLessEqual(len(evidence[key]), 3)
            for sample in evidence[key]:
                x, y, w, h = sample["crop_box"]
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(x + w, 32)
                self.assertLessEqual(y + h, 24)
                self.assertLess(w * h, 32 * 24)
                self.assertIn(sample["display_scale"], range(1, 9))
                self.assertTrue((self.root / sample["path"]).is_file())
                if sample["region_index"] is not None:
                    region = report[key][sample["region_index"] - 1]
                    self.assertEqual(sample["support_pixels"], region["affected_pixels"])
        self.assertEqual(gain["crop_box"][:2], [0, 0])
        x, y, w, h = loss["crop_box"]
        self.assertEqual((x + w, y + h), (32, 24))
        with Image.open(self.root / gain["path"]) as triptych:
            scale = gain["display_scale"]
            self.assertEqual(triptych.getpixel((0, 20)), (100, 100, 100))
            self.assertEqual(triptych.getpixel((0, 20 + scale)), (35, 35, 35))
            panel_width = max(gain["crop_box"][2] * scale, 44)
            self.assertEqual(triptych.getpixel((panel_width + 6, 20)), (160, 150, 140))
            self.assertEqual(triptych.getpixel((2 * (panel_width + 6), 20)), (100, 100, 100))

    def test_eligible_worst_worsening_has_evidence_even_outside_top_list(self):
        target = self.image("target.png")
        changed = self.image("changed.png", [((0, 0, 7, 7), "white")])
        before = compare(target, target, top=1)
        after = compare(target, changed, top=1)
        report = evaluate_gate(before, after)
        self.assertIsNotNone(report["eligible_worst_worsening"])
        report["worsenings"] = []
        evidence = write_gate_evidence(before, after, report, self.root)
        self.assertEqual(len(evidence["worsenings"]), 1)
        standalone = evidence["worsenings"][0]
        self.assertIsNone(standalone["region_index"])
        self.assertEqual(standalone["box"], report["eligible_worst_worsening"]["box"])
        self.assertTrue((self.root / standalone["path"]).is_file())

    def test_triggered_micro_and_dense_evidence_have_priority(self):
        size = (256, 256)
        target = self.image("priority-target.png", size=size, color="white")
        old = self.image("priority-old.png", size=size, color="gray")
        new = self.image("priority-new.png", [((80, 80, 87, 87), "black")],
                         size=size, color="white")
        before, after = compare(target, old, top=1), compare(target, new, top=1)
        report = evaluate_gate(before, after)
        self.assertFalse(report["checks"]["micro_worsening_limit"])
        self.assertFalse(report["checks"]["local_worsening_limit"])
        evidence = write_gate_evidence(before, after, report, self.root)["worsenings"]
        self.assertEqual(evidence[0]["source"], "micro_worst_worsening")
        self.assertEqual(evidence[0]["box"], report["micro_worst_worsening"]["box"])
        self.assertEqual(evidence[1]["source"], "eligible_worst_worsening")
        self.assertEqual(evidence[1]["box"], report["eligible_worst_worsening"]["box"])
        self.assertEqual(len(evidence), len({tuple(e["box"]) for e in evidence}))
        for entry in evidence:
            self.assertTrue((self.root / entry["path"]).is_file())
        legacy = evaluate_gate(before, after, max_local_worsening=None)
        evidence = write_gate_evidence(before, after, legacy, self.root)["worsenings"]
        self.assertEqual(evidence[0]["box"], legacy["worsenings"][0]["box"])
        self.assertEqual(evidence[0]["source"], "worsenings")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "mass_blink", *map(str, args)],
                              capture_output=True, text=True, check=False)

    def test_gate_cli_worsening_flags_and_stale_links(self):
        target = self.image("target.png", size=(64, 64))
        before = self.image("before.png", [((0, 0, 31, 31), "white")], size=(64, 64))
        after = self.image("after.png", [((48, 48, 55, 55), "black")], size=(64, 64))
        out = self.root / "report"
        args = ("gate", target, before, after, "--out", out, "--max-local-regression", 1, "--json")
        strict = self.cli(*args, "--max-local-worsening", 0)
        self.assertEqual(strict.returncode, 1, strict.stderr)
        report = json.loads(strict.stdout)
        self.assertEqual(report, json.loads((out / "gate.json").read_text()))
        self.assertEqual(report["limits"]["max_local_worsening"], 0)
        self.assertEqual(report["limits"]["min_improvement"], 0.00001)
        self.assertEqual(report["status"], "needs_review")
        self.assertTrue(report["evidence"]["gains"])
        self.assertTrue(report["evidence"]["worsenings"])
        unrelated = out / "evidence" / "keep.txt"
        unrelated.write_text("user data")
        legacy = self.cli(*args, "--legacy-gate")
        self.assertEqual(legacy.returncode, 0, legacy.stderr)
        report = json.loads(legacy.stdout)
        self.assertIsNone(report["limits"]["max_local_worsening"])
        self.assertEqual(report["status"], "improved")
        self.assertEqual(unrelated.read_text(), "user data")

        unchanged = self.cli("gate", target, target, target, "--out", out, "--json")
        self.assertEqual(unchanged.returncode, 1, unchanged.stderr)
        report = json.loads(unchanged.stdout)
        self.assertEqual(report["evidence"], {"gains": [], "worsenings": []})
        self.assertEqual(unrelated.read_text(), "user data")

        human = self.cli("gate", target, before, after, "--out", out,
                         "--max-local-regression", 1, "--legacy-gate")
        self.assertEqual(human.returncode, 0, human.stderr)
        self.assertIn("status=improved", human.stdout)
        self.assertIn("improvement and local change limits", human.stdout)

    def test_json_errors_for_argument_and_input_failures(self):
        target = self.image("target.png")
        out = self.root / "report"
        for args in (
            ("gate", target, target, target, "--out", out, "--max-local-worsening", "nan"),
            ("gate", target, target, target, "--out", out, "--legacy-gate", "--max-local-worsening", 0),
            ("compare", target, self.root / "does-not-exist.png", "--out", out),
            ("compare", target, target, "--out", out, "--mode", "unknown"),
            ("compare", target, target, "--out", out, "--tolerance", "nan"),
        ):
            with self.subTest(args=args):
                result = self.cli(*args, "--json")
                self.assertEqual(result.returncode, 2, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "error")
                self.assertTrue(report["error"])


if __name__ == "__main__":
    unittest.main()
