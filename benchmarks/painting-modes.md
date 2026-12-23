# Mass Blink comparison modes – local painting benchmark

Experimental comparison modes were evaluated during development of version 0.2 on seven previously confirmed landscape painting/reference pairs. The private images remain local; this report records aggregate observations.

## Method

Each true painting/photo pair used its pre-existing rough affine alignment from the earlier landscape analysis. No new alignment was fitted during this benchmark. Images were resized to a maximum dimension of 800 pixels; a binary mask excludes unobserved background and edge pixels. The same mask is used for every comparison mode, including during feature smoothing. The seven masks include 98.3–100% of their paired images.

Three evaluations were performed: six modes on the seven real pairs (42 comparisons); five controlled changes on each painting, evaluated with six modes (210 comparisons); and a seven-reference ranking per painting across all six modes (294 comparisons). The ranking places the six nonmatching photos on the same canvas by resizing and uses a common overlap mask across all candidates. True pairs benefit from their prior registration. This controlled experiment evaluates prealigned images. Structure mode was revised after the first pass on these seven pairs, so this is a development-set evaluation.

## Correct reference rank

| Mode | Ranked first (of 7 paintings) | Within top two | Mean rank |
|---|---:|---:|---:|
| Pixel | 6/7 | 7/7 | 1.14 |
| Structure | 7/7 | 7/7 | 1.00 |
| Colour | 5/7 | 6/7 | 1.86 |
| Detail | 1/7 | 3/7 | 3.71 |
| Composition | 6/7 | 7/7 | 1.14 |
| Lighting | 6/7 | 7/7 | 1.14 |

Structure performed best on the registered match-ranking task. Lighting, composition and pixel comparison were also effective. Colour is useful for palette differences but can rank an intentionally recoloured painting's reference poorly. Detail performs poorly for overall scene matching, as expected when fine photograph texture and painted brushwork differ.

## Controlled alterations on the seven paintings

Reference images in this section are the original painting rasters. Controlled candidate variations change CIE Lab lightness or chroma, introduce a small brush-scale luminance pattern, displace a localized high-gradient feature or change the broad distribution of light and dark. This tests each mode's sensitivity and cross-talk. The values below are mode-specific median scores over seven paintings. Scores are calibrated differently by mode. Compare values within a column.

| Alteration | Pixel | Structure | Colour | Detail | Composition | Lighting |
|---|---:|---:|---:|---:|---:|---:|
| Global exposure +8 L* | 0.14013 | 0.00000 | 0.00000 | 0.00000 | 0.00000 | 0.06052 |
| Chroma shift | 0.14010 | 0.00000 | 0.09650 | 0.00000 | 0.00000 | 0.00000 |
| Brush-scale detail | 0.01097 | 0.00000 | 0.00000 | 0.00864 | 0.00000 | 0.00000 |
| Local shape displacement | 0.00816 | 0.00280 | 0.00110 | 0.00474 | 0.00010 | 0.00029 |
| Broad tonal redistribution | 0.12141 | 0.07187 | 0.00011 | 0.00001 | 0.15481 | 0.05215 |

- The top structure region contained the center of the known local shape displacement in 7/7 tests.
- The top detail region contained the center of the synthetic brush-scale texture change in 7/7 tests.
- Structure, composition and detail generally suppressed global exposure or chroma changes, with small residuals on some paintings due to clipping or image content. A spatially uneven change to light and dark masses still affects structure because intermediate-scale tonal form is part of that comparison.
- Composition reacts strongly to redistribution of value masses. Lighting reacts to both global exposure and broad shading differences. The algorithm measures apparent luminance; pigment or material can also affect apparent luminance.
- All five mode-specific gates accepted a correction that restored the original painting in a controlled test.

## Compatibility and scope

At the preview stage, default pixel comparison produced exactly the previously recorded scores on the four website benchmarks. Eleven unit tests passed on Python 3.9 and 3.12. The preview wheel was installed in an isolated directory and successfully compared a real pair in colour mode with an inclusion mask. Version 0.2 also corrects the tolerance-boundary rounding behavior by computing RGB and gradient differences in channel units before normalization.

The feature modes are intended to support critique and targeted corrections. Artistic departures can be deliberate and desirable. Inputs need shared coordinates. Automatic painting-to-photo registration, more extensive independent evaluation and physical lighting/albedo separation are possible future improvements.
