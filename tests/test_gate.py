import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from mass_blink import compare, evaluate_gate


class EditGateTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.target = self.image("target")

    def image(self, name, rectangles=(), color="white", size=(256, 256)):
        image = Image.new("RGB", size, color)
        draw = ImageDraw.Draw(image)
        for box, fill in rectangles:
            draw.rectangle(box, fill=fill)
        path = self.root / f"{name}.png"
        image.save(path)
        return path

    def compare(self, image, **settings):
        return compare(self.target, image, **settings)

    def test_tiny_exact_correction_finishes(self):
        before = self.compare(self.image("dot", [((20, 20, 20, 20), (240, 240, 240))]))
        after = self.compare(self.target)
        report = evaluate_gate(before, after)
        self.assertLess(report["improvement"], report["limits"]["min_improvement"])
        self.assertTrue(report["accepted"])
        self.assertEqual(report["status"], "finished")
        self.assertTrue(report["target_reached"])
        self.assertFalse(report["worsenings"])

    def test_cutoff_crossing_bypasses_progress_but_preserves_net_check(self):
        before = self.compare(self.image("before", [((0, 0, 127, 127), "gray")]))
        good = self.compare(self.image("good", [((0, 0, 31, 31), "gray")]))
        bad = self.compare(self.image("bad", [((200, 200, 215, 215), "black")]))
        finished = evaluate_gate(before, good, min_improvement=1, target_score=good.metrics["score"])
        self.assertEqual(finished["status"], "finished")
        self.assertTrue(finished["accepted"])
        self.assertTrue(finished["target_reached"])
        rejected = evaluate_gate(before, bad, min_improvement=1, target_score=bad.metrics["score"])
        self.assertEqual(rejected["status"], "rejected")
        self.assertTrue(rejected["checks"]["global_improvement"])
        self.assertFalse(rejected["checks"]["local_regression_limit"])
        self.assertFalse(rejected["accepted"])
        missed = evaluate_gate(before, good, min_improvement=0, target_score=0)
        self.assertFalse(missed["checks"]["target_score"])
        self.assertEqual(missed["status"], "rejected")

    def test_hidden_local_harm_requires_review_despite_net_improvement(self):
        before = self.compare(self.image("gray", color="gray"))
        after = self.compare(self.image("defect", [((80, 80, 87, 87), "black")]))
        report = evaluate_gate(before, after)
        self.assertGreater(report["improvement"], 0)
        self.assertTrue(report["checks"]["local_regression_limit"])
        self.assertFalse(report["checks"]["local_worsening_limit"])
        self.assertEqual(report["status"], "needs_review")
        self.assertFalse(report["accepted"])
        self.assertTrue(report["reasons"])
        self.assertGreater(report["worst_eligible_dense_local_worsening"], 0.02)
        self.assertEqual(report["worst_local_worsening"], report["worsenings"][0]["mean_worsening"])
        self.assertEqual(report["worst_eligible_dense_local_worsening"],
                         report["eligible_worst_worsening"]["mean_dense_worsening"])
        crossed = evaluate_gate(before, after, min_improvement=1, target_score=after.metrics["score"])
        self.assertTrue(crossed["checks"]["global_improvement"])
        self.assertEqual(crossed["status"], "needs_review")
        legacy = evaluate_gate(before, after, max_local_worsening=None)
        self.assertTrue(legacy["accepted"])
        self.assertEqual(legacy["status"], "improved")
        for regions, sign in ((report["gains"], -1), (report["worsenings"], 1)):
            self.assertTrue(regions)
            for region in regions:
                x, y, w, h = region["box"]
                delta = sign * (after.heat - before.heat)[y:y + h, x:x + w]
                rows, columns = np.nonzero(delta > 0)
                self.assertEqual(region["affected_pixels"], len(rows))
                self.assertEqual(region["affected_bounds"], [x + int(columns.min()), y + int(rows.min()),
                                 int(np.ptp(columns)) + 1, int(np.ptp(rows)) + 1])
                self.assertAlmostEqual(region["mean_gain"],
                                       float(np.maximum(-sign * delta, 0).mean()))
                self.assertAlmostEqual(region["mean_worsening"],
                                       float(np.maximum(sign * delta, 0).mean()))

    def test_thin_shape_move_exposes_raw_worsening_without_dense_veto(self):
        before = self.compare(self.image("old-line", [((70, 90, 130, 90), "black")], color="gray"))
        after = self.compare(self.image("new-line", [((70, 94, 130, 94), "black")]))
        report = evaluate_gate(before, after)
        self.assertGreater(report["worst_local_worsening"], 0.02)
        self.assertLess(report["worst_eligible_dense_local_worsening"], 0.02)
        self.assertTrue(report["checks"]["local_worsening_limit"])
        self.assertTrue(report["checks"]["micro_worsening_limit"])
        self.assertEqual(report["status"], "improved")
        self.assertTrue(report["accepted"])

    def test_sparse_mask_evidence_is_visible_but_ineligible(self):
        mask = self.root / "sparse-mask.png"
        image = Image.new("L", (256, 256), 0)
        draw = ImageDraw.Draw(image)
        draw.rectangle((8, 8, 11, 11), fill=255)
        draw.rectangle((240, 240, 249, 249), fill=255)
        image.save(mask)
        before = self.compare(self.image("gray", color="gray"), mask=mask)
        after = self.compare(self.image("isolated", [((8, 8, 11, 11), "black"),
                                                     ((20, 20, 50, 50), "black")]), mask=mask)
        report = evaluate_gate(before, after, max_local_regression=1)
        self.assertGreater(report["worst_dense_local_worsening"], 0.02)
        self.assertEqual(report["worst_eligible_dense_local_worsening"], 0)
        self.assertIsNone(report["eligible_worst_worsening"])
        self.assertIsNone(report["micro_worst_worsening"])
        self.assertEqual(report["worsenings"][0]["affected_bounds"], [8, 8, 4, 4])
        self.assertFalse(report["worsenings"][0]["eligible"])
        self.assertTrue(report["accepted"])

    def test_micro_veto_detects_tiny_mixed_edit_and_target_crossing(self):
        before = self.compare(self.image("remote-defect", [((0, 0, 63, 63), "black")]))
        after = self.compare(self.image("new-speck", [((120, 120, 121, 122), "gray")]))
        report = evaluate_gate(before, after)
        self.assertTrue(report["checks"]["local_regression_limit"])
        self.assertTrue(report["checks"]["local_worsening_limit"])
        self.assertFalse(report["checks"]["micro_worsening_limit"])
        self.assertEqual(report["status"], "needs_review")
        self.assertFalse(report["accepted"])
        micro = report["micro_worst_worsening"]
        self.assertEqual(micro["scale"], "8px")
        self.assertEqual(micro["included_pixels"], 64)
        self.assertGreaterEqual(micro["affected_pixels"], 8)
        self.assertEqual(micro["before_context_std"], 0)
        self.assertEqual(micro["context_box"][2:], [32, 32])
        self.assertAlmostEqual(micro["mean_worsening"], report["worst_micro_worsening"])
        x, y, w, h = micro["box"]
        expected = np.maximum(after.heat[y:y + h, x:x + w] - before.heat[y:y + h, x:x + w], 0)
        self.assertAlmostEqual(float(expected.mean()), micro["mean_worsening"])
        self.assertIn("previously uniform residual area", " ".join(report["reasons"]))
        crossed = evaluate_gate(before, after, min_improvement=1, target_score=after.metrics["score"])
        self.assertTrue(crossed["checks"]["global_improvement"])
        self.assertTrue(crossed["target_reached"])
        self.assertFalse(crossed["accepted"])
        missed_ceiling = evaluate_gate(before, after, target_score=0)
        self.assertEqual(missed_ceiling["status"], "rejected")
        self.assertFalse(missed_ceiling["checks"]["micro_worsening_limit"])
        self.assertFalse(missed_ceiling["checks"]["target_score"])
        legacy = evaluate_gate(before, after, max_local_worsening=None)
        self.assertTrue(legacy["checks"]["micro_worsening_limit"])
        self.assertTrue(legacy["accepted"])
        self.assertEqual(legacy["micro_worst_worsening"], micro)

    def test_uniform_wrong_area_and_micro_edge_grid(self):
        before = self.compare(self.image("old-uniform-wrong", color="gray"))
        after = self.compare(self.image("new-eight-pixel", [((160, 160, 167, 160), "black")]))
        report = evaluate_gate(before, after)
        self.assertGreater(report["worst_micro_worsening"], 0.02)
        self.assertEqual(report["micro_worst_worsening"]["affected_pixels"], 8)
        self.assertGreater(report["micro_worst_worsening"]["before"], 0)
        self.assertLess(report["micro_worst_worsening"]["before_context_std"], 0.01)

        size = (257, 259)
        target = self.image("odd-target", size=size)
        old = self.image("odd-old", [((0, 0, 63, 63), "black")], size=size)
        new = self.image("odd-new", [((255, 256, 256, 258), "black")], size=size)
        report = evaluate_gate(compare(target, old), compare(target, new))
        self.assertFalse(report["checks"]["micro_worsening_limit"])
        x, y, w, h = report["micro_worst_worsening"]["box"]
        self.assertEqual((x + w, y + h), size)
        cx, cy, cw, ch = report["micro_worst_worsening"]["context_box"]
        self.assertEqual((cx + cw, cy + ch), size)
        self.assertEqual((cw, ch), (20, 20))

    def test_micro_support_floor_and_feature_mode_skip(self):
        before = self.compare(self.image("old-block", [((0, 0, 63, 63), "black")]))
        new = self.image("new-single", [((120, 120, 120, 120), "black")])
        after = self.compare(new)
        report = evaluate_gate(before, after)
        self.assertLessEqual(report["worsenings"][0]["affected_pixels"], 7)
        self.assertTrue(report["checks"]["micro_worsening_limit"])
        self.assertIsNone(report["micro_worst_worsening"])
        feature = evaluate_gate(self.compare(self.target, mode="detail"), self.compare(new, mode="detail"))
        self.assertNotIn("micro_worsening_limit", feature["checks"])
        self.assertIsNone(feature["micro_worst_worsening"])
        self.assertEqual(feature["worst_micro_worsening"], 0)

    def test_unchanged_status_and_legacy_zero_minimum(self):
        before = self.compare(self.image("gray", color="gray"))
        self.assertEqual(evaluate_gate(before, before)["status"], "unchanged")
        self.assertFalse(evaluate_gate(before, before)["accepted"])
        accepted = evaluate_gate(before, before, min_improvement=0)
        self.assertEqual(accepted["status"], "unchanged")
        self.assertTrue(accepted["accepted"])
        failed_ceiling = evaluate_gate(before, before, min_improvement=0, target_score=0)
        self.assertEqual(failed_ceiling["status"], "rejected")
        self.assertFalse(failed_ceiling["accepted"])
        perfect = self.compare(self.target)
        already_finished = evaluate_gate(perfect, perfect, min_improvement=0)
        self.assertEqual(already_finished["status"], "unchanged")
        self.assertTrue(already_finished["target_reached"])

    def test_equal_scores_with_different_residuals_are_not_unchanged(self):
        before = self.compare(self.image("old", [((32, 32, 35, 35), "black")]))
        after = self.compare(self.image("new", [((64, 64, 67, 67), "black")]))
        report = evaluate_gate(before, after, max_local_regression=1, max_local_worsening=None)
        self.assertEqual(report["improvement"], 0)
        self.assertEqual(report["status"], "stalled")
        self.assertFalse(report["accepted"])
        self.assertTrue(report["gains"])
        self.assertTrue(report["worsenings"])

    def test_rejects_global_regression_even_with_permissive_local_limits(self):
        before = self.compare(self.target)
        after = self.compare(self.image("defect", [((30, 30, 35, 35), "black")]))
        report = evaluate_gate(before, after, min_improvement=0, max_local_regression=1,
                               max_local_worsening=None)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "rejected")

    def test_settings_and_threshold_validation(self):
        before = self.compare(self.target)
        after = self.compare(self.target, top=1)
        with self.assertRaises(ValueError):
            evaluate_gate(before, after)
        for name in ("min_improvement", "max_local_regression", "max_local_worsening", "target_score"):
            for value in (-0.1, 1.1, math.nan, math.inf):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    evaluate_gate(before, before, **{name: value})
        for name in ("min_improvement", "max_local_regression"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate_gate(before, before, **{name: None})


if __name__ == "__main__":
    unittest.main()
