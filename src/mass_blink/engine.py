"""Deterministic, mask-aware comparison of aligned visual output."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
from PIL import Image, ImageOps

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


def _rectangle_mask(size: tuple[int, int], ignore: Sequence[Box]) -> np.ndarray:
    width, height = size
    valid = np.ones((height, width), dtype=bool)
    for x, y, w, h in ignore:
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
            raise ValueError(f"Ignore rectangle {(x, y, w, h)} lies outside {size}.")
        valid[y:y + h, x:x + w] = False
    if not valid.any():
        raise ValueError("Ignore rectangles cover the entire image.")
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
    return {
        **patch,
        "signal": _classify(patch["appearance"], patch["edge"]),
        "reference_mean_rgb": np.round(ref.mean(axis=0), 1).tolist(),
        "candidate_mean_rgb": np.round(cand.mean(axis=0), 1).tolist(),
    }


def compare(reference: Path, candidate: Path, *, tolerance: float = 5,
            ignore: Sequence[Box] = (), top: int = 12) -> Comparison:
    """Compare two same-size images. Coordinates are pixels, score is lower-is-better."""
    if not np.isfinite(tolerance) or not 0 <= tolerance < 255:
        raise ValueError("Tolerance must be in [0, 255).")
    if top < 1:
        raise ValueError("At least one region must be requested.")
    ref_image = load_image(reference)
    cand_image = load_image(candidate)
    if ref_image.size != cand_image.size:
        raise ValueError(f"Image sizes differ: {ref_image.size} vs {cand_image.size}. "
                         "Capture both at the same viewport and device scale.")
    valid = _rectangle_mask(ref_image.size, ignore)
    ref = np.asarray(ref_image, dtype=np.float32) / 255
    cand = np.asarray(cand_image, dtype=np.float32) / 255
    cutoff = tolerance / 255
    raw = np.max(np.abs(ref - cand), axis=2)
    appearance = np.maximum(raw - cutoff, 0) / (1 - cutoff)
    edge = _edge_residual(ref, cand, valid)
    edge = np.maximum(edge - cutoff, 0) / (1 - cutoff)
    changed = raw > cutoff + 1e-7
    heat = 0.65 * appearance + 0.25 * edge + 0.10 * changed
    heat *= valid
    metrics = {
        "score": float(heat[valid].mean()),
        "appearance": float(appearance[valid].mean()),
        "edge": float(edge[valid].mean()),
        "changed_fraction": float(changed[valid].mean()),
        "included_fraction": float(valid.mean()),
    }
    tables = [_integral(array * valid) for array in (heat, appearance, edge, changed, valid)]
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
                patches.append({
                    "box": list(box),
                    "scale": scale,
                    "score": score,
                    "appearance": color,
                    "edge": contour,
                    "changed_fraction": fraction,
                    "included_pixels": int(area),
                })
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
    return Comparison(ref_image, cand_image, heat, valid, metrics, patches, regions,
                      {"tolerance": tolerance, "ignore": [list(b) for b in ignore], "top": top})


def evaluate_gate(before: Comparison, after: Comparison, *,
                  min_improvement: float = 0.0001,
                  max_local_regression: float = 0.02,
                  target_score: Optional[float] = None) -> dict:
    """Evaluate an edit against the same target and a pre-edit render."""
    for name, value in (("min_improvement", min_improvement),
                        ("max_local_regression", max_local_regression),
                        ("target_score", target_score)):
        if value is not None and (not np.isfinite(value) or not 0 <= value <= 1):
            raise ValueError(f"{name} must be in [0, 1].")
    if (before.reference.size != after.reference.size
            or before.reference.tobytes() != after.reference.tobytes()
            or before.settings != after.settings):
        raise ValueError("Gate comparisons must share the same reference and settings.")
    if [p["box"] for p in before.patches] != [p["box"] for p in after.patches]:
        raise ValueError("Gate comparisons must share the same patch bank.")
    improvement = before.metrics["score"] - after.metrics["score"]
    regressions = []
    for old, new in zip(before.patches, after.patches):
        delta = new["score"] - old["score"]
        if delta > 1e-8:
            regressions.append({"box": new["box"], "scale": new["scale"],
                                "before": old["score"], "after": new["score"], "increase": delta})
    regressions.sort(key=lambda r: r["increase"], reverse=True)
    worst = max((r["increase"] for r in regressions), default=0.0)
    checks = {
        "global_improvement": improvement >= min_improvement - 1e-8,
        "local_regression_limit": worst <= max_local_regression + 1e-8,
    }
    if target_score is not None:
        checks["target_score"] = after.metrics["score"] <= target_score
    return {
        "schema_version": 1,
        "accepted": all(checks.values()),
        "checks": checks,
        "score_before": before.metrics["score"],
        "score_after": after.metrics["score"],
        "improvement": improvement,
        "worst_local_regression": worst,
        "limits": {"min_improvement": min_improvement,
                   "max_local_regression": max_local_regression, "target_score": target_score},
        "regressions": regressions[:after.settings["top"]],
    }
