# Run-to-run variation in one stratum of the coding agent testbed

## A December 2026 replication of the Claude Code t-wAUC stratum of He, Liu, Kuhlman and Deng (arXiv:2607.06413)

Omid Golchin, December 2026. Code, run-level data and the preregistered plan: github.com/omidgolchin/coding-agent-testbed-replication (private; access on request).

## 1. What was replicated

The published testbed runs each of its 144 configurations once (Section 3.2; Section 6.2 names this as a limitation). This replication runs one stratum three times over.

- **Stratum:** Claude Code (claude-opus-4-7), Task 1, target metric weighted AUC (t-wAUC).
- **Configurations:** effort {medium, high} x fold {0, 1, 2} x discovery regime {full, partial} = 12. The max effort level was not replicated.
- **Replicates:** 3 per configuration, 36 scored runs, run 2 to 3 December 2026.
- **Code:** the authors' harness at commit 15063eb. Three files were changed, all in run-name parsing, so that replicate runs can be stored: evaluate.py, aggregate_final_data.py and launch_cell.sh. No scoring or aggregation code was changed (diff checked against the public repository).
- **Checks before any run:** the unmodified aggregation script reproduced all 53 columns it produces in the published analysis_data_clean.csv (largest difference 8.9e-16), and the unmodified evaluation script reproduced the published score of one stored run digit for digit (0.724498600559582).
- **Plan:** the analysis plan, including the replicates formula, the target width W = 0.50 and the verdict bands, was frozen on 2 December 2026 before the first replicate run.

## 2. Summary

1. **Run-to-run error is about 0.037 wAUC.** The pooled within-configuration SD is 0.0366 (95% CI 0.0286 to 0.0509, 24 df). This is at least as large as the residual SD of the paper's model refit to the 18 published runs of this stratum (0.025) and the SD of those 18 scores themselves (0.027).
2. **It is very uneven.** Per-configuration SDs range from 0.0006 to 0.078. In two configurations the three scores agree to within 0.005; in others one run lands on a much worse model.
3. **Replicates needed depend on the target width.** At the preregistered W = 0.50, R* = 1 in every grouping. That width turned out to be on the standardized utility scale of the paper's Table 5, not on raw wAUC (Section 4). At the width a single-run fit gives on raw wAUC for this stratum (0.032), R* = 2, with a 95% CI of 2 to 4, and 3 for the partial regime.
4. **December data cannot separate medium from high effort**, and no stratum-level change from the published July values can be claimed.

## 3. Preregistered primary result

**Table 1. The 36 replicate scores (weighted AUC) by configuration.** July is the paper's published single run, for reference only.

| Effort | Fold | Regime | Rep 1 | Rep 2 | Rep 3 | Mean | SD | July (n = 1) |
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

The required number of replicates per configuration is R* = ceil((2 x 1.96 x sigma / W)^2 / 12), the number that brings the full width of the 95% interval for the linear effort slope down to W (12 is the sum of squared linear effort codes over the 18 runs of a stratum). The preregistration sets a heterogeneity switch: Levene p < 0.01, or a variance ratio above 3 between effort levels or between regimes. Between groups the ratios are 1.22 (high to medium) and 1.68 (partial to full), and Levene p = 0.78, so by the rule as written the switch does not fire and the pooled estimate is primary. The analysis script instead compared the largest and smallest of the 12 configuration variances (ratio 18,889). With two degrees of freedom per configuration that comparison exceeds 3 almost always, even when all variances are equal, so it does not test the rule. Both the pooled and the group values are shown; all give R* = 1 at W = 0.50.

**Table 2. Run-to-run SD and R* at the preregistered W = 0.50.**

| Group | Configurations | sigma | 95% CI for sigma | R* | 95% CI for R* |
|---|---|---|---|---|---|
| Pooled (primary) | 12 | 0.0366 | 0.0286 to 0.0509 | 1 | 1 to 1 |
| Effort = medium | 6 | 0.0348 | 0.0250 to 0.0574 | 1 | 1 to 1 |
| Effort = high | 6 | 0.0384 | 0.0275 to 0.0634 | 1 | 1 to 1 |
| Regime = full | 6 | 0.0317 | 0.0227 to 0.0523 | 1 | 1 to 1 |
| Regime = partial | 6 | 0.0410 | 0.0294 to 0.0677 | 1 | 1 to 1 |

Under this formula, R* first exceeds 1 when sigma passes 0.442. Replacing 1.96 with the t quantile on 24 df does not change any value in the table.

## 4. Reading R* against the paper's own scale (added after the analysis)

The target width W = 0.50 was chosen to match the narrowest intervals printed in the paper, the directed utility slopes of Table 5 (full widths 0.53 to 1.44). Those intervals are on a utility score built from responses standardized to unit variance within each stratum (Table 2 of the paper), so 0.50 there is measured in stratum standard deviations, not in score units. Applied to raw wAUC, where the 18 published scores of this stratum have an SD of 0.027, W = 0.50 is about 18 stratum SDs wide, and R* = 1 follows from that choice rather than from the data. On that standardized scale, the run-to-run SD of the primary metric is about 1.3 stratum SDs.

On raw wAUC, the paper's Table 4 reports the effort slope for the pooled t-wAUC model as +0.005 (p = 0.187). Refitting that model to the published data reproduces this exactly, with an interval of full width 0.016. The same model fitted to the 18 Claude Code runs alone gives a residual SD of 0.025 and an effort slope interval of full width 0.032. With sigma = 0.0366, a single run per configuration would be expected to give a width of about 0.041.

![Figure 1](fig_rstar.png)

**Figure 1.** R* against the target width W. One run per configuration is enough only for W above about 0.041 (0.058 at the upper confidence limit of sigma).

**Table 3. R* at W = 0.032, the July single-run slope interval for this stratum.**

| Group | R* | 95% CI for R* |
|---|---|---|
| Pooled | 2 | 2 to 4 |
| Effort = medium | 2 | 1 to 5 |
| Effort = high | 2 | 1 to 6 |
| Regime = full | 2 | 1 to 4 |
| Regime = partial | 3 | 2 to 6 |

By the verdict bands frozen before the runs (R* of 2 or less, single runs adequate; 3 to 7, insufficient; 8 or more, inference in trouble), the pooled value sits at the boundary and its interval reaches into the insufficient band. Resolving an effort slope of the size Table 4 reports (0.005) would take far more: a width of 0.01 needs R* = 18 (11 to 34).

## 5. Where the variation comes from

Almost all of the run-to-run variance comes from a few configurations. In medium, fold 2, full the three scores were 0.6960, 0.6958 and 0.6969, and in medium, fold 2, partial they were within 0.005 of each other. In medium, fold 1, full they were 0.7380, 0.6361 and 0.6216, and in high, fold 1, partial 0.5729, 0.7117 and 0.7041. A configuration SD of 0.078 is larger than every December effort difference in Table 4 and far larger than the paper's effort slope on t-wAUC (0.005), so a single run in such a configuration can reverse a comparison. If all twelve configurations had the same variance, a largest-to-smallest ratio as extreme as the observed 18,889 would arise about 2 times in 1,000 (a check made after the fact; Levene's test, p = 0.78, has little power with three runs). With three runs per configuration each SD rests on 2 df, so the pattern of near-deterministic versus bifurcating configurations is suggestive rather than established. The final models the agent registered in each run, which would show whether the low scores come from a different model family, have not yet been examined.

## 6. Secondary results (preregistered as labelled secondary)

**Table 4. December effort differences, high minus medium, by fold and regime.** Each difference compares two configuration means of three runs; standard error 0.0299 from the pooled pure error (24 df).

| Fold | Regime | Difference | 95% CI |
|---|---|---|---|
| 0 | full | -0.018 | -0.080 to +0.044 |
| 0 | partial | +0.045 | -0.017 to +0.107 |
| 1 | full | +0.071 | +0.009 to +0.133 |
| 1 | partial | +0.038 | -0.024 to +0.100 |
| 2 | full | +0.015 | -0.047 to +0.077 |
| 2 | partial | -0.012 | -0.074 to +0.050 |

One of the six intervals excludes zero (fold 1, full; unadjusted p = 0.026). It does not survive a Bonferroni correction across the six comparisons (adjusted p = 0.16), and with the two configurations' unequal variances a Welch test gives p = 0.19. Run as Welch tests instead, a different comparison falls below 0.05 (fold 2, full; p = 0.046, from two nearly deterministic configurations), and it does not survive the correction either. Averaged over all six, high minus medium is +0.023 (95% CI -0.002 to +0.048). With intervals about 0.12 wide per comparison, three runs per configuration cannot separate medium from high in this stratum. (The analysis script in the repository used a standard error of 0.0423, which treats each difference as a contrast of two configurations per effort level; the values above correct this.)

**Comparison with the published July values.** Printed only under the assumption that July run-to-run error equals December's. The mean over the 12 configurations of the December mean minus the July value is -0.020 (95% CI -0.045 to +0.006). If July error were twice December's, the interval would be -0.065 to +0.026. Per-configuration differences (from -0.119 to +0.083) mix any real change with July run variation, and no drift claim is made.

## 7. Cost

| Runs | n | Total | Mean | Median | Range |
|---|---|---|---|---|---|
| December scored runs with a recorded cost | 34 | $109.39 | $3.22 | $1.94 | $0.98 to $26.07 |
| July published runs, same 12 configurations | 12 | $32.35 | $2.70 | $2.61 | $1.56 to $4.59 |

The project total was $125.63: the scored runs above, $3.31 for two charged attempts that produced no score, and $12.93 for one out-of-scope probe at the max effort level. It is a floor, because two scored runs were recovered from their output files and have no recorded cost. December runs were cheaper on the median and dearer on the mean, which one $26.07 run pulls up. Prices mostly reflect API pricing and model version, so no cheaper-or-dearer conclusion is drawn.

Across the 34 runs with a cost, more spending did not buy a better score. The rank correlation between cost and wAUC within configurations is -0.03 (p = 0.88). The pooled rank correlation of +0.49 reflects that high effort costs more per run, not that dearer runs score better. The most expensive run (high, fold 0, full, rep 3, $26.07) scored 0.657, the lowest in its configuration.

## 8. Execution record

By the batch runner's progress log (not in the repository), it made 58 launches, of which 34 produced scores and 24 failed: 10 were killed when the machine running the batch was replaced mid-run, 12 failed at start-up after an API account's credit ran out, 1 was a launcher refusal to overwrite a completed run's files, and 1 agent run ended without a scoreable result. Three further runs were made by hand outside the runner (the first sentinel run, a high effort probe that became a design run, and the max effort probe), for 37 scored runs in total. Failed launches were relaunched under the preregistered failure rules, and no configuration was dropped.

## 9. Limits

- Only the Claude Code stratum of the t-wAUC condition was replicated, at two of its three effort levels. The Codex stratum was not: GPT-5.5 could not be reached from the accounts available (the ChatGPT account does not support it, and the API route was blocked).
- Three replicates per configuration give 2 df per configuration SD, so per-configuration values are rough; the pooled and group estimates carry the inference.
- December runs used the same model name as July, but the model and its pricing may have changed between July and December, which the drift comparison cannot separate from run variation.
- The harness also records other metrics (log-loss, per-class F1, MRI, accuracy) for every run. They were looked at after the fact on 3 December 2026, are outside the preregistered plan, and are excluded from every claim here.
- Section 4 is a post hoc reading of the preregistered result. The preregistered numbers are reported unchanged in Section 3.
- Two parts of the analysis script were corrected after the fact: the standard error of the effort differences and the heterogeneity check. CORRECTIONS.md in the repository lists both, with a script that recomputes every corrected value.
