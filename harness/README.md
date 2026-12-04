# Agentic model discovery on networked anagram games

Data and code for the paper *An Experimental Design Approach to Evaluating Agentic AI's Autonomous Model Discovery* (He et al., in preparation). The repository contains the source game data, the prompts, all 144 agent runs with their full traces, the evaluation harness, and the analysis-ready dataset used in the paper.

## Contents

```
starf-anagram-game-model-discovery-data-collection/
├── README.md               This file
├── CODEBOOK.md             Column reference for analysis_master.csv and analysis_data_clean.csv
├── analysis_data_clean.csv Analysis-ready dataset used for all results in the paper
└── experiment/
    ├── data_master/        Source data: game sessions and fold assignments
    │                         (TeamWords.csv, data_final.csv, data_network.csv,
    │                          data_sequences.csv, folds.csv, word_corpus.txt)
    ├── prompts/            Prompt components (stable/, factorial/, output_contract/)
    │                       and registry.csv, which records the SHA of every
    │                       component used in every cell
    ├── harness/            Evaluation harness:
    │                         - build_prompt.py: assemble a cell's AGENTS.md
    │                         - provision_workspace.py: stage a per-cell workspace
    │                         - predict_runner.py: run a Task 1 submission
    │                         - run_simulations.py: run a Task 2 submission
    │                         - metrics.py: Task 1 / Task 2 metric definitions
    │                         - evaluate.py: score a run and write result CSVs
    │                         - make_folds.py, extract_word_corpus.py,
    │                           record_run_metadata.py: data prep and bookkeeping
    ├── analysis/           Dataset assembly:
    │                         - aggregate_final_data.py: build analysis_master.csv
    │                         - validate.py: post-hoc checks on the assembled data
    ├── orchestrator/       Cell launcher (launch_cell.sh)
    ├── models/             One directory per experimental cell (144 total).
    │                       Each cell contains:
    │                         - AGENTS.md: the exact prompt the agent received
    │                         - outputs/: the agent's submission
    │                         - logs/: agent_session.log, run_simulations.log
    │                         - scripts/: the agent's working files
    ├── logs/               Environment snapshot (env_freeze_baseline.txt)
    └── results/
        ├── master_results.csv    Long-format metric results (input to aggregator)
        ├── runs_metadata.csv     Agent runtime metadata (input to aggregator)
        └── analysis_master.csv   Aggregated dataset, one row per cell
```

## Design

| Factor | Levels |
|---|---|
| Agent | claude-code, codex |
| Task | timestep (Task 1: next-action prediction), abm (Task 2: agent-based simulator) |
| Optimization metric | Task 1: wauc, mri. Task 2: kl6, dld |
| Reasoning effort | codex: low, medium, xhigh. claude-code: medium, high, max |
| Fold | 0, 1, 2 (3-fold session-grouped held-out split) |
| Discovery regime | full (all non-held-out folds) or partial (one non-held-out fold: `(fold+1) mod 3`) |

Total: 2 × 2 × 2 × 3 × 3 × 2 = **144 cells**. 140 are valid for analysis; the four invalid cells are listed below.

## Reasoning-effort ladder

Codex and Claude Code name their reasoning-effort levels differently. We align them by ladder position, not by name:

| Position | codex | claude-code |
|---|---|---|
| Low effort | low | medium |
| Mid effort | medium | high |
| High effort | xhigh | max |

The dataset keeps each agent's original level name in `reasoning_effort`. Cross-agent comparisons should use ladder position.

## Dataset files

Two tabular files describe the same 144 cells, with identical `experiment_setting_id` values and row order:

- **`experiment/results/analysis_master.csv`** — the aggregated dataset, one row per cell, produced by the aggregator below. Every column is defined in [`CODEBOOK.md`](CODEBOOK.md).
- **`analysis_data_clean.csv`** (repo root) — `analysis_master.csv` plus derived columns: an agent indicator, a task–metric condition label, effort contrasts, oriented performance scores, the non-optimized metric, a unified USD cost that fills in codex's estimated cost, and a cached/fresh token split. These columns are documented in the final section of [`CODEBOOK.md`](CODEBOOK.md). All results in the paper use this file.

## Rebuilding the analysis dataset

```bash
# 1. Check that the source CSVs are present
ls experiment/results/master_results.csv experiment/results/runs_metadata.csv

# 2. Run the aggregator
python experiment/analysis/aggregate_final_data.py

# Output: experiment/results/analysis_master.csv
```

The aggregator reads the two source CSVs and the cell directories. It does not modify any source file and can be re-run safely.

## Running a single cell

```bash
AGENT=<claude-code|codex> N_SEEDS=100 PER_CALL_TIMEOUT=60 \
  bash experiment/orchestrator/launch_cell.sh \
  --task <t1|t2> \
  --metric <wauc|mri|kl6|dld> \
  --reasoning <level> \
  --fold <0|1|2> \
  [--partial]
```

The launcher assembles the cell's AGENTS.md, provisions a workspace from `experiment/data_master/` and `experiment/prompts/`, runs the agent CLI, and evaluates the submission against the held-out fold.

## Invalid cells

Four cells failed the harness's simulation validation. They are kept in the repo, appear in the dataset with `is_valid = False`, and are described in Appendix B of the paper:

- **`claude-code__abm__dld__max__0__partial`** (1 of 900 sims valid): inventory treated as a set instead of a multiset. A max-effort run costing $15.37 whose own internal validation reported a strong score.
- **`claude-code__abm__dld__medium__1`** (806/900): t=0 inventory occasionally drawn with `inv_size=4`, outside the discovery support.
- **`codex__abm__dld__medium__0__partial`** (361/900): word formation skipped the set-rule constructibility check.
- **`codex__abm__dld__medium__2__partial`** (885/1000): same t=0 `inv_size=4` issue.

## Notes on data quality

Three cells (`codex__abm__dld__low__1`, `claude-code__abm__dld__medium__0`, `claude-code__abm__kl6__max__1`) wrote malformed `model_registry.csv` files (unquoted commas inside JSON-shaped or sentence-shaped fields). Their registry fields in `analysis_master.csv` were recovered from `logs/agent_session.log` and hardcoded in the aggregator; see `LOG_RECOVERED_REGISTRIES` in `experiment/analysis/aggregate_final_data.py` and the comments above it, which trace each value to its log content.

For codex cells, the codex CLI reports a single combined token total (`tokens used: N`) rather than separate input and output counts. This appears in `analysis_master.csv` as `tokens_total`; `tokens_input_total` and `tokens_output` are NaN for codex cells. `is_cost_estimated` is True for codex (USD cost not reported by the CLI) and False for claude-code (`total_cost_usd` from the SDK).

`experiment/prompts/backup/` holds superseded drafts that no registered run used. The prompt each cell actually received is its `AGENTS.md`; the component SHAs per cell are in `experiment/prompts/registry.csv`.

## Citation

If you use this dataset, please cite:

> He, H. et al. (in preparation, 2026). An Experimental Design Approach to Evaluating Agentic AI's Autonomous Model Discovery.

## Contact

Hao He, haoh@vt.edu, Virginia Tech Department of Statistics.
