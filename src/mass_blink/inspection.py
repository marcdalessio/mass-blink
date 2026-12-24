"""Adaptive, mask-aware paired views of changed pixels."""

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .artifacts import write_json
from .engine import Comparison, _integral, _sum


def _positions(length, window):
    last = length - window
    positions = list(range(0, last + 1, max(1, window // 2)))
    if positions[-1] != last:
        positions.append(last)
    return positions


def _bank(result):
    width, height = result.reference.size
    boxes = set()
    for patch in result.patches:
        x, y, w, h = patch["box"]
        cw, ch = min(w, 320), min(h, 256)
        boxes.add((x + (w - cw) // 2, y + (h - ch) // 2, cw, ch))
    for sw, sh in ((160, 128), (320, 256)):
        w, h = min(width, sw), min(height, sh)
        for y in _positions(height, h):
            for x in _positions(width, w):
                boxes.add((x, y, w, h))
    return sorted(boxes, key=lambda b: (b[2] * b[3], b[1], b[0], b[2], b[3]))


def _slice(box):
    x, y, w, h = box
    return np.s_[y:y + h, x:x + w]


def _bounds(support, box):
    x, y, _, _ = box
    rows, cols = np.nonzero(support[_slice(box)])
    if not rows.size:
        return None
    return (x + int(cols.min()), y + int(rows.min()),
            int(cols.max() - cols.min() + 1), int(rows.max() - rows.min() + 1))


def _crop(bounds, size):
    x, y, w, h = bounds
    width, height = size
    # Sixteen pixels of context on each side, with a minimum useful view.
    cw = min(width, max(96, w + 32))
    ch = min(height, max(72, h + 32))
    left = min(max(0, x - (cw - w) // 2), width - cw)
    top = min(max(0, y - (ch - h) // 2), height - ch)
    return left, top, cw, ch


def _tile_weights(residual_heat, represented):
    height, width = residual_heat.shape
    ys, xs = np.arange(0, height, 64), np.arange(0, width, 64)
    totals = np.add.reduceat(np.add.reduceat(residual_heat, ys, axis=0), xs, axis=1)
    weights = np.minimum(1, np.sqrt(totals / 8))
    weights[represented] *= 0.25
    scale = np.divide(weights, totals, out=np.zeros_like(totals), where=totals > 0)
    return residual_heat * np.repeat(np.repeat(scale, 64, axis=0), 64, axis=1)[:height, :width]


def _select(result, changed, budget):
    width, height = result.reference.size
    bank = _bank(result)
    residual = changed.copy()
    represented = np.zeros(((height + 63) // 64, (width + 63) // 64), dtype=bool)
    heat = np.asarray(result.heat, dtype=np.float64)
    crops = []
    for step in range(budget):
        if not residual.any():
            break
        weighted = heat * residual
        if step:
            weighted = _tile_weights(weighted, represented)
        integral = _integral(weighted)
        best = None
        best_score = 0.0
        # The bank is ordered by the specified tie breakers.
        for box in bank:
            score = _sum(integral, box)
            if not step:
                score /= np.sqrt(box[2] * box[3])
            if score > best_score + 1e-12:
                best, best_score = box, score
        if best is None:
            break
        bounds = _bounds(residual, best)
        if bounds is None:
            break
        box = _crop(bounds, (width, height))
        area = _slice(box)
        newly = int(residual[area].sum())
        crops.append({"source_box_xywh": list(box), "support_bbox_xywh": list(_bounds(changed, box)),
                      "changed_pixels": int(changed[area].sum()), "newly_covered_pixels": newly})
        rows, cols = np.nonzero(residual[area])
        x, y, w, h = box
        represented[(rows + y) // 64, (cols + x) // 64] = True
        residual[area] = False
    return crops, residual


def _coverage(changed, residual, budget, count):
    height, width = changed.shape
    tiles, fully, remaining = 0, 0, []
    for y in range(0, height, 64):
        for x in range(0, width, 64):
            box = (x, y, min(64, width - x), min(64, height - y))
            area = _slice(box)
            if changed[area].any():
                tiles += 1
                n = int(residual[area].sum())
                if n:
                    remaining.append({"box_xywh": list(box), "remaining_pixels": n})
                else:
                    fully += 1
    total, left = int(changed.sum()), int(residual.sum())
    return {"changed_pixels": total, "covered_changed_pixels": total - left,
            "uncovered_changed_pixels": left,
            "changed_fraction_covered": (total - left) / total if total else None,
            "tiles_with_changes": tiles, "fully_covered_tiles": fully,
            "budget_exhausted": bool(left and count >= budget), "uncovered_tiles": remaining}


def _pair_images(result):
    images = []
    for image in (result.reference, result.candidate):
        pixels = np.array(image.convert("RGB"))
        pixels[~result.valid] = (128, 128, 128)
        images.append(Image.fromarray(pixels))
    return images


def _panel(image, box, limit):
    x, y, w, h = box
    crop = image.crop((x, y, x + w, y + h))
    scale = limit / max(crop.size)
    if scale < 1:
        crop.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    elif scale > 1 and limit == 420:
        size = tuple(max(1, round(d * scale)) for d in crop.size)
        crop = crop.resize(size, Image.Resampling.NEAREST)
    return crop


def _sheet(images, rows, limit, path):
    panels = [tuple(_panel(image, box, limit) for image in images) for box in rows]
    gap, header = 8, 24
    # Keep the labels in separate columns even for single-pixel panels.
    panel_width = max(112, max(pair[0].width for pair in panels))
    width = panel_width * 2 + gap
    heights = [pair[0].height + header for pair in panels]
    sheet = Image.new("RGB", (width, sum(heights) + gap * (len(rows) - 1)), "#20242b")
    draw = ImageDraw.Draw(sheet)
    y = 0
    sizes = []
    for index, (a, b) in enumerate(panels):
        label = "Overview" if path.name == "overview.png" else f"Detail {index + 1}"
        draw.text((4, y + 4), f"A  {label}", fill="white")
        draw.text((panel_width + gap + 4, y + 4), "B  Candidate", fill="white")
        sheet.paste(a, (0, y + header))
        sheet.paste(b, (panel_width + gap, y + header))
        sizes.append(list(a.size))
        y += heights[index] + gap
    sheet.save(path)
    return list(sheet.size), sizes


def _measure(result, changed, box):
    bounds = _bounds(changed, box)
    mask = changed[_slice(box)]
    count = int(mask.sum())
    if not count:
        a = b = delta = None
    else:
        ref = np.asarray(result.reference.crop(_pil_box(box)), dtype=np.float64)[mask]
        cand = np.asarray(result.candidate.crop(_pil_box(box)), dtype=np.float64)[mask]
        a, b = ref.mean(axis=0).tolist(), cand.mean(axis=0).tolist()
        delta = (cand - ref).mean(axis=0).tolist()
    return {"changed_pixels": count, "support_bbox_xywh": list(bounds) if bounds else None,
            "mean_rgb_a": a, "mean_rgb_b": b, "mean_signed_rgb_b_minus_a": delta}


def _pil_box(box):
    x, y, w, h = box
    return x, y, x + w, y + h


def _clean_previous(directory):
    manifest = directory / "inspection.json"
    if not manifest.is_file():
        return
    try:
        old = json.loads(manifest.read_text(encoding="utf-8"))
        artifacts = old.get("artifacts", {})
        names = artifacts.get("details", [])
        if not isinstance(names, list):
            names = []
        for name in names:
            if isinstance(name, str) and re.fullmatch(r"detail-[0-9]{3}\.png", name):
                (directory / name).unlink(missing_ok=True)
        if artifacts.get("measurements") == "measurements.json":
            (directory / "measurements.json").unlink(missing_ok=True)
    except (ValueError, AttributeError, TypeError):
        return


def write_inspection(result: Comparison, directory: Path, *, budget=6, measurements=False) -> dict:
    """Write clean paired views and exact coverage for a pixel comparison."""
    if result.settings.get("mode") != "pixel":
        raise ValueError("Inspection requires pixel mode.")
    if type(budget) is not int or not 0 <= budget <= 12:
        raise ValueError("Inspection budget must be an integer in [0, 12].")
    directory = Path(directory)
    width, height = result.reference.size
    ref = np.asarray(result.reference, dtype=np.int16)
    cand = np.asarray(result.candidate, dtype=np.int16)
    changed = result.valid & (np.max(np.abs(cand - ref), axis=2) > result.settings["tolerance"])
    crops, residual = _select(result, changed, budget)
    directory.mkdir(parents=True, exist_ok=True)
    _clean_previous(directory)
    images = _pair_images(result)
    full = (0, 0, width, height)
    overview_size, panels = _sheet(images, [full], 900, directory / "overview.png")
    sheets = []
    details = []
    for start in range(0, len(crops), 3):
        name = f"detail-{start // 3 + 1:03d}.png"
        group = crops[start:start + 3]
        size, panels_detail = _sheet(images, [c["source_box_xywh"] for c in group], 420, directory / name)
        sheets.append({"path": name, "size": size})
        details.append(name)
        for row, (crop, panel) in enumerate(zip(group, panels_detail), 1):
            crop.update({"sheet": name, "row": row, "panel_size": panel})
    Image.fromarray(residual.astype(np.uint8) * 255).save(directory / "uncovered.png")
    artifacts = {"overview": "overview.png", "details": details, "uncovered": "uncovered.png"}
    if measurements:
        measured = {"schema_version": 1, "overview": _measure(result, changed, full),
                    "crops": [_measure(result, changed, c["source_box_xywh"]) for c in crops]}
        write_json(directory / "measurements.json", measured)
        artifacts["measurements"] = "measurements.json"
    report = {"schema_version": 1, "size": [width, height], "budget": budget,
              "settings": result.settings,
              "overview": {"source_box_xywh": list(full), "panel_size": panels[0], "size": overview_size},
              "crops": crops, "sheets": sheets,
              "coverage": _coverage(changed, residual, budget, len(crops)), "artifacts": artifacts}
    write_json(directory / "inspection.json", report)
    return report
