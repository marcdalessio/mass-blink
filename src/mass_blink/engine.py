"""Deterministic, mask-aware comparison of aligned visual output."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
from PIL import Image, ImageOps

from .modes import MODES, feature_residuals

Box = tuple[int, int, int, int]
SCALES = (2, 4, 8, 16)


@dataclass
class Comparison:
    reference: Image.Image
    candidate: Image.Image
    heat: np.ndarray
    valid: np.ndarray
    metrics: dict
    patches: list[dict]
    regions: list[dict]
    settings: dict

    def report(self) -> dict:
        return {
            "schema_version": 1,
            "size": list(self.reference.size),
            "settings": self.settings,
            "metrics": self.metrics,
            "patches_evaluated": len(self.patches),
            "regions": self.regions,
        }


def load_image(path: Path) -> Image.Image:
    with Image.open(path) as source:
        rgba = ImageOps.exif_transpose(source).convert("RGBA")
    background = Image.new("RGBA", rgba.size, "white")
    return Image.alpha_composite(background, rgba).convert("RGB")


def _comparison_mask(size: tuple[int, int], ignore: Sequence[Box],
                     mask: Optional[Path]) -> np.ndarray:
    width, height = size
    valid = np.ones((height, width), dtype=bool)
    if mask is not None:
        with Image.open(mask) as source:
            mask_image = ImageOps.exif_transpose(source).convert("L")
        if mask_image.size != size:
            raise ValueError(f"Mask size {mask_image.size} differs from image size {size}.")
        valid &= np.asarray(mask_image) >= 128
    for x, y, w, h in ignore:
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
            raise ValueError(f"Ignore rectangle {(x, y, w, h)} lies outside {size}.")
        valid[y:y + h, x:x + w] = False
    if not valid.any():
        raise ValueError("The mask and ignore rectangles exclude the entire image.")
    return valid


def _positions(length: int, window: int) -> list[int]:
    stride = max(1, window // 2)
    positions = list(range(0, length - window + 1, stride))
    if positions[-1] != length - window:
        positions.append(length - window)
    return positions


def _integral(array: np.ndarray) -> np.ndarray:
    summed = np.cumsum(np.cumsum(array, axis=0, dtype=np.float64), axis=1)
    return np.pad(summed, ((1, 0), (1, 0)))


def _sum(integral: np.ndarray, box: Box) -> float:
    x, y, w, h = box
    return float(integral[y + h, x + w] - integral[y, x + w]
                 - integral[y + h, x] + integral[y, x])


def _edge_residual(ref: np.ndarray, cand: np.ndarray, valid: np.ndarray) -> np.ndarray:
    # Only use gradients whose endpoints are both visible. Ignore rectangles
    # should never introduce artificial contours into the comparison.
    residual = np.zeros(valid.shape, dtype=np.float32)
    dx = np.max(np.abs(np.diff(cand, axis=1) - np.diff(ref, axis=1)), axis=2) / 2
    dy = np.max(np.abs(np.diff(cand, axis=0) - np.diff(ref, axis=0)), axis=2) / 2
    dx *= valid[:, 1:] & valid[:, :-1]
    dy *= valid[1:, :] & valid[:-1, :]
    residual[:, 1:] = dx
    residual[:, :-1] = np.maximum(residual[:, :-1], dx)
    residual[1:, :] = np.maximum(residual[1:, :], dy)
    residual[:-1, :] = np.maximum(residual[:-1, :], dy)
    return residual


def _overlap(first: Box, second: Box) -> float:
    x1, y1, w1, h1 = first
    x2, y2, w2, h2 = second
    overlap = max(0, min(x1 + w1, x2 + w2) - max(x1, x2))
    overlap *= max(0, min(y1 + h1, y2 + h2) - max(y1, y2))
    return overlap / min(w1 * h1, w2 * h2)


def _classify(pixel: float, edge: float) -> str:
    if edge > 0.6 * pixel:
        return "edge_or_detail"
    if edge < 0.2 * pixel:
        return "color_or_fill"
    return "mixed"


def _region(patch: dict, reference: Image.Image, candidate: Image.Image,
            valid: np.ndarray) -> dict:
    x, y, w, h = patch["box"]
    crop = (x, y, x + w, y + h)
    mask = valid[y:y + h, x:x + w]
    ref = np.asarray(reference.crop(crop))[mask]
    cand = np.asarray(candidate.crop(crop))[mask]
    components = patch.get("mode_components")
    signal = (max(components, key=components.get) if components
              else _classify(patch["appearance"], patch["edge"]))
    return {
        **patch,
        "signal": signal,
        "reference_mean_rgb": np.round(ref.mean(axis=0), 1).tolist(),
        "candidate_mean_rgb": np.round(cand.mean(axis=0), 1).tolist(),
    }


def compare(reference: Path, candidate: Path, *, tolerance: float = 5,
            ignore: Sequence[Box] = (), top: int = 12,
            mode: str = "pixel", mask: Optional[Path] = None) -> Comparison:
    """Compare two same-size images. Coordinates are pixels, score is lower-is-better."""
    if mode == "colour":
        mode = "color"
    if mode not in MODES:
        raise ValueError(f"Unknown comparison mode {mode!r}. Choose from {', '.join(MODES)}.")
    if not np.isfinite(tolerance) or not 0 <= tolerance < 255:
        raise ValueError("Tolerance must be in [0, 255).")
    if top < 1:
        raise ValueError("At least one region must be requested.")
    ref_image = load_image(reference)
    cand_image = load_image(candidate)
    if ref_image.size != cand_image.size:
        raise ValueError(f"Image sizes differ: {ref_image.size} vs {cand_image.size}. "
                         "Capture both at the same viewport and device scale.")
    valid = _comparison_mask(ref_image.size, ignore, mask)
    # Compute the RGB and gradient differences in exact channel units before
    # normalization, so values at the tolerance boundary are excluded.
    ref = np.asarray(ref_image, dtype=np.float32)
    cand = np.asarray(cand_image, dtype=np.float32)
    raw = np.max(np.abs(ref - cand), axis=2).astype(np.float64)
    changed = raw > tolerance
    appearance = (np.maximum(raw - tolerance, 0) / (255 - tolerance)).astype(np.float32)
    edge = _edge_residual(ref, cand, valid).astype(np.float64)
    edge = (np.maximum(edge - tolerance, 0) / (255 - tolerance)).astype(np.float32)
    components = {}
    if mode == "pixel":
        heat = (0.65 * appearance + 0.25 * edge + 0.10 * changed) * valid
    else:
        heat, components = feature_residuals(ref / 255, cand / 255, valid, mode, tolerance)
    metrics = {
        "score": float(heat[valid].mean()),
        "appearance": float(appearance[valid].mean()),
        "edge": float(edge[valid].mean()),
        "changed_fraction": float(changed[valid].mean()),
        "included_fraction": float(valid.mean()),
    }
    if components:
        metrics["mode_components"] = {
            name: float(values[valid].mean()) for name, values in components.items()
        }
        metrics["mode_changed_fraction"] = float((heat[valid] > 0).mean())
    tables = [_integral(array * valid) for array in (heat, appearance, edge, changed, valid)]
    component_tables = {name: _integral(values) for name, values in components.items()}
    width, height = ref_image.size
    patches = []
    sizes_seen = set()
    for scale in SCALES:
        w = min(width, max(8, round(width / scale)))
        h = min(height, max(8, round(height / scale)))
        if (w, h) in sizes_seen:
            continue
        sizes_seen.add((w, h))
        for y in _positions(height, h):
            for x in _positions(width, w):
                box = (x, y, w, h)
                area = _sum(tables[4], box)
                if area < 1:
                    continue
                score, color, contour, fraction = (_sum(table, box) / area for table in tables[:4])
                patch = {
                    "box": list(box),
                    "scale": scale,
                    "score": score,
                    "appearance": color,
                    "edge": contour,
                    "changed_fraction": fraction,
                    "included_pixels": int(area),
                }
                if component_tables:
                    patch["mode_components"] = {
                        name: _sum(table, box) / area for name, table in component_tables.items()
                    }
                patches.append(patch)
    # Balance error density with affected area so a widespread mismatch can
    # compete with a concentrated one. Keep the patch bank intact for gates.
    regions = []
    for patch in sorted(patches, key=lambda p: p["score"] * np.sqrt(p["included_pixels"]),
                        reverse=True):
        if patch["score"] <= 1e-8:
            break
        if all(_overlap(tuple(patch["box"]), tuple(r["box"])) < 0.25 for r in regions):
            regions.append(_region(patch, ref_image, cand_image, valid))
        if len(regions) == top:
            break
    metrics["worst_patch"] = max((p["score"] for p in patches), default=metrics["score"])
    settings = {"mode": mode, "tolerance": tolerance, "ignore": [list(b) for b in ignore], "top": top}
    if mask is not None:
        settings["mask_sha256"] = hashlib.sha256(valid.tobytes()).hexdigest()
    return Comparison(ref_image, cand_image, heat, valid, metrics, patches, regions, settings)


def _change_region(patch: dict, affected: np.ndarray, *, worsening: bool) -> dict:
    x, y, w, h = patch["box"]
    rows, columns = np.nonzero(affected[y:y + h, x:x + w])
    bounds = [x + int(columns.min()), y + int(rows.min()),
              int(columns.max() - columns.min() + 1), int(rows.max() - rows.min() + 1)]
    region = {
        **patch,
        "affected_pixels": int(rows.size),
        "affected_bounds": bounds,
    }
    if not worsening:
        del region["eligible"]
    return region


def _top_changes(patches: list[dict], affected: np.ndarray, *,
                 worsening: bool, top: int) -> list[dict]:
    regions = []
    for patch in patches:
        if all(_overlap(tuple(patch["box"]), tuple(region["box"])) < 0.25 for region in regions):
            regions.append(_change_region(patch, affected, worsening=worsening))
        if len(regions) == top:
            break
    return regions


def _dense_worsening(worsening: np.ndarray) -> np.ndarray:
    # Keep only increases supported across a 3x3 neighborhood. Thin edges
    # still appear in the raw evidence and in the original net local check.
    height, width = worsening.shape
    padded = np.pad(worsening, 1, mode="edge")
    dense = worsening.copy()
    for y in range(3):
        for x in range(3):
            np.minimum(dense, padded[y:y + height, x:x + width], out=dense)
    return dense


def _indexed_sums(table, left, top, right, bottom):
    return table[bottom, right] - table[top, right] - table[bottom, left] + table[top, left]


def _micro_worst_worsening(before, after, worsening_pixels, worsening_count,
                           worsening_table, dense_table, gain_table):
    """Find small new discrepancies in a previously uniform pixel residual area."""
    width, height = before.reference.size
    if width < 8 or height < 8 or worsening_pixels.sum() < 8:
        return None

    # Evaluate all 8x8 windows with stride four using existing integral tables,
    # then restrict the larger context calculations to potential candidates.
    x_positions = np.array(_positions(width, 8))
    y_positions = np.array(_positions(height, 8))
    x = x_positions[None, :]
    y = y_positions[:, None]
    rows, columns = np.nonzero(_indexed_sums(worsening_count, x, y, x + 8, y + 8) >= 8)
    x, y = x_positions[columns], y_positions[rows]
    if not x.size:
        return None
    valid_table = _integral(before.valid)
    included = _indexed_sums(valid_table, x, y, x + 8, y + 8) == 64
    x, y = x[included], y[included]
    if not x.size:
        return None

    left, top = np.maximum(0, x - 12), np.maximum(0, y - 12)
    right, bottom = np.minimum(width, x + 20), np.minimum(height, y + 20)
    n = _indexed_sums(valid_table, left, top, right, bottom)
    before_heat = before.heat.astype(np.float64) * before.valid
    before_table = _integral(before_heat)
    squared_table = _integral(before_heat ** 2)
    mean = _indexed_sums(before_table, left, top, right, bottom) / n
    variance = _indexed_sums(squared_table, left, top, right, bottom) / n - mean ** 2
    std = np.sqrt(np.maximum(variance, 0))
    eligible = (n >= 64) & (std <= 0.01)
    indices = np.flatnonzero(eligible)
    if not indices.size:
        return None
    worsening = _indexed_sums(worsening_table, x, y, x + 8, y + 8) / 64
    index = indices[np.argmax(worsening[indices])]
    box = (int(x[index]), int(y[index]), 8, 8)
    bx, by, bw, bh = box
    patch = {
        "box": list(box),
        "scale": "8px",
        "before": _sum(before_table, box) / 64,
        "after": float(after.heat[by:by + bh, bx:bx + bw].mean(dtype=np.float64)),
        "mean_gain": max(0.0, _sum(gain_table, box) / 64),
        "mean_worsening": float(worsening[index]),
        "mean_dense_worsening": max(0.0, _sum(dense_table, box) / 64),
        "included_pixels": 64,
        "eligible": True,
        "context_box": [int(left[index]), int(top[index]), int(right[index] - left[index]),
                        int(bottom[index] - top[index])],
        "before_context_std": float(std[index]),
    }
    return _change_region(patch, worsening_pixels, worsening=True)


def evaluate_gate(before: Comparison, after: Comparison, *,
                  min_improvement: float = 0.00001,
                  max_local_regression: float = 0.02,
                  target_score: Optional[float] = None,
                  max_local_worsening: Optional[float] = 0.02) -> dict:
    """Evaluate an edit against the same target and a pre-edit render."""
    for name, value, optional in (("min_improvement", min_improvement, False),
                                  ("max_local_regression", max_local_regression, False),
                                  ("target_score", target_score, True),
                                  ("max_local_worsening", max_local_worsening, True)):
        if value is None and optional:
            continue
        if value is None or not np.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be in [0, 1].")
    if (before.reference.size != after.reference.size
            or before.reference.tobytes() != after.reference.tobytes()
            or before.settings != after.settings
            or not np.array_equal(before.valid, after.valid)):
        raise ValueError("Gate comparisons must share the same reference and settings.")
    if [p["box"] for p in before.patches] != [p["box"] for p in after.patches]:
        raise ValueError("Gate comparisons must share the same patch bank.")
    score_before = before.metrics["score"]
    score_after = after.metrics["score"]
    improvement = score_before - score_after
    target_reached = score_after == 0 or (target_score is not None and score_after <= target_score)
    newly_finished = ((score_before > 0 and score_after == 0)
                      or (target_score is not None and score_before > target_score >= score_after))
    epsilon = 1e-8
    delta = np.where(before.valid, after.heat - before.heat, 0)
    unchanged = not newly_finished and not bool(np.any(np.abs(delta) > epsilon))
    worsening = np.maximum(delta, 0)
    gain = np.maximum(-delta, 0)
    worsening_pixels = worsening > 0
    gain_pixels = gain > 0
    worsening_table = _integral(worsening)
    dense_table = _integral(_dense_worsening(worsening))
    gain_table = _integral(gain)
    worsening_count = _integral(worsening_pixels)
    gain_count = _integral(gain_pixels)
    valid_count = int(before.valid.sum())
    min_valid = min(64, valid_count)
    min_worsened = min(8, valid_count)
    regressions = []
    gains = []
    worsenings = []
    for old, new in zip(before.patches, after.patches):
        increase = new["score"] - old["score"]
        if increase > epsilon:
            regressions.append({"box": new["box"], "scale": new["scale"],
                                "before": old["score"], "after": new["score"], "increase": increase})
        box = tuple(new["box"])
        area = new["included_pixels"]
        worsened = _sum(worsening_count, box)
        gained = _sum(gain_count, box)
        patch = {
            "box": new["box"],
            "scale": new["scale"],
            "before": old["score"],
            "after": new["score"],
            "mean_gain": max(0.0, _sum(gain_table, box) / area) if gained else 0.0,
            "mean_worsening": max(0.0, _sum(worsening_table, box) / area) if worsened else 0.0,
            "mean_dense_worsening": max(0.0, _sum(dense_table, box) / area) if worsened else 0.0,
            "included_pixels": area,
            "eligible": area >= min_valid and worsened >= min_worsened,
        }
        if gained:
            gains.append(patch)
        if worsened:
            worsenings.append(patch)
    regressions.sort(key=lambda r: r["increase"], reverse=True)
    gains.sort(key=lambda patch: patch["mean_gain"], reverse=True)
    worsenings.sort(key=lambda patch: patch["mean_worsening"], reverse=True)
    worst = max((r["increase"] for r in regressions), default=0.0)
    worst_worsening = worsenings[0]["mean_worsening"] if worsenings else 0.0
    eligible = [patch for patch in worsenings if patch["eligible"]]
    worst_eligible_worsening = eligible[0]["mean_worsening"] if eligible else 0.0
    worst_dense_worsening = max((patch["mean_dense_worsening"] for patch in worsenings), default=0.0)
    eligible_worst = max(eligible, key=lambda patch: patch["mean_dense_worsening"], default=None)
    worst_eligible_dense_worsening = eligible_worst["mean_dense_worsening"] if eligible_worst else 0.0
    mode = before.settings.get("mode", "pixel")
    micro_worst = (_micro_worst_worsening(before, after, worsening_pixels, worsening_count,
                                          worsening_table, dense_table, gain_table)
                   if mode == "pixel" else None)
    worst_micro_worsening = micro_worst["mean_worsening"] if micro_worst else 0.0
    global_pass = newly_finished or improvement >= min_improvement - epsilon
    if unchanged:
        global_pass = min_improvement == 0 and improvement >= -epsilon
    checks = {
        "global_improvement": global_pass,
        "local_regression_limit": worst <= max_local_regression + epsilon,
        "local_worsening_limit": (max_local_worsening is None
                                  or worst_eligible_dense_worsening <= max_local_worsening + epsilon),
    }
    if mode == "pixel":
        checks["micro_worsening_limit"] = (max_local_worsening is None
                                           or worst_micro_worsening <= max_local_worsening + epsilon)
    if target_score is not None:
        checks["target_score"] = score_after <= target_score

    reasons = []
    if (improvement < -epsilon or not checks["local_regression_limit"]
            or not checks.get("target_score", True)):
        if improvement < -epsilon:
            reasons.append("The global residual score increased.")
        if not checks["local_regression_limit"]:
            reasons.append("The net local regression exceeds its limit.")
        status = "rejected"
    elif not checks["local_worsening_limit"] or not checks.get("micro_worsening_limit", True):
        status = "needs_review"
    elif unchanged:
        reasons.append("The selected residuals are unchanged.")
        status = "unchanged"
    elif not checks["global_improvement"]:
        status = "stalled"
    elif newly_finished:
        reasons.append("The edit reached the target.")
        status = "finished"
    else:
        reasons.append("The edit meets the improvement and local change limits.")
        status = "improved"
    if not checks["global_improvement"] and improvement >= -epsilon:
        reasons.append("The global score improvement is below the required minimum.")
    if not checks.get("target_score", True):
        reasons.append("The resulting score exceeds the target score ceiling.")
    if not checks["local_worsening_limit"]:
        reasons.append("Dense local worsening exceeds its limit. Review the edit.")
    if not checks.get("micro_worsening_limit", True):
        reasons.append("A new discrepancy in a previously uniform residual area exceeds the micro worsening limit. Review the edit.")

    top = after.settings["top"]
    return {
        "schema_version": 1,
        "mode": mode,
        "accepted": all(checks.values()),
        "status": status,
        "reasons": reasons,
        "checks": checks,
        "score_before": score_before,
        "score_after": score_after,
        "improvement": improvement,
        "target_reached": target_reached,
        "worst_local_regression": worst,
        "worst_local_worsening": worst_worsening,
        "worst_micro_worsening": worst_micro_worsening,
        "micro_worst_worsening": micro_worst,
        "worst_eligible_local_worsening": worst_eligible_worsening,
        "worst_dense_local_worsening": worst_dense_worsening,
        "worst_eligible_dense_local_worsening": worst_eligible_dense_worsening,
        "eligible_worst_worsening": (_change_region(eligible_worst, worsening_pixels, worsening=True)
                                    if eligible_worst else None),
        "limits": {"min_improvement": min_improvement,
                   "max_local_regression": max_local_regression, "target_score": target_score,
                   "max_local_worsening": max_local_worsening},
        "regressions": regressions[:top],
        "gains": _top_changes(gains, gain_pixels, worsening=False, top=top),
        "worsenings": _top_changes(worsenings, worsening_pixels, worsening=True, top=top),
    }
