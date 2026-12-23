"""Explicit similarity alignment from corresponding image landmarks."""

import json
import math
import tempfile
from pathlib import Path
from typing import Optional
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .artifacts import write_json
from .engine import load_image
from .registration import _fingerprint, _mask, _seal


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r} in landmark file.")
        result[key] = value
    return result


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)


def _coordinates(value, label):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{label} must contain two coordinates.")
    try:
        if any(type(number) not in (int, float) or not math.isfinite(number) for number in value):
            raise ValueError(f"{label} must contain finite numeric coordinates.")
    except OverflowError as error:
        raise ValueError(f"{label} must contain finite numeric coordinates.") from error
    return float(value[0]), float(value[1])


def _landmark(value, mask, label):
    x, y = _coordinates(value, label)
    height, width = mask.shape
    if not (0 <= x <= width - 1 and 0 <= y <= height - 1):
        raise ValueError(f"{label} is outside the decoded image.")
    if not mask[math.floor(y + 0.5), math.floor(x + 0.5)]:
        raise ValueError(f"{label} is excluded by its mask.")
    return x, y


def _read_points(path, rm, cm):
    data = _read_json(path)
    if (not isinstance(data, dict) or set(data) != {"schema_version", "points"}
            or type(data["schema_version"]) is not int or data["schema_version"] != 1
            or not isinstance(data["points"], list) or len(data["points"]) < 3):
        raise ValueError("Landmark file must have schema_version 1 and at least three points.")
    source, target = [], []
    for index, pair in enumerate(data["points"], 1):
        if not isinstance(pair, dict) or set(pair) != {"candidate", "reference"}:
            raise ValueError(f"Landmark {index} must have candidate and reference coordinates.")
        source.append(_landmark(pair["candidate"], cm, f"Landmark {index} candidate"))
        target.append(_landmark(pair["reference"], rm, f"Landmark {index} reference"))
    if len(set(source)) != len(source) or len(set(target)) != len(target):
        raise ValueError("Candidate and reference landmarks must each be unique.")
    return np.asarray(source), np.asarray(target)


def _geometry(points, size):
    centered = points - points.mean(axis=0)
    singular = np.linalg.svd(centered, compute_uv=False)
    ratio = float(singular[1] / singular[0]) if singular[0] > 0 else 0.0
    radius = float(np.sqrt(np.mean(np.sum(centered ** 2, axis=1))))
    return {"svd_ratio": ratio, "rms_radius": radius, "minimum_rms_radius": 0.10 * min(size)}


def _complex_points(points):
    return points[:, 0] + 1j * points[:, 1]


def _fit(source, target):
    z, w = _complex_points(source), _complex_points(target)
    centered = z - z.mean()
    denominator = float(np.vdot(centered, centered).real)
    if denominator <= 0:
        return None, None, None
    a = complex(np.vdot(centered, w - w.mean()) / denominator)
    b = complex(w.mean() - a * z.mean())
    if not all(map(math.isfinite, (a.real, a.imag, b.real, b.imag))):
        return None, None, None
    prediction = a * z + b
    return a, b, prediction


def _fit_report(a, b):
    return {"a": [a.real, a.imag], "b": [b.real, b.imag],
            "matrix": [[a.real, -a.imag, b.real], [a.imag, a.real, b.imag]],
            "scale": abs(a), "angle_degrees": math.degrees(math.atan2(a.imag, a.real))}


def _inverse(a, b):
    g = 1 / a
    t = (0.5 + 0.5j) - g * (b + 0.5 + 0.5j)
    coefficients = (g.real, -g.imag, t.real, g.imag, g.real, t.imag)
    if not all(map(math.isfinite, coefficients)):
        raise ValueError("Landmark fit does not have a finite inverse transform.")
    return g, coefficients


def _warp(candidate, rm, cm, a, b):
    g, coefficients = _inverse(a, b)
    height, width = rm.shape
    aligned = candidate.transform((width, height), Image.Transform.AFFINE, coefficients,
                                  resample=Image.Resampling.BILINEAR, fillcolor="white")
    eroded = np.asarray(Image.fromarray(cm.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(3))) > 0
    eroded[[0, -1], :] = False
    eroded[:, [0, -1]] = False
    overlap = np.zeros_like(rm)
    x = np.arange(width, dtype=np.float64)[None, :]
    for y0 in range(0, height, 128):
        y1 = min(height, y0 + 128)
        y = np.arange(y0, y1, dtype=np.float64)[:, None]
        with np.errstate(over="ignore", invalid="ignore"):
            z = g * (x + 1j * y - b)
        # Integer coordinates denote pixel centers. Conservative 3x3
        # support is tested at the nearest source center before sampling.
        xx, yy = np.floor(z.real + 0.5), np.floor(z.imag + 0.5)
        valid = ((xx >= 0) & (xx < cm.shape[1]) & (yy >= 0) & (yy < cm.shape[0]) & rm[y0:y1])
        overlap[y0:y1][valid] = eroded[yy[valid].astype(int), xx[valid].astype(int)]
    return aligned, overlap


def _preview(reference, candidate, aligned, path):
    panels = [("Target", reference.copy()), ("Original", candidate.copy())]
    if aligned is not None:
        panels.append(("Proposed", aligned.copy()))
    for _, panel in panels:
        panel.thumbnail((480, 480))
    width = max(panel.width for _, panel in panels)
    height = max(panel.height for _, panel in panels)
    preview = Image.new("RGB", (len(panels) * (width + 8) - 8, height + 24), "#30343a")
    draw = ImageDraw.Draw(preview)
    for index, (label, panel) in enumerate(panels):
        x = index * (width + 8)
        draw.text((x + 4, 4), label, fill="white")
        preview.paste(panel, (x + (width - panel.width) // 2, 24 + (height - panel.height) // 2))
    preview.save(path)


def _publish(out, report, reference, candidate, aligned, overlap):
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    prefix = Path("runs") / uuid4().hex
    names = {"preview": "preview.png", "report": "registration.json"}
    if aligned is not None:
        image_key = "aligned" if report["accepted"] else "proposed"
        mask_key = "overlap" if report["accepted"] else "proposed_overlap"
        names[image_key] = f"{image_key}.png"
        names[mask_key] = mask_key.replace("_", "-") + ".png"
    report["artifacts"] = {key: (prefix / name).as_posix() for key, name in names.items()}
    report["fingerprint"]["report_sha256"] = _seal(report)
    with tempfile.TemporaryDirectory(dir=runs, prefix=".landmarks-") as temporary:
        stage = Path(temporary)
        if aligned is not None:
            aligned.save(stage / names[image_key])
            Image.fromarray(overlap.astype(np.uint8) * 255).save(stage / names[mask_key])
        _preview(reference, candidate, aligned, stage / "preview.png")
        write_json(stage / "registration.json", report)
        stage.rename(out / prefix)
    with tempfile.NamedTemporaryFile(dir=out, prefix=".registration-", suffix=".json", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        write_json(temporary, report)
        temporary.replace(out / "registration.json")
    finally:
        temporary.unlink(missing_ok=True)
    return report


def _replay(path, reference, candidate, rm, cm):
    report = _read_json(path)
    try:
        if (type(report["schema_version"]) is not int or report["schema_version"] != 1
                or report["method"] != "landmark_similarity" or report["accepted"] is not True
                or report["status"] not in ("registered", "applied")
                or report["size"] != list(reference.size) or report["candidate_size"] != list(candidate.size)
                or report["fingerprint"]["report_sha256"] != _seal(report)):
            raise ValueError("Transform is not an intact accepted landmark registration of these sizes.")
        a = complex(*_coordinates(report["fit"]["a"], "Transform a"))
        b = complex(*_coordinates(report["fit"]["b"], "Transform b"))
        fit = report["fit"]
        expected = _fit_report(a, b)
        scale, angle = _coordinates([fit["scale"], fit["angle_degrees"]], "Transform scale and angle")
        if (not 0.25 <= abs(a) <= 4 or set(fit) != set(expected)
                or fit["matrix"] != expected["matrix"]
                or any(type(value) not in (int, float) for row in fit["matrix"] for value in row)
                or not math.isclose(scale, expected["scale"], rel_tol=1e-12, abs_tol=1e-12)
                or not math.isclose(angle, expected["angle_degrees"], rel_tol=1e-12, abs_tol=1e-12)):
            raise ValueError("Stored landmark fit has invalid parameters.")
        aligned, overlap = _warp(candidate, rm, cm, a, b)
        count = int(overlap.sum())
        if (count < max(64, 0.10 * int(rm.sum())) or count != report["overlap_pixels"]
                or any(report["fingerprint"][key] != value for key, value in
                       _fingerprint(reference, rm, cm, overlap).items())):
            raise ValueError("Transform reference, masks, or overlap do not match this registration.")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Malformed landmark transform.") from error
    report["status"] = "applied"
    report["confidence_source"] = "inherited"
    report["source_report_sha256"] = report["fingerprint"]["report_sha256"]
    report["reasons"] = ["Applied the accepted landmark similarity without refitting."]
    return report, aligned, overlap


def register_landmarks(reference: Path, candidate: Path, out: Path, *, points: Optional[Path] = None,
                       apply_transform: Optional[Path] = None, reference_mask: Optional[Path] = None,
                       candidate_mask: Optional[Path] = None) -> dict:
    """Fit or replay an oriented similarity using explicit corresponding pixel centers."""
    if (points is None) == (apply_transform is None):
        raise ValueError("Specify exactly one of points and apply_transform.")
    ref, cand = load_image(reference), load_image(candidate)
    rm, cm = _mask(reference_mask, ref.size), _mask(candidate_mask, cand.size)
    if apply_transform is not None:
        report, aligned, overlap = _replay(apply_transform, ref, cand, rm, cm)
        return _publish(out, report, ref, cand, aligned, overlap)

    source, target = _read_points(points, rm, cm)
    source_geometry, target_geometry = _geometry(source, cand.size), _geometry(target, ref.size)
    cross = (source - source.mean(axis=0)).T @ (target - target.mean(axis=0))
    orientation = float(np.linalg.det(cross))
    a, b, prediction = _fit(source, target)
    threshold = max(1.5, 0.003 * math.hypot(*ref.size))
    minimum_coverage = max(64, 0.10 * int(rm.sum()))
    reasons = []
    for label, geometry in (("Candidate", source_geometry), ("Reference", target_geometry)):
        if geometry["svd_ratio"] < 0.10 or geometry["rms_radius"] < geometry["minimum_rms_radius"]:
            reasons.append(f"{label} landmarks are too collinear or too tightly clustered.")
    if orientation <= 0:
        reasons.append("Landmark correspondence is reflected or has indeterminate orientation.")
    fit, residual_rms, residual_max = None, None, None
    aligned, overlap = None, np.zeros_like(rm)
    point_report = [{"candidate": first.tolist(), "reference": second.tolist()}
                    for first, second in zip(source, target)]
    if a is None:
        reasons.append("The landmarks do not define an invertible oriented similarity.")
    else:
        fit = _fit_report(a, b)
        if not 0.25 <= fit["scale"] <= 4:
            reasons.append("The fitted uniform scale is outside [0.25, 4].")
        residual = prediction - _complex_points(target)
        distances = np.abs(residual)
        residual_rms = float(np.sqrt(np.mean(distances ** 2)))
        residual_max = float(distances.max())
        if residual_rms > threshold or residual_max > 2 * threshold:
            reasons.append("Landmark reprojection error exceeds the allowed limits.")
        for item, projected, error, distance in zip(point_report, prediction, residual, distances):
            item.update({"predicted_reference": [float(projected.real), float(projected.imag)],
                         "residual": [float(error.real), float(error.imag)], "residual_pixels": float(distance)})
        if abs(a) == 0:
            reasons.append("The landmark fit has no invertible oriented similarity.")
        elif 0.25 <= fit["scale"] <= 4:
            try:
                aligned, overlap = _warp(cand, rm, cm, a, b)
            except (OverflowError, ValueError):
                reasons.append("The landmark fit cannot be safely resampled.")
    count = int(overlap.sum())
    if count < minimum_coverage:
        reasons.append("Conservative shared valid coverage is insufficient.")
    accepted = not reasons
    if accepted:
        reasons.append("The supplied landmarks define a well-supported oriented similarity.")
    report = {
        "schema_version": 1, "method": "landmark_similarity", "accepted": accepted,
        "status": "registered" if accepted else "uncertain", "confidence_source": "supplied_landmarks",
        "size": list(ref.size), "candidate_size": list(cand.size), "fit": fit, "points": point_report,
        "overlap_pixels": count, "overlap_fraction": count / int(rm.sum()), "reasons": reasons,
        "confidence": {"reference_geometry": target_geometry, "candidate_geometry": source_geometry,
                       "min_svd_ratio": 0.10, "orientation_determinant": orientation,
                       "residual_rms": residual_rms, "residual_max": residual_max,
                       "max_residual_rms": threshold, "max_residual_max": 2 * threshold,
                       "minimum_overlap_pixels": math.ceil(minimum_coverage)},
        "fingerprint": _fingerprint(ref, rm, cm, overlap),
    }
    return _publish(out, report, ref, cand, aligned, overlap)
