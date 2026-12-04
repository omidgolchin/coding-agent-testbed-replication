# Task: agent-based simulator

You are building a *stochastic simulator* that generates complete 300-second multi-agent trajectories for an entire session at a time. Quality is judged by comparing the emergent distribution of properties from simulated sessions against the corresponding distribution from held-out experimental sessions.

You are not building a one-step-ahead predictor. You are building a generator: a complete model of the session that, when run, produces a plausible 300-second trace for all players listed in the provided session configuration.

## Additional data file for this task

Beyond `data_sequences.csv` and `data_network.csv`, you also have:

### `data_final.csv`

One row per (session, player, second), with event detail attached. Relevant columns beyond those in `data_sequences.csv`:

| Column | Description |
|--------|-------------|
| `counterparties_reply`   | When `XE = 2` (reply), the player id of the neighbor that the reply was directed to. Empty / NaN otherwise. |
| `counterparties_request` | When `XE = 3` (request), the player id of the neighbor that was asked. Empty / NaN otherwise. |
| `words_formed`           | When `XE = 4` (form), the word string that was formed. Empty / NaN otherwise. |

Your simulator's output must conform to this exact schema (same column names, same types, same empty/NaN semantics on inapplicable rows). The harness validates this and rejects malformed outputs.

## Modeling decisions left to you

The session config (described below) gives only the *structural* setup: session id, the list of players, and the network topology. Everything else is a modeling choice. In particular:

- **Initial conditions.** The original game protocol deals each player a private set of letters at the start. These initial letter sets are not in the discovery data as a separate field and are not provided in the session config. You decide how to handle them. Options range from explicitly modeling letter dynamics (e.g., sample initial letters from a distribution inferred from the discovery data) to bypassing the letter abstraction entirely and generating `XE` sequences directly conditioned on player position, time, and any features you construct.

- **Vocabulary.** When `XE = 4` (form), the simulator must produce a word string in the `words_formed` column. The set of admissible words is your decision. The discovery `data_final.csv` contains every `words_formed` entry across the observed sessions; building a vocabulary from this set is the obvious baseline. You may also use external English-word resources if you wish, provided they are available in your runtime.

- **Action grammar.** Whether `XE = 2` (reply) must be preceded by a matching `XE = 3` (request) from the targeted neighbor; whether the same word can be re-formed; whether a player's behavior depends on their letter inventory at all. The discovery data is your evidence for what is and is not consistent with real play. The prompt does not prescribe a specific game logic.

The metrics ($\mathrm{KL}_6$, $D_{\mathrm{LD}}$) are computed on *distributional* properties pooled across many simulated draws; they do not require your simulator to reproduce any specific held-out session, only to match the marginal statistics of held-out play.

## What you submit

A Python script at `outputs/abm_run.py` that runs as a CLI:

```bash
python abm_run.py \
    --session-config <path/to/session_config.json> \
    --seed <int> \
    --output <path/to/output.csv>
```

- `--session-config` points to a JSON file describing the session to simulate. Schema (example uses string ids, but ids may be integers in your actual data — see the note below):

  ```json
  {
    "session": "S27",
    "players": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"],
    "network": [
      {"player": "P1",  "neighbor_1": "P2", "neighbor_2": "P10"},
      {"player": "P2",  "neighbor_1": "P1", "neighbor_2": "P3"},
      {"player": "P3",  "neighbor_1": "P2", "neighbor_2": "P4"},
      "...": "..."
    ]
  }
  ```

  **ID handling.** Identifiers must match the type and values in the input files. Session and player ids may be integers or strings depending on how the data was processed. Treat session ids, player ids, and neighbor ids as opaque values and echo them exactly as they appear in `session_config.json` (do not cast to int, do not strip leading zeros, do not lowercase). Player ids are unique within a session; the same id value may appear in different sessions.

- `--seed` is the integer seed for this single simulation. **Different seeds must produce different draws; the same seed must reproduce the same draw exactly.** Reproducibility under a fixed seed is verified by the harness.

- `--output` is the path the script writes its result CSV to.

## Output CSV schema

The output CSV must have exactly these columns, in this order:

| Column | Type | Description |
|--------|------|-------------|
| `session` | echo from config | The session id, written exactly as it appears in `--session-config`. |
| `player`  | echo from config | One of the player ids from the config, written with the same type/value. |
| `t`       | int  | Second, 0–299. |
| `XE`      | int  | Simulated action code at time `t`, in {1, 2, 3, 4}. |
| `counterparties_reply`   | neighbor player id, or empty | The neighbor's player id (one of this player's `neighbor_1`/`neighbor_2`) when `XE = 2`; empty otherwise. |
| `counterparties_request` | neighbor player id, or empty | The neighbor's player id when `XE = 3`; empty otherwise. |
| `words_formed`           | string, or empty | The word string when `XE = 4`; empty otherwise. |

There must be exactly `len(players) × 300` rows: one row for every `(player, second)` pair, where `players` is the list in `session_config.json`.

### Output integrity constraints

The harness will check that:

- `session` is constant within a CSV and matches the config.
- The set of `player` values equals the set in the config (compared as strings to be type-agnostic).
- For every `(player, t)` with `t ∈ {0, …, 299}`, there is exactly one row.
- `counterparties_reply` is non-empty if and only if `XE = 2`.
- `counterparties_request` is non-empty if and only if `XE = 3`.
- `words_formed` is non-empty if and only if `XE = 4`.
- When `counterparties_reply` or `counterparties_request` is set, its value equals one of `neighbor_1` / `neighbor_2` for that player in the config (compared as strings).

CSVs that fail any of these checks are discarded and the run is marked failed.

## How the harness calls abm_run.py

For every held-out session, the harness calls your `abm_run.py` many times with different `--seed` values, producing many simulated draws of that same session. Across all held-out sessions and seeds, the total number of simulated sessions is on the order of 1,000.

Implications:

- Each invocation should complete in a small number of seconds. Aim for under 10 s per session on a modern laptop; under 1 s is excellent.
- The simulator is launched as a fresh process each time; expensive initialization (loading fitted models, vocabularies) must be fast to repeat, or split into a one-time `outputs/abm_artifacts/` load that the script reads at startup.
- The harness invokes `abm_run.py` with `cwd` set to your cell-fold root, so relative paths like `Path("data/...")` and `Path("outputs/abm_artifacts/...")` resolve the way they did during your development.

## Loading fitted state

Serialize any fitted state inside `outputs/abm_artifacts/`. The harness sets the environment variable `STARF_ABM_ARTIFACTS` to the absolute path of that directory before invoking your script. Inside `abm_run.py`:

```python
import os
from pathlib import Path

_ARTIFACTS = Path(os.environ["STARF_ABM_ARTIFACTS"])
# load fitted model / word list / parameters from _ARTIFACTS
```

Loading state once at the top of the script (before `argparse`) keeps repeated-invocation overhead minimal.
