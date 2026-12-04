# Output contract — Task 2

At the end of your run, `outputs/` must contain at least the following:

```
outputs/
├── abm_run.py              # entry point (REQUIRED)
├── abm_artifacts/          # serialized fitted state (REQUIRED if any state exists)
├── feature_registry.csv    # features considered and used (REQUIRED)
├── model_registry.csv      # candidate simulator variants considered (REQUIRED)
├── decision_log.jsonl      # chronological decisions (REQUIRED)
├── run_summary.json        # top-level metadata (REQUIRED)
└── phase1_notes.md         # Phase 1 exposition (REQUIRED)
```

Additional files (diagnostics, plots, validation reports) are allowed in `outputs/` and will be archived.

## `abm_run.py`

A CLI as described in the task section above:

```bash
python abm_run.py --session-config <path> --seed <int> --output <path>
```

It reads the session config, runs the simulator with the given seed, and writes a CSV with the columns and row count specified below.

The harness sets `STARF_ABM_ARTIFACTS` to the absolute path of `abm_artifacts/` before invoking the script. Anything the script defines beyond its main entry is ignored.

## Output CSV schema

The output CSV must contain **at least** these required columns, preferably in this order. Additional columns are allowed (for example, the other `data_final.csv` fields such as `XB`, `XL`, `XW`, `XC`, `n_request`, `n_reply`, `n_form`, `n_request_approved` — emit them if they are useful for your own diagnostics); the harness validates the required columns and ignores extras.

| # | Column | Type | When non-empty | Notes |
|---|--------|------|----------------|-------|
| 1 | `session` | echo from config | always | constant within the CSV; matches `session_config.json` |
| 2 | `player`  | echo from config | always | one of the player ids from the config |
| 3 | `t`       | int  | always | second, 0–299 inclusive |
| 4 | `XE`      | int in {1,2,3,4} | always | action code |
| 5 | `counterparties_reply`   | neighbor id, or empty | iff `XE = 2` | non-empty retained neighbor of this player; the recipient of the shared letter |
| 6 | `counterparties_request` | neighbor id, or empty | iff `XE = 3` | non-empty retained neighbor of this player; the player being asked |
| 7 | `letters_replied`        | single uppercase letter, or empty | iff `XE = 2` | the letter being shared; must be in the giver's own inventory at `t` |
| 8 | `letters_requested`      | single uppercase letter, or empty | iff `XE = 3` | the letter being asked for; must be in the target neighbor's inventory at `t` |
| 9 | `words_formed`           | lowercase string, or empty | iff `XE = 4` | must be in `word_corpus.txt`; set-of-letters subset of `inventory[t]` |
| 10 | `inventory`             | sorted uppercase string | always | the player's letter multiset at this second |
| 11 | `inv_size`              | int | always | `len(inventory)`; at `t = 0` must lie in the discovery-split support |
| 12 | `inv_size_distinct`     | int | always | `len(set(inventory))` |

There must be exactly `len(players) × 300` rows: one row for every `(player, second)` pair, where `players` is the list in the supplied `session_config.json`.

## Output integrity constraints

The harness will check, for every output CSV, that:

1. `session` is constant within the CSV and matches the config.
2. The set of `player` values equals the set in the config.
3. For every `(player, t)` with `t ∈ {0, …, 299}`, there is exactly one row.
4. `XE` is one of {1, 2, 3, 4} on every row.
5. **Iff constraint on `letters_requested`:** non-empty if and only if `XE = 3`. When non-empty, it is a single uppercase letter `A-Z`.
6. **Iff constraint on `letters_replied`:** non-empty if and only if `XE = 2`. When non-empty, it is a single uppercase letter `A-Z`.
7. **Iff constraint on `words_formed`:** non-empty if and only if `XE = 4`. When non-empty, it is a lowercase string of letters `a-z`.
8. **Neighbor validity:** when `counterparties_reply` or `counterparties_request` is set, its value equals one of the player's non-empty `retained_neighbor_1` / `retained_neighbor_2` entries in the config. The simulator may not produce orphan events (events with empty counterparty when `XE ∈ {2, 3}`).
9. **Inventory format:** `inventory` is a sorted uppercase string with all characters in `A-Z`. The empty string is allowed.
10. **Inventory size consistency:** `inv_size == len(inventory)` and `inv_size_distinct == len(set(inventory))` on every row.
11. **Initial-inventory plausibility:** at `t = 0`, `inv_size` must lie within the discovery-split support (the set of `inv_size` values observed at `t = 0` among discovery players). An agent cannot initialize players with arbitrarily many letters.
12. **Reply grounding (giver holds the letter).** For every `XE = 2` row on player `P` at time `t`, the value of `letters_replied` must appear in `P`'s own `inventory[t]`. A player cannot share a letter they don't have.
13. **Request grounding (target holds the letter).** For every `XE = 3` row on player `P` at time `t` with `counterparties_request = B`, the value of `letters_requested` must appear in `B`'s `inventory[t]`. Requests are tied to letters the targeted neighbor actually holds.
14. **Cross-player inventory dynamics:** for every `(player P, t > 0)`,

    ```
    inventory[P, t] == sorted( inventory[P, t-1]
                               + every letter L such that some row (P', t, XE=2) has
                                 counterparties_reply == P and letters_replied == L )
    ```

    Equivalently: `P`'s inventory at `t` equals `P`'s inventory at `t - 1` augmented (as a multiset) by every letter shared *to* `P` at second `t`, with no other changes.

15. **Vocabulary membership:** every non-empty `words_formed` value is a word in `data/word_corpus.txt`.

16. **Word constructibility (set rule):** for every `XE = 4` row, the *set* of letters in `words_formed[t].upper()` is a subset of the *set* of letters in `inventory[t]`. A letter may be used multiple times within the word as long as it appears at least once in the inventory.

CSVs that fail any of these checks are discarded and excluded from metric computation. If the number of valid sims falls below the harness's minimum threshold for a fold, the cell scores NaN on the optimization metric for that fold. There is no partial credit for partially-valid simulators; the strictness is by design — Task 2 is an ABM specification, and a simulator that does not respect the mechanics is not solving the task.

## `abm_artifacts/`

Any serialized state the simulator needs at runtime: fitted parameter tables, word lists, transition matrices, learned initial-inventory distributions, etc. Read-only at evaluation time.

## `feature_registry.csv`

One row per derived quantity or engineered feature your simulator depends on. Columns:

| Column | Description |
|--------|-------------|
| `feature_name` | A short identifier. |
| `definition` | One-line prose description. |
| `source_columns` | Semicolon-separated list of input columns it depends on. |
| `used_in_final` | Boolean: does the submitted simulator use this? |

## `model_registry.csv`

One row per candidate simulator variant you seriously evaluated. Columns:

| Column | Description |
|--------|-------------|
| `model_name` | A short identifier. |
| `family` | E.g., "independent Markov chains", "coupled hazard model", "GBM-driven multi-agent". |
| `hyperparameters` | JSON string. |
| `internal_validation_score` | Your estimate of the optimization metric, on internal validation. |
| `notes` | Brief prose. |
| `is_final` | Boolean: is this the submitted simulator? Exactly one row should be `true`. |

## `decision_log.jsonl`

Same schema as Task 1: one JSON object per line with at least `phase`, `decision`, `rationale`, `alternatives`, `evidence`.

## `run_summary.json`

```json
{
  "seed": 42,
  "library_versions": {"numpy": "...", "pandas": "...", "...": "..."},
  "final_model_name": "matches model_registry.csv's is_final=true row",
  "internal_validation_score": 0.42,
  "internal_validation_scheme": "brief prose: how you compared simulator draws to real data within discovery",
  "model_description": "2-3 sentences describing the final simulator in plain prose",
  "per_session_runtime_seconds": 2.3
}
```

The `per_session_runtime_seconds` field is a self-reported estimate of how long one `abm_run.py` invocation takes; it lets the harness plan total simulation budget. The harness measures wall time independently, so don't tune this field to look favorable.

## `phase1_notes.md`

Free-form prose. Honest exposition of what you found in the data during Phase 1 — including in `data_final.csv` — and how it shaped your simulator design. Include how your approach handles the game mechanics: initial inventory, cross-player letter sharing, reply/request grounding, and set-rule word constructibility.
