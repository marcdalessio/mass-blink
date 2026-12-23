"""Conservative, mask-aware integer translation for aligned image comparison."""

import hashlib
import json
import math
import tempfile
from pathlib import Path
from typing import Optional
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .artifacts import write_json
from .engine import load_image
from .modes import smooth


def _mask(path, size):
    if path is None:
        return np.ones((size[1], size[0]), dtype=bool)
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("L")
        if image.size != size:
            raise ValueError(f"Registration mask size {image.size} differs from image size {size}.")
        valid = np.asarray(image) >= 128
    if not valid.any():
        raise ValueError("Registration mask excludes the entire image.")
    return valid


def _digest(array):
    value = np.asarray(array)
    prefix = json.dumps(list(value.shape)).encode("ascii")
    return hashlib.sha256(prefix + value.tobytes()).hexdigest()


def _signal(luma, valid):
    small = smooth(luma, valid, 1)
    broad = smooth(small, valid, 4)
    return (0.6 * (luma - small) + small - broad) * valid


def _reduce(luma, valid):
    h, w = valid.shape
    h, w = h // 2, w // 2
    blocks = valid[:2*h, :2*w].reshape(h, 2, w, 2)
    support = blocks.all(axis=(1, 3))
    values = (luma[:2*h, :2*w] * valid[:2*h, :2*w]).reshape(h, 2, w, 2)
    return values.mean(axis=(1, 3)) * support, support


def _pyramid(image, valid, radius):
    rgb = np.asarray(image, dtype=np.float32) / 255
    luma = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    levels = []
    factor = 1
    while True:
        levels.append((factor, _signal(luma, valid), valid))
        if (max(valid.shape) <= 192 and radius / factor <= 20) or min(valid.shape) < 64:
            return levels
        luma, valid = _reduce(luma, valid)
        factor *= 2


def _bounds(shape, dx, dy, tile=None):
    h, w = shape
    x0, y0, x1, y1 = max(0, dx), max(0, dy), min(w, w + dx), min(h, h + dy)
    if tile is not None:
        tx0, ty0, tx1, ty1 = tile
        x0, y0, x1, y1 = max(x0, tx0), max(y0, ty0), min(x1, tx1), min(y1, ty1)
    return x0, y0, x1, y1


def _score(ref, cand, ref_mask, cand_mask, dx, dy, step=1, tile=None):
    x0, y0, x1, y1 = _bounds(ref.shape, dx, dy, tile)
    x0, y0 = ((x0 + step - 1) // step * step, (y0 + step - 1) // step * step)
    if x0 >= x1 or y0 >= y1:
        return -1.0, 0, 0.0, 0.0
    rs = np.s_[y0:y1:step, x0:x1:step]
    cs = np.s_[y0-dy:y1-dy:step, x0-dx:x1-dx:step]
    valid = ref_mask[rs] & cand_mask[cs]
    n = int(valid.sum())
    if n < 16:
        return -1.0, n, 0.0, 0.0
    a, b = ref[rs][valid], cand[cs][valid]
    a, b = a - a.mean(), b - b.mean()
    aa, bb = float(np.dot(a, a)), float(np.dot(b, b))
    std_a, std_b = math.sqrt(aa / n), math.sqrt(bb / n)
    if min(std_a, std_b) < 1e-5:
        return -1.0, n, std_a, std_b
    return float(np.clip(np.dot(a, b) / math.sqrt(aa * bb), -1, 1)), n, std_a, std_b


def _separated(first, second, pixels):
    return max(abs(first[0] - second[0]), abs(first[1] - second[1])) >= pixels


def _rank(offsets, ref, cand, rm, cm, step):
    smaller = min(int(rm[::step, ::step].sum()), int(cm[::step, ::step].sum()))
    ranked = []
    for dx, dy in offsets:
        score, count, std_a, std_b = _score(ref, cand, rm, cm, dx, dy, step)
        # A tiny overlap can correlate by chance; keep the search itself
        # inside a meaningful shared area before final verification.
        if count >= max(16, 0.60 * smaller) and min(std_a, std_b) >= 0.001:
            ranked.append(((dx, dy), score))
    ranked.sort(key=lambda item: (-item[1], abs(item[0][0]) + abs(item[0][1]), item[0]))
    return ranked


def _estimate(reference, candidate, rm, cm, radius):
    ref_levels, cand_levels = _pyramid(reference, rm, radius), _pyramid(candidate, cm, radius)
    peaks = []
    for (factor, ref, valid_ref), (_, cand, valid_cand) in zip(reversed(ref_levels), reversed(cand_levels)):
        limit = math.ceil(radius / factor)
        if not peaks:
            height, width = ref.shape
            x_limit, y_limit = min(limit, width - 1), min(limit, height - 1)
            area_floor = max(16, 0.60 * min(int(valid_ref.sum()), int(valid_cand.sum())))
            offsets = ((x, y) for y in range(-y_limit, y_limit + 1) for x in range(-x_limit, x_limit + 1)
                       if (width - abs(x)) * (height - abs(y)) >= area_floor)
        else:
            offsets = {(2*x + dx, 2*y + dy) for x, y in peaks for dy in range(-2, 3) for dx in range(-2, 3)
                       if abs(2*x + dx) <= limit and abs(2*y + dy) <= limit}
            offsets.add((0, 0))
        step = max(1, math.ceil(math.sqrt(ref.size / 50000)))
        ranked = _rank(offsets, ref, cand, valid_ref, valid_cand, step)
        peaks = []
        for offset, _ in ranked:
            if all(_separated(offset, other, 2) for other in peaks):
                peaks.append(offset)
            if len(peaks) == 5:
                break
        if (0, 0) not in peaks:
            peaks.append((0, 0))

    # Full valid-support scores for finalist peaks, their immediate
    # neighbors, identity, and separated alternatives from the final search.
    finalists = {(0, 0)}
    for x, y in peaks:
        finalists.update((x + dx, y + dy) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))
                         if abs(x + dx) <= radius and abs(y + dy) <= radius)
    finalists.update(offset for offset, _ in ranked[:8])
    final = _rank(finalists, ref, cand, rm, cm, 1)
    best = final[0][0] if final else (0, 0)
    score, count, std_a, std_b = _score(ref, cand, rm, cm, *best)
    identity = _score(ref, cand, rm, cm, 0, 0)[0]
    runner = next(((offset, value) for offset, value in final if _separated(offset, best, 3)), None)
    return best, score, identity, runner, count, std_a, std_b, ref_levels, cand_levels


def _tiles(ref, cand, rm, cm, offset):
    height, width = ref.shape
    step = max(1, math.ceil(math.sqrt(ref.size / 80000)))
    tiles = []
    for row in range(3):
        for column in range(3):
            box = (width * column // 3, height * row // 3, width * (column + 1) // 3, height * (row + 1) // 3)
            _, n, a, b = _score(ref, cand, rm, cm, *offset, step, box)
            if n < 32 or min(a, b) < 0.003:
                continue
            search = []
            for dx in range(offset[0] - 3, offset[0] + 4):
                for dy in range(offset[1] - 3, offset[1] + 4):
                    score, count, _, _ = _score(ref, cand, rm, cm, dx, dy, step, box)
                    if count >= 0.75 * n:
                        search.append(((dx, dy), score))
            search.sort(key=lambda item: (-item[1], abs(item[0][0] - offset[0]) + abs(item[0][1] - offset[1])))
            if not search:
                continue
            peak, score = search[0]
            alternative = next((value for other, value in search if _separated(peak, other, 2)), -1)
            agrees = not _separated(peak, offset, 2) and score >= 0.50 and score - alternative >= 0.025
            tiles.append({"row": row, "column": column, "offset": {"dx": peak[0], "dy": peak[1]},
                          "score": score, "margin": score - alternative, "agrees": bool(agrees)})
    return tiles


def _confirm_alternative(ref, cand, rm, cm, best, radius, runner):
    # Fine periodic patterns can disappear on a coarse pyramid. Check a
    # bounded set of full-resolution cardinal and diagonal alternatives
    # before trusting the winning offset, without changing that offset.
    offsets = {(best[0] + t * dx, best[1] + t * dy)
               for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1))
               for t in range(-2 * radius, 2 * radius + 1) if abs(t) >= 3
               and abs(best[0] + t * dx) <= radius and abs(best[1] + t * dy) <= radius}
    step = max(1, math.ceil(math.sqrt(ref.size / 6000)))
    ranked = _rank(offsets, ref, cand, rm, cm, step)
    alternatives = []
    for offset, _ in ranked:
        if all(_separated(offset, other, 3) for other in alternatives):
            alternatives.append(offset)
        if len(alternatives) == 4:
            break
    final = _rank(alternatives, ref, cand, rm, cm, 1)
    if final and (runner is None or final[0][1] > runner[1]):
        return final[0]
    return runner


def _outside_guard(ref_levels, cand_levels, best, score, radius, guard):
    """Look for competing translations beyond the trusted search range."""
    ref, rm = ref_levels[0][1:]
    cand, cm = cand_levels[0][1:]
    outer = guard["max_shift"]
    if outer <= radius:
        return
    guard["checked"] = True

    def in_annulus(x, y, factor):
        extent = max(abs(x), abs(y))
        inner = radius if factor == 1 else radius / factor - 1
        return inner < extent <= math.ceil(outer / factor)

    peaks = []
    for (factor, a, ma), (_, b, mb) in zip(reversed(ref_levels), reversed(cand_levels)):
        limit = math.ceil(outer / factor)
        if not peaks:
            height, width = a.shape
            x_limit, y_limit = min(limit, width - 1), min(limit, height - 1)
            area_floor = max(16, 0.60 * min(int(ma.sum()), int(mb.sum())))
            offsets = ((x, y) for y in range(-y_limit, y_limit + 1) for x in range(-x_limit, x_limit + 1)
                       if in_annulus(x, y, factor) and (width - abs(x)) * (height - abs(y)) >= area_floor)
        else:
            offsets = {(2*x + dx, 2*y + dy) for x, y in peaks for dy in range(-2, 3) for dx in range(-2, 3)
                       if in_annulus(2*x + dx, 2*y + dy, factor)}
        step = max(1, math.ceil(math.sqrt(a.size / 4000)))
        ranked = _rank(offsets, a, b, ma, mb, step)
        peaks = []
        for offset, _ in ranked:
            if all(_separated(offset, other, 3 if factor == 1 else 2) for other in peaks):
                peaks.append(offset)
            if len(peaks) == 3:
                break
        if not peaks:
            break

    # Keep two refined hypotheses. Independently search along the winning
    # offset's axes and diagonals, which also detect periods lost by reduction.
    candidates = set(peaks[:2]) if factor == 1 else set()
    rays = {(best[0] + t * dx, best[1] + t * dy)
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1))
            for t in range(-2 * outer, 2 * outer + 1)
            if in_annulus(best[0] + t * dx, best[1] + t * dy, 1)}
    step = max(1, math.ceil(math.sqrt(ref.size / 6000)))
    ray_peaks = []
    for offset, _ in _rank(rays, ref, cand, rm, cm, step):
        if all(_separated(offset, other, 3) for other in ray_peaks):
            ray_peaks.append(offset)
        if len(ray_peaks) == 4:
            break
    candidates.update(ray_peaks)

    min_support = max(512, 0.60 * min(int(rm.sum()), int(cm.sum())))
    strongest = None
    for offset in sorted(candidates):
        value, count, a_std, b_std = _score(ref, cand, rm, cm, *offset)
        if (count >= min_support and min(a_std, b_std) >= 0.003
                and (strongest is None or value > strongest[1])):
            strongest = offset, value, count
    if strongest is not None:
        offset, value, count = strongest
        guard.update({"outside_offset": {"dx": offset[0], "dy": offset[1]}, "outside_score": value,
                      "outside_margin": score - value, "overlap_pixels": count,
                      "conflict": score - value <= 0.06})


def _shift(candidate, rm, cm, dx, dy):
    x0, y0, x1, y1 = _bounds(rm.shape, dx, dy)
    aligned = Image.new("RGB", candidate.size, "white")
    overlap = np.zeros_like(rm)
    if x0 < x1 and y0 < y1:
        aligned.paste(candidate.crop((x0-dx, y0-dy, x1-dx, y1-dy)), (x0, y0))
        overlap[y0:y1, x0:x1] = rm[y0:y1, x0:x1] & cm[y0-dy:y1-dy, x0-dx:x1-dx]
    return aligned, overlap


def _fingerprint(reference, rm, cm, overlap):
    return {"reference_sha256": _digest(reference), "reference_mask_sha256": _digest(rm),
            "candidate_mask_sha256": _digest(cm), "overlap_sha256": _digest(overlap)}


def _seal(report):
    data = {**report, "fingerprint": {key: value for key, value in report["fingerprint"].items()
                                     if key != "report_sha256"}}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _replay(path, reference, candidate, rm, cm):
    report = json.loads(path.read_text(encoding="utf-8"))
    try:
        if (type(report["schema_version"]) is not int or report["schema_version"] != 1
                or report["method"] != "integer_translation" or report["accepted"] is not True
                or report["status"] not in ("registered", "already_aligned", "applied")
                or report["size"] != list(reference.size)
                or report["fingerprint"]["report_sha256"] != _seal(report)):
            raise ValueError("Transform is not an intact accepted registration of this size.")
        dx, dy = report["offset"]["dx"], report["offset"]["dy"]
        if (type(dx) is not int or type(dy) is not int or type(report["max_shift"]) is not int
                or not 0 <= report["max_shift"] <= 512 or max(abs(dx), abs(dy)) > report["max_shift"]):
            raise ValueError("Transform has an invalid integer offset or search limit.")
        aligned, overlap = _shift(candidate, rm, cm, dx, dy)
        if not overlap.any() or any(report["fingerprint"][key] != value for key, value in
                                    _fingerprint(reference, rm, cm, overlap).items()):
            raise ValueError("Transform reference, masks, or overlap do not match this registration.")
        if int(overlap.sum()) != report["overlap_pixels"]:
            raise ValueError("Transform overlap count differs from this registration.")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Malformed registration transform.") from error
    report["status"] = "applied"
    report["confidence_source"] = "inherited"
    report["source_report_sha256"] = report["fingerprint"]["report_sha256"]
    report["reasons"] = ["Applied the accepted integer translation without re-estimating alignment."]
    return report, aligned, overlap


def _preview(reference, candidate, aligned, path):
    panels = [image.copy() for image in (reference, candidate, aligned)]
    for image in panels:
        image.thumbnail((600, 600))
    w, h = panels[0].size
    preview = Image.new("RGB", (3*w + 16, h + 24), "#30343a")
    draw = ImageDraw.Draw(preview)
    for index, (image, label) in enumerate(zip(panels, ("Target", "Original", "Proposed"))):
        x = index * (w + 8)
        draw.text((x + 4, 4), label, fill="white")
        preview.paste(image, (x, 24))
    preview.save(path)


def _publish(out, report, reference, candidate, aligned, overlap):
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    prefix = Path("runs") / uuid4().hex
    image_name, mask_name = (("aligned.png", "overlap.png") if report["accepted"]
                             else ("proposed.png", "proposed-overlap.png"))
    names = {"aligned" if report["accepted"] else "proposed": image_name,
             "overlap" if report["accepted"] else "proposed_overlap": mask_name,
             "preview": "preview.png", "report": "registration.json"}
    report["artifacts"] = {key: (prefix / name).as_posix() for key, name in names.items()}
    report["fingerprint"]["report_sha256"] = _seal(report)
    with tempfile.TemporaryDirectory(dir=runs, prefix=".registration-") as temporary:
        stage = Path(temporary)
        aligned.save(stage / image_name)
        Image.fromarray(overlap.astype(np.uint8) * 255).save(stage / mask_name)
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


def register(reference: Path, candidate: Path, out: Path, *, max_shift: Optional[int] = None,
             reference_mask: Optional[Path] = None, candidate_mask: Optional[Path] = None,
             apply_transform: Optional[Path] = None) -> dict:
    """Estimate or replay a conservative integer translation without resizing or wrapping."""
    ref, cand = load_image(reference), load_image(candidate)
    if ref.size != cand.size:
        raise ValueError(f"Registration requires equal image sizes: {ref.size} vs {cand.size}.")
    rm, cm = _mask(reference_mask, ref.size), _mask(candidate_mask, ref.size)
    shift_cap = min(512, max(1, min(ref.size) // 2))
    if max_shift is not None and (type(max_shift) is not int or not 1 <= max_shift <= shift_cap):
        raise ValueError(f"max_shift must be an integer in [1, {shift_cap}].")
    if apply_transform is not None:
        if max_shift is not None:
            raise ValueError("max_shift cannot be used when applying a transform.")
        report, aligned, overlap = _replay(apply_transform, ref, cand, rm, cm)
        return _publish(out, report, ref, cand, aligned, overlap)
    radius = min(64, math.floor(0.10 * min(ref.size))) if max_shift is None else max_shift
    smaller_support = min(int(rm.sum()), int(cm.sum()))
    guard = {"checked": False, "max_shift": min(2 * radius, 512, min(ref.size) // 2),
             "outside_offset": None, "outside_score": None, "outside_margin": None,
             "overlap_pixels": None, "conflict": False}
    insufficient = smaller_support < 512 or min(ref.size) < 8
    if insufficient:
        offset, score, identity, runner, std_a, std_b, tiles = (0, 0), -1.0, -1.0, None, 0.0, 0.0, []
    else:
        offset, score, identity, runner, _, std_a, std_b, ref_levels, cand_levels = _estimate(ref, cand, rm, cm, radius)
        ref_signal, cand_signal = ref_levels[0][1], cand_levels[0][1]
        tiles = _tiles(ref_signal, cand_signal, rm, cm, offset)
    aligned, overlap = _shift(cand, rm, cm, *offset)
    count = int(overlap.sum())
    fraction = count / smaller_support
    runner_score = runner[1] if runner is not None else None
    margin = score - runner_score if runner_score is not None else None
    agreeing = [tile for tile in tiles if tile["agrees"]]
    tile_fraction = len(agreeing) / len(tiles) if tiles else 0.0
    reasons = []
    if insufficient or count < 512 or fraction < 0.70:
        reasons.append("Shared valid overlap is insufficient.")
    if min(std_a, std_b) < 0.003:
        reasons.append("The shared area lacks informative texture.")
    if score < 0.50:
        reasons.append("The best structural correlation is too low.")
    if margin is None or margin < 0.06:
        reasons.append("No uniquely separated translation peak was found.")
    if offset != (0, 0) and score - identity < 0.03:
        reasons.append("The proposed shift does not sufficiently improve on identity.")
    if offset != (0, 0) and max(map(abs, offset)) >= radius:
        reasons.append("The proposed translation reaches the search limit.")
    if (len(agreeing) < 3 or tile_fraction < 0.70 or len({t["row"] for t in agreeing}) < 2
            or len({t["column"] for t in agreeing}) < 2):
        reasons.append("Informative tiles do not confirm a common translation across the image.")
    if not reasons:
        runner = _confirm_alternative(ref_signal, cand_signal, rm, cm, offset, radius, runner)
        runner_score = runner[1] if runner is not None else None
        margin = score - runner_score if runner_score is not None else None
        if margin is None or margin < 0.06:
            reasons.append("No uniquely separated translation peak was found.")
    if not reasons:
        _outside_guard(ref_levels, cand_levels, offset, score, radius, guard)
        if guard["conflict"]:
            reasons.append("A competing translation may exist beyond the requested search limit.")
    accepted = not reasons
    status = ("already_aligned" if offset == (0, 0) else "registered") if accepted else "uncertain"
    if accepted:
        reasons.append("A distinct translation peak is supported across the shared valid area.")
    report = {
        "schema_version": 1, "method": "integer_translation", "accepted": accepted, "status": status,
        "confidence_source": "original_estimate",
        "size": list(ref.size), "max_shift": radius, "offset": {"dx": offset[0], "dy": offset[1]},
        "score": score, "identity_score": identity, "runner_up_score": runner_score, "margin": margin,
        "runner_up_offset": {"dx": runner[0][0], "dy": runner[0][1]} if runner is not None else None,
        "overlap_fraction": fraction, "overlap_pixels": count, "reasons": reasons,
        "outside_guard": guard,
        "confidence": {"reference_texture_std": std_a, "candidate_texture_std": std_b,
                       "informative_tiles": len(tiles), "agreeing_tiles": len(agreeing),
                       "tile_agreement_fraction": tile_fraction, "tiles": tiles},
        "fingerprint": _fingerprint(ref, rm, cm, overlap),
    }
    return _publish(out, report, ref, cand, aligned, overlap)
