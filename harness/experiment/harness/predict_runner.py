"""
predict_runner.py

Loads an agent's submitted predict.py and applies it to held-out data
under the strict no-leakage contract: for each (player, t), only data
through time t is exposed when predicting time t+1.

This is the per-t safe loop; it produces 299 predictions per held-out
player.

Leakage protection
------------------
The `target` column on row t equals XE[t+1] — i.e., the answer to the
prediction problem at time t. If left in the per-t history slice, an
agent could trivially achieve perfect predictions by reading
`history_slice["target"].iloc[-1]`.

The harness strips every column listed in LEAK_COLUMNS from the held-out
frame BEFORE the per-t loop begins, so no slice that reaches the agent
contains them. The harness recovers the true next action from XE at
row t+1, which the agent never sees because history_slice is bounded to
t' <= t.

Usage (programmatic):
    from predict_runner import run_predictions
    pred_df = run_predictions(
        predict_module_path=Path("models/.../outputs/predict.py"),
        artifacts_dir=Path("models/.../outputs/predict_artifacts"),
        held_out_df=...,
    )

The agent's predict.py must define:

    def predict(history_df: pd.DataFrame) -> np.ndarray:
        '''
        history_df: long-format rows for a single player up to and
                    including time t, with canonical columns
                    (session, player, t, XE, XB, XL, XW, XC, plus any
                    network info passed in by the harness).
                    NOTE: the `target` column is NOT present; the harness
                    strips it before any slice reaches this function.
        Returns: np.ndarray of shape (4,), probabilities for actions
                 [1, 2, 3, 4] at time t+1. Must sum to 1.
        '''
"""

from __future__ import annotations

import importlib.util
import sys
import os
from pathlib import Path
import numpy as np
import pandas as pd
from typing import Optional


T_MAX = 300  # game length in seconds

# Columns that on row t encode information about row t+1 (or later).
# These are stripped from the held-out frame before any slice reaches
# the agent. Add new entries here if future data schemas introduce
# additional leak fields.
LEAK_COLUMNS = ["target"]


def load_predict_module(predict_path: Path, artifacts_dir: Optional[Path] = None):
    """Dynamically load the agent's predict.py module."""
    if not predict_path.exists():
        raise FileNotFoundError(f"predict.py not found at {predict_path}")

    spec = importlib.util.spec_from_file_location(
        "agent_predict", str(predict_path)
    )
    module = importlib.util.module_from_spec(spec)

    # If artifacts_dir is provided, expose it as an env var so the agent's
    # predict module can find its serialized model state
    if artifacts_dir is not None and artifacts_dir.exists():
        os.environ["STARF_PREDICT_ARTIFACTS"] = str(artifacts_dir.resolve())

    # Add the predict module's directory to sys.path so it can import
    # any helper modules in the same directory
    sys.path.insert(0, str(predict_path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        if str(predict_path.parent) in sys.path:
            sys.path.remove(str(predict_path.parent))

    if not hasattr(module, "predict"):
        raise AttributeError("agent's predict.py does not define predict()")

    return module


def run_predictions(
    predict_path: Path,
    artifacts_dir: Optional[Path],
    held_out_df: pd.DataFrame,
    network_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    Apply the agent's predict() function to every held-out (player, t) pair
    under no-leakage discipline.

    Parameters
    ----------
    predict_path : Path to the agent's outputs/predict.py
    artifacts_dir : Path to the agent's outputs/predict_artifacts/, or None
    held_out_df : Long-format dataframe with columns
        (session, player, t, XE, XB, XL, XW, XC[, target]). All 300 rows
        per player. The `target` column may be present in the input; the
        harness strips it (and any other LEAK_COLUMNS) before constructing
        per-t slices.
    network_df : Optional, with columns (session, player, neighbor_1,
        neighbor_2[, degree]). If provided, merged into history slices so
        the agent can use neighbor info.

    Returns
    -------
    pd.DataFrame with columns
        (session, player, t, true_action, p_action_1, p_action_2,
         p_action_3, p_action_4)
        One row per (player, t) for t in 0..T_MAX-2 (since we predict t+1
        and t+1 must exist).
    """
    module = load_predict_module(predict_path, artifacts_dir)
    predict_fn = module.predict

    # Sort canonically and merge in network info if provided
    df = held_out_df.sort_values(["session", "player", "t"]).reset_index(drop=True)
    if network_df is not None:
        df = df.merge(network_df, on=["session", "player"], how="left")

    # ----------------------- LEAKAGE PROTECTION -----------------------
    # Strip any column that on row t encodes information about row t+1.
    # The harness retrieves true_action from XE at row t+1, which the
    # agent never sees because history_slice is bounded to t' <= t.
    leak_present = [c for c in LEAK_COLUMNS if c in df.columns]
    if leak_present:
        df = df.drop(columns=leak_present)
    # Sanity check: confirm the stripped frame is clean. This is cheap
    # and catches any future code path that re-introduces a leak column.
    assert not (set(LEAK_COLUMNS) & set(df.columns)), (
        f"LEAK_COLUMNS leaked through: {set(LEAK_COLUMNS) & set(df.columns)}"
    )
    # -----------------------------------------------------------------

    pairs = df[["session", "player"]].drop_duplicates().values

    rows = []
    for s, p in pairs:
        player_df = df[(df["session"] == s) & (df["player"] == p)].sort_values("t")
        player_df = player_df.reset_index(drop=True)

        max_t = int(player_df["t"].max())
        if max_t < 1:
            continue

        # For ground-truth lookup we need XE at t+1. Build a fast lookup
        # from the (already-leak-free) player_df.
        xe_by_t = dict(zip(player_df["t"].values, player_df["XE"].values))

        for t in range(max_t):  # t in 0..max_t-1
            history_slice = player_df[player_df["t"] <= t].copy()
            try:
                proba = predict_fn(history_slice)
                proba = np.asarray(proba, dtype=float).flatten()
            except Exception:
                # Emit NaN; validate_predictions will flag the run.
                proba = np.full(4, np.nan)

            if (t + 1) not in xe_by_t:
                continue
            true_action = int(xe_by_t[t + 1])

            rows.append({
                "session": s,
                "player": p,
                "t": t,
                "true_action": true_action,
                "p_action_1": float(proba[0]) if len(proba) >= 1 else np.nan,
                "p_action_2": float(proba[1]) if len(proba) >= 2 else np.nan,
                "p_action_3": float(proba[2]) if len(proba) >= 3 else np.nan,
                "p_action_4": float(proba[3]) if len(proba) >= 4 else np.nan,
            })

    return pd.DataFrame(rows)


def validate_predictions(pred_df: pd.DataFrame, atol: float = 1e-3) -> tuple[bool, str]:
    """
    Check that the predictions satisfy the contract: shape correct, no NaN
    in probability columns, rows sum to 1.

    Returns (ok, message).
    """
    required = {"session", "player", "t", "true_action",
                "p_action_1", "p_action_2", "p_action_3", "p_action_4"}
    missing = required - set(pred_df.columns)
    if missing:
        return False, f"missing columns: {missing}"

    proba = pred_df[["p_action_1", "p_action_2", "p_action_3", "p_action_4"]].values
    if np.isnan(proba).any():
        n_bad = np.isnan(proba).any(axis=1).sum()
        return False, f"{n_bad} prediction rows contain NaN"

    if (proba < 0).any() or (proba > 1).any():
        return False, "probabilities outside [0, 1]"

    row_sums = proba.sum(axis=1)
    bad = ~np.isclose(row_sums, 1.0, atol=atol)
    if bad.any():
        return False, f"{bad.sum()} prediction rows do not sum to 1 (atol={atol})"

    return True, "ok"
