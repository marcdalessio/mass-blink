import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from mass_blink.suite import run_suite


class SuiteTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.manifest_path = self.inputs / "manifest.json"
        self.out = self.root / "results"
        self.white = self.image("white")
        self.original = self.image("original", [((20, 20, 100, 100), "gray")])
        self.better = self.image("better", [((20, 20, 39, 39), "gray")])
        self.defect = self.image("defect", [((150, 150, 158, 158), "black")])

    def image(self, name, rectangles=(), color="white", size=(256, 256)):
        image = Image.new("RGB", size, color)
        draw = ImageDraw.Draw(image)
        for box, fill in rectangles:
            draw.rectangle(box, fill=fill)
        filename = f"{name}.png"
        image.save(self.inputs / filename)
        return filename

    def improve(self, view_id, before=None, after=None, **options):
        return {"id": view_id, "role": "improve", "reference": self.white,
                "before": before or self.original, "after": after or self.better, **options}

    def preserve(self, view_id, after=None, **options):
        return {"id": view_id, "role": "preserve", "before": self.white,
                "after": after or self.white, **options}

    def write_manifest(self, views, **options):
        self.manifest_path.write_text(json.dumps({"schema_version": 1, "views": views, **options}),
                                      encoding="utf-8")

    def run_manifest(self, views, **options):
        self.write_manifest(views, **options)
        return run_suite(self.manifest_path, self.out)

    def test_improved_desktop_and_neutral_mobile(self):
        report = self.run_manifest([self.improve("desktop"), self.improve("mobile", after=self.original)],
                                   defaults={"top": 2, "mode": "pixel"})
        self.assertTrue(report["accepted"])
        self.assertEqual(report["status"], "improved")
        desktop, mobile = report["views"]
        self.assertEqual(desktop["status"], "improved")
        self.assertTrue(desktop["accepted"])
        self.assertEqual(mobile["status"], "unchanged")
        self.assertTrue(mobile["accepted"])
        self.assertEqual(mobile["waived_checks"], ["global_improvement"])
        self.assertEqual(desktop["limits"]["min_improvement"], 0.00001)
        self.assertEqual(report, json.loads((self.out / "suite.json").read_text()))
        self.assertTrue(desktop["evidence"]["gains"])
        for view in report["views"]:
            for path in view["artifacts"].values():
                self.assertFalse(Path(path).is_absolute())
                self.assertTrue((self.out / path).is_file())
            for region in view["evidence"]["gains"] + view["evidence"]["worsenings"]:
                self.assertTrue((self.out / region["path"]).is_file())
        gate = json.loads((self.out / desktop["artifacts"]["report"]).read_text())
        self.assertTrue(gate["accepted"])
        self.assertEqual(len(gate["gains"]), 2)

    def test_preservation_local_ceiling_rejects_even_when_desktop_improves(self):
        report = self.run_manifest([self.improve("desktop"),
                                    self.preserve("mobile", after=self.defect, max_score=1)])
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "rejected")
        desktop, mobile = report["views"]
        self.assertTrue(desktop["accepted"])
        self.assertFalse(mobile["accepted"])
        self.assertEqual(mobile["status"], "rejected")
        self.assertTrue(mobile["checks"]["global_score"])
        self.assertFalse(mobile["checks"]["worst_patch"])
        self.assertTrue(mobile["evidence"]["worsenings"])
        self.assertTrue((self.out / mobile["evidence"]["worsenings"][0]["path"]).is_file())

    def test_all_unchanged_views_stall(self):
        report = self.run_manifest([self.improve("desktop", after=self.original),
                                    self.improve("mobile", after=self.original)])
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "stalled")
        self.assertTrue(all(view["status"] == "unchanged" for view in report["views"]))

    def test_unchanged_view_with_missed_target_blocks_suite(self):
        report = self.run_manifest([self.improve("desktop"),
                                    self.improve("mobile", after=self.original, target_score=0)])
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "rejected")
        self.assertFalse(report["views"][1]["checks"]["target_score"])

    def test_preserve_only_suite_passes_without_improvement(self):
        report = self.run_manifest([self.preserve("desktop"), self.preserve("mobile")],
                                   defaults={"min_improvement": 1})
        self.assertTrue(report["accepted"])
        self.assertEqual(report["status"], "preserved")
        for view in report["views"]:
            self.assertEqual(view["status"], "preserved")
            self.assertEqual(view["score_after"], 0)
            self.assertEqual(view["limits"], {"max_score": 0.0001, "max_patch_score": 0.02,
                                              "max_local_worsening": 0.02})

    def test_tiny_preserved_view_artifact_requires_review(self):
        tiny = self.image("tiny", [((152, 152, 153, 153), "black")])
        report = self.run_manifest([self.preserve("mobile", after=tiny)])
        self.assertEqual(report["status"], "needs_review")
        self.assertFalse(report["accepted"])
        view = report["views"][0]
        self.assertTrue(view["checks"]["global_score"])
        self.assertTrue(view["checks"]["worst_patch"])
        self.assertFalse(view["checks"]["micro_worsening_limit"])
        self.assertEqual(view["evidence"]["worsenings"][0]["source"], "micro_worst_worsening")
        self.assertTrue((self.out / view["evidence"]["worsenings"][0]["path"]).is_file())
        legacy = self.run_manifest([self.preserve("mobile", after=tiny, max_local_worsening=None)])
        self.assertTrue(legacy["accepted"])
        self.assertEqual(legacy["status"], "preserved")

    def test_finished_suite_and_needs_review_status(self):
        report = self.run_manifest([self.improve("desktop", after=self.white),
                                    self.improve("mobile", before=self.white, after=self.white)])
        self.assertTrue(report["accepted"])
        self.assertEqual(report["status"], "finished")
        gray = self.image("gray", color="gray")
        report = self.run_manifest([self.improve("desktop", before=gray, after=self.defect),
                                    self.improve("mobile")])
        self.assertFalse(report["accepted"])
        self.assertEqual(report["status"], "needs_review")
        self.assertEqual(report["views"][0]["status"], "needs_review")

    def test_safe_reuse_keeps_previous_artifacts_and_latest_report_on_failure(self):
        first = self.run_manifest([self.improve("desktop")])
        previous_artifact = self.out / first["views"][0]["artifacts"]["report"]
        previous_contents = previous_artifact.read_bytes()
        second = self.run_manifest([self.improve("desktop", after=self.white)])
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertEqual(previous_artifact.read_bytes(), previous_contents)
        self.assertEqual(json.loads((self.out / "suite.json").read_text()), second)
        bad_size = self.image("bad-size", size=(32, 32))
        self.write_manifest([self.improve("desktop"), self.improve("mobile", after=bad_size)])
        with self.assertRaises(ValueError):
            run_suite(self.manifest_path, self.out)
        self.assertEqual(json.loads((self.out / "suite.json").read_text()), second)
        self.assertEqual({path.name for path in (self.out / "runs").iterdir()},
                         {first["run_id"], second["run_id"]})

    def test_rejects_unsafe_ids_and_invalid_manifest_before_output(self):
        invalid = [
            ([self.improve("../escape")], {}),
            ([self.improve("desktop"), self.preserve("DESKTOP")], {}),
            ([self.improve("desktop", unknown=1)], {}),
            ([self.improve("desktop", top=True)], {}),
            ([self.improve("desktop", tolerance=255)], {}),
            ([self.improve("desktop", mode="invalid")], {}),
            ([self.improve("desktop", max_local_worsening=-0.1)], {}),
            ([self.improve("desktop", ignore=[[0, 0, 1, -1]])], {}),
            ([self.improve("desktop", before="no-such-file")], {}),
            ([self.improve("desktop"), {"id": "mobile", "before": self.white, "after": self.white}], {}),
            ([self.preserve("desktop", reference=self.white)], {}),
            ([self.preserve("desktop", max_score=None)], {}),
            ([self.improve("desktop", max_patch_score=0.1)], {}),
            ([self.improve("desktop")], {"defaults": {"top": 0}}),
            ([self.improve("desktop")], {"defaults": {"unknown": 1}}),
            ([self.improve("desktop")], {"schema_version": True}),
            ([self.improve("desktop")], {"schema_version": 2}),
            ([], {}),
        ]
        for views, options in invalid:
            with self.subTest(views=views, options=options):
                self.write_manifest(views, **options)
                with self.assertRaises(ValueError):
                    run_suite(self.manifest_path, self.out)
                self.assertFalse(self.out.exists())
        self.manifest_path.write_text('{"schema_version": 1, "views": [], "views": []}')
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            run_suite(self.manifest_path, self.out)

    def test_animated_and_masked_relative_input_paths(self):
        mask = Image.new("L", (256, 256), 255)
        ImageDraw.Draw(mask).rectangle((150, 150, 158, 158), fill=0)
        mask.save(self.inputs / "mask.png")
        self.write_manifest([self.preserve("mobile", after=self.defect, mask="mask.png")])
        report = run_suite(self.manifest_path, self.out, animate=True)
        self.assertTrue(report["accepted"])
        after = self.out / report["views"][0]["artifacts"]["after"]
        self.assertTrue((after.parent / "blink.gif").is_file())

    def test_suite_cli_exit_codes_and_json(self):
        command = [sys.executable, "-m", "mass_blink", "suite", str(self.manifest_path),
                   "--out", str(self.out), "--json"]
        self.write_manifest([self.improve("desktop", after=self.white)])
        accepted = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout)["status"], "finished")
        self.assertEqual(json.loads(accepted.stdout), json.loads((self.out / "suite.json").read_text()))
        self.write_manifest([self.preserve("desktop", after=self.defect)])
        rejected = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(rejected.returncode, 1, rejected.stderr)
        self.assertEqual(json.loads(rejected.stdout)["status"], "rejected")
        self.write_manifest([])
        invalid = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertEqual(json.loads(invalid.stdout)["status"], "error")


if __name__ == "__main__":
    unittest.main()
