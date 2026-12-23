# Experimental registration benchmark

The optional `register` command estimates a global integer translation between same-size images. It reports uncertainty when structural correlation, overlap, distinctness or spatial agreement is insufficient. The intended use is to remove an unintended global coordinate offset before a local comparison. An accepted transform can be replayed on later captures without re-estimating positions.

## Independent blind trials

An independent fixture agent generated image pairs with known signed shifts, varied scenes, exposure/color/style changes, masks, occlusion, repeated patterns, unsupported transforms and unrelated images. The registration implementation and confidence thresholds were developed on a separate 12-pair development set.

| Measure | First frozen holdout | Revised policy, fresh holdout |
|---|---:|---:|
| Known unique translations | 24 | 32 |
| Accepted unique translations | 22/24 | 32/32 |
| Correct to the exact pixel among accepted known translations | 22/22 | 32/32 |
| Unsafe or ambiguous pairs incorrectly accepted | 1/8 | 0/28 |
| Labelled ambiguous pairs withheld | 4/4 | 15/15 |
| Pixel-exact overlap and included source values | 23/23 accepted | 32/32 accepted |
| Exact fixed-transform replay after a candidate edit | 23/23 accepted | 32/32 accepted |
| Median initial API time | 0.172 s | 0.288 s |

The first 32-case holdout revealed a meaningful weakness. A true 43-pixel horizontal displacement exceeded the allowed ±32-pixel search range, but a repeated motif produced a strong in-range match at one pixel. The initial policy incorrectly accepted that alias. Two otherwise valid translations lying exactly at the search limit were withheld by design.

The revised implementation checks for competing matches beyond the permitted displacement using a bounded sampled multiscale search and cardinal/diagonal alternatives. It retains the user's requested bound for trusted transforms. A strong competing outside match now causes uncertainty. It withheld the previously failed case in a post-fix regression check. The initial holdout result is preserved separately and was not counted as a fresh trial of the revised policy.

A second fixture agent task produced a fresh, disjoint 60-case holdout with additional oblique periodic patterns, uniform and near-uniform content, local object motion, unrelated pairs, rotations, scaling, out-of-bounds shifts, separate masks, and challenging valid translations. The revised policy accepted and recovered every known valid translation exactly, including both stylized cases and both recolor-plus-blur cases, and withheld every unsafe case. It met the predeclared targets of at least 95% accepted accuracy, at least 80% ordinary translation coverage, at most 5% unsafe acceptance, zero ambiguous approvals and exact masks/replay on accepted cases.

The reported time includes decoding the pair, estimating alignment and writing its artifacts. Replay and independent pixel/mask verification run separately. Benchmarks used small and medium original procedural raster scenes. Additional large synthetic 1 MP and 2 MP probes took approximately 0.55 and 0.74 seconds respectively on the same local machine.

## Real painting and photograph probe

Seven previously roughly registered painting/reference pairs were tested privately. The automatic translation estimator withheld all seven original cross-domain pairs and all seven variants with an injected integer shift. The paired paintings and photos have local shape, texture and tonal differences, and the algorithm does not have evidence that their alignment is explained by one global translation. Seven same-painting injected-shift controls recovered their known translations exactly. These results support using existing alignment and the experimental structure, color, detail, composition or lighting modes for the painting/photo comparisons. They do not establish that the manually registered painting/photo framing should be changed. See the [painting comparison-mode development test](painting-modes.md).

## Method and reproduction

The two independently generated fixture suites, evaluation harness, freeze records and per-case results are in [`registration/`](registration/). Known ground-truth translations use candidate-to-reference signed integer offsets. Experimental confidence is assessed against unique matches and negative/ambiguous controls, not against whether an image looks aesthetically consistent after alignment. Validation independently reconstructs the overlap mask and checks the original shifted candidate pixel values. Replay edits a small part of the input raster and verifies that the accepted displacement, coverage and pixel mapping remain fixed.

Regenerate and evaluate the final policy on the fresh suite with NumPy, Pillow and the original macOS system fonts (Arial and Georgia). Fonts and rendering may vary between platforms.

```sh
python -m pip install .
python benchmarks/registration/fresh/generate.py
python benchmarks/registration/evaluate.py \
  --manifest benchmarks/registration/fresh/holdout_manifest.json \
  --out /tmp/registration-results.json --artifacts /tmp/registration-artifacts
```

[Original protocol](registration/protocol.md), [first freeze](registration/policy-freeze.json), [initial holdout results](registration/initial-holdout-results.json), [second freeze](registration/v2-policy-freeze.json), [fresh holdout results](registration/fresh-holdout-results.json), [private probe aggregate](registration/painting-probe-aggregate.json).

Registration remains experimental. It searches a bounded set of translations and alternatives, and the confidence checks cannot guarantee a unique correct match for arbitrary imagery. Use the preview and task context, and freeze the accepted transform when comparing successive revisions.
