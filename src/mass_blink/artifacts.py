"""Image and JSON report artifacts shared by comparison commands."""

import json

import numpy as np
from PIL import Image, ImageDraw


def write_json(path, report):
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_compare_artifacts(result, directory, animate=False):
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
    write_json(directory / "report.json", report)
    return report
