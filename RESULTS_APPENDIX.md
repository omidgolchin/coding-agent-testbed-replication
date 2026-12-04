# Appendix: full results (structured)

Companion to the memo to Prof. Deng. All values from the December 2026
replication of the Claude Code stratum of the t-wAUC condition
(12 configurations x 3 replicates), computed with the authors' own
harness at commit 15063eb. Analysis per the preregistration frozen
2026-12-02 (PREREGISTRATION.md). Script: analysis.py.

## Table 1. The 36 replicate scores (weighted AUC), by configuration

| Effort | Fold | Regime | Rep 1 | Rep 2 | Rep 3 | Mean | SD | Published (July, n=1) |
|---|---|---|---|---|---|---|---|---|
| medium | 0 | full | 0.7203 | 0.7304 | 0.7207 | 0.7238 | 0.0057 | 0.7402 |
| medium | 0 | partial | 0.6396 | 0.7127 | 0.7035 | 0.6853 | 0.0398 | 0.7099 |
| medium | 1 | full | 0.7380 | 0.6361 | 0.6216 | 0.6652 | 0.0634 | 0.7417 |
| medium | 1 | partial | 0.6027 | 0.6709 | 0.6004 | 0.6247 | 0.0401 | 0.7433 |
| medium | 2 | full | 0.6960 | 0.6958 | 0.6969 | 0.6962 | 0.0006 | 0.7036 |
| medium | 2 | partial | 0.6839 | 0.6796 | 0.6793 | 0.6809 | 0.0026 | 0.6910 |
| high | 0 | full | 0.7309 | 0.7292 | 0.6571 | 0.7057 | 0.0421 | 0.7345 |
| high | 0 | partial | 0.7243 | 0.7391 | 0.7273 | 0.7302 | 0.0078 | 0.6473 |
| high | 1 | full | 0.7222 | 0.7452 | 0.7404 | 0.7359 | 0.0122 | 0.6712 |
| high | 1 | partial | 0.5729 | 0.7117 | 0.7041 | 0.6629 | 0.0780 | 0.7324 |
| high | 2 | full | 0.7051 | 0.7115 | 0.7167 | 0.7111 | 0.0058 | 0.7109 |
| high | 2 | partial | 0.6991 | 0.6461 | 0.6624 | 0.6692 | 0.0271 | 0.7019 |

The July column is the paper's published single run for the same
configuration, shown for reference. Differences between the December
mean and the July value mix any real change with July run variation
(July n = 1); per the preregistration, no per-configuration drift
claim is made from them.

## Table 2. Run-to-run error and required replicates, by group

Heterogeneity switch (frozen): cell variance ratio 18,889 > 3, so the
pooled estimate is demoted and groups are reported. Pooled reference:
sigma 0.0366, 95% CI [0.0286, 0.0509], R* = 1, CI [1, 1].

| Group | sigma (run-to-run SD) | R* at W = 0.50 | 95% CI for R* | Verdict band |
|---|---|---|---|---|
| Effort = medium | 0.0348 | 1 | [1, 1] | vindication |
| Effort = high | 0.0384 | 1 | [1, 1] | vindication |
| Regime = full | 0.0317 | 1 | [1, 1] | vindication |
| Regime = partial | 0.0410 | 1 | [1, 1] | vindication |

R* = ceil((2 x 1.96 x sigma / W)^2 / 12), W = 0.50 full width;
verified unchanged with t(24) in place of 1.96. Bands frozen before
the runs: R* <= 2 vindication / 3-7 insufficiency / >= 8
defence-in-trouble. Sigma would need to reach 0.583 for R* = 2.

## Table 3. December effort differences (high minus medium), labelled secondary

Pure-error standard error 0.0423 (df 24) for each difference.

| Fold | Regime | Difference | 95% CI |
|---|---|---|---|
| 0 | full | -0.018 | [-0.105, +0.069] |
| 0 | partial | +0.045 | [-0.042, +0.132] |
| 1 | full | +0.071 | [-0.017, +0.158] |
| 1 | partial | +0.038 | [-0.049, +0.126] |
| 2 | full | +0.015 | [-0.073, +0.102] |
| 2 | partial | -0.012 | [-0.099, +0.076] |

## Drift summary (labelled; assumption sigma_July = sigma_Dec)

Mean of (December mean minus July value) over the 12 configurations:
-0.0197, 95% CI [-0.0449, +0.0055]. At sigma_July = 2 x sigma_Dec:
[-0.0701, +0.0307]. No drift conclusion is drawn.

## Cost

| | n | Total | Mean | Median | Range |
|---|---|---|---|---|---|
| December runs (charged attempts) | 34 | $107.09 | $3.15 | $1.94 | $0.98 to $26.07 |
| July published runs, same stratum | 12 | $32.35 | $2.70 | $2.61 | $1.56 to $4.59 |

Project total $125.63 (includes Wave 0 and two probes; a floor: two
runs scored from their output files have no recorded cost). Cost vs
score across the 36 runs: pooled Pearson r = +0.03 (p = 0.87);
within-configuration rank correlation -0.03 (p = 0.88). The pooled
rank correlation (+0.49) is a between-configuration artefact of
effort pricing.

## Execution record

58 launches produced 34 scored runs; 3 further scored runs were done
manually outside the runner (37 scored runs in total, including the
out-of-scope max-effort probe). 24 launches failed: 10 killed when
the batch runner died mid-run (machine replacement), 12 when an API
account's credit ran out, 1 launcher refusal over a completed run's
files, 1 agent run that ended without a scoreable result.
