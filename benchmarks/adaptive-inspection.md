# Mass Blink adaptive visual inspection

Prerelease 0.3.0a1, 23 December 2026. Astra designed and reviewed the implementation and benchmark protocol. Codex orchestrated independent fixture, implementation, solver and judging agents. The earlier public release remains fixed during this study.

## Implementation

`mass-blink inspect reference.png candidate.png --out reports/inspection --budget 6` exports a clean paired overview, up to 6 paired detail crops, exact changed-pixel coverage and a binary image of remaining changes (`uncovered.png`). Valid budgets are 0–12. `--measurements` adds a separate file with changed-only RGB means, signed B−A differences, pixel support counts and support bounds. The adaptive selector picks a concentrated discrepancy first, then prioritizes previously uncovered changed pixels across weighted spatial tiles with a bounded crop size. It automatically stops if all changed pixels occur inside the displayed detail crops. This is pixel-mode inspection. It respects tolerance, ignored rectangles and inclusion masks. Existing comparison and gate logic is preserved.

The 69-test suite passed, including mask/tolerance boundaries, tiny/skinny input, overlap union coverage, deterministic budget prefixes, distant edits, stale artifact cleanup, optional measurements and the CLI. The local wheel was built and installed into an isolated folder and the CLI smoke test passed. The final implementation's crop boxes were independently regenerated for all 28 cases at both budgets and matched the frozen study packets. After the packet freeze, the renderer and report were improved for narrow image labels and recorded comparison settings. The selection output was unchanged.

## Experimental protocol

A new held-out selection was frozen before solving. It uses the official previously pinned [DiffSpot](https://huggingface.co/datasets/tencent/DiffSpot) test release, 12 hard changed pairs plus 4 verified pixel-identical negatives, and [DiffBench](https://huggingface.co/datasets/JadeCheng/DiffBench) test release, 12 upper-tertile dense documents containing 379 gold differences. Every reference is distinct and disjoint from the previous study's source IDs and reference hashes. DiffSpot spans 12 mutation operators and 15 domains. DiffBench release image and annotation checksums were verified. Seed 20261224; local source bytes and private labels remain private.

Four arms received identical case order, question and 900px overview. B adds the previous fixed top-three crop policy; C adds up to three adaptive crops; D adds up to six adaptive crops (C is the prefix). All study crops use the same max-420px pair renderer and three rows per sheet. Normalization uses white top-left padding and equal scale with max 1600px canvas, tolerance 0. The optional numerical and uncovered-mask evidence is excluded to focus on visual assistance. The product command uses its own equivalent paired renderer. In C and D unchanged pairs have no details and sparse cases can have fewer than the cap. This visual cue is a feature of the policy, and C−B is a cap-matched policy comparison. Nulls are scored separately. On nine changed UI cases, C and D have identical visual evidence, so any score differences for them reflect solver variation. All 12 dense documents use exactly 3 vs. 6 adaptive crops.

## Geometric coverage and evidence size

Coverage is the fraction of changed pixels inside the union of detail crop boxes. It is averaged across changed cases only; mean crop counts and rendered evidence pixels include all cases. A has an overview but no detail coverage. This is a geometric metric rather than semantic understanding.

| Dataset | Condition | Mean coverage | Mean details | Mean total rendered pixels |
|---|---|---:|---:|---:|
| DiffSpot | B · fixed three | 85.51% | 3.00 | 1.93M |
| DiffSpot | C · adaptive ≤3 | 95.65% | 1.63 | 1.51M |
| DiffSpot | D · adaptive ≤6 | **100.00%** | 1.88 | 1.58M |
| DiffBench | B · fixed three | **76.28%** | 3.00 | 2.24M |
| DiffBench | C · adaptive ≤3 | 37.50% | 3.00 | 2.29M |
| DiffBench | D · adaptive ≤6 | 69.93% | 6.00 | 3.31M |

Adaptive evidence covers more of localized UI changes with fewer and smaller details. On dense documents its tighter windows capture fewer changed pixels than the previous broad windows, even at six crops. The semantic comparisons measure whether that added detail is more informative.

## DiffSpot semantic results (final)

| Condition | Clean changed cases / 12 | All correct changed cases / 12 | True nulls / 4 | Overall correct / 16 |
|---|---:|---:|---:|---:|
| A · overview | 2 (16.7%) | 3 (25.0%) | 4 | 7 |
| B · fixed three | 7 (58.3%) | **9 (75.0%)** | 4 | 13 |
| C · adaptive ≤3 | 7 (58.3%) | 8 (66.7%) | 4 | 12 |
| D · adaptive ≤6 | **8 (66.7%)** | 8 (66.7%) | 4 | 12 |

A clean identification requires the right target and change with no unsupported or duplicate claims. All 16 independently double-scored answers agreed on the match and clean classification. No adjudication was required. The four arms had 6, 12, 13 and 12 claims respectively, of which 3, 4, 6 and 4 were flagged unsupported. All 64 responses were valid.

D gained 50 percentage points over A (six wins, zero losses, six ties; paired percentile bootstrap interval +25 to +75 points, exact two-sided McNemar p=.03125, nominal exploratory result with multiple comparisons). B and C both gained 41.67 points over A (five wins, zero losses, seven ties; intervals +16.67 to +66.67 points; p=.0625). At equal maximum budget C and B tied in clean scores (one win, one loss, ten ties, −25 to +25 point interval). D's one additional clean hit relative to C occurred among nine cases whose C/D evidence was byte-identical. On the three cases actually receiving additional adaptive crops, both C and D got 3/3 clean. The discordant case received identical visual evidence, so it cannot demonstrate benefit from extra crops; solver variability or context effects remain possible. There was no observed gain from the additional crops on those three cases. C preserves legacy clean accuracy with higher geometric coverage and fewer rendered evidence pixels. Restricting to the 12 changed cases removes the null omission cue: B/C/D averaged 3.00/2.17/2.50 detail pairs and 1.931M/1.641M/1.729M rendered pixels; C used 15.0% fewer rendered pixels than B with equal clean hits. No reliable superiority over legacy ranking is established.

In this local packet run the mean adaptive inspection call (including its own artifact writing, excluding the existing comparison computation and solver inference) took approximately 0.052s for DiffSpot and 0.126s for DiffBench. These timing observations were collected while the two datasets were processed concurrently, so they are descriptive and not a controlled latency or cost comparison.

## DiffBench semantic results (final)

| Condition | Macro dimension recall | Matched assignments / 505 | Distinct gold changes / 379 | Annotation-supported claims |
|---|---:|---:|---:|---:|
| A · overview | 26.92% | 137 | 110 | 74/95 (77.9%) |
| B · fixed three | 27.49% | 140 | 113 | 70/85 (82.4%) |
| C · adaptive ≤3 | 26.39% | 127 | 101 | 58/71 (81.7%) |
| D · adaptive ≤6 | **28.38%** | **144** | **114** | 71/89 (79.8%) |

| Dimension | Gold assignments | A | B | C | D |
|---|---:|---:|---:|---:|---:|
| Content integrity | 51 | 15 | 14 | 17 | 17 |
| Relations | 191 | 57 | 57 | 48 | 54 |
| Visual properties | 229 | 57 | 60 | 54 | 65 |
| Layout | 34 | 8 | 9 | 8 | 8 |

The macro metric is the unweighted mean of the four dimension-specific recalls. All 48 responses were valid. Independent blind double-scoring of three cases (12 answers) agreed on 465/480 gold-dimension units; five answers had identical matched-unit sets. Seven disputed answers were third-judged anonymously with majority at individual gold-dimension level. The reported totals are adjudicated. Unmatched claims are unverified because annotations can be incomplete.

D−B was +0.89 percentage points (7 page wins, 5 losses, paired document-bootstrap 95% interval −5.08 to +8.08 points), with 2.58 points lower annotation-supported claim precision. D−A was +1.46 points (−3.64 to +7.80); D−C +1.99 (−2.21 to +8.66); C−B −1.10 (−6.06 to +2.86). The predefined +5 point improvement threshold for dense documents was missed. The small gain of D on this sample is uncertain and requires more evidence. C reduced semantic recall and pixel coverage on these dense documents. D also added significant rendered evidence and failed to improve layout recall over B.

## Decision

Keep the new inspect workflow optional and favor the three-crop inspection cap for localized UI checks. Both legacy and adaptive crops substantially improved clean hard-change identification over the overview. At matched cap the adaptive selector achieved equal clean identification with better changed-pixel coverage and less rendered evidence, including when removing the true-null cases from the cost comparison. The evidence does not establish a semantic advantage of six adaptive crops over three. For dense documents retain whole-image context and the existing broad-region ranking; the adaptive detail policy may be useful for specific locations, with uncovered coverage shown explicitly. A future design for extensive changes should test mixed broad/fine crops on a fresh holdout with repeated solver runs, independently of this observed study. Numerical evidence remains opt-in for specific measurements and was held out of this constrained visual comparison.

The test is exploratory with 28 selected public benchmark cases, a single solver response per case and condition, instruction-based evidence isolation, and human-language judgments by independent AI agents. It evaluates visual discrepancy descriptions, rather than actual visual repairs or official full-benchmark leaderboard scores. The four conditions do not have identical rendered-pixel budgets; rendered pixels are descriptive, not a measured model token or price cost. All 112 responses and displayed inputs were frozen and verified.
