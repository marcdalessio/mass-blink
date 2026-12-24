# Mass Blink

**Automated visual comparison and correction for AI coding agents.**

Mass Blink compares a program's visual output against a reference image across hundreds of overlapping regions at multiple scales. It identifies localized discrepancies, generates visual feedback, and allows an AI agent to repeatedly refine its work while checking for unintended regressions.

**Render → Compare → Correct → Repeat**

Inspired by the blink-comparison technique used by painters and astronomers, Mass Blink runs deterministic image comparisons locally so an agent can examine thousands of regions every second. It works with web screenshots, desktop interfaces, rendered PDFs, game frames and other aligned raster images. No model or API key is required for the comparisons.

## Real website test

In the original 0.1.0 controlled trial on a local copy of a real artist's portfolio website, Codex used Mass Blink to correct six deliberately introduced CSS defects and restore a pixel-perfect match across seven desktop, tablet and mobile views.

| Measured result | Value |
|---|---:|
| Mean visual error before → after | 0.068047 → 0.000000 |
| Local regions per four-screen comparison | 5,223 |
| Regions evaluated in 100 image comparisons | 130,575 |
| Comparison benchmark time | 11.39 seconds |
| Median single-image comparison | 0.136 seconds |

The local regression gate caught unintended changes during intermediate proposals. See the [complete test results and methodology](benchmarks/website-trial.md) for per-view scores, the gate outcomes and timing scope.

A same-machine rerun with the 0.2.0 engine processed 100 comparisons of the same four website views in 11.52 seconds, evaluating 130,575 patches (about 11,337 regions per second). The published 0.1.0 engine took 12.06 seconds in that rerun. Evaluating 100 new edit gates on precomputed comparison maps took 2.68 seconds. These timings exclude browser capture, artifact writing and agent inference. See the [0.2 throughput results](benchmarks/throughput-0.2.json).

## Independent blind benchmarks

Version 0.2 improves the edit gate and introduces localized crop evidence, multi-view suites, experimental feature comparison modes, optional integer registration and explicit landmark alignment. Its pixel gate was frozen before two independent 64-case raster holdouts were evaluated, one with standard UI and graphic scenes and one with anti-aliased, textured and high-DPR scenes.

| Held-out outcome (128 cases) | Published 0.1 gate | New gate |
|---|---:|---:|
| Harmful edits withheld from automatic acceptance | 26/64 | **63/64** |
| Benign edits accepted | 37/56 | **55/56** |
| Complete small repairs accepted | 0/16 | **16/16** |
| Harm located with top-three IoU ≥ 0.25 | 12/64 | **56/64** |

See the [blind gate benchmark](benchmarks/blind-gates.md) for the frozen protocol, individual results and missed stress cases.

In two paired agent studies, visual-only and Mass Blink-assisted coding agents independently corrected original desktop and mobile fixtures and a real responsive portfolio site. The Mass Blink agent reached exact equality on both synthetic pages, while the visual-only agent reached one exact and one close match, using six screenshots each. Both agents restored all seven real-site views pixel-for-pixel, including three unseen views. The Mass Blink agent used eight screenshots compared with twelve for visual inspection alone. The [paired agent study](benchmarks/agent-trial.md) includes the method and measured errors.

A follow-up on the same synthetic pages using a lower-cost model (`gpt-6-luna`) found **91.12% less final RGB error** with Mass Blink than with visual inspection alone, using nine captures compared with eight. Both solutions retained some pixel differences. This is a separate small paired repeat with fresh agents.

## Visual examples

The Caracalla example shows a 2D photographic reference, its aligned flat-shaded 3D projection and the resulting heatmap. The second row demonstrates a controlled geometry edit, moving four nose-tip vertices by just 0.012 units laterally while keeping the camera and per-plane colors fixed. Only 768 pixels (0.23% of the 532 × 617 image) differ above the configured RGB tolerance, yet Mass Blink's highest-scoring region identifies the nose.

![Caracalla photograph, 3D projection, and a subtle synthetic nose displacement with Mass Blink heatmaps](assets/geometry-comparison.png)

In the synthetic UI example, the button is displaced by only two pixels and the card color differs from the reference by at most six RGB channel levels. Mass Blink highlights both subtle changes and verifies the corrected render.

![Reference, current UI, Mass Blink heatmap, and improved render](assets/ui-comparison.png)

## Install

Requires Python 3.9 or newer.

With [uv](https://docs.astral.sh/uv/), install the CLI into an isolated tool environment directly from GitHub:

```sh
uv tool install git+https://github.com/marcdalessio/mass-blink.git
mass-blink --version
```

Alternatively use a virtual environment and a current version of pip:

```sh
git clone https://github.com/marcdalessio/mass-blink.git
cd mass-blink
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
mass-blink --help
```

You can also run the package with `python -m mass_blink`.

## Compare a render against a target

Capture both at the same viewport, device scale and state.

```sh
mass-blink compare target.png current.png --out reports/current --blink
```

The output contains the following files.

- `report.json` — score, appearance and edge residuals, changed-pixel fraction, patch count and ranked regions with pixel coordinates and approximate discrepancy signals.
- `heatmap.png` — the current render with mismatches highlighted in red.
- `regions.png` — numbered regions that correspond to the ranked report.
- `blink.gif` — optional alternating views of target and candidate.

Use `--json` to print the same report to stdout. Set `--ignore X,Y,W,H` (repeatable) for intentional dynamic regions like a clock or rotating ad. Set `--tolerance` for render noise, expressed in RGB channel levels (default 5 of 255). A nonzero tolerance makes the comparison intentionally insensitive to small pixel variations.

The score is a normalized error in [0, 1]; lower is closer to the supplied reference. Zero means no measured residual exceeds the selected tolerance. Use `--mode pixel --tolerance 0` to verify equality of included RGB pixels. The score measures agreement with the supplied reference.

## Inspect subtle or distributed visual differences (experimental)

```sh
mass-blink inspect target.png current.png --out reports/inspection --budget 6
```

This produces a clean side-by-side overview and up to six paired detail crops at a shared zoom. The first crop prioritizes a concentrated discrepancy. Subsequent crops cover remaining changes across the image so distant document elements can be inspected. For a small UI edit, try `--budget 3`. Increase the budget up to 12 when a dense document leaves changes outside the selected crops, or set it to 0 for the overview alone.

Read `inspection.json` for paths to `overview.png`, the paired `detail-*.png` sheets and `uncovered.png`. The uncovered mask marks pixels above the selected RGB tolerance that remain outside all displayed detail crop boxes. Coverage counts refer to changed pixels in that union of boxes. They do not measure semantic correctness. An identical included image pair yields zero detail crops. This command supports the same size, tolerance, mask and ignored-rectangle options as pixel comparison; excluded pixels appear neutral in its evidence images.

Add `--measurements` to export `measurements.json` when a task needs numerical evidence. It contains changed-only RGB means, signed candidate-minus-reference RGB offsets, support counts and source-coordinate support bounds. Start with the overview and detail sheets for semantic inspection, then request measurements for questions about colour or location. The existing `compare`, `gate` and `suite` commands remain available for numerical similarity and regression decisions.

In a fresh exploratory holdout of 12 hard UI changes, the original pair yielded 2 clean identifications. Legacy three-crop and adaptive three-crop evidence each yielded 7, with adaptive selection using 15% fewer rendered pixels on changed cases. Six adaptive crops yielded 8, though the extra correct answer received identical evidence to the three-crop condition. The 12 dense document comparisons showed a small, uncertain recall improvement with a six-crop cap. See the [complete adaptive evidence study](benchmarks/adaptive-inspection.md). These are selected examples and a single run per condition.

## Comparison modes (experimental)

The default `--mode pixel` preserves the original screenshot residual comparison. For approximately matching images, choose a signal that reflects the kind of agreement you need.

| Mode | Measures | Useful for |
|---|---|---|
| `structure` | Locally normalized luminance contours and intermediate-scale tonal forms | Shapes, proportions and spatial layout when fine texture differs |
| `color` (or `colour`) | Local and broad CIE Lab chroma differences | Palette and hue/chroma relationships while suppressing lightness differences |
| `detail` | High-frequency lightness residuals and local texture energy | Fine details, edges and brush texture |
| `composition` | Large smoothed tonal masses and relative balance, normalized for global exposure | Broad value arrangement and composition |
| `lighting` | Medium- and large-scale CIE Lab lightness differences | Apparent shading and tonal differences, including exposure |

For a reference photograph and an aligned painting, run:

```sh
for mode in structure color detail composition lighting; do
  mass-blink compare reference.png painting.png --mode "$mode" --out "reports/painting-$mode"
done
```

All modes require matching pixel dimensions and a shared view/crop. Align photographs and paintings first if the framing, camera angle or perspective differs. With `--mask overlap.png`, white or light-gray pixels (128–255) include a region and dark pixels exclude it, which is useful when an aligned reference covers only part of the painting. Masked pixels are excluded from both the patch scores and multiscale feature smoothing. Combine masks with `--ignore` as appropriate. See the [painting and photograph development benchmark](benchmarks/painting-modes.md) for mode selection and limitations.

Each mode retains the original RGB measurements in the JSON report and includes its own component scores. The mode score and heatmap describe the selected signal. The tolerance is applied to normalized feature residuals in feature modes; it retains its RGB-channel meaning in pixel mode. Scores are useful for comparing successive candidates in the same mode with identical settings; score scales differ between modes.

The feature modes suppress some irrelevant differences through spatial smoothing and tone normalization. They still measure visual discrepancy between raster images. Structure comparisons respond to larger changes in apparent form; the lighting mode measures image lightness and shading, which may also reflect pigment, material or artistic choices. The painting's fine brush texture may be intentionally different from a photograph. Use the signals to inform visual critique alongside human judgment.

## Optional image registration (experimental)

When two same-size images share a view but have an unintentional global translation, attempt an alignment before performing a local comparison.

```sh
mass-blink register reference.png candidate.png --max-shift 32 --out reports/alignment --json
```

Registration estimates an integer candidate-to-reference offset in pixels using masked luminance structure correlation at multiple resolutions. Positive `dx` and `dy` move the candidate right and down. The resulting image preserves the original included candidate pixel values without scaling, interpolation or wrapping. The companion overlap mask includes only pixels observed in both images.

Inspect `registration.json` and its linked preview. An accepted `registered` or `already_aligned` report includes `artifacts.aligned`, `artifacts.overlap`, and an immutable `artifacts.report`, with paths relative to the output directory. Compare the aligned candidate using the overlap mask, for example:

```sh
mass-blink compare reference.png reports/alignment/runs/RUN_ID/aligned.png \
  --mask reports/alignment/runs/RUN_ID/overlap.png --mode structure --out reports/form
```

If the best shift is ambiguous, has insufficient valid overlap, lacks spatial agreement or has a competing match, registration returns `uncertain` with diagnostic artifacts and exit code 1. Its proposed image and mask are named separately. Confidence is a heuristic based on structural evidence. Repeated patterns, large movement, changes to scale or rotation, and substantially different images can produce uncertain or incorrect estimates. The default displacement limit is 10% of the shorter image dimension, capped at 64 pixels. An explicit `--max-shift` may be at most 512 pixels or half of the shorter dimension. Tiny search limits may leave insufficient evidence to certify a distinct alignment. Optional `--reference-mask` and `--candidate-mask` flags apply inclusion masks in their respective original image coordinates.

When evaluating an edit, freeze the initial accepted transform and reuse it for later captures. Re-estimating each time can obscure a new positioning discrepancy.

```sh
mass-blink register reference.png revised.png \
  --apply-transform reports/alignment/registration.json --out reports/revised-alignment
```

Supply the same registration masks if they were used initially. Replay verifies the unchanged reference, image dimensions, masks, and overlap, then applies the saved integer offset without estimating a new one. Its `applied` report carries inherited diagnostics and links the source report digest. The immutable per-run report remains available even if a later command updates `registration.json`.

Use registration only when removing a global translation is appropriate for the task. For exact screenshot reproduction, preserve the original coordinate system whenever element positioning matters. More complex changes in framing, camera angle, perspective, scale or artistic form require their own alignment or visual assessment. See the [blind registration benchmark](benchmarks/registration.md) for evaluated coverage, uncertainty and limitations.

## Align different framing with matching landmarks (experimental)

When a reference and candidate have different framing, resolution or rotation, manually identified landmarks can specify their shared coordinate system. The `landmarks` command fits one similarity transform (translation, rotation and uniform scale) from at least three well-spread point pairs supplied by an artist or agent. It permits different image dimensions. It checks landmark spread, orientation and reprojection errors before accepting a fit.

For example, the following point file describes four correspondences from a 400 × 300 candidate to an 800 × 600 reference, using native image pixel centers with `(0,0)` at the top-left pixel.

```json
{
  "schema_version": 1,
  "points": [
    {"candidate": [20, 20], "reference": [40, 40]},
    {"candidate": [360, 20], "reference": [720, 40]},
    {"candidate": [20, 260], "reference": [40, 520]},
    {"candidate": [360, 260], "reference": [720, 520]}
  ]
}
```

```sh
mass-blink landmarks reference.png candidate.png --points points.json \
  --out reports/landmarks --json
```

![Matching landmarks align an original synthetic pigment chart to a rotated reference view](assets/landmark-registration.png)

An accepted report links the candidate resampled into the reference coordinates, a conservative shared-valid overlap mask, the preview and an immutable `registration.json`. It records the fitted matrix, the landmark reprojection errors and the coverage. The candidate is resampled with bilinear interpolation; the overlap mask excludes boundaries or masked neighborhoods with insufficient valid support. Pass the resulting aligned image and mask to a comparison mode suitable for the task. `--reference-mask` and `--candidate-mask` support separate input inclusion masks.

As with integer registration, freeze the initial accepted transform for an iterative edit loop.

```sh
mass-blink landmarks reference.png revised.png \
  --apply-transform reports/landmarks/registration.json --out reports/revised-landmarks
```

The command evaluates whether the supplied correspondences agree with a single oriented similarity. It cannot verify that the chosen landmarks are semantically correct. Use stable correspondences across the shared view, and assess local differences separately. Perspective, shear, reflection and nonrigid differences may require a different alignment approach. See the [blind landmark benchmark](benchmarks/landmarks.md) for known-transform recovery, unsafe fits and conservative-mask verification.

## Check whether an edit actually helped

```sh
mass-blink gate target.png before.png after.png --out reports/edit
```

A proposed edit passes when the global score improves by at least `--min-improvement` (default 0.00001), the net regression of every overlapping patch stays within `--max-local-regression` (default 0.02), and the additional worsening checks pass. An edit that moves an imperfect render to zero residual, or newly crosses an explicit `--target-score` ceiling, may pass even when its global gain is tiny. Local safety limits still apply.

Large corrections can conceal fresh damage in an already incorrect area. The gate records increases in residual separately from decreases. It checks concentrated worsening using a 3 × 3 neighborhood and, in pixel mode, scans overlapping 8 × 8 windows for new discrepancies in a previously uniform residual area. Set `--max-local-worsening` (default 0.02) to adjust these checks. If an extra check fails while the global score and net local regression pass, the edit requires review. The earlier net-regression policy is available for comparison with `--legacy-gate`, which disables the two additional safety checks while retaining the current progress and target rules.

The JSON `accepted` field indicates whether automatic acceptance is appropriate. `status` explains the outcome.

| Status | Meaning |
|---|---|
| `finished` | The edit newly reached zero residual or the configured target and passed the safety checks. |
| `improved` | The required progress and safety checks passed. |
| `needs_review` | One of the extra local-worsening checks found a potentially harmful change. Inspect its evidence. |
| `rejected` | The global error increased, a net local regression exceeded its limit, or the absolute target ceiling was missed. |
| `unchanged` | The selected residual map remains unchanged. This may pass if `--min-improvement 0` is set and all other limits pass. |
| `stalled` | The edit changed the residual map but did not make sufficient progress. |

Pass the same `--mode` and optional `--mask` for iterative non-pixel comparisons, for example:

```sh
mass-blink gate reference.png painting-before.png painting-after.png \
  --mode structure --mask overlap.png --out reports/form-edit
```

The gate writes `gate.json`, the complete before/after comparison artifacts and up to three zoomed **target / before / after** crops of the most improved and worsened regions. Each crop is linked from `evidence` in the gate report. Its metadata includes the analysis window, affected-pixel bounds, crop coordinates, and signed mean RGB and CIE L* changes relative to the target on the affected pixels. Negative L* means darker than the target. An agent can examine the evidence before choosing how to modify the rendering code.

In this synthetic example, a broad correction nearly eliminates the global error but introduces a faint 4 × 3 pixel mark. The gate requests review and supplies a magnified crop of the mark.

![A corrected weather dashboard with a new subtle gray mark and Mass Blink's zoomed evidence](assets/local-regression-evidence.png)

The extra safety checks are heuristics. A meaningful shift or a deliberate new difference can require review. The pixel micro check evaluates fully included 8 × 8 windows with at least eight worsening pixels and a locally uniform pre-edit residual context. Very small defects, masked edges, and textured or already irregular residual areas can escape this check. Raw worsening regions remain available independently of the safety verdict.

For regression testing against an unchanged baseline, use explicit thresholds:

```sh
mass-blink compare baseline.png new.png \
  --max-score 0.005 --max-patch-score 0.035 --out reports/ci
```

Exit code **0** indicates a passed comparison or accepted edit, **1** indicates a failed threshold or an edit requiring attention, and **2** indicates invalid inputs or an operational error. Without thresholds, `compare` reports differences without failing. `--json` returns a structured error on invalid inputs.

## Protect multiple views and UI states

An agent often fixes a desktop layout while risking changes to its mobile version, another page, or a previously correct feature. The `suite` command checks each view independently. Create `views.json` in the directory containing the screenshots.

```json
{
  "schema_version": 1,
  "defaults": {"tolerance": 5, "max_local_worsening": 0.02},
  "views": [
    {
      "id": "desktop",
      "role": "improve",
      "reference": "desktop-target.png",
      "before": "desktop-before.png",
      "after": "desktop-after.png"
    },
    {
      "id": "mobile",
      "role": "preserve",
      "before": "mobile-before.png",
      "after": "mobile-after.png",
      "max_score": 0.0001,
      "max_patch_score": 0.02
    }
  ]
}
```

```sh
mass-blink suite views.json --out reports/views --json
```

`improve` views use the edit gate against their own reference. An unchanged view can be neutral in a successful suite if another view improves, all safety checks pass and any configured target is met. Its suite entry lists the waived `global_improvement` check. `preserve` views use their before image as the reference and enforce explicit global, patch and worsening limits. A suite with only preservation checks passes if all views stay within their ceilings. Any rejected or review-required view blocks automatic acceptance of the entire suite.

All input paths resolve relative to the manifest. Each view accepts its own comparison mode, tolerance, `mask` path, `ignore` rectangles and applicable thresholds. Defaults can set shared options. View IDs must be unique and contain letters, numbers, hyphens or underscores. `max_local_worsening: null` disables the additional worsening checks for a view. Every completed run writes an independent artifact directory and atomically updates `suite.json` with the aggregate decision and paths to the per-view reports and evidence crops.

## Coding agents

Mass Blink deliberately accepts files as input so any agent can capture renders using tools it already has. It can be used as part of a feedback loop with Codex, Claude Code, or any other agent that can run commands and modify code.

Give the agent [this skill](skills/mass-blink/SKILL.md) as a workflow, or use these instructions:

1. Capture the target and current state at matching dimensions. Preserve the current capture as the initial baseline.
2. Run `mass-blink compare` for a score, or `mass-blink inspect --budget 3` with the target and current captures to get paired detail crops. Read the whole pair and details to locate the responsible component or rendering code; expand the inspection budget if necessary.
3. Make a small, reversible correction and recapture the same state.
4. Run `mass-blink gate` using the target, last accepted capture and new capture. Use `mass-blink suite` when several viewports or states must be protected.
5. Inspect the crop evidence for improvements and any review-required areas. Recheck functionality and other relevant viewports before declaring success. Stop when the requested quality bar is reached or meaningful progress stalls.

If there is no reference design, capture a baseline to detect unintended changes and evaluate requested visual improvements against the user's design requirements. An image-difference score alone cannot define what a better design looks like.

Install the CLI in the agent's environment first. The [`mass-blink` skill](skills/mass-blink/SKILL.md) contains the visual correction workflow. You can install it with the [open Skills CLI](https://github.com/vercel-labs/skills) (requires Node.js 22.20 or newer):

```sh
# Claude Code
npx skills add marcdalessio/mass-blink --skill mass-blink -a claude-code -g

# Codex
npx skills add marcdalessio/mass-blink --skill mass-blink -a codex -g
```

Omit `-g` to install for the current project instead of your user account. You can also copy the `skills/mass-blink` folder into an agent's skill directory manually. Other agents can read the same Markdown workflow.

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

Mass Blink assumes aligned, same-size renders and composites transparent pixels onto white. Pixel comparison uses RGB channel values; feature modes use luminance or CIE Lab signals depending on the selected mode. An agent supplies the target and controls the source edits. Stable fonts, animation, time, responsive state and rendering environment improve repeatability. Calibrate thresholds with representative examples for your application.

Inspired by automated multiscale blink comparison used in planar portrait reconstruction, where local visual agreement and independent geometric checks jointly guide revisions.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

MIT licensed.
