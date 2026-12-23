# Real website benchmark

The test used an isolated copy of a real artist's portfolio website, rendered with Chromium at real desktop and mobile viewport sizes. Images and fonts were fully loaded. Six CSS defects affecting the wall color, catalogue padding and heading, mobile spacing, and journal layout were seeded in the candidate copy.

The reference screenshots were taken from the original local site. Repeated unchanged captures were byte-identical across the four initial views. Codex used the reports, screenshots and candidate CSS to make grouped repairs. The setup was controlled and the defect categories were known to the testing agent. This measures recovery toward a known design.

## Scores (lower is better)

| View | Before | First proposal | Second proposal | Final | Regions per comparison |
|---|---:|---:|---:|---:|---:|
| home-desktop | 0.103232 | 0.009501 | 0.000000 | 0.000000 | 1,297 |
| home-mobile | 0.071353 | 0.044161 | 0.044161 | 0.000000 | 1,332 |
| journal-desktop | 0.034584 | 0.034617 | 0.034617 | 0.000000 | 1,297 |
| landscapes-desktop | 0.063018 | 0.000000 | 0.000000 | 0.000000 | 1,297 |
| Mean (equal weight per view) | 0.068047 | 0.022070 | 0.019694 | 0.000000 | 5,223 total |

The first proposal fixed the wall color but the home desktop gate flagged a worst local regression of 0.02661, above its 0.02 limit, due to the already misaligned enquiry button. The journal's score also rose slightly. The second proposal fixed the catalogue card and retained the wall correction, but the small journal regression still failed the per-view gate. The final grouped repair passed all four gates against the initial candidate and restored exact image equality.

Three additional views were then captured for validation. All three were byte-identical to their original reference captures, with zero discrepancy even at tolerance 0. Gallery opening and closing passed at the tablet size.

## Throughput

- 100 image comparisons across the four actual views.
- 130,575 overlapping local regions evaluated.
- 11.39 seconds of image loading and multiscale comparison.
- 11,465 regional comparisons per second.
- Median full image comparison 0.136 seconds.

Chromium captures and output artifact generation take additional time. The 100-comparison benchmark excludes both. A complete four-screen candidate evaluation analyzed 5,223 regions in about 1.2 seconds with annotated image and GIF output, while a four-screen gate with the previous image set took around 1.5–1.8 seconds. These timings are specific to this machine and image sizes.


## Scope

The experiment demonstrates iterative correction against a known reference with shared underlying assets. The six errors were seeded, their categories were known to the testing agent, and the original source was used to generate the reference. The results are specific to this controlled trial. Broader design tasks, independent implementations and varied rendering environments require further evaluation.

The [included synthetic demo](../examples/demo.py) provides a reproducible example of both a successful correction and a rejected local regression.
