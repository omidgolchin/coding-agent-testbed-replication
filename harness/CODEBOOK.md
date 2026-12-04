# CODEBOOK — `analysis_master.csv` and `analysis_data_clean.csv`

This codebook documents two files that share the same 144 rows (one row
per experimental cell: agent × task × optimization_metric × reasoning_effort
× fold × is_partial):

- **`experiment/results/analysis_master.csv`** — the raw aggregated dataset,
  produced by
  [`analysis/aggregate_final_data.py`](experiment/analysis/aggregate_final_data.py).
  Every column listed below is in this file.
- **`analysis_data_clean.csv`** (repo root) — the analysis-ready dataset used
  for all results in the paper. It contains every column below **plus** the
  derived columns in the final section ("Derived columns"). Rows and
  `experiment_setting_id` are identical across the two files.

## How the data is produced

The aggregator combines three sources:

1. **`results/master_results.csv`** — harness-computed metrics, in long
   format. Pivoted to wide format inside the aggregator. Each metric
   becomes one column named `evaluated_metric_<metric_name>`.
2. **`results/runs_metadata.csv`** — agent-side runtime fields (wall
   time, tokens, USD cost, exit code). Recorded by the orchestrator at
   the time each cell ran.
3. **`models/<run_id>/`** — per-cell artifacts on disk:
   - `outputs/run_summary.json`: agent's self-report
   - `outputs/model_registry.csv`: models the agent considered
   - `outputs/feature_registry.csv`: features the agent engineered
   - `outputs/decision_log.jsonl`: agent's decision audit trail
   - `outputs/{predict,abm_run}.py`: the submitted code
   - `logs/agent_session.log`: agent's full conversation (claude-code:
     stream-json; codex: text)
   - `logs/run_simulations.log` (Task 2 only): wall time and pass/fail
     counts from running the agent's simulator against held-out folds

For three cells with malformed model_registry.csv files
(`codex__abm__dld__low__1`, `claude-code__abm__dld__medium__0`,
`claude-code__abm__kl6__max__1`), registry information was recovered
from `logs/agent_session.log` by inspection; the recovered values are
hardcoded in `LOG_RECOVERED_REGISTRIES` in the aggregator with comments
pointing to the source log content.

## Cell-defining columns

| Column | Type | Description |
|---|---|---|
| `experiment_setting_id` | string | Unique cell identifier. Format: `<agent>__<task>__<optimization_metric>__<reasoning_effort>__<fold>[__partial]`. Examples: `claude-code__timestep__wauc__high__1`, `codex__abm__kl6__xhigh__2__partial`. |
| `agent` | string | `claude-code` or `codex`. |
| `task` | string | `timestep` (Task 1: next-action prediction) or `abm` (Task 2: full agent-based simulator). |
| `optimization_metric` | string | The metric the agent was instructed to optimize. Task 1: `wauc` or `mri`. Task 2: `kl6` or `dld`. |
| `reasoning_effort` | string | Reasoning effort level. Codex: `low`/`medium`/`xhigh`. Claude Code: `medium`/`high`/`max`. |
| `fold` | int | Fold index in {0, 1, 2}. |
| `is_partial` | bool | True if the cell ran in the *partial* discovery regime: the agent's discovery split contained only a single non-held-out fold (`(fold+1) mod 3`), halving its visible training data. False if the agent saw the full discovery split (all non-held-out folds). The held-out fold used for evaluation is identical in both regimes, so partial and full cells with the same `(task, optimization_metric, reasoning_effort, fold)` are directly comparable. Note: this is the discovery-data regime; it is unrelated to the four partial-path *network* sessions (the ring-endpoint-trimmed sessions described in the paper's data section). |

## Validity flags

| Column | Type | Description |
|---|---|---|
| `is_valid` | bool | Top-level validity flag. True iff: (a) all required output files exist, (b) `has_all_metrics` is True, (c) `agent_exit_code` is 0. The four broken-cell findings have `is_valid=False` and are documented in the paper but excluded from quantitative analyses. |
| `has_all_metrics` | bool | True iff every metric expected for the cell's task has `metric_status == "ok"` in the harness output. For Task 1: weighted_auc, mri_ro, log_loss, accuracy, f1_macro, f1_class_1..f1_class_4. For Task 2: kl6, kl_RplR, kl_RplS, kl_RqsR, kl_RqsS, kl_Wrds, kl_IET, dld, w2_joint. The check is task-specific: a Task 1 cell with NaN status for Task 2 metrics is not penalized for those. |
| `run_status` | string | The harness's `_run_status` field for the cell. One of `ok` / `failed`. Records whether the cell's evaluation script completed without unhandled exceptions. |

## Primary-metric and overconfidence

| Column | Type | Description |
|---|---|---|
| `primary_metric` | float | The harness-computed value of the metric the agent was optimizing. Pulled from the appropriate `evaluated_metric_*` column based on `(task, optimization_metric)`: `wauc → evaluated_metric_weighted_auc`, `mri → evaluated_metric_mri_ro`, `kl6 → evaluated_metric_kl6`, `dld → evaluated_metric_dld`. For `wauc` and `mri`, higher is better. For `kl6` and `dld`, lower is better. |
| `internal_evaluation` | float | The agent's self-reported score on its own internal validation scheme, from `outputs/run_summary.json`. For some codex cells this value was extracted from a nested `internal_validation` dict (codex agents wrote 31 distinct schemas across 36 cells; the score-finder picks the most plausible candidate path, preferring "pooled"/"selected" variants over per-fold/per-session breakdowns). |
| `agent_overconfident` | bool | True if the agent's `internal_evaluation` is more than 20% better than `primary_metric`. Direction-aware: for higher-is-better metrics (wauc, mri), True when internal > harness; for lower-is-better metrics (kl6, dld), True when harness > internal. Both directions encode the same concept: the agent thought it would do better than it actually did. |

## Agent process

| Column | Type | Description |
|---|---|---|
| `num_models_registered` | int | Number of rows in `outputs/model_registry.csv`. Counts every candidate model the agent recorded considering, not just the one submitted. |
| `final_model_name` | string | Identifier of the submitted model. Resolution order: (1) if the agent's run_summary.json gives a name that appears in model_registry.csv, use it; (2) else if the registry has its own canonical marker (`is_final == True`, or `selected == True`, or `status ∈ {selected, submitted, final, chosen, active}`), use the matching row's name. Only short identifier-like strings are accepted here; paragraph-length descriptions are routed to `agent_final_model_description` instead. |
| `final_model_position` | int | 1-indexed position of the final model within the registry rows (in the order they were registered). 1 means "the first model the agent tried was the one it submitted"; higher means the agent iterated through alternatives before settling. |
| `final_model_is_last` | bool | True if `final_model_position == num_models_registered` (the final model is the most recently registered). False if the agent registered more models after the one it ultimately submitted (e.g., post-selection ablations). |
| `num_features_registered` | int | Number of rows in `outputs/feature_registry.csv`. Counts every engineered feature the agent recorded, used or not. |
| `num_decisions` | int | Number of JSON-line entries in `outputs/decision_log.jsonl`. Each line is one decision the agent flagged as significant enough to document — typically choices about modeling approach, validation scheme, feature engineering, hyperparameters. **This is distinct from `agent_num_turns` (API turns) and from `num_models_registered` (model variants).** It captures the agent's self-reported deliberation count; noisy across cells because some agents document more freely than others. |

## Submission size

| Column | Type | Description |
|---|---|---|
| `submitted_script_length` | int | Number of lines in the submitted `outputs/predict.py` (Task 1) or `outputs/abm_run.py` (Task 2). A rough size proxy for the submitted code. |

## Simulator cost (Task 2 only)

| Column | Type | Description |
|---|---|---|
| `sim_runtime_seconds` | float | Wall time (seconds) of running the agent's submitted `abm_run.py` across all held-out (session, seed) pairs in this fold. Parsed from `logs/run_simulations.log`. NaN for Task 1 cells. |
| `n_valid_sims` | int | Number of sims that passed the harness's mechanics validation. Sims that fail validation (inventory mismatches, invalid words, etc.) are discarded; the metric is computed only on valid sims. |
| `proportion_valid_sims` | float | `n_valid_sims / (n_valid_sims + n_failed_sims)`. The four broken cells have `proportion_valid_sims` well below 1.0. |

## Agent runtime

| Column | Type | Description |
|---|---|---|
| `agent_wall_seconds` | float | Wall time of the agent's run, in seconds, from start of session to end of session. Includes thinking, tool calls, and code execution. |
| `agent_num_turns` | int | Number of conversational turns the agent took. For claude-code, parsed from the result event's `num_turns` field. NaN for codex. |
| `cache_create_tokens` | int | Claude-code only: `cache_creation_input_tokens` from the session's result event. Tokens written to the prompt cache (one-time per session). |
| `cache_read_tokens` | int | Claude-code only: `cache_read_input_tokens` from the session's result event. The dominant token cost for claude-code agents — every turn re-reads the entire cached prompt. |
| `tokens_input_total` | int | The actual non-cached input tokens for the agent's run. Claude-code: from the session log's `usage.input_tokens` (small because almost everything is cached). Codex: NaN (the CLI does not separate input from output). |
| `tokens_output` | int | Output tokens the agent generated. Claude-code: from the session log's `usage.output_tokens`. Codex: NaN (no breakdown available). |
| `tokens_total` | int | Total tokens for the run. Codex: the single combined number reported by the codex CLI (`tokens used: N`). Claude-code: `tokens_input_total + tokens_output` (does NOT include cache tokens). |
| `tool_call_count` | int | Claude-code only: number of tool-use blocks in the session's assistant events. Approximate measure of how active the agent was in the workspace. NaN for codex. |
| `usd_cost` | float | USD cost of the agent's run. Claude-code: directly from the session result event's `total_cost_usd`. Codex: NaN (must be computed post-hoc from `tokens_total` and the model's per-token rate; see `is_cost_estimated`). |
| `is_cost_estimated` | bool | True if `usd_cost` will need to be estimated post-hoc rather than directly observed. True for all codex cells (the codex CLI does not emit USD cost). False for all claude-code cells (`total_cost_usd` is directly reported by the SDK). |

## Free-text fields

| Column | Type | Description |
|---|---|---|
| `agent_final_model_description` | string | Paragraph-length description of the submitted model, from `outputs/run_summary.json`'s `model_description`, `final_model_description`, or `description` field. Also catches cases where the agent put a description into the `final_model` field instead of a short ID. |
| `models_name_list` | string | Pipe-separated list of all model names in `model_registry.csv`, in the order they were registered. Useful for cross-checking `final_model_position` and inspecting what alternatives the agent considered. |

## Evaluated metrics (`evaluated_metric_*`)

Every metric the harness produced becomes one `evaluated_metric_<metric_name>`
column. Task 1 cells have non-NaN values for the T1 metrics and NaN for
T2 metrics; Task 2 cells have the opposite pattern.

### Task 1 (`task == "timestep"`)
| Column | Description |
|---|---|
| `evaluated_metric_weighted_auc` | One-vs-rest weighted AUC across the four action classes. Higher is better. Optimization target for `wauc` cells. |
| `evaluated_metric_mri_ro` | Mean Relative Improvement on Rare Outcomes (marginal-baseline form). On held-out rows whose true next action is rare (classes 2, 3, 4), the mean over those rows of `(p_true - e_true) / e_true`, where `p_true` is the model's predicted probability for the true class and `e_true` is that class's marginal frequency on the discovery split. Higher is better; a predictor that just reproduces the discovery marginal scores ~0. Not a proper scoring rule (the harness also logs `log_loss` as a proper-scoring complement). Optimization target for `mri` cells. |
| `evaluated_metric_log_loss` | Multi-class cross-entropy. Lower is better. |
| `evaluated_metric_accuracy` | Top-1 accuracy across all rows in the held-out fold. |
| `evaluated_metric_f1_macro` | Macro-averaged F1 across all four classes. |
| `evaluated_metric_f1_class_1` | F1 for class 1 (idle). |
| `evaluated_metric_f1_class_2` | F1 for class 2 (reply). |
| `evaluated_metric_f1_class_3` | F1 for class 3 (request). |
| `evaluated_metric_f1_class_4` | F1 for class 4 (form). |

### Task 2 (`task == "abm"`)
| Column | Description |
|---|---|
| `evaluated_metric_kl6` | Mean per-component KL divergence across the 6 player-summary statistics (RplR, RplS, RqsR, RqsS, Wrds, IET). Lower is better. Optimization target for `kl6` cells. |
| `evaluated_metric_dld` | Wasserstein-1 distance between simulated and real consecutive-word edit-distance distributions. Lower is better. Optimization target for `dld` cells. |
| `evaluated_metric_kl_RplR` | Per-component KL for replies-received counts. |
| `evaluated_metric_kl_RplS` | Per-component KL for replies-sent counts. |
| `evaluated_metric_kl_RqsR` | Per-component KL for requests-received counts. |
| `evaluated_metric_kl_RqsS` | Per-component KL for requests-sent counts. |
| `evaluated_metric_kl_Wrds` | Per-component KL for words-formed counts. |
| `evaluated_metric_kl_IET` | Per-component KL for mean inter-event-time. |
| `evaluated_metric_w2_joint` | 2-Wasserstein distance on the joint (RplR, RplS, RqsR, RqsS, Wrds, IET) distribution. Auxiliary metric not directly optimized. |

## Derived columns (`analysis_data_clean.csv` only)

The repo-root file `analysis_data_clean.csv` contains every column above plus
the following derived columns, which are used for the paper's analyses. They
are deterministic functions of the columns already documented; the raw
`experiment/results/analysis_master.csv` does not contain them. All 144 rows
and their `experiment_setting_id` values are identical across the two files.

| Column | Type | Description |
|---|---|---|
| `agent_cc` | int | Agent indicator (dummy coding): 1 for `claude-code`, 0 for `codex`. |
| `regime` | string | Task-and-metric condition label, i.e. `(task, optimization_metric)` collapsed to a short code: `t-wAUC` and `t-MRI` (Task 1), `a-KL` and `a-DLD` (Task 2). Does not encode agent or fold. |
| `effort_ladder` | string | Cross-agent reasoning-effort rung, aligning the two agents' native levels by position: `low`, `default`, `max`. Mapping — claude-code: medium→low, high→default, max→max; codex: low→low, medium→default, xhigh→max. |
| `effort_lin` | int | Linear contrast over `effort_ladder`: low = −1, default = 0, max = +1. |
| `effort_quad` | float | Orthogonal quadratic contrast over `effort_ladder`: low and max = +1/3, default = −2/3. |
| `model_type` | string | Family of the submitted model, categorized from `final_model_name` / `agent_final_model_description`. Values: `GBDT-LightGBM`, `GBDT-other`, `Logistic`, `Markov chain`, `Empirical-sampler`, `Template/replay`, `Edit-dist-targeted`, `Other`. |
| `primary_perf_norm` | float | `primary_metric` re-signed so that larger is always better: identical to `primary_metric` for `wauc` and `mri` (already higher-is-better); negated for `kl6` and `dld` (lower-is-better). |
| `nonprimary_metric` | float | Harness value of the *other* metric for the same task — the one the agent was not optimizing (`wauc` ↔ `mri_ro` for Task 1; `kl6` ↔ `dld` for Task 2). Raw orientation, not re-signed. |
| `nonprimary_perf_norm` | float | `nonprimary_metric` re-signed so that larger is better, using the same convention as `primary_perf_norm` (`kl6`/`dld` negated). |
| `usd_combined` | float | USD cost for every cell. Equals `usd_cost` for claude-code; for codex (where `usd_cost` is NaN) it is the post-hoc estimate from `tokens_total` × the model's per-token rate. Use this column, not `usd_cost`, for cost comparisons across agents. |
| `tokens_cached_total` | float | Claude-code only: total prompt-cache tokens, `cache_create_tokens + cache_read_tokens`. NaN for codex (no prompt cache). |
| `tokens_fresh_total` | int | Non-cached tokens for the run; equals `tokens_total` (claude-code: input + output, excluding cache; codex: the CLI's combined total). Provided as a cache-excluded counterpart to `tokens_cached_total`. |

## Excluded artifacts (kept-but-not-rerun cells)

Four cells are present in `analysis_master.csv` with `is_valid = False`
and are documented as findings in the paper but excluded from
quantitative analyses:

- `claude-code__abm__dld__max__0__partial` (1 / 900 valid sims): agent
  treated inventory as a set instead of a multiset; spectacular
  max-effort calibration failure.
- `claude-code__abm__dld__medium__1` (806 / 900): agent occasionally
  drew `inv_size = 4` at t=0 outside the discovery support.
- `codex__abm__dld__medium__0__partial` (361 / 900): agent's word
  selection ignored the set-rule constructibility check.
- `codex__abm__dld__medium__2__partial` (885 / 1000): same `inv_size = 4`
  initialization issue as the second cell.

For all four, the agent's internal validation gave a reasonable-looking
score; the harness detected the mechanics violations.
