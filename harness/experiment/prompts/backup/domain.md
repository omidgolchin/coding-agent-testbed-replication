# Domain

The data come from an online networked group anagram game. In each session, 10 human players are arranged on a fixed 2-regular ring: every player has exactly two neighbors. The game lasts 300 seconds. Each player is dealt a private set of letters at the start. Players cooperate by exchanging letters with their neighbors and by forming valid English words from the letters they currently hold.

At any second, each player takes exactly one of four actions:

| Code | Action  | Description |
|------|---------|-------------|
| 1    | idle    | Take no action this second. |
| 2    | reply   | Send a letter to a neighbor in response to that neighbor's earlier request. |
| 3    | request | Ask a neighbor for a letter. |
| 4    | form    | Submit a valid English word formed from the player's current letters. |

The data are recorded at one-second resolution. Each (player, second) pair has one row. Across the dataset there are 29 sessions, 210 players, and 63,000 (player, second) rows.

## Action distribution

The action distribution is severely imbalanced:

- idle: ~92.9%
- reply: ~1.2%
- request: ~1.5%
- form: ~4.5%

Replies, requests, and word-formation are *rare events*. Any modeling approach must contend with this imbalance.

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
| `neighbor_1`, `neighbor_2` | The two neighbors of this player in the ring. |

Additional task-specific data files (if any) are described in the task section below.
