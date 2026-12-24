"""Adaptive inspection coverage, rendering and command-line tests."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

from mass_blink import compare, write_inspection
from mass_blink.inspection import _coverage, _tile_weights


class InspectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.out = self.root / "out"

    def tearDown(self):
        self.temp.cleanup()

    def pair(self, size, edits=(), base=(100, 100, 100)):
        a = Image.new("RGB", size, base)
        b = a.copy()
        draw = ImageDraw.Draw(b)
        for box, color in edits:
            draw.rectangle(box, fill=color)
        pa, pb = self.root / "a.png", self.root / "b.png"
        a.save(pa)
        b.save(pb)
        return pa, pb

    def test_tiny_skinny_and_no_change(self):
        for size in ((1, 1), (1, 250), (300, 1), (13, 9)):
            with self.subTest(size=size):
                a, b = self.pair(size)
                report = write_inspection(compare(a, b), self.out, measurements=True)
                self.assertEqual(report["crops"], [])
                self.assertIsNone(report["coverage"]["changed_fraction_covered"])
                self.assertFalse(report["coverage"]["budget_exhausted"])
                self.assertEqual(report["settings"]["tolerance"], 5)
                self.assertGreaterEqual(report["overview"]["size"][0], 232)
                measured = json.loads((self.out / "measurements.json").read_text())
                self.assertIsNone(measured["overview"]["mean_rgb_a"])
                a, b = self.pair(size, [((0, 0, size[0] - 1, size[1] - 1), (0, 110, 150))])
                report = write_inspection(compare(a, b), self.out, measurements=True)
                self.assertEqual(report["coverage"]["changed_fraction_covered"], 1)
                self.assertEqual(report["crops"][0]["source_box_xywh"], [0, 0, *size])
                measured = json.loads((self.out / "measurements.json").read_text())
                self.assertEqual(measured["overview"]["mean_signed_rgb_b_minus_a"], [-100, 10, 50])

    def test_mask_tolerance_and_neutral_rendering(self):
        a, b = self.pair((100, 80), [
            ((0, 0, 9, 9), (105, 100, 100)),
            ((10, 0, 19, 9), (106, 100, 100)),
            ((20, 0, 29, 9), (255, 0, 0)),
            ((30, 0, 39, 9), (0, 255, 0)),
        ])
        mask = Image.new("L", (100, 80), 255)
        ImageDraw.Draw(mask).rectangle((20, 0, 29, 9), fill=127)
        ImageDraw.Draw(mask).rectangle((10, 0, 19, 9), fill=128)
        pm = self.root / "mask.png"
        mask.save(pm)
        report = write_inspection(compare(a, b, mask=pm, ignore=[(30, 0, 10, 10)]),
                                  self.out, budget=0, measurements=True)
        self.assertIn("mask_sha256", report["settings"])
        self.assertEqual(report["settings"]["ignore"], [[30, 0, 10, 10]])
        self.assertEqual(report["coverage"]["changed_pixels"], 100)
        self.assertEqual(report["coverage"]["uncovered_changed_pixels"], 100)
        self.assertTrue(report["coverage"]["budget_exhausted"])
        uncovered = np.asarray(Image.open(self.out / "uncovered.png"))
        self.assertEqual(int((uncovered == 255).sum()), 100)
        overview = Image.open(self.out / "overview.png")
        self.assertEqual(overview.getpixel((20, 24)), (128, 128, 128))
        self.assertEqual(overview.getpixel((30, 24)), (128, 128, 128))
        measured = json.loads((self.out / "measurements.json").read_text())["overview"]
        self.assertEqual(measured["changed_pixels"], 100)
        self.assertEqual(measured["mean_signed_rgb_b_minus_a"], [6, 0, 0])

    def test_distant_support_determinism_prefix_and_exact_union(self):
        edits = [((10, 10, 35, 35), (0, 0, 0)), ((180, 90, 205, 115), (255, 255, 255)),
                 ((520, 380, 530, 390), (0, 0, 0)), ((690, 480, 690, 480), (0, 0, 0))]
        a, b = self.pair((720, 510), edits)
        result = compare(a, b)
        reports = [write_inspection(result, self.root / str(n), budget=n) for n in range(5)]
        for n, report in enumerate(reports):
            self.assertEqual(report["crops"], reports[-1]["crops"][:n])
            covered = np.zeros((510, 720), dtype=bool)
            ref, cand = np.asarray(result.reference), np.asarray(result.candidate)
            changed = np.max(np.abs(cand.astype(int) - ref.astype(int)), axis=2) > 5
            for crop in report["crops"]:
                x, y, w, h = crop["source_box_xywh"]
                newly = int((changed[y:y+h, x:x+w] & ~covered[y:y+h, x:x+w]).sum())
                self.assertEqual(newly, crop["newly_covered_pixels"])
                covered[y:y+h, x:x+w] = True
            cov = report["coverage"]
            self.assertEqual(cov["covered_changed_pixels"], int((changed & covered).sum()))
            self.assertEqual(cov["uncovered_changed_pixels"], int((changed & ~covered).sum()))
            self.assertEqual(sum(t["remaining_pixels"] for t in cov["uncovered_tiles"]),
                             cov["uncovered_changed_pixels"])
            self.assertEqual(cov["fully_covered_tiles"] + len(cov["uncovered_tiles"]),
                             cov["tiles_with_changes"])
        again = write_inspection(result, self.root / "again", budget=4)
        self.assertEqual(again, reports[-1])
        self.assertGreaterEqual(len(again["crops"]), 3)

    def test_overlap_tile_weights(self):
        heat = np.zeros((70, 130), dtype=float)
        heat[0, 0] = 8
        heat[0, 1] = 8
        heat[0, 65] = 2
        heat[69, 129] = 8
        represented = np.zeros((2, 3), dtype=bool)
        represented[0, 0] = True
        weights = _tile_weights(heat, represented)
        self.assertAlmostEqual(weights[0, :64].sum(), 0.25)
        self.assertAlmostEqual(weights[0, 64:128].sum(), 0.5)
        self.assertAlmostEqual(weights[64:, 128:].sum(), 1)
        changed = heat > 0
        residual = changed.copy()
        residual[0, 0] = False
        cov = _coverage(changed, residual, 2, 1)
        self.assertEqual(cov["covered_changed_pixels"], 1)
        self.assertEqual(cov["fully_covered_tiles"], 0)

    def test_reuse_removes_only_owned_stale_outputs(self):
        a, b = self.pair((500, 300), [((10, 10, 20, 20), (0, 0, 0)),
                                       ((200, 200, 210, 210), (0, 0, 0)),
                                       ((400, 250, 410, 260), (0, 0, 0))])
        result = compare(a, b)
        report = write_inspection(result, self.out, budget=6, measurements=True)
        self.assertTrue((self.out / "measurements.json").exists())
        unrelated = self.out / "detail-999.png"
        unrelated.write_text("keep")
        write_inspection(result, self.out, budget=0)
        self.assertFalse((self.out / "measurements.json").exists())
        for name in report["artifacts"]["details"]:
            self.assertFalse((self.out / name).exists())
        self.assertEqual(unrelated.read_text(), "keep")

    def test_cli_and_invalid_inputs(self):
        a, b = self.pair((30, 20), [((0, 0, 2, 2), (0, 0, 0))])
        command = [sys.executable, "-m", "mass_blink", "inspect", str(a), str(b),
                   "--out", str(self.out), "--json"]
        run = subprocess.run(command + ["--budget", "1", "--measurements"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report, json.loads((self.out / "inspection.json").read_text()))
        self.assertEqual(report["coverage"]["changed_pixels"], 9)
        run = subprocess.run(command + ["--budget", "13"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["status"], "error")
        with self.assertRaises(ValueError):
            write_inspection(compare(a, b, mode="color"), self.out)
        for invalid in (-1, 13, True, 1.5):
            with self.assertRaises(ValueError):
                write_inspection(compare(a, b), self.out, budget=invalid)


if __name__ == "__main__":
    unittest.main()
