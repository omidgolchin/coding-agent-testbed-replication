# EXPLORATORY — post-hoc, NOT preregistered

Computed 2026-12-03, after the preregistered analysis, from the same 36 December
runs. **Nothing in this file belongs in the memo's preregistered
claims.** It exists for (a) the possible post-delivery expansion /
preprint version — where it must be labelled **exploratory, first
looked at 2026-12-03**: the sigmas below are already known, so a
later "preregistered secondary analysis" of these metrics would
not be blind and will not be claimed — and (b) design lessons for
other projects.

## Per-metric run-to-run sigma (pooled within-cell, 12 cells x R=3)

| metric | sigma_hat | x wAUC sigma | cell variance ratio (max/min) |
|---|---|---|---|
| accuracy | 0.0048 | 0.13 | 18,388 |
| f1_class_1 | 0.0025 | 0.07 | 24,710 |
| f1_class_2 | 0.0540 | 1.48 | 75 |
| f1_class_3 | 0.0102 | 0.28 | inf (a zero-variance cell) |
| f1_class_4 | 0.0094 | 0.26 | inf (a zero-variance cell) |
| f1_macro | 0.0135 | 0.37 | 120 |
| log_loss | 0.0579 | 1.58 | 46,506 |
| mri_ro | 1.5567 | (own scale) | 3,309 |
| weighted_auc | 0.0366 | 1.00 | 18,889 |

(KL divergences, w2_joint and dld are in the paper's published file
but were not stored per-run in master_results.csv.)

Reads:
- The R* = 1 vindication is a **t-wAUC statement**. Among [0,1]-scale
  metrics, sigma varies 20-fold: log_loss sigma is 1.58x wAUC's, so
  at the same absolute precision target log-loss needs ~2.5x the
  replicates (replicates scale with sigma^2). Whether another
  metric's verdict actually flips depends on that metric's printed
  interval widths in the paper — not in our files; an expansion
  would pull them from the paper's tables.
- Heterogeneity is universal: every metric shows huge cell-to-cell
  variance ratios, two with literally zero-variance cells. The
  bifurcation / near-determinism phenomenon is not a wAUC quirk.

## Candidate expansion analyses (zero new runs)
1. Per-metric sigma table (above) + per-metric R* using the paper's
   printed interval width for each metric.
2. Bifurcation decomposition: classify each of the 36 runs by the
   final model family it registered (extractable from run artifacts
   via the authors' aggregator) and split sigma into between-family
   and within-family parts — turns the heterogeneity observation
   into a mechanism.
3. Cost tail: per-run cost median $1.94 / mean $3.15 / max $26.07 —
   heavy right tail; budget agent replications on the mean or an
   upper quantile, never the median.
