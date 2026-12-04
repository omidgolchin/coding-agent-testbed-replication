# Task: agent-based simulator

You are building a *stochastic simulator* that generates complete 300-second multi-agent trajectories for an entire session at a time. Quality is judged by comparing the emergent distribution of properties from simulated sessions against the corresponding distribution from held-out experimental sessions.

You are not building a one-step-ahead predictor. You are building a generator: a complete model of the session that, when run, produces a plausible 300-second trace for every player in the session, **including each player's letter inventory at every second**.

## Required output: full game-event trace with inventory

The simulator's output must reconstruct enough of the real `data_final.csv` schema that the simulated session could plausibly stand in for a real one. Every (player, second) row must include:

- `XE` — the action code at this second.
- `counterparties_reply`, `letters_replied` — when `XE = 2`, the neighbor receiving a shared letter and the letter being shared. Empty otherwise.
- `counterparties_request`, `letters_requested` — when `XE = 3`, the neighbor being asked and the letter being requested. Empty otherwise.
- `words_formed` — when `XE = 4`, the lowercase word string formed at this second. Empty otherwise.
- `inventory` — the player's current letter multiset at this second, written as a sorted uppercase string (e.g., `"AESS"`).
- `inv_size`, `inv_size_distinct` — the size and distinct size of `inventory`.

The full integrity contract is in the output-contract section; here we describe the *mechanics* the simulator must respect.

## Game mechanics the simulator must obey

These are not optional modeling assumptions. They are the actual rules of the game; the harness validates that your output respects them and discards outputs that do not.

1. **Reply attribution (giver's row).** An `XE = 2` event is recorded on the **giver's** row. The giver is the player who approved a prior request and is now sharing a copy of one of their letters. The giver's own inventory does not change. The recipient is identified by `counterparties_reply`. The shared letter is recorded in `letters_replied`. The giver must hold `letters_replied` in their own inventory at second `t` (the harness checks this). The simulator does not need to write a corresponding "received" row on the recipient's timeline at that second — the recipient's row at second `t` is whatever they were doing at that second (typically idle).

2. **Cross-player inventory update.** For each player `P` and each second `t > 0`:

   ```
   inventory[P, t] == sorted( inventory[P, t-1]
                              + every letter L such that some row (P', t, XE=2) has
                                counterparties_reply == P and letters_replied == L )
   ```

   This is the cross-player consistency the simulator must produce. When player A's row at time `t` has `XE = 2`, `letters_replied = L`, `counterparties_reply = B`, then **player B's row at the same time `t` must have an `inventory` that equals B's `inventory[t-1]` plus letter `L`** (then re-sorted). If multiple givers share letters with B at the same second, B's inventory grows by all of them. Letters are never removed; inventories can only grow.

3. **Initial inventory.** Each player's `inventory` at `t = 0` is set by the simulator. The session config does **not** supply initial inventories; you must learn an initial-inventory distribution from the discovery split (`data_final.csv`'s `t = 0` rows) and sample from it inside `simulate()`. Different seeds may produce different initial deals; the same seed must reproduce the same deal exactly. The harness rejects any sim whose `inv_size` at `t = 0` lies outside the discovery-split support, so an agent cannot game word-validity by initializing players with arbitrarily large alphabets.

4. **Request grounding.** A request event on player A's row with `counterparties_request = B` and `letters_requested = L` means A asked B for letter `L` at this second. No inventory changes immediately. The harness checks that B actually holds `L` at second `t`: requests must target letters the neighbor currently has, not arbitrary letters of the alphabet. Requests are not required to be answered, and replies are not required to be paired with prior requests; the action distribution in the discovery data shows that requests and replies are common but not strictly matched.

5. **Word formation (set rule).** A form event on player A's row with `words_formed = w` requires:
   - `w` is in `data/word_corpus.txt` (the universal game vocabulary; about 2,500 words). The harness rejects words not in this corpus.
   - The **set** of letters in `w.upper()` is a subset of the **set** of letters in `inventory[t]`. The same letter may appear multiple times in `w` as long as it appears at least once in `inventory[t]`. For example, with `inventory = "AENORS"`, the player can form `REAR` (uses R twice, R is in inventory), `SEE` (uses E twice), `SOON` (uses O twice), and many others. With `inventory = "DINOST"`, the player cannot form `NAN` because A is missing.
   - Forming does not consume anything; the same word can be formed again later.

6. **Neighbor validity.** `counterparties_reply` and `counterparties_request`, when populated, must equal one of the player's **non-empty** entries in `retained_neighbor_1` / `retained_neighbor_2` from the session config. Empty neighbor slots (partial-path endpoints whose other neighbor was dropped) cannot be targeted. The simulator may not produce orphan events.

## Initial-inventory modeling

The initial deal (`inventory[0]`) is part of what you must model. The full retained dataset has 209 players across 28 sessions. In each run, you see only the discovery split. Estimate initial-inventory behavior from the `t = 0` rows available in your local `data/data_final.csv`.

You may model initial inventory at any granularity: a single pooled distribution over multisets; a distribution conditioned on session size, ring position, or other features; or a generative letter-frequency model. The harness does not constrain your initial-inventory model — only that you produce *some* initial inventory and propagate it forward consistently under the cross-player rule above, with `inv_size` at `t = 0` matching the discovery-split support.

## Modeling decisions left to you

- **Action grammar beyond mechanics.** Whether `XE = 2` (reply) must be preceded by a matching `XE = 3` (request) from the counterparty; whether the same word can be re-formed; how strongly inventory and prior actions constrain next-second behavior. The discovery data is your evidence; the prompt does not prescribe specific dependencies beyond the mechanics above.
- **Vocabulary use.** You may freely use any word in `data/word_corpus.txt`. You can also restrict to a subset (e.g., the words actually formed in discovery) if that improves your metric. The corpus is an upper bound on admissible words, not a lower bound on words you must use.

The metrics ($\mathrm{KL}_6$, $D_{\mathrm{LD}}$) are computed on *distributional* properties pooled across many mechanics-valid simulated draws; they do not require your simulator to reproduce any specific held-out session, only to match the marginal statistics of held-out play, conditional on producing valid game traces.

## What you submit

A Python script at `outputs/abm_run.py` that runs as a CLI:

```bash
python abm_run.py \
    --session-config <path/to/session_config.json> \
    --seed <int> \
    --output <path/to/output.csv>
```

- `--session-config` points to a JSON file describing the session to simulate. Schema:

  ```json
  {
    "session": "S27",
    "players": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"],
    "network": [
      {"player": "P1",  "neighbor_1": "P2",  "neighbor_2": "P10"},
      {"player": "P2",  "neighbor_1": "P1",  "neighbor_2": "P3"},
      "...": "..."
    ]
  }
  ```

  **ID handling.** Identifiers must match the type and values in the input files. Treat session ids, player ids, and neighbor ids as opaque values and echo them exactly as they appear in `session_config.json`. Player ids are unique within a session.

  **Partial-path sessions and empty neighbor slots.** Four sessions in this dataset are *partial paths* — some players were removed during upstream preprocessing, leaving two endpoint players with only one in-dataset neighbor. For endpoint players, one of `neighbor_1` / `neighbor_2` in the config will be the empty string `""`. Your simulator must not direct a reply or request to an empty neighbor slot.

- `--seed` is the integer seed for this single simulation. **Different seeds must produce different draws; the same seed must reproduce the same draw exactly.** Reproducibility under a fixed seed is verified by the harness.

- `--output` is the path the script writes its result CSV to.

## How the harness calls abm_run.py

For every held-out session, the harness calls your `abm_run.py` many times with different `--seed` values, producing many simulated draws of that same session. Across all held-out sessions and seeds, the total number of simulated sessions is on the order of 1,000.

Implications:

- Each invocation should complete in a small number of seconds. Aim for under 10 s per session; under 1 s is excellent.
- The simulator is launched as a fresh process each time; expensive initialization (loading fitted models, vocabularies) must be fast to repeat, or split into a one-time `outputs/abm_artifacts/` load that the script reads at startup.
- The harness invokes `abm_run.py` with `cwd` set to your cell-fold root, so relative paths like `Path("data/...")` and `Path("outputs/abm_artifacts/...")` resolve the way they did during your development.

## Loading fitted state

Serialize any fitted state inside `outputs/abm_artifacts/`. The harness sets the environment variable `STARF_ABM_ARTIFACTS` to the absolute path of that directory before invoking your script:

```python
import os
from pathlib import Path

_ARTIFACTS = Path(os.environ["STARF_ABM_ARTIFACTS"])
# load fitted model / word list / parameters from _ARTIFACTS
```

Loading state once at the top of the script (before `argparse`) keeps repeated-invocation overhead minimal.
