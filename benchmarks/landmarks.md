# Manual landmark alignment benchmark

Manual landmark alignment lets an artist or agent supply matching points across differently framed images. The `landmarks` command fits one oriented similarity transform (translation, rotation and uniform scale) from these correspondences. It checks geometric spread, orientation, reprojection residuals and overlap. The tool does not discover correspondences or infer how an image should look.

## Independent blind evaluation

After development and review on a separate eight-case set, the implementation was frozen and scored on 28 independently generated held-out cases. These supplied correspondence sets include different raster sizes, exact and subpixel translations, substantial rotations, scale changes, stylistic/palette differences, crops, overlapping masks and small landmark measurement errors. Unsafe controls include collinear or clustered points, mirrored or sheared mapping, incorrect pairs and outliers.

| Measure | Held-out result |
|---|---:|
| Valid correspondence sets accepted | **18/18** |
| Known generating transform recovered within one pixel over source corners and center | **18/18** |
| Unsafe or incompatible correspondence sets withheld | **10/10** |
| Exact independent conservative overlap-mask checks | **18/18** |
| Interpolated RGB within one channel level of independent bilinear calculation | **18/18** |
| Exact transform replay after content edit | **18/18** |
| Median initial API time | 0.037 s |

This meets the preregistered acceptance, geometry, safety, mask and replay targets. The three noisy accepted cases had maximum source-corner errors between 0.24 and 0.55 pixels relative to the generating transform. All accepted fits based on exact correspondences were within 0.000006 pixels of the known transform.

![Original synthetic pigment chart aligned into the rotated reference view using supplied matching landmarks](../assets/landmark-registration.png)

The resampled image of the synthetic pigment chart preserves the underlying palette differences. The area outside the supplied candidate coverage is excluded by the overlap mask.

## Method

- Ground-truth forward similarity transforms generate the image-coordinate pairs independently of the implementation. Validation compares the estimated 2×3 matrix at the source's four corners and center.
- The evaluator independently calculates reference pixel centers in the original candidate coordinate system, checks a conservative 3×3 valid-pixel neighborhood around the nearest source center, intersects the reference mask, and validates bilinear interpolated RGB on exactly that coverage.
- Replay changes a small region of the candidate image and uses the immutable accepted report to apply the same transformation, checking the same mask and pixel mapping. A changed reference or registration mask is invalid for replay.
- `uncertain` means there is no accepted transform. It can include a proposed preview when the geometry is well-defined enough to resample safely. No trusted alignment is emitted for a rejected fit.

The method measures consistency of the supplied points. A set of consistently wrong correspondences can fit a coherent transform, so the landmark choices themselves require independent visual judgment. Parts of images can genuinely differ in geometry. Choose stable shared landmarks for the view alignment and reserve the regions being assessed for the subsequent comparison. For exact screenshot position checks, preserve the original frame.

## Reproduction

The independently generated fixture scripts, evaluator, protocol and recorded results are in [`landmarks/`](landmarks/). The original environment used macOS system fonts and NumPy/Pillow. Generate and evaluate from the project directory:

```sh
python -m pip install .
python benchmarks/landmarks/generate.py
python benchmarks/landmarks/evaluate.py \
  --manifest benchmarks/landmarks/holdout_manifest.json \
  --out /tmp/landmark-results.json --artifacts /tmp/landmark-artifacts
```

[Protocol](landmarks/protocol.md), [policy freeze](landmarks/policy-freeze.json), [development results](landmarks/development-results.json), [blind holdout results](landmarks/holdout-results.json).
