"""Image comparison CLI for humans, automation and coding agents."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import __version__, compare, evaluate_gate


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


def _write_json(path, report):
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _write_artifacts(result, directory, animate):
    directory.mkdir(parents=True, exist_ok=True)
    size = result.reference.size
    heat = np.clip(result.heat * 3, 0, 1)[..., None]
    base = np.asarray(result.candidate, dtype=np.float32)
    red = np.array([255, 54, 35], dtype=np.float32)
    overlay = base * (1 - 0.75 * heat) + red * (0.75 * heat)
    overlay[~result.valid] *= 0.4
    heatmap = Image.fromarray(overlay.astype(np.uint8))
    heatmap.save(directory / "heatmap.png")
    marked = result.candidate.copy()
    draw = ImageDraw.Draw(marked)
    line = max(1, min(size) // 300)
    for index, region in reversed(list(enumerate(result.regions, 1))):
        x, y, w, h = region["box"]
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline="#ff492c", width=line)
        label = f"{index}  {region['score']:.3f}"
        bounds = draw.textbbox((x + 2, y + 2), label)
        draw.rectangle((bounds[0] - 2, bounds[1] - 2, bounds[2] + 2, bounds[3] + 2),
                       fill="#991b0d")
        draw.text((x + 2, y + 2), label, fill="white")
    marked.save(directory / "regions.png")
    files = {"heatmap": "heatmap.png", "regions": "regions.png"}
    if animate:
        result.reference.save(directory / "blink.gif", save_all=True,
                              append_images=[result.candidate], duration=600,
                              loop=0, optimize=False)
        files["blink"] = "blink.gif"
    report = result.report()
    report["artifacts"] = files
    _write_json(directory / "report.json", report)
    return report


def _common(parser):
    parser.add_argument("--out", type=Path, required=True, help="directory for report and images")
    parser.add_argument("--tolerance", type=float, default=5,
                        help="ignore RGB channel differences up to this value (0–254)")
    parser.add_argument("--ignore", type=_rectangle, action="append", default=[],
                        metavar="X,Y,W,H", help="ignore a rectangle; repeat as needed")
    parser.add_argument("--top", type=int, default=12, help="maximum highlighted regions")
    parser.add_argument("--blink", action="store_true", help="also export an animated comparison")
    parser.add_argument("--json", action="store_true", help="print the JSON result to stdout")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mass-blink", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("compare", help="compare two screenshots")
    check.add_argument("reference", type=Path)
    check.add_argument("candidate", type=Path)
    check.add_argument("--max-score", type=_fraction, help="maximum allowed global score")
    check.add_argument("--max-patch-score", type=_fraction, help="maximum allowed patch score")
    _common(check)
    gate = commands.add_parser("gate", help="test an edit against the previous render")
    gate.add_argument("reference", type=Path)
    gate.add_argument("before", type=Path)
    gate.add_argument("after", type=Path)
    gate.add_argument("--min-improvement", type=_fraction, default=0.0001)
    gate.add_argument("--max-local-regression", type=_fraction, default=0.02)
    gate.add_argument("--target-score", type=_fraction)
    _common(gate)
    args = parser.parse_args(argv)
    options = dict(tolerance=args.tolerance, ignore=args.ignore, top=args.top)
    try:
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
                                   target_score=args.target_score)
            _write_artifacts(before, args.out / "before", args.blink)
            _write_artifacts(after, args.out / "after", args.blink)
            report["artifacts"] = {"before": "before/report.json", "after": "after/report.json"}
            _write_json(args.out / "gate.json", report)
            passed = report["accepted"]
        if args.json:
            print(json.dumps(report, indent=2, allow_nan=False))
        elif args.command == "compare":
            print(f"Score {result.metrics['score']:.6f}; "
                  f"{len(result.regions)} highlighted regions; {args.out / 'report.json'}")
        else:
            verdict = "ACCEPT" if passed else "REJECT"
            print(f"{verdict}: score {report['score_before']:.6f} -> "
                  f"{report['score_after']:.6f}; {args.out / 'gate.json'}")
        return 0 if passed else 1
    except (OSError, ValueError) as error:
        print(f"mass-blink: {error}", file=sys.stderr)
        return 2
