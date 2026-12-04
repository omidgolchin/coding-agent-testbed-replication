# Coding agent testbed: replication of one stratum

This repository holds a replication of one stratum of the coding agent
testbed in He, Liu, Kuhlman and Deng (arXiv:2607.06413). In that paper
each configuration was run once, and the limitations section notes
that replication at a larger scale was left to future work because of
the cost, and that this may limit the stability of the uncertainty
estimates.

I ran the replications for the Claude Code stratum of the t-wAUC
condition: two reasoning effort levels (medium and high), three
discovery folds, and the two discovery regimes (full and partial),
twelve configurations, three runs each, in December 2026. The runs
used the authors' own code, with three small fixes described below.

## Result

The standard deviation of the scores within a configuration was about
0.04 (pooled value 0.037). Turned into the number of replicates the
paper's confidence intervals would need, at a full interval width of
0.50, the answer is one, in every grouping tried: medium effort, high
effort, the full regime, and the partial regime. The single runs were
enough for this stratum.

The movement is not uniform. Some configurations give almost the same
score on every run. In others the agent sometimes lands on a much
worse model, and almost all of the movement comes from those. The
full numbers are in RESULTS_APPENDIX.md, and the analysis behind
them is in ANALYSIS.md.

## What is here

- PREREGISTRATION.md: the analysis plan, written before the runs.
- ANALYSIS.md and ANALYSIS.txt: the preregistered analysis and its
  raw output. RESULTS_APPENDIX.md: every number, in tables.
- EXPLORATORY.md: a look at the other metrics the pipeline computes,
  done after the fact and labelled as such.
- WAVE0_REPORT.md: the checks, made before anything was run, that the
  authors' code gives back their published numbers.
- METRIC_SHEET.md: what the t-wAUC metric is, read from the harness
  code.
- PILOT_LOG.md and COST_LEDGER.csv: how the runs were executed, what
  failed and why, and what each run cost. The project total was
  $125.63.
- analysis.py: the analysis script. run_pilot.sh: the batch runner
  the runs were made with.
- harness/: the authors' code (next section), with the run level
  results in harness/experiment/results/. master_results.csv and
  runs_metadata.csv carry the December runs next to the originals.

## The harness

harness/ is the authors' repository
(github.com/haohe13/starf-anagram-game-model-discovery-data-collection)
at commit 15063eb, under their MIT license (harness/LICENSE). Their
own readme and codebook are kept as harness/README.md and
harness/CODEBOOK.md.

Three files differ from the original, all in how run names are read,
so that replicate runs can be stored:

- experiment/harness/evaluate.py
- experiment/analysis/aggregate_final_data.py
- experiment/orchestrator/launch_cell.sh

The code that computes the scores was not touched. Before the runs,
the unmodified aggregation script reproduced the published
analysis_data_clean.csv exactly, and the evaluation script reproduced
one published score exactly (WAVE0_REPORT.md).

The model artifacts the runs produced (the experiment/models folder
in the original layout) are not included here; they come to about
900 MB. The run level data is in the results files above.

## Running the analysis

analysis.py reads the results file and the published data. The two
path constants at the top of the script (ROOT and EXP) point at the
working layout the runs were made in. Point EXP at this repository's
harness/experiment folder and the July data path at
harness/analysis_data_clean.csv, then run:

    python3 analysis.py

## Scope

Only the Claude Code stratum of the t-wAUC condition was replicated.
The Codex stratum was not: the model behind it is no longer offered,
so those configurations cannot be run again as published.
