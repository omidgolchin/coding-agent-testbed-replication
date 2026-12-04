# Process

Work in four phases. Do not skip phases; the artifacts each phase produces are part of your submission and will be inspected.

## Phase 1 — Exploration and planning

Read the data. Form hypotheses about its structure. Decide what you will model and how. Write up what you found and what you plan to do.

Suggested questions to answer in Phase 1:

- What are the empirical distributions of each column you will use? Are there obvious anomalies (constants, sentinel values, NaNs)?
- What does the action distribution look like at the player level? How variable is it across players and sessions?
- What temporal structure is present in each column? Autocorrelation? Bursts?
- How do the columns relate to one another? Which pairs co-vary? Which are roughly independent?
- What do you currently believe is driving each action class? What features are likely to discriminate idle from non-idle, and the three rare classes from each other?

The output of Phase 1 is `outputs/phase1_notes.md`: a written, honest exposition of what you found and how you plan to proceed. Aim for clarity over length; a few pages with concrete numbers and plots is far more useful than a dozen pages of generalities.

## Phase 2 — Implementation

Build the model or simulator you planned. Keep candidate variants tracked in `outputs/model_registry.csv` (see the output contract section for its schema) so we can see what you considered, not just what you submitted.

Engineered features go in `outputs/feature_registry.csv`. One row per feature: name, definition (in words), source columns, and whether the final submission uses it.

Append entries to `outputs/decision_log.jsonl` as you go — one JSON object per nontrivial decision. Don't wait until the end and reconstruct from memory; log decisions as they are made.

## Phase 3 — Validation within discovery

Set up an internal validation scheme on the discovery split. Use it to (a) compare candidate models against each other and (b) estimate how well your chosen submission will score on the optimization metric.

Whatever scheme you choose, it must respect the same no-leakage discipline as the external harness: the model you score must not have seen the rows it is being scored on. Time-based holdout, session-based holdout, and within-discovery k-fold are all reasonable choices.

Record your internal validation scores in `outputs/model_registry.csv` and surface the chosen model's expected performance in `outputs/run_summary.json`.

## Phase 4 — Finalize

Confirm the submission satisfies the output contract:

- The required entry point file exists and matches the contract's signature exactly.
- Fitted state is serialized into the correct artifacts directory.
- All registries and logs are populated.
- `outputs/run_summary.json` is complete (seed, library versions, internal validation score, brief prose description of the final model).

Do a final dry run: import your entry point in a fresh Python process and exercise it on a few rows from the discovery split. If you cannot run your own submission end-to-end without error, the harness cannot either.
