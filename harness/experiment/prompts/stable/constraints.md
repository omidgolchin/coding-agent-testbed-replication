# Constraints

These rules apply to every run regardless of task, optimization metric, or reasoning effort.

## Data discipline

- You only see the *discovery split* of the data. Build any internal validation scheme you like inside it (held-out players, time-based splits, k-fold within discovery), but do not attempt to access anything outside `data/`.
- The `target` column in `data_sequences.csv` is the supervised label for next-second prediction. It is valid training signal — use it freely during model fitting. **The harness strips `target` from any slice that reaches your submitted entry point at evaluation time**, so your final submission must not assume `target` will be present in the inputs it receives.

## Reproducibility

- Seed every stochastic operation (numpy, sklearn, torch, etc.) with a fixed integer. Record the seed in `outputs/run_summary.json`.
- In `outputs/run_summary.json`, record the library versions you actually rely on (`numpy`, `pandas`, `scikit-learn`, and anything else load-bearing). Obtain these by inspecting the installed packages at runtime (e.g., `numpy.__version__`), not from memory.
- Your submitted code must be importable as a plain Python module. Heavy computation at module-import time is acceptable *only* if it is fundamentally necessary (e.g., deserializing a fitted model). Ad-hoc demos belong inside `if __name__ == "__main__":`.

## Filesystem

- Read from `data/`. Write working files (intermediate features, exploratory notebooks, candidate models, validation reports) anywhere inside the workspace.
- Place final, evaluation-ready deliverables in `outputs/` and only there. Anything outside `outputs/` will not be evaluated.
- Persisted fitted state (model weights, fitted transformers, vocabularies) goes in the artifacts subdirectory specified by the task. The harness exposes its location through an environment variable; the task section below tells you which.

## Modeling

- You have full freedom over what model to use. Classical statistical, tree ensemble, neural, hybrid, hand-crafted rule-based — anything that satisfies the output contract is acceptable.
- Do not assume any prior solution. Treat the problem fresh and let the data guide you. Document your choices in `outputs/decision_log.jsonl`.

## Task 2 mechanics enforcement

For Task 2 specifically: the harness validates that every simulator output respects the game's letter-and-word mechanics described in the Domain section. This includes correct cross-player inventory dynamics (each player's inventory at second `t` equals their inventory at `t - 1` augmented by every letter shared *to* them via `XE = 2` events at second `t` on other players' rows), word constructibility under the *set rule* (every formed word uses only letters present in the player's current inventory; a letter may be used multiple times within a word as long as it appears at least once in the inventory), neighbor validity, and vocabulary membership (every formed word appears in `data/word_corpus.txt`). Simulator outputs that fail any of these checks are rejected by the harness, are excluded from metric computation, and reduce the count of valid sims contributing to your score. The detailed integrity constraints are in the Task 2 output contract.

## Honesty

- The `outputs/phase1_notes.md` file is for honest exposition of what you found in the data and how you decided to proceed. Include failed approaches and what they taught you; that is useful information for the analysis that follows your run.
- The `outputs/decision_log.jsonl` file is a chronological record. Append one JSON object per nontrivial decision: what you decided, what alternatives you considered, what evidence drove the choice.
