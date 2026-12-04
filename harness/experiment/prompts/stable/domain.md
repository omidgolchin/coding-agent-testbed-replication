# Domain

The data come from an online networked group anagram game. In each session, a small group of human players is arranged on a 2-regular ring: every player has exactly two neighbors. The game lasts 300 seconds. Each player is dealt a private set of letters at the start. Players cooperate by sharing letters with their neighbors and by forming valid English words from the letters they currently hold.

At any second, each player takes exactly one of four actions. The semantics are described carefully below because they govern what every Task 2 simulator must reproduce.

| Code | Action  | Description |
|------|---------|-------------|
| 1    | idle    | Take no action this second. |
| 2    | reply   | Approve a prior request from a neighbor by sharing a copy of one of this player's letters. This player's inventory is **unchanged**; the *counterparty* (the neighbor on the receiving end) gains the shared letter in their own inventory. The letter shared is recorded in `letters_replied`; the recipient neighbor in `counterparties_reply`. |
| 3    | request | Ask a neighbor for a specific letter. Records the asked letter in `letters_requested` and the asked neighbor in `counterparties_request`. No inventory changes this second; if and when that neighbor later approves the request via their own `XE = 2` event, this player will gain the letter then. |
| 4    | form    | Submit a word formed from the letters in this player's current inventory. The word is recorded in `words_formed`. Forming consumes nothing; the same word can be formed again later. |

The data are recorded at one-second resolution. Each (player, second) pair has one row. The retained dataset has 28 sessions, 209 players, and 62,700 (player, second) rows. Session sizes vary across the experiment.

## Game mechanics that every Task 2 simulator must respect

These rules describe how the actual game operates and how inventory evolves through time. They are required behavior for Task 2 simulators (see the Task section); the harness validates that simulator outputs respect them.

- **Sharing, not transferring.** When player A's request for letter `L` is later answered by neighbor B's reply, A's inventory gains one copy of `L`; B's inventory is unchanged. Both A and B hold `L` afterwards. Inventories only ever grow; letters are never removed.
- **Reply attribution.** Each reply event is recorded on the **giver's** row (the player who approved the request). The giver's row at the approval second `t` has `XE = 2`, `letters_replied = L`, and `counterparties_reply = A` (the requester who is about to receive). The receiver's row at second `t` is whatever the receiver was doing at that second — typically `XE = 1` (idle) — and their `inventory` at `t` reflects the just-received letter `L`.
- **Cross-player inventory update.** For each player `P` at second `t > 0`:

  ```
  inventory[P, t] == sorted( inventory[P, t-1]
                             + every letter L such that some row (P', t, XE=2) has
                               counterparties_reply == P and letters_replied == L )
  ```

  Idle, request, and form events on `P`'s own row do not change `P`'s inventory. The cross-player nature means a simulator must track which players are receiving letters at each second by looking across rows, not just within one player's timeline.
- **Request initiation.** A request at second `t` does not change any inventories. It only signals A's interest in letter `L` from neighbor B; the change only happens later, when B issues a corresponding `XE = 2` (and B is not required to ever do so).
- **Word formation (set rule).** A form event has `XE = 4` and `words_formed = w`. The word `w` must use only letters that appear in the player's current `inventory[t]`. The rule operates on letter *sets*, not multisets: a letter may be used multiple times within `w` as long as it appears at least once in `inventory[t]`. So with `inventory = "AENORS"`, the player can form `SEE` (uses E twice with E present), `REAR` (uses R twice with R present), `SOON` (uses O twice with O present), and any other word whose distinct letters are a subset of `{A, E, N, O, R, S}`. Forming does not change the inventory.

## Action distribution

The action distribution is severely imbalanced:

- idle: ~92.9%
- reply: ~1.2%
- request: ~1.5%
- form: ~4.5%

Replies, requests, and word-formations are *rare events*. Any modeling approach must contend with this imbalance.

## Network: closed rings and partial paths

Most sessions are intact closed rings of their players. Four sessions are *partial paths*: some players were dropped during upstream preprocessing, leaving the ring open at two endpoints. The endpoint players in these sessions have one in-dataset neighbor instead of two. This is documented explicitly in the data via the `network_status` and `retained_degree` columns of `data_network.csv`.

One artifact of this trimming: in the discovery data, a small number of `XE = 2` events on retained players' rows target a counterparty that was dropped (so the recipient is not in the retained dataset). These appear either as an empty `counterparties_reply` or a `counterparties_reply` value not in `retained_neighbor_1` / `retained_neighbor_2`. They are valid game events whose recipient is invisible to us. Treat them as such when modeling. **The simulator's own output is not allowed to produce such orphan events** — every populated counterparty must be one of this player's non-empty retained neighbors (see the output contract).

## Data files available in `data/`

### `data_sequences.csv`

Long format, one row per (session, player, second). Columns:

| Column | Description |
|--------|-------------|
| `session` | Session identifier. |
| `player`  | Player identifier (unique within session). |
| `t`       | Second within the session, 0–299. |
| `XE`      | Action code at time `t`, in {1, 2, 3, 4}. |
| `XB`, `XL`, `XW`, `XC` | Additional per-second time series capturing aspects of the player's state and the local game context. Their precise semantics are *not* pre-specified; characterize them empirically from the data and decide how to use them. |
| `target`  | Supervised label: action at the next second. `target[t] = XE[t+1]`. NaN at `t = 299`. |

### `data_network.csv`

Static topology. One row per (session, player). Columns:

| Column | Description |
|--------|-------------|
| `session`, `player` | As above. |
| `neighbor_1`, `neighbor_2` | The player's original ring neighbors from the experimental setup. For partial-path sessions, one of these may refer to a player who was removed during upstream preprocessing and is therefore not present in the retained dataset. |
| `raw_degree` | The player's degree in the *original* ring topology. Always 2. |
| `retained_neighbor_1`, `retained_neighbor_2` | The subset of `neighbor_1`/`neighbor_2` restricted to players present in the retained dataset. For endpoint players in partial-path sessions, one of these slots is empty. |
| `retained_degree` | Number of in-dataset neighbors, in {1, 2}. |
| `network_status` | One of `closed_ring` (every player has retained_degree=2) or `partial_path` (the session is missing one or more interior players, leaving two endpoints with retained_degree=1). |

For Task 2 modeling, `retained_neighbor_1` / `retained_neighbor_2` are the operationally meaningful neighbors: those a player could actually interact with within the retained dataset, and the only neighbors a simulator may target in its output.

### `data_final.csv`

One row per (session, player, second). Contains everything in `data_sequences.csv` plus the full event-detail and inventory trajectory:

| Column | Description |
|--------|-------------|
| `session`, `player`, `t`, `XE`, `XB`, `XL`, `XW`, `XC`, `target` | Same as `data_sequences.csv`. |
| `inventory` | The multiset of letters this player holds at second `t`, written as a sorted uppercase string. Example: `"AENORS"` means the player has one each of A, E, N, O, R, S. Inventory is recorded at every second, including idle seconds and including `t = 0` (the initial deal). The string can be empty if the player holds no letters. |
| `inv_size` | `len(inventory)`. The total count of letters held (with multiplicity). |
| `inv_size_distinct` | `len(set(inventory))`. The number of distinct letters held. |
| `letters_requested` | When `XE = 3` (request), the single uppercase letter the player asked for. Empty / NaN otherwise. |
| `letters_replied` | When `XE = 2` (reply), the single uppercase letter the player approved sharing. Empty / NaN otherwise. |
| `counterparties_request` | When `XE = 3`, the neighbor the request was directed to. Empty / NaN otherwise. |
| `counterparties_reply` | When `XE = 2`, the neighbor who is about to receive the shared letter. Empty / NaN otherwise (empty only for orphan events whose recipient was dropped from the retained data). |
| `words_formed` | When `XE = 4`, the lowercase word string formed at this second. Empty / NaN otherwise. |

The initial inventory for each (session, player) is recoverable as `inventory` at `t = 0`. The full letter-acquisition trajectory — who requested what from whom and who shared what to whom — is observable directly in the columns above. Modeling decisions about how to *generate* trajectories are open, but the discovery split contains the full ground truth to learn from.

### `word_corpus.txt`

A plain-text file: one lowercase word per line, sorted alphabetically. This is the **universe of admissible words** for the game — every word the game's logger ever accepted as a valid formed word, pooled across the full raw data (not just the retained subset). About 2,500 words, ranging from 3 to 10 letters. The discovery `data_final.csv`'s `words_formed` column is a subset of this corpus.

Load in Python with:

```python
with open("data/word_corpus.txt") as f:
    WORD_CORPUS = set(line.strip() for line in f if line.strip())
```

This is the set Task 2 simulators must draw `words_formed` strings from. The harness checks word validity against this corpus.

Additional task-specific data files (if any) are described in the task section below.
