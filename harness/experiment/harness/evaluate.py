"""
Post-hoc evaluator for a single completed agent run. For Task 1, it loads
the agent's predict.py, applies it to held-out data under no-leakage
discipline, validates the predictions, then computes metrics. For Task 2,
it expects simulated_sessions/ to already be populated by run_simulations.py
and computes metrics directly.

Usage:
    python harness/evaluate.py --run-dir <path> [--n-sims-min 800]

Master CSV schema (long format):
    run_id, agent, task, optimization_metric, reasoning, fold,
    metric_name, metric_value, metric_status

The run_id stored in master_results.csv may optionally end in `__partial`
(see provision_workspace.py --partial). The discovery_regime factor is
derivable from the run_id and is intentionally NOT a separate column in
master_results.csv; downstream analysis scripts should derive it via
`run_id.str.endswith("__partial")`. parse_run_id() exposes it in run_meta
for any consumer that wants it before writing.
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from metrics import (  # noqa: E402
    marginal_class_probabilities,
    task1_full_metrics,
    task2_full_metrics,
)
from predict_runner import (  # noqa: E402
    run_predictions,
    validate_predictions,
)


# =====================================================================
#                          Configuration
# =====================================================================

ROOT = SCRIPT_DIR.parent
DATA_MASTER = ROOT / "data_master"
RESULTS_DIR = ROOT / "results"
MASTER_CSV = RESULTS_DIR / "master_results.csv"

MASTER_COLS = [
    "run_id",
    "agent",
    "task",
    "optimization_metric",
    "reasoning",
    "fold",
    "metric_name",
    "metric_value",
    "metric_status",
]

# Discovery regime suffixes recognized in run_dir names.
# The default (no suffix) is "full" — agent saw all non-held-out folds.
KNOWN_REGIME_SUFFIXES = {"partial"}


# =====================================================================
#                          Run-ID parsing
# =====================================================================


def parse_run_id(run_dir_name: str) -> dict:
    """Parse {agent}__{task}__{metric}__{reasoning}__{fold}[__{discovery_regime}].

    The discovery_regime suffix is optional. If absent, defaults to "full"
    (the agent saw all non-held-out folds). If present, the only currently
    supported value is "partial" (the agent saw only fold (held_out + 1) % K;
    see harness/provision_workspace.py --partial).

    Returns a dict with keys:
        agent, task, optimization_metric, reasoning, fold, discovery_regime
    """
    parts = run_dir_name.split("__")
    # Fork change (name parsing ONLY; no metric code touched): accept an
    # optional trailing __r<k> replicate suffix produced by the forked
    # launcher's --rep flag, e.g. ...__0__r2 or ...__0__partial__r2.
    rep = None
    if parts and parts[-1].startswith("r") and parts[-1][1:].isdigit():
        rep = int(parts[-1][1:])
        parts = parts[:-1]
    if len(parts) not in (5, 6):
        raise ValueError(
            f"Run directory '{run_dir_name}' has {len(parts)} __-parts, "
            f"expected 5 or 6: agent__task__metric__reasoning__fold[__regime]"
        )

    discovery_regime = "full"
    if len(parts) == 6:
        suffix = parts[5]
        if suffix not in KNOWN_REGIME_SUFFIXES:
            raise ValueError(
                f"Unsupported discovery regime suffix '{suffix}' in "
                f"'{run_dir_name}'. Allowed: {sorted(KNOWN_REGIME_SUFFIXES)}."
            )
        discovery_regime = suffix

    try:
        fold = int(parts[4])
    except ValueError:
        raise ValueError(
            f"Run directory '{run_dir_name}' has non-integer fold '{parts[4]}'."
        )

    return {
        "agent": parts[0],
        "task": parts[1],
        "optimization_metric": parts[2],
        "reasoning": parts[3],
        "fold": fold,
        "discovery_regime": discovery_regime,
        "rep": rep,
    }


# =====================================================================
#                          Data loading
# =====================================================================


def load_folds() -> pd.DataFrame:
    folds_path = DATA_MASTER / "folds.csv"
    if not folds_path.exists():
        raise FileNotFoundError(f"Missing folds.csv at {folds_path}")
    return pd.read_csv(folds_path)


def split_by_fold(
    df: pd.DataFrame, folds: pd.DataFrame, fold: int
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (discovery, inference) for the given fold.

    NOTE: the harness's "discovery" view is ALL non-held-out data, even for
    cells the agent was provisioned with `--partial`. The agent's training
    data differs between full and partial cells, but the harness's view of
    population statistics (baselines, KL bins, t=0 inv-size support) does
    not. This keeps full and partial cells directly comparable on the same
    held-out fold.
    """
    inf_keys = folds[folds["fold"] == fold][["session", "player"]]
    disc_keys = folds[folds["fold"] != fold][["session", "player"]]
    inf_df = df.merge(inf_keys, on=["session", "player"], how="inner")
    disc_df = df.merge(disc_keys, on=["session", "player"], how="inner")
    return disc_df, inf_df


# =====================================================================
#                          Task 1 evaluation
# =====================================================================


def evaluate_task1(run_dir: Path, fold: int) -> dict:
    """
    Evaluate a Task 1 run by applying the agent's predict.py to held-out
    data under no-leakage discipline.
    """
    predict_path = run_dir / "outputs" / "predict.py"
    if not predict_path.exists():
        return {
            "_run_status": (
                np.nan,
                f"failed: outputs/predict.py not found",
            )
        }

    artifacts_dir = run_dir / "outputs" / "predict_artifacts"
    if not artifacts_dir.exists():
        artifacts_dir = None

    # Load held-out data
    seqs = pd.read_csv(DATA_MASTER / "data_sequences.csv")
    network = pd.read_csv(DATA_MASTER / "data_network.csv")
    folds = load_folds()
    disc_df, held_df = split_by_fold(seqs, folds, fold)

    if len(held_df) == 0:
        return {
            "_run_status": (
                np.nan,
                f"failed: no held-out data for fold {fold}",
            )
        }

    # Run the agent's predict() under no-leakage discipline
    print(f"  Applying agent's predict() to held-out fold {fold}...")
    print(f"    Held-out players: {held_df[['session', 'player']].drop_duplicates().shape[0]}")
    print(f"    This may take a few minutes (per-t safe loop).")
    try:
        pred_df = run_predictions(
            predict_path=predict_path,
            artifacts_dir=artifacts_dir,
            held_out_df=held_df,
            network_df=network,
        )
    except Exception as e:
        return {
            "_run_status": (
                np.nan,
                f"failed during predict execution: {e}\n{traceback.format_exc()}",
            )
        }

    # Validate the contract
    ok, msg = validate_predictions(pred_df)
    if not ok:
        return {
            "_run_status": (
                np.nan,
                f"failed: prediction contract violation: {msg}",
            )
        }

    # Save the harness-generated predictions for archival
    harness_out_dir = run_dir / "harness_generated"
    harness_out_dir.mkdir(exist_ok=True)
    pred_df["fold"] = fold
    pred_df.to_csv(harness_out_dir / "harness_predictions.csv", index=False)

    # Compute metrics
    y_true = pred_df["true_action"].values.astype(int)
    proba = pred_df[
        ["p_action_1", "p_action_2", "p_action_3", "p_action_4"]
    ].values

    if "target" not in disc_df.columns:
        return {
            "_run_status": (
                np.nan,
                "failed: discovery split missing 'target' column",
            )
        }
    target_values = disc_df["target"].dropna().values.astype(int)
    e_marginal = marginal_class_probabilities(target_values)
    if np.any(np.isnan(e_marginal)) or e_marginal.sum() == 0:
        return {
            "_run_status": (
                np.nan,
                f"failed: could not compute discovery-split marginals: {e_marginal}",
            )
        }

    try:
        metrics_dict = task1_full_metrics(y_true, proba, e_marginal)
    except Exception as e:
        return {
            "_run_status": (
                np.nan,
                f"failed during metric computation: {e}",
            )
        }

    out = {name: (float(val), "ok") for name, val in metrics_dict.items()}
    out["_run_status"] = (np.nan, "ok")
    return out


# =====================================================================
#                          Task 2 evaluation
# =====================================================================


def evaluate_task2(run_dir: Path, fold: int, n_sims_min: int = 800) -> dict:
    """
    Evaluate a Task 2 run. Reads simulated_sessions/sim_*.csv (produced by
    run_simulations.py) and compares against the held-out portion of
    data_final.csv.
    """
    sim_dir = run_dir / "simulated_sessions"
    if not sim_dir.exists():
        return {
            "_run_status": (
                np.nan,
                f"failed: simulated_sessions/ not found",
            )
        }

    sim_files = sorted(sim_dir.glob("sim_*.csv"))
    if len(sim_files) < n_sims_min:
        return {
            "_run_status": (
                np.nan,
                f"failed: only {len(sim_files)} simulated sessions, "
                f"need {n_sims_min}",
            )
        }

    final_path = DATA_MASTER / "data_final.csv"
    if not final_path.exists():
        return {
            "_run_status": (
                np.nan,
                f"failed: data_final.csv not found at {final_path}",
            )
        }

    real_full = pd.read_csv(final_path)
    folds = load_folds()
    disc_df, real_held = split_by_fold(real_full, folds, fold)

    if len(real_held) == 0:
        return {
            "_run_status": (
                np.nan,
                f"failed: no held-out data for fold {fold}",
            )
        }

    sim_dfs = []
    failed_loads = 0
    for sf in sim_files:
        try:
            sim_dfs.append(pd.read_csv(sf))
        except Exception:
            failed_loads += 1

    if len(sim_dfs) < n_sims_min:
        return {
            "_run_status": (
                np.nan,
                f"failed: only {len(sim_dfs)} valid sims after loading "
                f"({failed_loads} failed to parse)",
            )
        }

    try:
        metrics_dict = task2_full_metrics(real_held, sim_dfs, disc_df)
    except Exception as e:
        return {
            "_run_status": (
                np.nan,
                f"failed during metric computation: {e}\n{traceback.format_exc()}",
            )
        }

    out = {name: (float(val), "ok") for name, val in metrics_dict.items()}
    out["_run_status"] = (np.nan, "ok")
    return out


# =====================================================================
#                          Master CSV management
# =====================================================================


def init_master_csv():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if not MASTER_CSV.exists():
        pd.DataFrame(columns=MASTER_COLS).to_csv(MASTER_CSV, index=False)


def write_results(run_id: str, run_meta: dict, metrics_dict: dict):
    """
    Idempotent append: drop existing rows for this run_id, then add new.
    Atomic via temp file + rename.
    """
    init_master_csv()

    rows = []
    for metric_name, (value, status) in metrics_dict.items():
        rows.append({
            "run_id": run_id,
            "agent": run_meta["agent"],
            "task": run_meta["task"],
            "optimization_metric": run_meta["optimization_metric"],
            "reasoning": run_meta["reasoning"],
            "fold": run_meta["fold"],
            "metric_name": metric_name,
            "metric_value": value,
            "metric_status": status,
        })
    new_df = pd.DataFrame(rows, columns=MASTER_COLS)

    existing = pd.read_csv(MASTER_CSV)
    kept = existing[existing["run_id"] != run_id]
    combined = pd.concat([kept, new_df], ignore_index=True)

    tmp = MASTER_CSV.with_suffix(".csv.tmp")
    combined.to_csv(tmp, index=False)
    tmp.replace(MASTER_CSV)


# =====================================================================
#                          Main
# =====================================================================


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--n-sims-min", type=int, default=800)
    args = parser.parse_args()

    run_dir = args.run_dir.resolve()
    if not run_dir.exists() or not run_dir.is_dir():
        print(f"ERROR: run dir does not exist: {run_dir}", file=sys.stderr)
        sys.exit(1)

    run_id = run_dir.name
    try:
        run_meta = parse_run_id(run_id)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Evaluating run: {run_id}")
    print(f"  task={run_meta['task']}, "
          f"metric={run_meta['optimization_metric']}, "
          f"reasoning={run_meta['reasoning']}, "
          f"fold={run_meta['fold']}, "
          f"regime={run_meta['discovery_regime']}")

    if run_meta["task"] == "timestep":
        metrics_dict = evaluate_task1(run_dir, run_meta["fold"])
    elif run_meta["task"] == "abm":
        metrics_dict = evaluate_task2(
            run_dir, run_meta["fold"], n_sims_min=args.n_sims_min
        )
    else:
        print(f"ERROR: unknown task '{run_meta['task']}'", file=sys.stderr)
        sys.exit(1)

    status = metrics_dict.get("_run_status", (np.nan, "unknown"))[1]
    print(f"\nRun status: {status}")
    if status == "ok":
        print("\nComputed metrics:")
        for name, (val, st) in metrics_dict.items():
            if name == "_run_status":
                continue
            val_str = f"{val:.6f}" if not np.isnan(val) else "NaN"
            print(f"  {name}: {val_str} ({st})")

    write_results(run_id, run_meta, metrics_dict)
    print(f"\nResults written to {MASTER_CSV}")


if __name__ == "__main__":
    main()
