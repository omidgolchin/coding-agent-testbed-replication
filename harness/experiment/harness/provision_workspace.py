"""
provision_workspace.py

Provision the cell-fold workspace for one experimental cell-fold:

  1. Create the directory layout (data/, scripts/, outputs/, outputs/predict_artifacts/, logs/).
  2. Copy the discovery split of each task-relevant data file into data/.
  3. Copy task-relevant auxiliary files (e.g. word_corpus.txt) verbatim into data/.

Held-out sessions never enter the cell-fold dir, so the agent has no
filesystem path to held-out data even if it tries to walk the tree.

The script is pure data movement — it does not create a venv, does not
launch the agent, does not modify anything outside --cell-dir except for
reading data_master/.

Discovery regime
----------------
Two modes:
  --partial absent (default): full discovery, all non-held-out folds.
  --partial present         : single-fold discovery, only fold (FOLD + 1) % K.
                              Halves the agent's visible training data.
This affects ONLY what the agent sees. The harness's evaluator still uses
all non-held-out data for population statistics (baselines, bins), so
partial and full cells with the same held-out fold are directly comparable.

Usage (from experiment/):

    python harness/provision_workspace.py \\
        --cell-dir models/codex__timestep__wauc__low__0 \\
        --fold 0 \\
        --task t1

    python harness/provision_workspace.py \\
        --cell-dir models/codex__timestep__wauc__low__0__partial \\
        --fold 0 \\
        --task t1 \\
        --partial

By default the script refuses to overwrite a non-empty data/ directory.
Pass --force to overwrite (useful when re-running provisioning after a
failed agent run).
"""

import argparse
import shutil
import sys
from pathlib import Path

import pandas as pd

DATA_MASTER = Path("data_master")
FOLDS_PATH = DATA_MASTER / "folds.csv"

# CSV files each task's agent receives. These are filtered by session
# to exclude the held-out fold before being written into data/.
TASK_DATA_FILES = {
    "t1": ["data_sequences.csv", "data_network.csv"],
    "t2": ["data_sequences.csv", "data_network.csv", "data_final.csv"],
}

# Auxiliary (non-CSV) files copied verbatim into data/ for each task.
# These have no per-session structure and are not filtered by fold.
# word_corpus.txt is the universal game vocabulary used by Task 2
# simulators (see prompts/stable/domain.md and the Task 2 validator).
TASK_AUX_FILES = {
    "t1": [],
    "t2": ["word_corpus.txt"],
}

WORKSPACE_SUBDIRS = ["data", "scripts", "outputs", "outputs/predict_artifacts", "logs"]


def filter_keep_sessions(df: pd.DataFrame, keep_sessions: set) -> pd.DataFrame:
    if "session" not in df.columns:
        raise ValueError("data file is missing required 'session' column")
    return df[df["session"].isin(keep_sessions)].copy()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cell-dir", required=True, type=Path)
    p.add_argument("--fold",     required=True, type=int)
    p.add_argument("--task",     required=True, choices=sorted(TASK_DATA_FILES.keys()))
    p.add_argument("--force",    action="store_true",
                   help="Overwrite existing data/ contents.")
    p.add_argument("--partial",  action="store_true",
                   help="Discovery split contains only ONE fold: (fold + 1) %% K, "
                        "rather than all non-held-out folds. Halves the agent's "
                        "visible training data. Held-out fold is unchanged.")
    args = p.parse_args()

    # ---- Validate inputs ----
    if not FOLDS_PATH.exists():
        sys.exit(f"Missing {FOLDS_PATH}. Run harness/make_folds.py first.")
    folds = pd.read_csv(FOLDS_PATH)
    k_max = folds["fold"].max()
    n_folds = k_max + 1
    if not (0 <= args.fold <= k_max):
        sys.exit(f"--fold {args.fold} out of range [0, {k_max}] (from {FOLDS_PATH})")

    cell_dir = args.cell_dir
    cell_dir.mkdir(parents=True, exist_ok=True)
    data_dir = cell_dir / "data"
    if data_dir.exists() and any(data_dir.iterdir()) and not args.force:
        sys.exit(
            f"Refusing to overwrite non-empty {data_dir}. "
            f"Pass --force to overwrite, or delete {cell_dir} and re-provision."
        )

    # ---- Create subdir structure ----
    for sub in WORKSPACE_SUBDIRS:
        (cell_dir / sub).mkdir(parents=True, exist_ok=True)

    # ---- Determine which sessions the agent gets to see ----
    heldout_fold = args.fold
    if args.partial:
        discovery_fold = (heldout_fold + 1) % n_folds
        keep_sessions = set(
            folds.loc[folds["fold"] == discovery_fold, "session"].unique()
        )
        regime_desc = (
            f"partial (single-fold discovery, "
            f"fold={discovery_fold} of {n_folds})"
        )
    else:
        keep_sessions = set(
            folds.loc[folds["fold"] != heldout_fold, "session"].unique()
        )
        regime_desc = f"full ({n_folds - 1} non-held-out folds)"

    if not keep_sessions:
        sys.exit(
            f"No discovery sessions selected (fold={args.fold}, partial={args.partial}). "
            f"Check folds.csv assignments."
        )

    # ---- Filter each task-relevant CSV file ----
    csv_files = TASK_DATA_FILES[args.task]
    csv_summary_rows = []
    for fname in csv_files:
        src = DATA_MASTER / fname
        if not src.exists():
            sys.exit(f"Missing source data file: {src}")
        dst = data_dir / fname
        if dst.exists() and args.force:
            dst.unlink()
        df = pd.read_csv(src)
        n_before = len(df)
        df_disc = filter_keep_sessions(df, keep_sessions)
        df_disc.to_csv(dst, index=False)
        csv_summary_rows.append({
            "file": fname,
            "rows_in_master": n_before,
            "rows_kept": len(df_disc),
            "sessions_kept": int(df_disc["session"].nunique()),
        })

    # ---- Copy auxiliary (non-CSV) files verbatim ----
    aux_files = TASK_AUX_FILES.get(args.task, [])
    aux_summary_rows = []
    for fname in aux_files:
        src = DATA_MASTER / fname
        if not src.exists():
            sys.exit(f"Missing source aux file: {src}")
        dst = data_dir / fname
        if dst.exists() and args.force:
            dst.unlink()
        shutil.copy2(src, dst)
        aux_summary_rows.append({
            "file": fname,
            "size_bytes": dst.stat().st_size,
        })

    # ---- Report ----
    print(f"Provisioned {cell_dir}")
    print(f"  Held out:    fold={args.fold}")
    print(f"  Regime:      {regime_desc}")
    print(f"  Task:        {args.task}")
    print(f"  Sessions in discovery split: {len(keep_sessions)}")
    print()
    print("  CSV data files written to data/ (filtered to discovery split):")
    for row in csv_summary_rows:
        print(f"    {row['file']:24s}  "
              f"rows_kept={row['rows_kept']:>6d}  "
              f"(of {row['rows_in_master']:>6d}, "
              f"{row['sessions_kept']} sessions)")
    if aux_summary_rows:
        print()
        print("  Auxiliary files copied verbatim to data/:")
        for row in aux_summary_rows:
            print(f"    {row['file']:24s}  "
                  f"size_bytes={row['size_bytes']:>8d}")


if __name__ == "__main__":
    main()
