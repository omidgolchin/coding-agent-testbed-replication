# Corrections (4 December 2026)

The preregistered analysis (analysis.py, ANALYSIS.txt) and the documents
written on 2 and 3 December are kept as they were, so the record of what
was planned and first computed stays visible. This file lists everything
in them that a check against the run-level data found to be wrong or
overstated, with the corrected value. analysis_corrections.py recomputes
every corrected value from the files in this repository:

    python3 analysis_corrections.py

None of the 36 scores, the pooled run-to-run SD (0.0366) or its interval
changes. The corrections are to how those numbers were turned into
conclusions.

## 1. "The single runs were enough" (README.md, ANALYSIS.md)

The preregistered target width W = 0.50 was chosen to match the narrowest
intervals printed in the paper, the directed utility slopes of its Table 5
(full widths 0.53 to 1.44). Those slopes are on a utility scale built
from responses standardized within each stratum, so 0.50 there is half a
stratum SD per unit, not 0.50 wAUC. The 18 published Claude Code scores
in this stratum have an SD of 0.027, so W = 0.50 applied to raw wAUC is
about 18 stratum SDs wide and R* = 1 follows from that choice.
METRIC_SHEET.md had already recorded that the paper's standardized scale
is not reproducible from the repository code.

On raw wAUC, the paper's own model fitted to the 18 Claude Code runs gives
an effort-slope interval of full width 0.032. At that width R* = 2
(95% CI 2 to 4) pooled, and 3 (2 to 6) for the partial regime. One run
per configuration stops being enough once W drops below about 0.041.
This reading is post hoc and is labelled so in writeup/results.pdf
(Section 4). The preregistered values at W = 0.50 are unchanged.

Also in ANALYSIS.md and RESULTS_APPENDIX.md: "sigma would need to reach
0.583 for R* = 2". Under the frozen formula R* first exceeds 1 at
sigma = 0.442 (and exceeds 2 at 0.625).

## 2. The heterogeneity switch (analysis.py, ANALYSIS.txt, ANALYSIS.md, RESULTS_APPENDIX.md)

PREREGISTRATION.md sets the switch as "Levene p < 0.01 or variance ratio
> 3 (by effort or regime)". analysis.py builds the effort and regime groups
but never tests them: it prints "SWITCH FIRED" unconditionally, from the
ratio of the largest to the smallest of the 12 configuration variances
(18,889).

- By the rule as written, the switch does not fire: variance ratio
  high/medium 1.22, partial/full 1.68, Levene p = 0.78. The pooled
  estimate is the primary one, not a demoted reference.
- The max/min ratio over 12 configurations with 2 df each exceeds 3 in
  about 99.99% of samples even when every variance is equal, so it cannot
  serve as the switch.
- The heterogeneity itself still looks real: a max/min ratio as large as
  18,889 arises about 2 times in 1,000 under equal variances (simulated,
  post hoc). ANALYSIS.md's per-cell p of about 0.0003 for medium, fold 2,
  full is correct for one configuration chosen in advance; picked as the
  smallest of 12, it is about 0.003.

This changes no R* value: pooled and group estimates all give R* = 1 at
W = 0.50.

## 3. Standard error of the effort differences (analysis.py, ANALYSIS.txt, ANALYSIS.md, RESULTS_APPENDIX.md Table 3)

Each difference compares one high and one medium configuration, each the
mean of 3 runs, so its standard error is sqrt(2 sigma^2 / 3) = 0.0299.
analysis.py used sqrt(4 sigma^2 / 3) = 0.0423 (its comment describes a
two-configurations-per-side contrast that the code does not compute), so
every interval was about 1.4 times too wide.

| Fold | Regime | Difference | Corrected 95% CI | p | Bonferroni x6 | Welch p |
|---|---|---|---|---|---|---|
| 0 | full | -0.018 | -0.080 to +0.044 | 0.55 | 1.00 | 0.54 |
| 0 | partial | +0.045 | -0.017 to +0.107 | 0.15 | 0.88 | 0.19 |
| 1 | full | +0.071 | +0.009 to +0.132 | 0.026 | 0.16 | 0.19 |
| 1 | partial | +0.038 | -0.023 to +0.100 | 0.21 | 1.00 | 0.51 |
| 2 | full | +0.015 | -0.047 to +0.077 | 0.62 | 1.00 | 0.046 |
| 2 | partial | -0.012 | -0.073 to +0.050 | 0.70 | 1.00 | 0.53 |

"All six CIs include 0" (ANALYSIS.md) is no longer true: fold 1, full
excludes zero before adjustment. No comparison survives a Bonferroni
correction, and by Welch tests a different single comparison falls below
0.05, so the conclusion that December data do not separate medium from
high stands. Averaged over all six, high minus medium is +0.023
(95% CI -0.002 to +0.048).

## 4. Drift, 2x sensitivity (analysis.py, ANALYSIS.txt, ANALYSIS.md, RESULTS_APPENDIX.md)

The sensitivity case "sigma_July = 2 x sigma_Dec" was computed by
doubling the whole standard error, which also doubles the December part.
With only the July part doubled, the interval is -0.065 to +0.026
(printed: -0.070 to +0.031). The main drift interval (-0.045 to +0.006)
and the conclusion (no drift claim) are unchanged.

## 5. Cost wording (ANALYSIS.md, RESULTS_APPENDIX.md, EXPLORATORY.md)

"December runs, n = 34, $107.09, mean $3.15" are the charged pilot and
retry attempts. They exclude two design runs paid from the Wave 0 budget
(the sentinel and the high-effort probe) and include two charged attempts
that produced no score. Per scored design run with a recorded cost:
n = 34 of 36, total $109.39, mean $3.22, median $1.94, range $0.98 to
$26.07. The direction of every cost statement is unchanged.

## 6. Smaller wording points

- README.md: the Codex stratum "is no longer offered". What was observed
  is narrower: GPT-5.5 could not be reached from the accounts available
  (the ChatGPT account does not support it, and the API-key route was
  blocked), see WAVE0_REPORT.md.
- ANALYSIS.md: the per-configuration SDs range "a factor of ~130"; it is
  about 137 (0.0780 / 0.0006 in the exact values).
- ANALYSIS.md and EXPLORATORY.md: "R* = 1 / vindication" and the reading
  that the single-run design was adequate rest on item 1 and should be
  read with it.
- WAVE0_REPORT.md section S0 says the fork differs in two files; its
  addendum on the same day records the third (aggregate_final_data.py).
  Three is the final count.

## Edits that are not corrections

Personal and internal notes unrelated to the results were removed
from ANALYSIS.md, EXPLORATORY.md, PILOT_LOG.md and PREREGISTRATION.md
(a private folder path, a credential fragment, a section about another
project, and two remarks). No number, result or analysis step changed.

## What could not be checked from this repository

- The launch counts in PILOT_LOG.md and ANALYSIS.md (58 launches, 10
  runner deaths, 1 launcher refusal) come from the runner's progress log,
  which is not included. The 12 credit failures and the one charged
  attempt without a score are in COST_LEDGER.csv.
- S1 and S2 in WAVE0_REPORT.md cannot be rerun from this repository alone:
  S2 needs the stored model files, and S1 needs
  harness/experiment/data_master/data_final.csv (see README.md).

## Checked and correct

All 36 scores and the 12 July values; configuration means and SDs; pooled
SD 0.0366 and its 95% CI 0.0286 to 0.0509; group SDs 0.0348, 0.0384,
0.0317, 0.0410; Levene p = 0.78; drift -0.0197 (95% CI -0.0449 to
+0.0055) and the rep-1 comparison -0.0244 (-0.0553 to +0.0065);
t-quantile check (R* stays 1 at W = 0.50); the per-metric SDs and ratios
in EXPLORATORY.md; the max-effort probe ($12.93, wAUC 0.7288); the
sentinel run ($1.52, 358 s, wAUC 0.7203 against July 0.7402); project
spend $125.63 (account 1 $36.17, account 2 $89.46); July costs (n = 12,
$32.35, mean $2.70, median $2.61); cost and score correlations (pooled
Pearson +0.03, pooled Spearman +0.49, within-configuration Spearman
-0.03 and Pearson -0.17); the fork diff (evaluate.py +8 lines,
aggregate_final_data.py +5, launch_cell.sh +11, nothing removed); the
published file's 144 rows; the citation of Ariño de la Rubia and Pafka
(arXiv:2609.33812).
