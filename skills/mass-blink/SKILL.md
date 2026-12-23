---
name: mass-blink
description: Compare screenshots or other rendered images against a reference, locate visual discrepancies, and validate iterative visual corrections or visual regressions with the Mass Blink CLI.
---

Use the `mass-blink` CLI when an implementation has a reference image or needs a visual regression check. The package must be installed in the working environment. If the executable is unavailable, try `python -m mass_blink --help` or install from the package checkout in an appropriate environment.

## Visual correction loop

- Capture a target and initial implementation at the same pixel dimensions, viewport, device scale and UI state. Use the existing screenshot or render tools for the project. Make captures stable, including fonts, scroll position and animation state.
- Run `mass-blink compare target.png current.png --out reports/current --json`. Read the ranked region boxes, each expressed as [x, y, width, height], and inspect `regions.png` or `heatmap.png`. Treat signal labels as evidence about residuals, then inspect the relevant code.
- Make a focused correction and capture a fresh render.
- Run `mass-blink gate target.png current.png revised.png --out reports/revision --json`. A successful gate has exit code 0 and `accepted: true`. Inspect the largest local regressions when a gate rejects. Revise or undo only your own unsuccessful changes, preserving the user's edits.
- Use the most recently accepted render as `current.png` for the next iteration. Keep the target and comparison settings fixed. Stop when the requested match is reached or further useful progress stalls.
- Independently verify functionality, accessibility where relevant, and other requested viewports. A score measures similarity to the supplied reference.

Use `--ignore X,Y,W,H` for intentional changing areas identified from the task. Use the same masks and tolerance across iterations. For an unchanged-baseline test use `compare --max-score 0.005 --max-patch-score 0.035` as starting thresholds and adjust for the application's calibrated noise and meaningful differences.

Use a supplied design target when available. If there is no target, a baseline comparison can reveal unintended changes, and the user's requirements and visual inspection guide intentional improvements.
