# Paired coding-agent visual repair trial

Does Mass Blink improve an agent's own visual correction loop? Two small paired studies tested normal screenshot inspection against the same workflow with Mass Blink available. Both arms used independent `gpt-6.2-sol` coding agents at medium reasoning effort. No solver received the correct source or another solver's edits. Each had the same initial CSS, target screenshots, capture tools and repair budget.

## Original synthetic websites

An independent fixture agent created a desktop reading dashboard and a mobile workshop booking page, each with six deliberately altered CSS declarations. Each solver received the flawed page source and a target screenshot, with at most six new screenshots per task and eight minutes total. Both could inspect screenshots and edit CSS. The Mass Blink arm could additionally compare, inspect residuals and use its edit gate. The visual-only arm relied on screenshot judgment.

Each final CSS solution was independently rendered and scored using mean absolute RGB channel error (0–255). Exact match requires every RGB channel of every pixel to match the target.

| Task | Initial error | Visual-only final error | Mass Blink final error | Fresh captures, visual-only / Mass Blink |
|---|---:|---:|---:|---:|
| Desktop, 1280 × 800 | 9.391759 | 0.000000 | 0.000000 | 3 / 2 |
| Mobile, 390 × 844 | 12.541061 | 0.177268 | 0.000000 | 3 / 4 |
| Mean / total captures | 10.966410 | 0.088634 | 0.000000 | 6 / 6 |

Both agents substantially repaired the two pages. Visual inspection alone reached an exact desktop match and a close mobile match. The mean of its two per-task percentage error reductions was 99.29%. The remaining mobile differences affected 15.09% of pixels, almost all by at most five RGB channel levels. Mass Blink reached exact equality on both pages in the same total number of captures.

During the mobile repair, the Mass Blink agent accidentally enlarged part of the wordmark while correcting other CSS. The first proposed change improved the global score from 0.075139 to 0.002244 (97.0%), but the gate rejected it because of a new local discrepancy. The agent inspected the evidence crop, restored the logo, and continued to an exact result.

![Localized evidence of the accidental wordmark regression during the mobile trial](../assets/agent-logo-evidence.png)

## Real responsive website

A separate independent fixture agent copied a working artist portfolio website locally and introduced eight modest CSS changes covering typography, palette, catalogue and gallery layout, journal spacing and a mobile breakpoint. The two solvers saw four target views and were given the same maximum of five capture rounds and eight minutes. Each round captured the four visible views. Three additional viewports and pages were withheld for final scoring.

| Measure | Visual-only | Mass Blink |
|---|---:|---:|
| Exact matches, four visible views | 4/4 | 4/4 |
| Exact matches, three unseen views | 3/3 | 3/3 |
| Total solver capture rounds | 3 | 2 |
| Total solver screenshots | 12 | 8 |
| Gallery open/close interaction | Passed | Passed |

Initial equal-weight mean absolute RGB error across the seven views was 9.126810. Both arms restored an exact match on all seven independently recaptured views and changed only the stylesheet. The Mass Blink arm used one fewer complete capture round, or 33% fewer screenshots. The capture-round counts in this real-site trial are based on the saved complete round directories, corroborated by the solver reports; independent scoring captures are excluded.

## Lower-cost model follow-up

After releasing 0.2.0, we repeated the paired synthetic-page trial with two fresh instances of the lower-cost `gpt-6-luna` model at medium reasoning effort. Both received the same flawed source, targets, capture instructions and budget as the first synthetic trial. The agents operated independently and were instructed to avoid the correct source, prior results and the other arm. The released Mass Blink 0.2.0 tool was available in the treatment arm. The final CSS of both arms was independently rerendered and scored at zero tolerance.

| Task | Initial error | Visual-only final error | Mass Blink final error | Fresh captures, visual-only / Mass Blink |
|---|---:|---:|---:|---:|
| Desktop | 9.391759 | 1.794699 | 0.003611 | 4 / 4 |
| Mobile | 12.541061 | 2.957665 | 0.418625 | 4 / 5 |
| Mean / total captures | 10.966410 | 2.376182 | 0.211118 | 8 / 9 |

The Mass Blink-assisted lower-cost agent had **91.12% less final mean RGB error** than the visual-only agent, using one additional capture. The equal-weight mean error fell by 98.07% from the initial images with Mass Blink, versus 78.33% from visual inspection alone. Neither arm reached strict pixel equality. Both desktop solutions had zero pixels whose maximum RGB channel error exceeded five, but 91.47% of visual-only pixels and 0.37% of Mass Blink-assisted pixels remained nonidentical. The Mass Blink agent achieved zero default-tolerance residual on desktop, with a small nonzero independently measured strict RGB error remaining. Both arms modified only CSS.

This repeat uses the same original synthetic tasks and a different model, with one solver per arm. See the [lower-cost model metrics](ui-agent/luna-results.json) and corresponding `visual-only-luna` and `mass-blink-luna` fixture variants.

## Scope and reproducibility

The three paired solver trials cover three distinct repair tasks and eleven evaluated screenshots per arm, counting the two synthetic pages once for each model. The results demonstrate one way the tool can help agents converge and catch unintended local changes. They are a small sample, and the stronger visual-only agents were highly capable. The measured capture count is separate from total wall-clock latency or total compute cost. Real-site code and artwork remain local.

The synthetic pages and each final CSS solution are available in [`ui-agent/fixtures/`](ui-agent/fixtures/). The [synthetic metrics](ui-agent/synthetic-results.json) and [real-site aggregate and per-view metrics](ui-agent/real-site-results.json) record the independently scored outcomes. To rerender the original synthetic fixtures, install Playwright's Node package and Chromium in an appropriate local environment, then run the provided [`capture.cjs`](ui-agent/capture.cjs) with the task and variant:

```sh
node benchmarks/ui-agent/capture.cjs task-lantern reference /tmp/lantern-target.png
node benchmarks/ui-agent/capture.cjs task-lantern mass-blink /tmp/lantern-final.png
mass-blink compare /tmp/lantern-target.png /tmp/lantern-final.png --tolerance 0 --out /tmp/lantern-check
```

The study used the same local Chromium build, fonts, viewport, device scale, rendering settings and capture state for both arms. Different environments may render source fonts or antialiasing differently, so compare fresh captures made in the same environment.
