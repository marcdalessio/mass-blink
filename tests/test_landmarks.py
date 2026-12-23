import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from mass_blink.landmarks import register_landmarks
from mass_blink.registration import register


class LandmarkTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.out = self.root / "out"
        self.candidate_size = (160, 120)
        self.reference_size = (210, 220)
        x, y = np.meshgrid(np.arange(self.candidate_size[0]), np.arange(self.candidate_size[1]))
        self.candidate = Image.fromarray(np.stack((x, y, (x + y) // 2), axis=-1).astype(np.uint8))
        self.reference = Image.new("RGB", self.reference_size, "white")
        self.candidate_path = self.save(self.candidate, "candidate")
        self.reference_path = self.save(self.reference, "reference")
        self.source = np.array([14+15j, 145+18j, 18+105j, 136+101j])
        self.a, self.b = 1j, 150+20j

    def save(self, image, name):
        path = self.root / f"{name}.png"
        image.save(path)
        return path

    def write_points(self, source=None, target=None):
        source = self.source if source is None else source
        target = self.a * source + self.b if target is None else target
        pairs = [{"candidate": [float(z.real), float(z.imag)],
                  "reference": [float(w.real), float(w.imag)]} for z, w in zip(source, target)]
        path = self.root / "points.json"
        path.write_text(json.dumps({"schema_version": 1, "points": pairs}))
        return path

    def test_exact_rotation_unequal_dimensions_and_conservative_mask(self):
        cm = Image.new("L", self.candidate_size, 255)
        ImageDraw.Draw(cm).rectangle((31, 28, 42, 43), fill=0)
        rm = Image.new("L", self.reference_size, 255)
        ImageDraw.Draw(rm).rectangle((70, 50, 90, 60), fill=0)
        report = register_landmarks(self.reference_path, self.candidate_path, self.out, points=self.write_points(),
                                    reference_mask=self.save(rm, "ref-mask"), candidate_mask=self.save(cm, "cand-mask"))
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertEqual(report["method"], "landmark_similarity")
        self.assertEqual(report["confidence_source"], "supplied_landmarks")
        self.assertEqual(report["size"], list(self.reference_size))
        self.assertEqual(report["candidate_size"], list(self.candidate_size))
        self.assertAlmostEqual(report["fit"]["angle_degrees"], 90)
        self.assertAlmostEqual(report["fit"]["scale"], 1)
        self.assertAlmostEqual(report["confidence"]["residual_rms"], 0)
        self.assertTrue(all(item["residual_pixels"] < 1e-8 for item in report["points"]))
        aligned = np.asarray(Image.open(self.out / report["artifacts"]["aligned"]))
        overlap = np.asarray(Image.open(self.out / report["artifacts"]["overlap"])) > 0
        valid = np.asarray(cm) >= 128
        expected = np.zeros_like(overlap)
        for y in range(self.reference_size[1]):
            for x in range(self.reference_size[0]):
                sx, sy = y - 20, 150 - x
                if 1 <= sx < self.candidate_size[0] - 1 and 1 <= sy < self.candidate_size[1] - 1:
                    expected[y, x] = valid[sy-1:sy+2, sx-1:sx+2].all() and rm.getpixel((x, y)) == 255
                    if expected[y, x]:
                        np.testing.assert_allclose(aligned[y, x], self.candidate.getpixel((sx, sy)), atol=1)
        np.testing.assert_array_equal(overlap, expected)
        self.assertEqual(report["overlap_pixels"], int(expected.sum()))

    def test_fractional_scale_rotation_pixel_centers_and_noisy_points(self):
        a = 1.15 * complex(math.cos(0.13), math.sin(0.13))
        b = 24.3 + 17.6j
        path = self.write_points(target=a * self.source + b)
        report = register_landmarks(self.reference_path, self.candidate_path, self.out, points=path)
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertAlmostEqual(report["fit"]["scale"], abs(a))
        aligned = np.asarray(Image.open(self.out / report["artifacts"]["aligned"]), dtype=float)
        overlap = np.asarray(Image.open(self.out / report["artifacts"]["overlap"])) > 0
        y, x = np.nonzero(overlap)
        inverse = (x + 1j*y - b) / a
        np.testing.assert_allclose(aligned[y, x, 0], inverse.real, atol=1.01)
        np.testing.assert_allclose(aligned[y, x, 1], inverse.imag, atol=1.01)
        noisy = a * self.source + b + np.array([0.3+0.2j, -0.5j, 0.4j, -0.5+0.1j])
        report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                    points=self.write_points(target=noisy))
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertGreater(report["confidence"]["residual_rms"], 0)

    def test_collinear_clustered_reflection_and_outlier_are_uncertain(self):
        line = np.array([20+20j, 60+40j, 100+60j, 140+80j])
        clustered = np.array([30+30j, 31+30j, 30+31j, 31+31j])
        targets = ((line, self.a*line + self.b), (clustered, self.a*clustered + self.b),
                   (self.source, np.conj(self.source) + 10+125j),
                   (self.source, self.a*self.source + self.b + np.array([0, 0, 0, 15+19j])))
        for source, target in targets:
            with self.subTest(source=source, target=target):
                report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                            points=self.write_points(source, target))
                self.assertFalse(report["accepted"])
                self.assertEqual(report["status"], "uncertain")
                self.assertNotIn("aligned", report["artifacts"])
                self.assertNotIn("overlap", report["artifacts"])
                self.assertTrue((self.out / report["artifacts"]["preview"]).is_file())

    def test_noninvertible_reflection_records_residuals_without_proposed_image(self):
        square = np.array([20+20j, 100+20j, 20+100j, 100+100j])
        report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                    points=self.write_points(square, np.conj(square) + 10+125j))
        self.assertFalse(report["accepted"])
        self.assertEqual(report["fit"]["scale"], 0)
        self.assertTrue(all(item["residual_pixels"] > 0 for item in report["points"]))
        self.assertEqual(set(report["artifacts"]), {"preview", "report"})

    def test_insufficient_conservative_coverage_is_uncertain(self):
        mask = Image.new("L", self.candidate_size, 0)
        for z in self.source:
            mask.putpixel((int(z.real), int(z.imag)), 255)
        report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                    points=self.write_points(), candidate_mask=self.save(mask, "sparse"))
        self.assertFalse(report["accepted"])
        self.assertEqual(report["overlap_pixels"], 0)
        self.assertAlmostEqual(report["confidence"]["residual_rms"], 0)
        self.assertTrue(any("coverage" in reason for reason in report["reasons"]))
        self.assertTrue((self.out / report["artifacts"]["proposed_overlap"]).is_file())

    def test_tall_image_reflection_fails_orientation_even_within_residual_limit(self):
        image = self.save(Image.new("RGB", (100, 2000), "white"), "tall")
        source = np.array([15+15j, 55+15j, 55+21j, 15+21j])
        target = np.conj(source) + 36j
        report = register_landmarks(image, image, self.out, points=self.write_points(source, target))
        self.assertFalse(report["accepted"])
        self.assertLess(report["confidence"]["residual_rms"], report["confidence"]["max_residual_rms"])
        self.assertLess(report["confidence"]["orientation_determinant"], 0)
        self.assertTrue(any("reflected" in reason for reason in report["reasons"]))

    def test_out_of_range_scales_never_resample(self):
        from unittest.mock import patch

        source = np.array([10+10j, 20+10j, 10+20j, 20+20j])
        for scale in (0.01, 5):
            with self.subTest(scale=scale), patch("mass_blink.landmarks._warp", side_effect=AssertionError("Unexpected resampling")):
                target = scale * source + 10+10j
                report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                            points=self.write_points(source, target))
                self.assertFalse(report["accepted"])
                self.assertEqual(set(report["artifacts"]), {"preview", "report"})
                self.assertTrue(any("scale" in reason for reason in report["reasons"]))

    def test_replay_changed_candidate_from_immutable_report(self):
        report = register_landmarks(self.reference_path, self.candidate_path, self.out, points=self.write_points())
        self.assertTrue(report["accepted"])
        original = self.out / report["artifacts"]["report"]
        ImageDraw.Draw(self.candidate).rectangle((50, 50, 65, 65), fill="purple")
        changed = self.save(self.candidate, "changed")
        register_landmarks(self.reference_path, changed, self.out, points=self.write_points())
        self.assertEqual(json.loads(original.read_text()), report)
        applied = register_landmarks(self.reference_path, changed, self.out, apply_transform=original)
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(applied["confidence_source"], "inherited")
        self.assertEqual(applied["source_report_sha256"], report["fingerprint"]["report_sha256"])
        self.assertEqual(applied["fit"], report["fit"])
        self.assertEqual(applied["points"], report["points"])
        aligned = Image.open(self.out / applied["artifacts"]["aligned"])
        np.testing.assert_allclose(aligned.getpixel((150 - 57, 57 + 20)), (128, 0, 128), atol=1)

    def test_invalid_replay_and_mask_corruption(self):
        cm = Image.new("L", self.candidate_size, 255)
        cm_path = self.save(cm, "cm")
        report = register_landmarks(self.reference_path, self.candidate_path, self.out,
                                    points=self.write_points(), candidate_mask=cm_path)
        self.assertTrue(report["accepted"])
        saved = self.root / "saved.json"
        for corrupt in ({**report, "method": "integer_translation"}, {**report, "accepted": False},
                        {**report, "fit": {**report["fit"], "a": [True, 1]}},
                        {**report, "candidate_size": [1, 1]}):
            saved.write_text(json.dumps(corrupt))
            with self.subTest(corrupt=corrupt), self.assertRaises(ValueError):
                register_landmarks(self.reference_path, self.candidate_path, self.out,
                                   apply_transform=saved, candidate_mask=cm_path)
        saved.write_text(json.dumps(report))
        cm.putpixel((50, 50), 0)
        self.save(cm, "cm")
        with self.assertRaises(ValueError):
            register_landmarks(self.reference_path, self.candidate_path, self.out,
                               apply_transform=saved, candidate_mask=cm_path)
        self.reference.putpixel((5, 5), (0, 0, 0))
        with self.assertRaises(ValueError):
            register_landmarks(self.save(self.reference, "altered-reference"), self.candidate_path, self.out,
                               apply_transform=saved)
        with self.assertRaises(ValueError):
            register(self.reference_path, self.reference_path, self.out, apply_transform=saved)

    def test_malformed_points_mask_and_exclusive_arguments(self):
        points = self.write_points()
        original = json.loads(points.read_text())
        with self.assertRaises(ValueError):
            register_landmarks(self.reference_path, self.candidate_path, self.out)
        with self.assertRaises(ValueError):
            register_landmarks(self.reference_path, self.candidate_path, self.out, points=points, apply_transform=points)
        for invalid in ({**original, "schema_version": True}, {**original, "points": original["points"][:2]},
                        {**original, "points": [original["points"][0]] * 3},
                        {**original, "points": [{**original["points"][0], "candidate": [True, 10]}, *original["points"][1:]]},
                        {**original, "points": [{**original["points"][0], "reference": [999, 999]}, *original["points"][1:]]}):
            points.write_text(json.dumps(invalid))
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                register_landmarks(self.reference_path, self.candidate_path, self.out, points=points)
        mask = Image.new("L", self.candidate_size, 255)
        mask.putpixel((14, 15), 0)
        with self.assertRaises(ValueError):
            register_landmarks(self.reference_path, self.candidate_path, self.out,
                               points=self.write_points(), candidate_mask=self.save(mask, "excluded"))
        with self.assertRaises(ValueError):
            register_landmarks(self.reference_path, self.candidate_path, self.out,
                               points=self.write_points(), candidate_mask=self.reference_path)


if __name__ == "__main__":
    unittest.main()
