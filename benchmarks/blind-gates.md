# Blind gate benchmark

The edit gate must accept useful repairs while withholding edits that introduce local discrepancies. A large global improvement can conceal damage to a small area. This experiment compares the published 0.1.0 gate policy with the new policy on independently generated, labelled raster triples.

## Results

| Measure | Published gate | New gate |
|---|---:|---:|
| Standard holdout harmful edits withheld | 13/32 (40.6%) | 32/32 (100%) |
| Standard holdout benign edits accepted | 20/28 (71.4%) | 28/28 (100%) |
| Textured / high-DPR stress holdout harmful edits withheld | 13/32 (40.6%) | 31/32 (96.9%) |
| Textured / high-DPR stress holdout benign edits accepted | 17/28 (60.7%) | 27/28 (96.4%) |
| Complete small repairs accepted, both holdouts | 0/16 | 16/16 |
| Neutral repeats or capture variations with a false safety flag | 0/8 | 0/8 |
| Harm location contained in a top-three region, both holdouts | 40/64 | 57/64 |
| Best top-three region with IoU ≥ 0.25, both holdouts | 12/64 | 56/64 |

Across the two disjoint 64-case holdouts, the new gate withheld 63 of 64 harmful edits and accepted 55 of 56 benign edits. Of the 63 harmful edits withheld, 26 were hard rejections and 37 required review. Review is a request to examine the evidence before automatic acceptance. It is not a classification of artistic or functional quality.

The complete-small-repair total combines the eight `tiny_complete_fix` standard cases and the eight `complete_small_fix` stress cases from the recorded per-case results. The frozen evaluator's narrower `tiny_complete_repairs` summary field counts only the former category, so the stress summary retains zero in that field.

The standard holdout used original raster UI and graphic scenes. The separate stress holdout used eight new procedural scene families with multiscale textures, anti-aliased glyphs and curves, gradients, 1×/2×/3× rendering resolutions, localized and diffuse discrepancies, and small or border-adjacent masks. The same frozen policy was evaluated on both.

## Method

- An independent fixture-building agent generated 24 development examples and 64 hidden standard holdout cases from disjoint scene templates. Each labelled triple contains a target, a before image and a proposed after image. Labels and harm bounds follow deliberate generating edits.
- The first iteration was developed on the 24 development cases. The final candidate introduced exact completion, a lower default progress floor, separate dense worsening and a pixel-mode micro check for compact worsening in a previously uniform residual area. The development cases and previous probes were used for threshold selection.
- The decision policy, code hashes and evaluation rules were recorded before accessing the holdout. The standard holdout was evaluated once at default thresholds. The independently generated stress holdout was evaluated afterward with the same gate code and thresholds.
- Each policy receives the same current pixel residual maps, comparison masks and multiscale patch bank. The published policy is loaded from commit `3634bb9a9c4d05a7e4253fdff4e56e694d273755` and uses its original progress and regression defaults. This isolates the gate policy rather than differences in image loading, mask support or floating-point normalization.
- A harmful edit counts as withheld if `accepted` is false, including `needs_review`. Benign examples are counted as accepted only when `accepted` is true. Neutral repeats or tiny capture variations are excluded from these denominators and checked for local safety flags. The published gate has no explicit `unchanged` status.
- Localization is evaluated among harmful edits with known generating bounds. The old policy supplies up to three net-regression windows. The new policy supplies the affected-pixel bounds from up to three worsening evidence crops, prioritizing triggered checks. We report containment of the ground-truth center and best box intersection-over-union (IoU) of at least 0.25.

The preregistered targets were at least 90% harmful edits withheld, at most 5% benign edits withheld, all complete tiny repairs accepted, and no neutral safety flags. Each holdout met the applicable targets.

## Missed stress cases

The new gate accepted one mixed edit where a broadly incorrect textured region was improved but a 44 × 8 pixel area lost texture and changed tone. The old residual was locally heterogeneous, outside the micro check's design. The affected area was still present in the new worsening evidence (IoU 0.65). One legitimate partial geometric repair on an anti-aliased curved marker at 3× rendering resolution was withheld because it exceeded the original net local regression limit and the dense worsening limit. These limitations are relevant for detailed artistic and high-DPR comparisons.

Mean gate-only runtime after the two comparisons were already available was about 0.52 ms before and 13.91 ms after on the standard holdout, and 1.21 ms before and 49.40 ms after on the larger stress holdout. Timing excludes file decoding, feature/patch comparison and artifact writing. The new policy performs more arithmetic and produces additional localization data.

## Reproduction

The complete procedural generators, evaluator, protocol and recorded results are in [`gates/`](gates/). They use NumPy and Pillow. The original rendering environment used macOS system Arial, Georgia and DIN Condensed fonts. Exact antialiasing and font metrics can vary on other systems. To regenerate with the same fonts, run from the project directory:

```sh
python -m pip install .
python benchmarks/gates/generate_standard.py
python benchmarks/gates/generate_stress.py
git show 3634bb9a9c4d05a7e4253fdff4e56e694d273755:src/mass_blink/engine.py > /tmp/mass-blink-published-engine.py
python benchmarks/gates/evaluate.py --manifest benchmarks/gates/holdout_manifest.json \
  --baseline-engine /tmp/mass-blink-published-engine.py --out /tmp/holdout-results.json
python benchmarks/gates/evaluate.py --manifest benchmarks/gates/stress_holdout_manifest.json \
  --baseline-engine /tmp/mass-blink-published-engine.py --out /tmp/stress-results.json
```

The first standard generation also produces the development manifest. The [frozen protocol](gates/protocol.md), [policy snapshot hashes](gates/policy-freeze.json), [development results](gates/development-results.json), [standard holdout results](gates/holdout-results.json) and [stress holdout results](gates/stress-holdout-results.json) accompany the benchmarks. The fixture labels are generated from intended synthetic edits. These tests complement the earlier real-site repair experiment and showcase the gate's behavior on controlled examples.
