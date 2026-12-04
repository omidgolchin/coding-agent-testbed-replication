# Deng replication — preregistered analysis (Claude-only form)

**Status: COMPLETE 2026-12-03.** All 12 cells at R=3 (36 design runs + 1
out-of-scope max probe). Script: `analysis.py` (frozen formulas from
DESIGN_FREEZE.md §2 and PREREGISTRATION.md); raw output: `ANALYSIS.txt`.

## Data
- December values: `fork/experiment/results/master_results.csv`,
  weighted_auc rows with `__r1/__r2/__r3` suffixes, claude-code only,
  max rung excluded. July values: `fork/analysis_data_clean.csv`
  (evaluated_metric_weighted_auc, medium/high only).
- Total project spend: account 2 $89.46 (30 cells) + account 1 $36.17
  (Wave 0 + probes $18.54, retry $17.63) = **$125.63**.

## Primary: sigma_run and R* (W = 0.50, z = 1.96, bands <=2 / 3-7 / >=8)
- Pooled (reference only — demoted, see below): sigma_hat = **0.0366**,
  95% CI [0.0286, 0.0509], **R* = 1, 95% CI [1, 1]**.
- **Heterogeneity switch FIRED**: variance ratio max/min = 18,889 > 3
  (Levene F=0.64, p=0.78 — the Levene leg did not fire). Per the frozen
  rule, pooling is demoted; per-group values are the headline:
  - effort=medium: sigma_hat 0.0348, R* = 1, CI (1, 1)
  - effort=high: sigma_hat 0.0384, R* = 1, CI (1, 1)
  - regime=full: sigma_hat 0.0317, R* = 1, CI (1, 1)
  - regime=partial: sigma_hat 0.0410, R* = 1, CI (1, 1)
- **Verdict: VINDICATION in every grouping, with the R* CI entirely
  inside the band.** t-verified (t24 = 2.064 in place of z leaves R* = 1).
  sigma_hat would need to reach 0.583 for R* = 2; the CI upper bound is
  0.051, an order of magnitude below.
- What it means: on this stratum, one replicate per cell already earns
  the precision the paper's intervals print. Deng's single-run design
  was adequate for the Claude arm of Task 1 / t-wAUC.

## The heterogeneity finding (the interesting part)
Per-cell run-to-run SD ranges 0.0006 to 0.0780 — a factor of ~130.
- Near-deterministic cells: medium__2 reps [0.6960, 0.6958, 0.6969]
  (s = 0.0006); medium__2__partial s = 0.0026; high__2 s = 0.0058.
  The agent finds the same model three times running.
- Bifurcating cells: medium__1 [0.7380, 0.6361, 0.6216] (s = 0.0634);
  high__1__partial [0.5729, 0.7117, 0.7041] (s = 0.0780);
  high__0 [0.7309, 0.7292, 0.6571]. The agent sometimes lands on a
  much worse model.
- So run-to-run error is not one number on this testbed: it is
  cell-dependent, driven by whether the agent's search bifurcates.
  The pooled sigma_hat hides this; the memo reports per-cell s
  alongside the group R* values. (With R=3, each cell's s^2 has 2 df,
  so per-cell s is noisy — but medium__2's near-zero variance is
  anomalous under pooling at p ~= 0.0003 per cell, so the
  heterogeneity itself is not a small-sample artefact.)

## Secondary (labelled)
- December effort slopes (high - medium), pure-error SE = 0.0423:
  all six fold x regime CIs include 0 (range -0.018 to +0.071).
  December data do not distinguish medium from high on this stratum.
- Drift panel (assumption sigma_July ~= sigma_Dec, printed with it):
  mean shift Dec(mean) - July = **-0.0197**, 95% CI [-0.0449, +0.0055]
  — includes zero. 2x sensitivity CI [-0.0701, +0.0307] — also includes
  zero. Wording-matched rep-1 comparison: -0.0244, CI [-0.0553,
  +0.0065]. **No defensible stratum-level drift claim.** Per-cell
  differences (record only, never claims): -0.119 to +0.083.

## Cost accounting
Source: COST_LEDGER.csv (reconciled to both accounts' spend files).
- December design attempts charged: n=34, total $107.09; per-run cost
  median $1.94, mean $3.15, max $26.07. Project total $125.63 incl.
  Wave 0 and the two condition-2 probes. NOTE: two scored runs
  (medium__1__partial__r3, high__0__partial__r3) were scored from
  their artifacts after runner deaths and their costs were never
  recorded — $125.63 is a floor for true spend.
- July same-stratum runs (published file): 12 runs, $32.35 total,
  mean $2.70, median $2.61, range $1.56-$4.59. December vs July:
  cheaper on the median ($1.94 vs $2.61), MORE expensive on the
  mean ($3.15 vs $2.70) — the December mean is pulled up by one
  $26.07 run. No "cheaper" claim is made: per-run prices mostly
  reflect API pricing and model version, not a like-for-like
  comparison. The binding answer to section 6.2's cost objection
  is R* = 1 (above): at the paper's own interval widths, no extra
  runs were needed, so the cost of replicates never arises.
- Cost vs quality, all 36 runs (34 with recorded costs): pooled
  Pearson r = +0.03 (p = 0.87) — no linear association. Pooled
  Spearman rho = +0.49 (p = 0.003) is a between-cell artefact
  (high-effort cells cost more per run); within cells (demeaned
  by cell), rho = -0.03 (p = 0.88) and r = -0.17 (p = 0.35):
  within a setting, a more expensive run did not score better.
  Example only: the priciest run of the design (high__0 rep 3,
  $26.07) produced the worst score in its cell (0.657 vs
  0.731 / 0.729).
- Launches and failures (pilot + retry, progress-log accounting):
  58 launches, 34 produced scores, 24 failed. (Three further
  scored runs — the Wave 0 sentinel and the two condition-2
  probes — were run manually outside the runner, for 37 scored
  runs in total.) Failures by cause: 10 launches killed when the
  runner died mid-run (machine replacement / session reaping);
  12 when the second account's credit ran out (the CLI died at
  startup, 11 at $0 and one at $0.99); 1 launcher refusal to run
  over a completed run's artifacts; 1 agent run that spent $2.32
  and ended without a scoreable result. Kill trigger K3 (agent
  failure rate > 25%) never fired on agent grounds.
- Max-rung probe (out of scope, one labelled point): $12.93,
  wAUC 0.7288 (fold 0, full).

## Also in the record (for the memo's methods section)
- S1: the authors' unmodified aggregator reproduces the published
  analysis_data_clean.csv exactly (144 rows, max diff ~9e-16).
- S2: unmodified evaluate.py reproduces a published cell's wAUC
  digit-for-digit (0.724498600559582), before and after the fork fix.
- The shipped harness cannot store replicates at all: its run-id
  parser (in BOTH evaluate.py and the aggregator) rejects replicate
  suffixes. The fork's only changes are the three parser/launcher
  fixes recorded in WAVE0_REPORT.md; no metric or aggregation
  computation code was touched.
- Other metrics: the harness recorded further metrics for every run
  (log-loss, per-class F1, MRI, accuracy). The freeze scoped the
  preregistered analysis to t-wAUC. The other metrics WERE examined
  post hoc on 2026-12-03 (EXPLORATORY.md) and are excluded from
  every claim in the memo; because they have already been looked
  at, any later use must be labelled exploratory with that date —
  a "preregistered secondary analysis" of them is no longer blind
  and will not be claimed. Final model names per replicate (the
  concrete bifurcation evidence) are extractable from the run
  artifacts via the aggregator if wanted.

## Scope limits (for the memo)
- Claims cover the Claude Code arm of Task 1 / t-wAUC only. The Codex
  arm is unmeasured (July Codex model unreachable — gpt-5.5 not
  available via the ChatGPT login; gpt-6-luna is the accessible
  default, not authorised by the freeze).
- The generic "agents need replicates" headline is already published
  (Arino de la Rubia & Pafka, Sept 2026) — cite them; only the
  Deng-specific quantities are claimed.
- July contrasts are not re-litigated: July n=1, drift vs July error
  aliased; the drift panel is a labelled component only.
