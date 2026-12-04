# Wave 0 report — Deng replication (2026-12-02)
Spend: **$1.52** of the $10 Wave 0 ceiling (all Anthropic; Codex side $0
cash via ChatGPT subscription). Anthropic credit remaining ≈ $48.48 of
$50. Pilot NOT started (not approved). Nobody contacted.

## Smoke tests — all pass
- **S0 (fork hygiene):** the fork differs from pinned commit 15063eb in
  exactly two code files: launch_cell.sh (+11 lines, the --rep suffix)
  and evaluate.py (+8 lines, name-parser only — see deviation below).
  Everything else in the tree is byte-identical to upstream.
- **S1 (aggregator):** the paper's unmodified aggregate_final_data.py,
  run on the shipped sources, reproduces analysis_data_clean.csv on all
  53 shared columns (max abs diff 8.9e-16, float dust only). The 12
  published-only columns are paper-side additions (incl. primary_perf_norm).
- **S2 (evaluator):** unmodified evaluate.py on the stored original cell
  codex__timestep__wauc__low__0 reproduced weighted_auc =
  0.724498600559582, digit-identical to the shipped value. Re-run AFTER
  the parser fix: identical again. The parser change provably does not
  alter scoring of original cells.

## Deviation from the freeze (one, forced, recorded)
The freeze allowed ONE fork change (launcher --rep). Reality required a
second, smaller one: evaluate.py's run-id parser rejected replicate
directory names ('__r1' read as an unknown regime suffix), so no
replicate could ever be scored. Fix: parse_run_id now strips an optional
trailing __r<k> part before the existing validation; no metric code was
touched, and S2 was re-verified after the change (above). The shipped
aggregator (aggregate_final_data.py) has NOT yet been tested against
replicate rows — that check belongs to the pilot's first wave.

## Reachability (the question Wave 0 existed to answer)
- **Claude — branch (a), the good branch.** claude-opus-4-7 is alive via
  API key, freezable, and every in-scope effort (medium, high, max)
  accepted. Full sentinel cell (medium, fold 0, full, rep 1) ran
  end-to-end: 358 s wall, **$1.515421**, weighted_auc 0.720303.
  (July's original run of the same cell: 0.740184 — a single-cell
  December-vs-July difference of −0.020, recorded as a datapoint, not
  a finding: at n=1 vs n=1 it is exactly the aliased comparison the
  council warned against interpreting.)
  Cost note: $1.52 for a medium cell vs the paper's $4.19 pooled median
  — December Claude metering is materially cheaper than the council's
  planning figures, which reopens pilot scope (see decision below).
- **Codex — branch (b) via the only route available.** gpt-5.5 is NOT
  supported through Codex with a ChatGPT account (explicit API error:
  model_not_in_accessible_catalog). The account's accessible default
  model is **gpt-6-luna** (responds normally; effort ladder low→xhigh
  accepted). The API-key route — the only route that could test gpt-5.5
  at list prices — remains untested because the secure gateway errored
  for Omid three times. So the Codex arm as frozen (gpt-5.5) cannot run
  today; a Codex arm on gpt-6-luna is possible at $0 cash (subscription
  usage limits instead of dollars) under the freeze's branch-(b)
  demotions: no Codex drift claims, no Codex survival sentence, headline
  on Claude.
- Failed attempts (all logged in COST_LEDGER.csv): Codex sentinel #1
  hung on an unclosed stdin and was killed by a runtime restart (launcher
  invocations now redirect stdin from /dev/null — the harness's Claude
  branch already did this; its Codex branch does not); Claude sentinel
  #1 failed 401 from a credential-extraction error on our side (the
  vault entry is a record; its ['surrogate'] field is the usable value).

## Scoop check #1 (from Step 0): clean — arXiv still v1 only; upstream
repo untouched since July 2026 (2 commits ever).

## What the pilot decision now looks like
The freeze's pilot (42 runs, $50 gate) assumed both agents at July
prices. December facts change the arithmetic, not the design:
- Claude Wave 1 (12 cells × R1, metering + drift panel) at December
  prices ≈ $20–35 (medium cells $1.52; high cells untested, est. $3–5).
- A Claude σ-probe (6-cell subgrid to R3) ≈ $18–30. Combined pilot
  plausibly fits the remaining ~$48 credit, tight but real — versus the
  council's expectation that the Claude arm alone would break $150.
- Codex adds $0 cash in branch (b) but draws on ChatGPT usage limits
  and carries demoted claims.
Decision requested: approve the pilot in one of the forms offered in
chat (Claude-only / Claude + Codex-on-luna / hold). PREREGISTRATION.md
freezes the moment a form is approved.

## Addendum 2026-12-02 — pilot approved (Claude-only) + condition 1
Omid approved the pilot in Claude-only form with four conditions
(2026-12-02 09:11 EST); PREREGISTRATION.md frozen accordingly (credit
ceiling $50.00 cumulative replaces the $150 cap; Codex excluded).
**Condition 1 (aggregator on replicate rows):** the SHIPPED aggregator
failed the test — replicate rows emerged unparsed (all fields NaN,
is_valid=False), because aggregate_final_data.py carries its own copy
of the run-id parser with the same suffix blindness as evaluate.py.
Third fork change applied: the identical 5-line suffix-strip in its
parse_run_id. Re-test PASSES: the Claude sentinel replicate aggregates
as a valid row with primary_metric 0.720303 (matching evaluate.py), the
failed Codex attempt's row is correctly invalid, and all 144 original
rows still reproduce the published file to ≤8.9e-16. Fork diff is now
three files, all id-parsing/launcher only; no metric or aggregation
computation code touched.
