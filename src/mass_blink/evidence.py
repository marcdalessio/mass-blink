"""Aligned visual evidence for localized changes measured by a gate."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .engine import Comparison
from .modes import _lab


def _padded_crop(bounds, size):
    x, y, width, height = bounds
    padding = max(4, min(24, round(max(width, height) * 0.1)))
    left = max(0, x - padding)
    top = max(0, y - padding)
    right = min(size[0], x + width + padding)
    bottom = min(size[1], y + height + padding)
    return left, top, right - left, bottom - top


def _triptych(images, valid, crop, path):
    x, y, width, height = crop
    scale = max(1, min(8, (128 + max(width, height) - 1) // max(width, height)))
    panel_width, panel_height = width * scale, height * scale
    gap, header = 6, 20
    column_width = max(panel_width, 44)
    canvas = Image.new("RGB", (column_width * 3 + gap * 2, panel_height + header), "#262a30")
    draw = ImageDraw.Draw(canvas)
    included = valid[y:y + height, x:x + width]
    for index, (label, image) in enumerate(zip(("Target", "Before", "After"), images)):
        left = index * (column_width + gap)
        panel = np.array(image.crop((x, y, x + width, y + height)), dtype=np.uint8)
        panel[~included] = (panel[~included] * 0.35).astype(np.uint8)
        visible = Image.fromarray(panel).resize((panel_width, panel_height), Image.Resampling.NEAREST)
        draw.text((left + 3, 3), label, fill="white")
        canvas.paste(visible, (left, header))
    canvas.save(path)
    return scale


def _signed_deltas(images, region, support):
    x, y, width, height = region
    colors = [np.asarray(image.crop((x, y, x + width, y + height)), dtype=np.float32)[support]
              for image in images]
    target, before, after = colors
    target_lab, before_lab, after_lab = (_lab(rgb / 255) for rgb in colors)
    return {
        "before_minus_target_mean_rgb": (before - target).mean(axis=0).tolist(),
        "after_minus_target_mean_rgb": (after - target).mean(axis=0).tolist(),
        "before_minus_target_mean_lstar": float((before_lab[:, 0] - target_lab[:, 0]).mean()),
        "after_minus_target_mean_lstar": float((after_lab[:, 0] - target_lab[:, 0]).mean()),
    }


def _selected_regions(regions, report=None):
    ranked = [(index, region, None) for index, region in enumerate(regions, start=1)]
    if report is None:
        return ranked[:3]
    checks = report.get("checks", {})
    priorities = []
    for key, check in (("micro_worst_worsening", "micro_worsening_limit"),
                       ("eligible_worst_worsening", "local_worsening_limit")):
        region = report.get(key)
        if region is not None and not checks.get(check, True):
            index = next((i for i, r in enumerate(regions, 1) if r["box"] == region["box"]), None)
            priorities.append((index, region, key))
    if not priorities:
        dense = report.get("eligible_worst_worsening")
        if dense is not None and not any(r["box"] == dense["box"] for _, r, _ in ranked[:3]):
            index = next((i for i, r in enumerate(regions, 1) if r["box"] == dense["box"]), None)
            ranked = ranked[:2] + [(index, dense, "eligible_worst_worsening")]
    selected = []
    for item in priorities + ranked:
        if any(other[1]["box"] == item[1]["box"] for other in selected):
            continue
        selected.append(item)
        if len(selected) == 3:
            break
    return selected


def write_gate_evidence(before: Comparison, after: Comparison, report: dict, directory: Path) -> dict:
    """Export top gain/worsening triptychs and signed RGB/L* differences on their support.

    Paths in the returned metadata are relative to ``directory``. The support includes
    only valid pixels in the original gate window whose heat changed in that direction.
    Crops add surrounding context without changing the support used for statistics.
    """
    images = before.reference, before.candidate, after.candidate
    delta = after.heat - before.heat
    evidence = {"gains": [], "worsenings": []}
    for key, name, sign in (("gains", "gain", -1), ("worsenings", "worsening", 1)):
        priority_report = report if key == "worsenings" else None
        direction = (sign * delta > 0) & before.valid
        for index, (region_index, region, source) in enumerate(_selected_regions(report[key], priority_report), 1):
            x, y, width, height = region["box"]
            support = direction[y:y + height, x:x + width]
            support_pixels = int(support.sum())
            if not support_pixels:
                continue
            bounds = region["affected_bounds"]
            crop = _padded_crop(bounds, before.reference.size)
            path = Path("evidence") / f"{name}-{index:02}.png"
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            display_scale = _triptych(images, before.valid, crop, directory / path)
            evidence[key].append({
                "region_index": region_index,
                "source": source or key,
                "box": region["box"],
                "affected_bounds": bounds,
                "crop_box": list(crop),
                "path": path.as_posix(),
                "support_pixels": support_pixels,
                "display_scale": display_scale,
                **_signed_deltas(images, region["box"], support),
            })
    return evidence
