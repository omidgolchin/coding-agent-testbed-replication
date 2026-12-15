# How many runs does an AI-agent benchmark need? A replication of one stratum of a coding-agent testbed

A replication of one stratum of:

> He, Liu, Kuhlman & Deng, "An Experimental Design Approach to Evaluating
> Agentic AI's Autonomous Model Discovery," 2026.
> arXiv: [2607.06413](https://arxiv.org/abs/2607.06413)

**In one line:** the paper ran each agent configuration once. Run three
times, the same configuration's score varied more from run to run
(pooled SD 0.037) than the 18 published scores of this stratum vary from
each other (SD 0.027). To reach the precision of the paper's own
estimates on these runs, a design needs about two runs per configuration
(95% CI 2 to 4), a reading made after the fact and labelled as such.

![Each configuration's three December runs next to its one published run](writeup/fig_runs.png)

*Each row is one configuration: its three December runs (blue) and the
single published run (orange). Drawn by writeup/make_runs_figure.py
from the run-level files in this repository.*

## The question, in plain terms

In this testbed, an AI coding agent is handed data from a networked
anagram game and asked to build a model that predicts players' next
action. The score is the weighted AUC of that model on held-out data
(higher is better). The paper varies the agent's reasoning effort, the
data fold and whether the agent may explore all the training folds or
only one, and runs each configuration once. An agent is not deterministic: run it again and it
may build a different model. If that run-to-run variation is large, one
run per configuration can make differences between configurations look
more certain than they are. The paper's limitations section notes that
replication at a larger scale was left to future work because of the
cost, and that this may limit the stability of its uncertainty
estimates. This repository measures that variation directly.

## What was run

- **Stratum:** Claude Code (claude-opus-4-7), Task 1, target metric
  weighted AUC (t-wAUC).
- **Configurations:** effort {medium, high} × fold {0, 1, 2} × discovery
  regime {full, partial} = 12.
- **Runs:** 3 per configuration, 36 scored runs, 2 to 3 December 2026.
- **Code:** the authors' own harness at commit 15063eb, with three small
  changes to how run names are read (see "The harness" below). No
  scoring code was changed.
- **Checks before any run:** the authors' unmodified code rebuilt
  their published dataset on every shared column and reproduced one
  published score digit for digit (WAVE0_REPORT.md).
- **Plan:** the analysis plan was frozen on 2 December 2026, before the
  pilot runs (PREREGISTRATION.md).
- **Cost:** $125.63 for the whole project, including the checks
  (COST_LEDGER.csv).

## Result

Within a configuration, the scores varied with a standard deviation of
0.037 (pooled over the twelve configurations, 95% CI 0.029 to 0.051).
That is larger than the spread of the published scores themselves:
the 18 published Claude Code scores in this stratum have an SD of
0.027.

How many runs per configuration that calls for depends on the
precision wanted:

- On raw wAUC, the paper's own model of these 18 runs gives an
  effort-slope interval of full width 0.032. To reach that width, the
  design needs about two runs per configuration (95% CI 2 to 4), and
  three for the partial regime. A single run gives a width of about
  0.041. This reading was made after the fact.
- The preregistered target, a full width of 0.50, gives one run per
  configuration in every grouping. That target was taken from the
  paper's directed utility slopes, which are on a standardized scale;
  on raw wAUC it is far wider than any interval the paper reports. I
  report it as preregistered, but it does not show that single runs
  were enough.

![Runs needed per configuration against the target interval width](writeup/fig_rstar.png)

*Runs per configuration needed for a given full width of the 95%
interval on the effort slope, at the pooled run-to-run SD (band: 95%
CI for that SD). Drawn by writeup/make_figure.py.*

The variation is not even across configurations. Some give almost the
same score on every run; in others the agent sometimes lands on a much
worse model, and most of the variation comes from those. By the
preregistered test (Levene p = 0.78; variance ratios 1.22 between
effort levels and 1.68 between regimes) the switch to group-specific
estimates does not fire, so the pooled estimate is the primary one.

The December runs do not separate medium from high effort: no
comparison survives a Bonferroni correction. The December scores are
on average 0.020 below the July ones (95% CI -0.045 to +0.006), which
is not evidence of drift.

The write-up for this result is
[writeup/results.pdf](writeup/results.pdf). The full tables of the
preregistered analysis are in RESULTS_APPENDIX.md, to be read with
CORRECTIONS.md.

## Corrections, 4 December 2026

A check of every number in this repository against the run-level data
found errors in the analysis script and in the documents written from
its output. They are listed in CORRECTIONS.md and recomputed by
analysis_corrections.py. The preregistered files are left as they were.
Everything above uses the corrected values.

## What is here

- writeup/: the results write-up (results.pdf, from results.md), the
  scripts that draw its two figures (make_runs_figure.py,
  make_figure.py) and the script that builds the PDF.
- CORRECTIONS.md and analysis_corrections.py: what the check of 4
  December found, and a script that recomputes every corrected value.
- PREREGISTRATION.md: the analysis plan, written before the runs.
- ANALYSIS.md and ANALYSIS.txt: the preregistered analysis and its raw
  output, as first run. RESULTS_APPENDIX.md: every number, in tables.
- EXPLORATORY.md: a look at the other metrics the pipeline computes,
  done after the fact and labelled as such.
- WAVE0_REPORT.md: the checks, made before anything was run, that the
  authors' code gives back their published numbers.
- METRIC_SHEET.md: what the t-wAUC metric is, read from the harness
  code.
- PILOT_LOG.md and COST_LEDGER.csv: how the runs were executed, what
  failed and why, and what each charged attempt cost. The project
  total was $125.63.
- analysis.py: the preregistered analysis script. run_pilot.sh: the
  batch runner the runs were made with.
- harness/: the authors' code (next section), with the run-level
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

## Not included

- harness/experiment/data_master/data_final.csv, the game data the
  agents model (about 6 MB). It is in the authors' repository at the
  commit above, at the same path. Copy it there to rerun the harness.
- The model files the runs produced (the experiment/models folder in
  the original layout). The run-level scores are in the results files
  above, but the stored-model check in WAVE0_REPORT.md cannot be rerun
  without them.
- The batch runner's progress log. The launch counts in PILOT_LOG.md
  (launches, runner deaths) come from it; the charged attempts and
  credit failures are in COST_LEDGER.csv.

## Running the analysis

analysis_corrections.py reads the files in this repository directly
(it needs numpy and scipy):

    python3 analysis_corrections.py

The two figures are redrawn from the same files (they also need
matplotlib):

    python3 writeup/make_runs_figure.py
    python3 writeup/make_figure.py

analysis.py is kept as preregistered, including its hard-coded paths.
To rerun it, point EXP at this repository's harness/experiment folder
and JULY at harness/analysis_data_clean.csv. Its output should match
ANALYSIS.txt; the parts it gets wrong are listed in CORRECTIONS.md.

## Scope

Only the Claude Code stratum of the t-wAUC condition was replicated.
The Codex stratum was not: GPT-5.5, the model behind it, could not be
reached from the accounts I had (the ChatGPT account does not support
it, and the API route was blocked), so those configurations could not
be run again as published.

## Licence and citation

My own files (the analysis scripts, the logs and the write-up) are
under the MIT licence in LICENSE. harness/ keeps the authors' MIT
licence (harness/LICENSE). To cite this replication, see
CITATION.cff, and cite He, Liu, Kuhlman and Deng (arXiv:2607.06413)
for the testbed itself.
