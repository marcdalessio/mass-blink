import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from mass_blink.registration import register


class RegistrationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.size = (321, 257)
        rng = np.random.default_rng(42)
        pixels = rng.integers(0, 256, (self.size[1], self.size[0], 3), dtype=np.uint8)
        self.reference = Image.fromarray(pixels).filter(ImageFilter.GaussianBlur(2))
        draw = ImageDraw.Draw(self.reference)
        draw.rectangle((50, 40, 100, 100), fill="red")
        draw.ellipse((140, 120, 200, 190), fill="yellow")
        self.reference_path = self.save(self.reference, "reference")
        self.out = self.root / "out"

    def save(self, image, name):
        path = self.root / f"{name}.png"
        image.save(path)
        return path

    def translated(self, dx, dy, image=None, fill="white"):
        image = self.reference if image is None else image
        candidate = Image.new(image.mode, image.size, fill)
        candidate.paste(image, (-dx, -dy))
        return candidate

    def test_signed_integer_shifts_and_odd_dimensions(self):
        for dx, dy in ((7, -5), (-9, 6), (1, 0), (0, -1)):
            with self.subTest(dx=dx, dy=dy):
                candidate = self.save(self.translated(dx, dy), "candidate")
                report = register(self.reference_path, candidate, self.out)
                self.assertTrue(report["accepted"], report["reasons"])
                self.assertEqual(report["status"], "registered")
                self.assertTrue(report["outside_guard"]["checked"])
                self.assertFalse(report["outside_guard"]["conflict"])
                self.assertEqual(report["offset"], {"dx": dx, "dy": dy})
                self.assertEqual(report["size"], list(self.size))
                aligned = np.asarray(Image.open(self.out / report["artifacts"]["aligned"]))
                overlap = np.asarray(Image.open(self.out / report["artifacts"]["overlap"]))
                expected = np.zeros((self.size[1], self.size[0]), dtype=bool)
                x0, x1 = max(0, dx), min(self.size[0], self.size[0] + dx)
                y0, y1 = max(0, dy), min(self.size[1], self.size[1] + dy)
                expected[y0:y1, x0:x1] = True
                np.testing.assert_array_equal(overlap, expected.astype(np.uint8) * 255)
                np.testing.assert_array_equal(aligned[expected], np.asarray(self.reference)[expected])
                self.assertEqual(report["overlap_pixels"], int(expected.sum()))

    def test_masks_translate_and_intersect_without_wrapping(self):
        dx, dy = -8, 5
        candidate = self.translated(dx, dy)
        ref_mask = Image.new("L", self.size, 255)
        ImageDraw.Draw(ref_mask).rectangle((35, 25, 55, 60), fill=0)
        cand_mask = self.translated(dx, dy, ref_mask, fill=0)
        ImageDraw.Draw(cand_mask).rectangle((100, 120, 120, 155), fill=0)
        report = register(self.reference_path, self.save(candidate, "candidate"), self.out,
                          reference_mask=self.save(ref_mask, "ref-mask"),
                          candidate_mask=self.save(cand_mask, "cand-mask"))
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertEqual(report["offset"], {"dx": dx, "dy": dy})
        self.assertTrue(report["outside_guard"]["checked"])
        self.assertFalse(report["outside_guard"]["conflict"])
        translated_mask = Image.new("L", self.size, 0)
        translated_mask.paste(cand_mask, (dx, dy))
        expected = (np.asarray(ref_mask) >= 128) & (np.asarray(translated_mask) >= 128)
        overlap = np.asarray(Image.open(self.out / report["artifacts"]["overlap"]))
        np.testing.assert_array_equal(overlap, expected.astype(np.uint8) * 255)

    def test_identity_and_uncertain_uniform_repeated_or_unrelated(self):
        same = register(self.reference_path, self.reference_path, self.out)
        self.assertEqual(same["status"], "already_aligned")
        self.assertTrue(same["accepted"])
        trusted = self.out / same["artifacts"]["aligned"]
        uniform = self.save(Image.new("RGB", self.size, "gray"), "uniform")
        rng = np.random.default_rng(123)
        different = self.save(Image.fromarray(rng.integers(0, 256, (self.size[1], self.size[0], 3), dtype=np.uint8)), "different")
        x, y = np.meshgrid(np.arange(self.size[0]), np.arange(self.size[1]))
        checker = self.save(Image.fromarray(((x // 6 + y // 6) % 2 * 255).astype(np.uint8)).convert("RGB"), "checker")
        for ref, cand in ((uniform, uniform), (checker, checker), (self.reference_path, different)):
            with self.subTest(ref=ref, cand=cand):
                report = register(ref, cand, self.out)
                self.assertEqual(report["status"], "uncertain")
                self.assertFalse(report["accepted"])
                self.assertNotIn("aligned", report["artifacts"])
                self.assertNotIn("overlap", report["artifacts"])
                self.assertTrue((self.out / report["artifacts"]["proposed"]).is_file())
                self.assertEqual(report, json.loads((self.out / "registration.json").read_text()))
        self.assertTrue(trusted.is_file())

    def test_at_search_limit_is_uncertain(self):
        candidate = self.save(self.translated(8, 0), "candidate")
        report = register(self.reference_path, candidate, self.out, max_shift=8)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["offset"], {"dx": 8, "dy": 0})
        self.assertTrue(any("search limit" in reason for reason in report["reasons"]))
        self.assertFalse(report["outside_guard"]["checked"])

    def test_fine_periodic_texture_has_separated_full_resolution_alternatives(self):
        rng = np.random.default_rng(4)
        period = rng.integers(0, 256, (24, 24), dtype=np.uint8)
        field = np.tile(period, (23, 36))
        reference = Image.fromarray(field[:512, :835]).convert("RGB")
        candidate = Image.fromarray(field[3:515, 2:837]).convert("RGB")
        report = register(self.save(reference, "periodic-ref"), self.save(candidate, "periodic-cand"), self.out)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "uncertain")
        self.assertLess(report["margin"], 0.06)

    def test_outside_annulus_withholds_rectilinear_and_oblique_periodic_aliases(self):
        rng = np.random.default_rng(42)
        rectilinear = np.tile(rng.integers(0, 256, (42, 42), dtype=np.uint8), (13, 21))
        x, y = np.meshgrid(np.arange(878), np.arange(534))
        pattern = rng.integers(0, 256, (79, 42), dtype=np.uint8)
        oblique = pattern[(y - (x // 42) * 15) % 79, x % 42]
        for field, dy in ((rectilinear, 5), (oblique, 20)):
            with self.subTest(dy=dy):
                reference = Image.fromarray(field[:512, :835]).convert("RGB")
                candidate = Image.fromarray(field[dy:dy+512, 43:878]).convert("RGB")
                report = register(self.save(reference, "outside-ref"), self.save(candidate, "outside-cand"),
                                  self.out, max_shift=32)
                self.assertFalse(report["accepted"])
                self.assertEqual(report["status"], "uncertain")
                self.assertEqual(report["offset"], {"dx": 1, "dy": 5})
                self.assertGreater(report["margin"], 0.06)
                guard = report["outside_guard"]
                self.assertTrue(guard["checked"])
                self.assertEqual(guard["max_shift"], 64)
                self.assertTrue(guard["conflict"])
                self.assertGreaterEqual(guard["outside_score"], report["score"] - 0.06)
                self.assertGreater(max(abs(value) for value in guard["outside_offset"].values()), 32)
                self.assertNotIn("aligned", report["artifacts"])

    def test_outside_guard_cannot_rescue_unaccepted_match(self):
        candidate = self.save(self.translated(18, 5), "outside")
        report = register(self.reference_path, candidate, self.out, max_shift=10)
        self.assertFalse(report["accepted"])
        self.assertFalse(report["outside_guard"]["checked"])
        self.assertLessEqual(max(abs(value) for value in report["offset"].values()), 10)

    def test_apply_transform_without_reestimating_after_moved_detail(self):
        dx, dy = 6, -4
        candidate = self.translated(dx, dy)
        candidate_path = self.save(candidate, "candidate")
        report = register(self.reference_path, candidate_path, self.out)
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertEqual(report["confidence_source"], "original_estimate")
        transform = self.out / report["artifacts"]["report"]
        self.assertEqual(json.loads(transform.read_text()), report)
        second = register(self.reference_path, self.reference_path, self.out)
        self.assertEqual(second["status"], "already_aligned")
        self.assertEqual(json.loads(transform.read_text()), report)
        ImageDraw.Draw(candidate).rectangle((100, 80, 125, 102), fill="purple")
        modified = self.save(candidate, "modified")
        applied = register(self.reference_path, modified, self.out, apply_transform=transform)
        self.assertTrue(applied["accepted"])
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(applied["confidence_source"], "inherited")
        self.assertEqual(applied["source_report_sha256"], report["fingerprint"]["report_sha256"])
        self.assertEqual(json.loads((self.out / applied["artifacts"]["report"]).read_text()), applied)
        self.assertEqual(applied["offset"], report["offset"])
        self.assertEqual(applied["confidence"], report["confidence"])
        self.assertEqual(applied["outside_guard"], report["outside_guard"])
        self.assertEqual(applied["score"], report["score"])
        aligned = np.asarray(Image.open(self.out / applied["artifacts"]["aligned"]))
        self.assertEqual(aligned[90 + dy, 110 + dx].tolist(), [128, 0, 128])

    def test_replay_rejects_modified_report_reference_or_mask(self):
        candidate = self.save(self.translated(6, -4), "candidate")
        mask = Image.new("L", self.size, 255)
        mask_path = self.save(mask, "mask")
        report = register(self.reference_path, candidate, self.out, reference_mask=mask_path)
        self.assertTrue(report["accepted"], report["reasons"])
        path = self.root / "transform.json"
        for changed in ({**report, "offset": {"dx": 1, "dy": 1}}, {**report, "accepted": False},
                        {**report, "schema_version": 2}, {**report, "score": 0.1}):
            path.write_text(json.dumps(changed))
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                register(self.reference_path, candidate, self.out, apply_transform=path)
        path.write_text(json.dumps(report))
        changed_reference = self.reference.copy()
        changed_reference.putpixel((0, 0), (255, 0, 0))
        with self.assertRaises(ValueError):
            register(self.save(changed_reference, "changed-ref"), candidate, self.out, apply_transform=path)
        mask.putpixel((100, 100), 0)
        self.save(mask, "mask")
        with self.assertRaises(ValueError):
            register(self.reference_path, candidate, self.out, reference_mask=mask_path, apply_transform=path)
        # An explicit all-valid mask and the default all-valid mask hash identically.
        applied = register(self.reference_path, candidate, self.out, apply_transform=path)
        self.assertTrue(applied["accepted"])

    def test_input_validation_and_insufficient_support(self):
        small = self.save(Image.new("RGB", (40, 40), "white"), "small")
        with self.assertRaises(ValueError):
            register(self.reference_path, small, self.out)
        with self.assertRaises(ValueError):
            register(self.reference_path, self.reference_path, self.out, reference_mask=small)
        for value in (0, -1, 513, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                register(self.reference_path, self.reference_path, self.out, max_shift=value)
        mask = Image.new("L", self.size, 0)
        ImageDraw.Draw(mask).rectangle((10, 10, 20, 20), fill=255)
        report = register(self.reference_path, self.reference_path, self.out,
                          reference_mask=self.save(mask, "tiny-mask"))
        self.assertFalse(report["accepted"])
        self.assertLess(report["overlap_pixels"], 512)

    def test_skinny_or_sparse_support_skips_expensive_search(self):
        skinny = self.save(Image.new("RGB", (6, 20000), "gray"), "skinny")
        with self.assertRaises(ValueError):
            register(skinny, skinny, self.out, max_shift=512)
        mask = self.save(Image.new("L", self.size, 0), "empty-mask")
        with self.assertRaises(ValueError):
            register(self.reference_path, self.reference_path, self.out, reference_mask=mask)
        sparse = Image.new("L", self.size, 0)
        ImageDraw.Draw(sparse).rectangle((5, 5, 10, 10), fill=255)
        sparse_path = self.save(sparse, "sparse-mask")
        with patch("mass_blink.registration._estimate", side_effect=AssertionError("Unexpected expensive search")):
            self.assertFalse(register(skinny, skinny, self.out)["accepted"])
            self.assertFalse(register(self.reference_path, self.reference_path, self.out,
                                      reference_mask=sparse_path)["accepted"])


if __name__ == "__main__":
    unittest.main()
