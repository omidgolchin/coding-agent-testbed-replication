"""
make_folds.py

Generates the K-fold session-level CV split for the STARF main experiment.

Output: data_master/folds.csv with columns (session, player, fold).

The split is at the session level: every player within one session is
assigned to the same fold. The output file lists (session, player) pairs
explicitly so downstream code can merge on both columns. Sessions are
placed greedily (largest first) into the fold with the smallest current
row count, which produces well-balanced folds despite session-size
variation.

K and SEED are frozen for the duration of the main experiment.

Usage (from experiment/):
    python harness/make_folds.py
"""

import numpy as np
import pandas as pd
from pathlib import Path

K = 3                # number of folds
SEED = 20260506      # frozen
DATA_PATH = Path("data_master/data_sequences.csv")
OUT_PATH = Path("data_master/folds.csv")


def main():
    df = pd.read_csv(DATA_PATH)
    for required in ("session", "player"):
        if required not in df.columns:
            raise ValueError(
                f"data_sequences.csv must have a {required!r} column"
            )

    # ---- Session-level greedy load-balanced assignment ----
    session_counts = (
        df.groupby("session").size().rename("n_rows").reset_index()
    )

    # Stable shuffle so ties break deterministically under SEED
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(len(session_counts))
    session_counts = session_counts.iloc[perm].reset_index(drop=True)

    # Sort by descending size (largest sessions placed first)
    session_counts = session_counts.sort_values(
        "n_rows", ascending=False, kind="mergesort"
    ).reset_index(drop=True)

    fold_sizes = [0] * K
    session_to_fold = {}
    for _, row in session_counts.iterrows():
        sid = row["session"]
        target_fold = int(np.argmin(fold_sizes))
        session_to_fold[sid] = target_fold
        fold_sizes[target_fold] += int(row["n_rows"])

    # ---- Expand to (session, player, fold) ----
    pairs = (
        df[["session", "player"]]
        .drop_duplicates()
        .sort_values(["session", "player"])
        .reset_index(drop=True)
    )
    pairs["fold"] = pairs["session"].map(session_to_fold).astype(int)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(OUT_PATH, index=False)

    # ---- Report ----
    print(f"Wrote {OUT_PATH}: {len(pairs)} (session, player) pairs "
          f"across K={K} folds (SEED={SEED}).")
    summary = (
        pairs.groupby("fold")
        .agg(n_sessions=("session", "nunique"),
             n_players=("player", "count"))
        .reset_index()
    )
    rows_by_session = df.groupby("session").size().rename("n_rows")
    rows_by_fold = (
        pairs[["session", "fold"]]
        .drop_duplicates()
        .merge(rows_by_session, left_on="session", right_index=True)
        .groupby("fold")["n_rows"].sum()
        .rename("n_rows")
        .reset_index()
    )
    summary = summary.merge(rows_by_fold, on="fold")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
