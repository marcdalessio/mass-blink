# Mass Blink

**Automated visual comparison and correction for AI coding agents.**

Mass Blink compares a program's visual output against a reference image across hundreds of overlapping regions at multiple scales. It identifies localized discrepancies, generates visual feedback, and allows an AI agent to repeatedly refine its work while checking for unintended regressions.

**Render → Compare → Correct → Repeat**

Inspired by the blink-comparison technique used by painters and astronomers, Mass Blink runs deterministic image comparisons locally so an agent can examine thousands of regions every second. It works with web screenshots, desktop interfaces, rendered PDFs, game frames and other aligned raster images. No model or API key is required for the comparisons.

## Real website test

In a controlled trial on a local copy of a real artist's portfolio website, Codex used Mass Blink to correct six deliberately introduced CSS defects and restore a pixel-perfect match across seven desktop, tablet and mobile views.

| Measured result | Value |
|---|---:|
| Mean visual error before → after | 0.068047 → 0.000000 |
| Local regions per four-screen comparison | 5,223 |
| Regions evaluated in 100 image comparisons | 130,575 |
| Comparison benchmark time | 11.39 seconds |
| Median single-image comparison | 0.136 seconds |

The local regression gate caught unintended changes during intermediate proposals. See the [complete test results and methodology](benchmarks/website-trial.md) for per-view scores, the gate outcomes and timing scope.

## Visual examples

The Caracalla example shows a 2D photographic reference, its aligned flat-shaded 3D projection and the resulting heatmap. The second row demonstrates a controlled geometry edit, moving four nose-tip vertices by just 0.012 units laterally while keeping the camera and per-plane colors fixed. Only 768 pixels (0.23% of the 532 × 617 image) differ above the configured RGB tolerance, yet Mass Blink's highest-scoring region identifies the nose.

![Caracalla photograph, 3D projection, and a subtle synthetic nose displacement with Mass Blink heatmaps](assets/geometry-comparison.png)

In the synthetic UI example, the button is displaced by only two pixels and the card color differs from the reference by at most six RGB channel levels. Mass Blink highlights both subtle changes and verifies the corrected render.

![Reference, current UI, Mass Blink heatmap, and improved render](assets/ui-comparison.png)

## Install

Requires Python 3.9 or newer.

```sh
git clone https://github.com/marcdalessio/mass-blink.git
cd mass-blink
python -m pip install .
mass-blink --help
```

You can also run the package with `python -m mass_blink`.

## Compare a render against a target

Capture both at the same viewport, device scale and state.

```sh
mass-blink compare target.png current.png --out reports/current --blink
```

The output contains:

- `report.json` — score, appearance and edge residuals, changed-pixel fraction, patch count and ranked regions with pixel coordinates and approximate discrepancy signals.
- `heatmap.png` — the current render with mismatches highlighted in red.
- `regions.png` — numbered regions that correspond to the ranked report.
- `blink.gif` — optional alternating views of target and candidate.

Use `--json` to print the same report to stdout. Set `--ignore X,Y,W,H` (repeatable) for intentional dynamic regions like a clock or rotating ad. Set `--tolerance` for render noise, expressed in RGB channel levels (default 5 of 255).

The score is a normalized error in [0, 1]; lower is closer to the supplied reference. Zero is an exact match within the configured tolerance. The score measures agreement with the supplied reference.

## Check whether an edit actually helped

```sh
mass-blink gate target.png before.png after.png --out reports/edit
```

A proposed edit passes when the global score improves by at least the configured minimum and no overlapping patch regresses beyond the local limit. Set these independently using `--min-improvement` and `--max-local-regression`. Optionally add `--target-score` to require an absolute final score.

The gate writes `gate.json` and the complete before/after comparison artifacts. Its JSON includes the largest local regressions, with coordinates and their old and new scores. It evaluates an edit; the calling agent manages code changes and decides whether to retain, revise or undo its own patch.

For regression testing against an unchanged baseline, use explicit thresholds:

```sh
mass-blink compare baseline.png new.png \
  --max-score 0.005 --max-patch-score 0.035 --out reports/ci
```

Exit codes: **0** for success or a passed comparison, **1** for a failed threshold or rejected edit, **2** for invalid inputs or an operational error. Without thresholds, `compare` reports differences without failing.

## Coding agents

Mass Blink deliberately accepts files as input so any agent can capture renders using tools it already has. It can be used as part of a feedback loop with Codex, Claude Code, or any other agent that can run commands and modify code.

Give the agent [this skill](skills/mass-blink/SKILL.md) as a workflow, or use these instructions:

1. Capture the target and current state at matching dimensions. Preserve the current capture as the initial baseline.
2. Run `mass-blink compare`. Read the ranked regions, inspect the screenshots and locate the responsible component or rendering code.
3. Make a small, reversible correction and recapture the same state.
4. Run `mass-blink gate` using the target, last accepted capture and new capture.
5. Inspect reported regressions and keep useful changes. Recheck functionality and other relevant viewports before declaring success. Stop when the requested quality bar is reached or meaningful progress stalls.

If there is no reference design, capture a baseline to detect unintended changes and evaluate requested visual improvements against the user's design requirements. An image-difference score alone cannot define what a better design looks like.

For Codex, install the package in the agent's environment and copy the `skills/mass-blink` folder into your Codex skills directory. The instructions are portable to agents that support Markdown workflows.

## Try it without screenshots of your own

```sh
python examples/demo.py
mass-blink compare examples/generated/target.png examples/generated/before.png --out reports/demo --blink
mass-blink gate examples/generated/target.png examples/generated/before.png examples/generated/after.png --out reports/improvement
mass-blink gate examples/generated/target.png examples/generated/before.png examples/generated/regression.png --out reports/regression
```

The first gate should accept an improvement; the second should reject a visually disruptive edit even when the average score improves.


An independent mechanical fixture example can also be generated locally:

```sh
python examples/geometry_demo.py
mass-blink compare examples/generated/geometry-target.png examples/generated/geometry-candidate.png --out reports/geometry
```

## How it works

The engine builds an RGB appearance residual, a local color-gradient residual and a changed-pixel mask. Four overlapping patch scales (roughly halves, quarters, eighths and sixteenths of the image dimensions) use summed-area tables to compute regional scores efficiently. Region boxes are ranked using discrepancy density and affected area, and overlapping results are suppressed for the repair checklist. The gate examines the complete patch bank, including regions beyond the top results.

The signal labels `edge_or_detail`, `color_or_fill` and `mixed` are heuristic descriptions of the measured residual. They do not prove which code, component or artistic choice caused a difference.

The initial release assumes aligned, same-size renders, composites transparent pixels onto white, and uses RGB values rather than a perceptual color model. It does not infer a target from a verbal description or autonomously edit source code. Stable fonts, animation, time, responsive state and rendering environment improve repeatability. Calibrate thresholds with representative examples for your application.

Inspired by automated multiscale blink comparison used in planar portrait reconstruction, where local visual agreement and independent geometric checks jointly guide revisions.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

MIT licensed.
