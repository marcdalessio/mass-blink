"""Image comparison CLI for humans, automation and coding agents."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, compare, evaluate_gate, write_inspection
from .artifacts import write_compare_artifacts as _write_artifacts, write_json as _write_json
from .evidence import write_gate_evidence
from .landmarks import register_landmarks
from .modes import MODES
from .registration import register
from .suite import run_suite


class _UsageError(ValueError):
    def __init__(self, parser, message):
        super().__init__(message)
        self.parser = parser


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(self, message)


def _report_error(error, json_requested):
    if json_requested:
        print(json.dumps({"schema_version": 1, "status": "error", "error": str(error)}))
    else:
        if isinstance(error, _UsageError):
            error.parser.print_usage(sys.stderr)
        print(f"mass-blink: {error}", file=sys.stderr)
    return 2


def _rectangle(value):
    try:
        box = tuple(int(part) for part in value.split(","))
        if len(box) != 4:
            raise ValueError
        return box
    except ValueError:
        raise argparse.ArgumentTypeError("Use x,y,width,height in pixels.") from None


def _fraction(value):
    try:
        number = float(value)
        if not 0 <= number <= 1:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError("Use a number between 0 and 1.") from None


def _common(parser):
    parser.add_argument("--out", type=Path, required=True, help="directory for report and images")
    parser.add_argument("--mode", choices=(*MODES, "colour"), default="pixel",
                        help="comparison signal (default: pixel)")
    parser.add_argument("--tolerance", type=float, default=5,
                        help="residual cutoff on a 0–254 scale (RGB channel levels in pixel mode)")
    parser.add_argument("--ignore", type=_rectangle, action="append", default=[],
                        metavar="X,Y,W,H", help="ignore a rectangle; repeat as needed")
    parser.add_argument("--mask", type=Path,
                        help="same-size grayscale mask: white includes, black excludes")
    parser.add_argument("--top", type=int, default=12, help="maximum highlighted regions")
    parser.add_argument("--blink", action="store_true", help="also export an animated comparison")
    parser.add_argument("--json", action="store_true", help="print the JSON result to stdout")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    json_requested = "--json" in argv
    parser = _ArgumentParser(prog="mass-blink", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("compare", help="compare two screenshots")
    check.add_argument("reference", type=Path)
    check.add_argument("candidate", type=Path)
    check.add_argument("--max-score", type=_fraction, help="maximum allowed global score")
    check.add_argument("--max-patch-score", type=_fraction, help="maximum allowed patch score")
    _common(check)
    inspect = commands.add_parser("inspect", help="write adaptive paired views of changed pixels")
    inspect.add_argument("reference", type=Path)
    inspect.add_argument("candidate", type=Path)
    inspect.add_argument("--out", type=Path, required=True, help="directory for inspection artifacts")
    inspect.add_argument("--budget", type=int, default=6, help="maximum detail crops, from 0 to 12")
    inspect.add_argument("--measurements", action="store_true", help="write changed-pixel RGB measurements")
    inspect.add_argument("--tolerance", type=float, default=5, help="RGB channel cutoff from 0 to 254")
    inspect.add_argument("--ignore", type=_rectangle, action="append", default=[],
                         metavar="X,Y,W,H", help="ignore a rectangle; repeat as needed")
    inspect.add_argument("--mask", type=Path, help="same-size inclusion mask")
    inspect.add_argument("--json", action="store_true", help="print the JSON result to stdout")
    gate = commands.add_parser("gate", help="test an edit against the previous render")
    gate.add_argument("reference", type=Path)
    gate.add_argument("before", type=Path)
    gate.add_argument("after", type=Path)
    gate.add_argument("--min-improvement", type=_fraction, default=0.00001)
    gate.add_argument("--max-local-regression", type=_fraction, default=0.02)
    worsening = gate.add_mutually_exclusive_group()
    worsening.add_argument("--max-local-worsening", type=_fraction, default=0.02,
                           help="limit dense and pixel micro worsening (default: 0.02)")
    worsening.add_argument("--legacy-gate", action="store_true",
                           help="disable the additional local worsening checks")
    gate.add_argument("--target-score", type=_fraction)
    _common(gate)
    suite = commands.add_parser("suite", help="check multiple improving or preserved views")
    suite.add_argument("manifest", type=Path, help="JSON suite manifest")
    suite.add_argument("--out", type=Path, required=True, help="directory for suite report and artifacts")
    suite.add_argument("--blink", action="store_true", help="also export animated comparisons")
    suite.add_argument("--json", action="store_true", help="print the JSON result to stdout")
    registration = commands.add_parser("register", help="estimate or reuse an integer alignment")
    registration.add_argument("reference", type=Path)
    registration.add_argument("candidate", type=Path)
    registration.add_argument("--out", type=Path, required=True, help="directory for registration report and images")
    transform = registration.add_mutually_exclusive_group()
    transform.add_argument("--max-shift", type=int, help="maximum displacement per axis in pixels")
    transform.add_argument("--apply-transform", type=Path, help="reuse an accepted registration.json without re-estimating")
    registration.add_argument("--reference-mask", type=Path, help="optional inclusion mask in reference coordinates")
    registration.add_argument("--candidate-mask", type=Path, help="optional inclusion mask in candidate coordinates")
    registration.add_argument("--json", action="store_true", help="print the JSON result to stdout")
    landmarks = commands.add_parser("landmarks", help="align imagery using supplied matching landmarks")
    landmarks.add_argument("reference", type=Path)
    landmarks.add_argument("candidate", type=Path)
    landmarks.add_argument("--out", type=Path, required=True, help="directory for registration report and images")
    source = landmarks.add_mutually_exclusive_group(required=True)
    source.add_argument("--points", type=Path, help="JSON with candidate/reference landmark correspondences")
    source.add_argument("--apply-transform", type=Path, help="reuse an accepted landmark registration.json")
    landmarks.add_argument("--reference-mask", type=Path, help="optional inclusion mask in reference coordinates")
    landmarks.add_argument("--candidate-mask", type=Path, help="optional inclusion mask in candidate coordinates")
    landmarks.add_argument("--json", action="store_true", help="print the JSON result to stdout")
    try:
        args = parser.parse_args(argv)
    except _UsageError as error:
        return _report_error(error, json_requested)
    try:
        if args.command == "inspect":
            result = compare(args.reference, args.candidate, tolerance=args.tolerance,
                             ignore=args.ignore, mask=args.mask)
            report = write_inspection(result, args.out, budget=args.budget, measurements=args.measurements)
            if args.json:
                print(json.dumps(report, indent=2, allow_nan=False))
            else:
                coverage = report["coverage"]
                print(f"{coverage['covered_changed_pixels']}/{coverage['changed_pixels']} changed pixels covered; "
                      f"{args.out / 'inspection.json'}")
            return 0
        if args.command == "landmarks":
            report = register_landmarks(args.reference, args.candidate, args.out,
                                        points=args.points, apply_transform=args.apply_transform,
                                        reference_mask=args.reference_mask, candidate_mask=args.candidate_mask)
            if args.json:
                print(json.dumps(report, indent=2, allow_nan=False))
            else:
                fit = report.get("fit") or {}
                description = f"scale={fit['scale']:.5f}; angle={fit['angle_degrees']:.3f}°; " if fit else ""
                print(f"{report['status']}: {description}{args.out / 'registration.json'}")
                for reason in report["reasons"]:
                    print(f"  {reason}")
            return 0 if report["accepted"] else 1
        if args.command == "register":
            report = register(args.reference, args.candidate, args.out,
                              max_shift=args.max_shift, reference_mask=args.reference_mask,
                              candidate_mask=args.candidate_mask, apply_transform=args.apply_transform)
            if args.json:
                print(json.dumps(report, indent=2, allow_nan=False))
            else:
                offset = report["offset"]
                print(f"{report['status']}: dx={offset['dx']} dy={offset['dy']}; {args.out / 'registration.json'}")
                for reason in report["reasons"]:
                    print(f"  {reason}")
            return 0 if report["accepted"] else 1
        if args.command == "suite":
            report = run_suite(args.manifest, args.out, animate=args.blink)
            if args.json:
                print(json.dumps(report, indent=2, allow_nan=False))
            else:
                verdict = "ACCEPT" if report["accepted"] else "REVIEW" if report["status"] == "needs_review" else "REJECT"
                print(f"{verdict}: {report['status']}; {len(report['views'])} views; {args.out / 'suite.json'}")
                for view in report["views"]:
                    print(f"  {view['id']}: {view['status']}; {view['score_before']:.6f} -> {view['score_after']:.6f}")
            return 0 if report["accepted"] else 1
        options = dict(tolerance=args.tolerance, ignore=args.ignore, top=args.top,
                       mode=args.mode, mask=args.mask)
        if args.command == "compare":
            result = compare(args.reference, args.candidate, **options)
            report = _write_artifacts(result, args.out, args.blink)
            checks = {}
            if args.max_score is not None:
                checks["global_score"] = result.metrics["score"] <= args.max_score
            if args.max_patch_score is not None:
                checks["worst_patch"] = result.metrics["worst_patch"] <= args.max_patch_score
            report["checks"] = checks
            report["passed"] = all(checks.values())
            _write_json(args.out / "report.json", report)
            passed = report["passed"]
        else:
            before = compare(args.reference, args.before, **options)
            after = compare(args.reference, args.after, **options)
            report = evaluate_gate(before, after, min_improvement=args.min_improvement,
                                   max_local_regression=args.max_local_regression,
                                   max_local_worsening=None if args.legacy_gate else args.max_local_worsening,
                                   target_score=args.target_score)
            _write_artifacts(before, args.out / "before", args.blink)
            _write_artifacts(after, args.out / "after", args.blink)
            report["artifacts"] = {"before": "before/report.json", "after": "after/report.json"}
            report["evidence"] = write_gate_evidence(before, after, report, args.out)
            _write_json(args.out / "gate.json", report)
            passed = report["accepted"]
        if args.json:
            print(json.dumps(report, indent=2, allow_nan=False))
        elif args.command == "compare":
            print(f"Score {result.metrics['score']:.6f}; "
                  f"{len(result.regions)} highlighted regions; {args.out / 'report.json'}")
        else:
            verdict = "ACCEPT" if passed else "REVIEW" if report["status"] == "needs_review" else "REJECT"
            print(f"{verdict}: score {report['score_before']:.6f} -> "
                  f"{report['score_after']:.6f}; status={report['status']}; "
                  f"{', '.join(report['reasons'])}; {args.out / 'gate.json'}")
        return 0 if passed else 1
    except (OSError, ValueError) as error:
        return _report_error(error, json_requested)
