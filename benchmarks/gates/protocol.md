# Pre-holdout evaluation protocol

Written before opening the independently generated holdout manifest or images. The fixture agent generated disjoint development (24 cases) and holdout (64 cases) rasters and labels independently of the gate implementation. Holdout labels remain outside implementer context until the release policy is frozen.

## Gate policy

Use developer calibration fixtures only. Compare the published 0.1.0 gate and candidate gate with identical pixel-residual maps, patch banks, tolerance (fixture value, default 5), and inclusion masks. Run both gates' own default progress policy. Configurable local net and worsening limits are 0.02 in both candidate checks where applicable. A candidate `needs_review` result counts as withholding automatic acceptance; it is not proof of harm. A gate's `accepted` boolean defines the automatic acceptance decision.

Prespecified release targets on the holdout: >=90% of harmful edits withheld, <=5% of benign edits withheld, all complete tiny repairs accepted, and no new local safety flags on neutral cases. Neutral labels are not included in the harmful/benign denominators. For known harm regions, report the fraction whose center lies inside a top-three region and fraction whose best top-three box IoU >=0.25. For the original gate use its top net-regression boxes; for the candidate use affected bounds of its top-three worsening evidence crops, including any triggering review priority. These localization measures are separate from safety verdicts. Also record exact status counts, per-category results and runtime of the gate alone.

If the first frozen holdout misses the goals, preserve that result and avoid tuning on those labels while reporting the same set as blind. If a changed policy requires validation, obtain a separately generated fresh holdout before testing it.

## Coding-agent trial

Two original tasks, 1280×800 desktop and 390×844 mobile, each have identical HTML and a flawed CSS file. Both independent solvers use the same model and reasoning effort, receive their own copies with the same candidate source and target PNG, are forbidden from seeing ground truth CSS or the other arm, and can make up to six new captures per task within eight minutes total. One arm uses normal visual inspection only; the other uses visual inspection plus Mass Blink. Both may edit CSS and must preserve HTML and avoid embedding target pixels. Capture command, browser and viewport are identical. Use fresh captures of the final code for scoring, independent from agent-reported or manually selected images. Primary measure mean absolute RGB channel error on the full image and relative reduction from initial error, secondary fraction of pixels with maximum channel error >5, exact pixel equality, number of captures, original candidate timing. Record agent elapsed time qualitatively unless objectively tracked. This is a small illustrative paired experiment with two tasks and one solver per arm.
