# Task: timestep prediction

You are building a model that predicts each player's next action one second ahead, conditional on that player's observable history through the current second.

Formally, for player $i$ at time $t$ with history $h_{i,t}$, your model produces

$$\hat{p}(a_{i,t+1} = j \mid h_{i,t}), \qquad j \in \{1, 2, 3, 4\}.$$

This is a four-class classification problem with severe class imbalance and sequence structure (predictions for the same player are not independent across time).

## What you submit

A Python module at `outputs/predict.py` that defines a single function with this exact signature:

```python
import numpy as np
import pandas as pd

def predict(history_df: pd.DataFrame) -> np.ndarray:
    """
    Parameters
    ----------
    history_df : pd.DataFrame
        Long-format rows for a single player up to and including time t.
        Canonical columns (in order, plus any extras the harness merges in):
            session, player, t, XE, XB, XL, XW, XC,
            neighbor_1, neighbor_2
        The `target` column is NOT present at evaluation time; the harness
        strips it before any slice reaches this function.

    Returns
    -------
    np.ndarray, shape (4,)
        Probabilities P(a_{i,t+1} = j) for j = 1, 2, 3, 4 in order
        (idle, reply, request, form). Must be non-negative and sum to 1
        within numerical tolerance.
    """
```

The harness will reject any submission whose `predict()` returns the wrong shape, contains NaN, has negative entries, or has rows that do not sum to 1.

## How the harness calls predict()

The harness iterates over every (player, t) pair in the held-out split. For each one it calls `predict(history_df)` with the player's rows from `t = 0` up to and including the current second `t`, then compares the returned 4-vector to the true next action `XE[t+1]`. Over a held-out fold this amounts to one call for each held-out (player, t) pair, with t = 0, …, 298.

Implications:

- `predict()` must be reasonably fast. Aim for well under 100 ms per call on typical histories; faster is better.
- `predict()` must be robust to short and long histories alike, including the boundary case where the slice has exactly one row (`t = 0`).
- Vectorize feature construction. Avoid Python-level loops over time inside the call.

## Loading fitted state

Serialize fitted state (sklearn estimator, neural-net weights, vocabularies, fitted transformers) inside `outputs/predict_artifacts/`. The harness sets the environment variable `STARF_PREDICT_ARTIFACTS` to the absolute path of that directory before importing your `predict.py`.

Recommended pattern: load state once at module import.

```python
import os, pickle
from pathlib import Path
import numpy as np
import pandas as pd

_ARTIFACTS = Path(os.environ["STARF_PREDICT_ARTIFACTS"])
with open(_ARTIFACTS / "model.pkl", "rb") as f:
    _MODEL = pickle.load(f)

def predict(history_df):
    # build feature vector from history_df, score with _MODEL, return shape-(4,) probs
    ...
```

Loading state at import keeps the per-call cost minimal.
