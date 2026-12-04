# Metric sheet — Deng replication (verified against repo code, 2026-12-02)

Source: fork/experiment/harness/metrics.py and evaluate.py at commit
15063eb, plus results/master_results.csv as shipped.

## Primary metric: t-wAUC (weighted_auc)
- Definition: `weighted_auc()` — one-vs-rest ROC AUC over action classes
  {1,2,3,4}; each class's AUC is weighted by that class's frequency in the
  held-out y_true; weights renormalised over classes with a valid AUC.
- Range [0,1]; HIGHER is better. It is the aggregator's `primary_metric`
  for (task=timestep, metric=wauc).
- "t" = timestep (Task 1): predicting the next action in the anagram-game
  sequence. Task 1 cells are named `__timestep__wauc__`.
- S2 verification (2026-12-02): re-running the unmodified evaluate.py on
  the stored original cell codex__timestep__wauc__low__0 reproduced
  weighted_auc = 0.724498600559582, identical to the shipped
  master_results.csv value to all printed digits.

## Cell registry (Task 1, wauc stratum — the replication scope)
- Codex: reasoning {low, medium, xhigh} × fold {0,1,2} × regime
  {full, partial} = 18 cells.
- Claude Code: reasoning {medium, high, max} × fold {0,1,2} × regime
  {full, partial} = 18 cells.
- Effort-ladder alignment (paper §3.1): Codex low ↔ Claude medium
  (rung 1); Codex medium ↔ Claude high (rung 2); Codex xhigh ↔ Claude
  max (rung 3). In-scope per the freeze: all Codex rungs; Claude rungs
  1–2 only (12 cells).

## KNOWN GAP — paper-side quantities NOT in the repo
The published analysis_data_clean.csv carries 12 columns the repo's
aggregator does not produce: regime, agent_cc, effort_ladder, effort_lin,
effort_quad, tokens_fresh_total, tokens_cached_total, usd_combined,
primary_perf_norm, nonprimary_metric, nonprimary_perf_norm, model_type.
In particular **primary_perf_norm** — the standardised performance scale
on which the paper's Table 5 slopes are estimated — is computed
paper-side; its standardisation constants are not in the repo code.
Consequence (statistician's objection, confirmed): fresh-run U values
can be computed on the raw metric scale exactly, but placing them on the
paper's standardised scale requires reconstructing the normalisation
from the published 144 rows (feasible: the aggregator reproduces all 53
shared columns exactly — S1, 2026-12-02 — so the paper-side columns can
be reverse-engineered against the shipped file, and any reconstruction
must be validated cell-by-cell before the pilot's first run).
