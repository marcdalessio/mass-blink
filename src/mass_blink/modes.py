"""Appearance, shape, palette, texture and tonal comparison features."""

import numpy as np

MODES = ("pixel", "structure", "color", "detail", "composition", "lighting")


def _box_axis(array: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """A normalized one-dimensional box filter, preserving the image shape."""
    widths = [(0, 0)] * array.ndim
    widths[axis] = (radius, radius)
    padded = np.pad(array, widths, mode="reflect")
    sums = np.cumsum(padded, axis=axis, dtype=np.float64)
    widths[axis] = (1, 0)
    sums = np.pad(sums, widths)
    window = 2 * radius + 1
    end = [slice(None)] * array.ndim
    start = end.copy()
    end[axis] = slice(window, None)
    start[axis] = slice(None, -window)
    return ((sums[tuple(end)] - sums[tuple(start)]) / window).astype(np.float32)


def _filtered(array: np.ndarray, radius: int) -> np.ndarray:
    # Two separable box passes approximate a smooth Gaussian at constant
    # cost per pixel and need no dependency beyond NumPy.
    for _ in range(2):
        array = _box_axis(_box_axis(array, radius, 0), radius, 1)
    return array


def smooth(array: np.ndarray, valid: np.ndarray, radius: int) -> np.ndarray:
    """Blur only included pixels, without importing masked content at the rim."""
    if valid.all():
        return _filtered(array, radius)
    mask = valid.astype(np.float32)
    weights = _filtered(mask, radius)
    if array.ndim == 3:
        mask = mask[..., None]
        weights = weights[..., None]
    total = _filtered(array * mask, radius)
    return np.divide(total, weights, out=np.zeros_like(total), where=weights > 1e-6)


def _lab(rgb: np.ndarray) -> np.ndarray:
    """Convert normalized sRGB to CIE L*a*b* under standard D65 white."""
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    transform = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ], dtype=np.float32)
    xyz = linear @ transform.T / np.array([0.95047, 1, 1.08883], dtype=np.float32)
    delta = 6 / 29
    transformed = np.where(xyz > delta ** 3, np.cbrt(xyz), xyz / (3 * delta ** 2) + 4 / 29)
    x, y, z = np.moveaxis(transformed, -1, 0)
    return np.stack((116 * y - 16, 500 * (x - y), 200 * (y - z)), axis=-1)


def _contrast_response(luma: np.ndarray, valid: np.ndarray, radius: int) -> np.ndarray:
    """Center-surround structure normalized by its local tone contrast."""
    low = smooth(luma, valid, radius)
    surround = smooth(low, valid, 3 * radius)
    variance = smooth(low ** 2, valid, 3 * radius) - surround ** 2
    contrast = np.sqrt(np.maximum(variance, 0))
    return np.tanh((low - surround) / (contrast + 0.035))


def _normalize_tones(luma: np.ndarray, valid: np.ndarray) -> np.ndarray:
    low, high = np.percentile(luma[valid], (5, 95))
    return np.clip((luma - low) / max(float(high - low), 0.1), 0, 1)


def _distance(first: np.ndarray, second: np.ndarray, scale: float = 1.0) -> np.ndarray:
    return np.clip(np.abs(first - second) * scale, 0, 1)


def _chroma_distance(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    return np.clip(np.linalg.norm(first - second, axis=-1) / 100, 0, 1)


def _structure(reference, candidate, valid, small, medium, broad, _largest):
    # Suppress leaf/brush texture at the fine scale, while comparing the
    # intermediate-scale tonal forms as well as local contour contrast.
    contour_radius = 2 * small
    fine = _distance(_contrast_response(reference, valid, contour_radius),
                     _contrast_response(candidate, valid, contour_radius), 0.5)
    ref_form = _normalize_tones(smooth(reference, valid, medium), valid)
    cand_form = _normalize_tones(smooth(candidate, valid, medium), valid)
    form = _distance(ref_form, cand_form)
    return {"contour_contrast": fine, "regional_form": form}, (0.45, 0.55)


def _color(reference, candidate, valid, small, medium, broad, _largest):
    local = _chroma_distance(smooth(reference, valid, small),
                             smooth(candidate, valid, small))
    palette = _chroma_distance(smooth(reference, valid, broad),
                               smooth(candidate, valid, broad))
    return {"local_chroma": local, "broad_palette": palette}, (0.7, 0.3)


def _detail(reference, candidate, valid, small, medium, broad, _largest):
    ref_detail = reference - smooth(reference, valid, small)
    cand_detail = candidate - smooth(candidate, valid, small)
    edges = _distance(ref_detail, cand_detail, 2.5)
    texture = _distance(smooth(np.abs(ref_detail), valid, medium),
                        smooth(np.abs(cand_detail), valid, medium), 4.0)
    return {"fine_detail": edges, "texture_energy": texture}, (0.65, 0.35)


def _composition(reference, candidate, valid, small, medium, broad, largest):
    # Normalize after smoothing so fine texture cannot set the tonal range.
    ref_masses = _normalize_tones(smooth(reference, valid, broad), valid)
    cand_masses = _normalize_tones(smooth(candidate, valid, broad), valid)
    ref_balance = _normalize_tones(smooth(reference, valid, largest), valid)
    cand_balance = _normalize_tones(smooth(candidate, valid, largest), valid)
    masses = _distance(ref_masses, cand_masses)
    balance = _distance(ref_balance, cand_balance)
    return {"tonal_mass": masses, "broad_balance": balance}, (0.65, 0.35)


def _lighting(reference, candidate, valid, small, medium, broad, _largest):
    local = _distance(smooth(reference, valid, medium),
                      smooth(candidate, valid, medium))
    broad_tone = _distance(smooth(reference, valid, broad),
                           smooth(candidate, valid, broad))
    return {"apparent_shading": local, "broad_luminance": broad_tone}, (0.6, 0.4)


_FEATURES = {
    "structure": _structure,
    "color": _color,
    "detail": _detail,
    "composition": _composition,
    "lighting": _lighting,
}


def feature_residuals(reference: np.ndarray, candidate: np.ndarray, valid: np.ndarray,
                      mode: str, tolerance: float) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Return mode-specific residuals and their weighted, tolerance-adjusted score.

    Radius choices are expressed relative to image size so the behavior scales
    with resolution. All modes preserve the fixed spatial alignment of the inputs.
    """
    short = min(valid.shape)
    scales = tuple(max(1, round(short / divisor)) for divisor in (150, 50, 12, 5))
    ref_lab = _lab(reference)
    cand_lab = _lab(candidate)
    if mode == "color":
        first, second = ref_lab[..., 1:], cand_lab[..., 1:]
    else:
        first, second = ref_lab[..., 0] / 100, cand_lab[..., 0] / 100
    features, weights = _FEATURES[mode](first, second, valid, *scales)
    cutoff = tolerance / 255
    components = {
        label: np.maximum(values - cutoff, 0) / (1 - cutoff) * valid
        for label, values in features.items()
    }
    heat = sum(weight * values for weight, values in zip(weights, components.values()))
    return heat, components
