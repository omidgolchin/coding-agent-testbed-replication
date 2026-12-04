# Preregistration — Deng testbed replication
Status: **FROZEN 2026-12-02** (Omid's approval of the pilot, Claude-only
form, with his four conditions, 2026-12-02 09:11 EST). This file was
frozen before the first pilot run. The aggregator test (condition 1)
uses only the Wave 0 sentinel replicate, which predates the freeze.
Design authority: DESIGN_FREEZE.md (council 2026-12-01, amended by
Omid's decisions 2026-12-02); not included in this repository.

## Scope (as approved)
One stratum of He, Liu, Kuhlman & Deng (arXiv:2607.06413), Task 1 /
t-wAUC, authors' public harness at commit 15063eb with the fork changes
recorded in WAVE0_REPORT.md.
- **Claude Code arm (the pilot):** claude-opus-4-7 via API key.
  In-scope cells: effort {medium, high} × fold {0,1,2} × regime
  {full, partial} = 12 cells. Replicates: Wave 1 = rep 1 of all 12;
  Wave 2a = σ-probe subgrid to R=3 (subgrid fixed in the freeze);
  completion waves only within the credit ceiling below.
- **Cost probes (Omid's condition 2):** one high cell and one max cell
  run first; their costs reported to Omid before the rest of Wave 1 is
  committed. The max cell is a probe only — the max rung is NOT in
  scope unless Omid later extends it.
- **Codex: EXCLUDED.** No Codex runs in this pilot (Omid's condition 4).
  gpt-6-luna may be proposed later as a labelled exploratory arm, after
  the Claude cells; it is not authorised by this freeze.

## Budget (Omid's condition 3 — supersedes the freeze's $150 cap)
Hard stop at the Anthropic organisation credit: cumulative project
spend ceiling **$50.00** (Wave 0 spent $1.52; pilot budget = the
remaining ≈$48.48). Stops occur only at whole-cell boundaries — a cell
is launched only if the ledger's cumulative spend plus a conservative
per-cell allowance keeps the projection under the ceiling; no cell is
ever partially replicated by a mid-run stop. Every run, probe and
attempt is logged in COST_LEDGER.csv.

## Estimands and endpoints
- Primary: December-2026 pure run-to-run error σ_run (saturated
  cell-means model on the Claude cells; within-cell variance), and R*
  at full CI width W = 0.50 for the effort contrast. Verdict bands
  frozen: R* ≤ 2 vindication / 3–7 insufficiency / ≥ 8
  defence-in-trouble; band ranges reported when the R* CI straddles a
  boundary.
- Secondary (labelled): December slopes with pure-error denominators;
  stratum-level drift shift vs published values, printed only with the
  σ_July ≈ σ_Dec assumption and 2× sensitivity. No per-cell drift claims.
- Heterogeneity switch: Levene p < 0.01 or variance ratio > 3 (by effort
  or regime) demotes the pooled σ².

## Failure and exclusion rules (pre-committed)
Only launch failures earn one flagged replacement; refusals one refill
then censor; no prompt-variation workarounds; ≤3 attempts per slot;
every attempt logged and charged. The paper's validity screen applies
unchanged (Task 1 has no a-DLD exclusions).

## Kill triggers
K1 scoop (arXiv v2 / upstream commits / Deng's reply) · K3 pilot failure
rate > 25% · K4 mid-build backend substitution · K5 trivial σ → pilot
memo · K6 large/cell-specific drift → freeze §6 fallback · K7 Jan 2
calendar kill → pilot-scale memo delivers Jan 5 · K8 Deng asks us to
stop. (K2, the freeze's dollar-cap projection, is replaced by the
credit ceiling above.)

## Model freeze (Wave 0 outcomes, 2026-12-02)
- Claude: claude-opus-4-7 via API key — reachable, efforts
  medium/high/max accepted. Frozen.
- Codex: excluded (above). gpt-5.5 unreachable via ChatGPT
  subscription (gpt-6-luna is the accessible default) — recorded for
  any later exploratory-arm proposal.
