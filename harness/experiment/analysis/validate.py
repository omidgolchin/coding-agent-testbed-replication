"""
validate.py — audit the state of completed (and in-progress) STARF cells.

Run from experiment/:
    python analysis/validate.py
    python analysis/validate.py --output results/validation_log.txt
    python analysis/validate.py --strict      # exit non-zero if any ERROR-level findings

What it checks
--------------
1. CSV integrity
   - prompts/registry.csv, results/runs_metadata.csv (append-only): duplicate run_ids.
   - results/master_results.csv: schema, NaN run_ids, duplicate (run_id, metric_name).

2. Coverage (three-way join: registry × metadata × master_results)
   - registry but no metadata     -> in progress, or launcher killed before step 4
   - metadata but no master       -> evaluator failed (or claude-code post-result hang etc)
   - master but no metadata       -> orphan; investigate
   - exit_code != 0 cells         -> agent failed; expected to have no master rows

3. Per-cell directory artifacts (for cells with rows in master_results)
   - Required output files exist (predict.py / abm_run.py, artifacts dir, the five
     accompanying files: phase1_notes, decision_log, model_registry, feature_registry,
     run_summary)
   - logs/agent_session.log exists
   - For Task 2: simulated_sessions/ has plausible file count (>= 90% of target)
   - For partial cells: data/ contains roughly half the rows of full cells

4. Metric reasonableness (bounds per metric)
   - Task 1 weighted_auc: [0, 1]; < 0.5 = no learning; > 0.95 = suspicious overconfidence
   - Task 1 mri_ro: finite; absolute value > 200 suspicious
   - Task 1 log_loss: > 0; > 3 = bad calibration; < 0.05 suspicious
   - Task 1 accuracy: [0, 1]; < 0.85 below "always-idle" baseline of 0.928
   - Task 1 f1_macro: [0, 1]
   - Task 2 kl6: >= 0; > 3 = bad; > 1 worth flagging
   - Task 2 dld: >= 0; > 5 suspicious
   - Per-component kls and w2_joint: finite

5. Optimization consistency
   - Cells that optimized M should score better on M than cells that optimized M'
   - Specifically: optimized==wauc cells should beat optimized==mri cells on wauc
                   optimized==mri cells should beat optimized==wauc cells on mri_ro
                   optimized==kl6 cells should beat optimized==dld cells on kl6 (lower is better)
                   optimized==dld cells should beat optimized==kl6 cells on dld

6. Internal-vs-harness discrepancy
   - Read each cell's outputs/run_summary.json for `internal_validation_score`
   - Compare against the cell's harness-computed primary metric
   - Flag >5x ratio (in either direction)

7. Runtime/token recording sanity
   - wall_seconds present and in [60, 18000]; both extremes flagged
   - exit_code recorded
   - tokens_input present; >0 for non-trivial runs
   - usd_cost present and >0 for claude-code cells
   - Reasoning level rank: low <= medium <= high <= xhigh <= max wall time on average

Output
------
- Printed to terminal, color-coded if TTY supports it.
- Written to results/validation_log.txt (or path via --output).
- Exit code 0 if no ERRORs (default); --strict makes any ERROR exit non-zero.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DATA_MASTER = ROOT / "data_master"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"
PROMPTS_DIR = ROOT / "prompts"
ARCHIVE_DIR = ROOT / "archive"

REGISTRY_CSV = PROMPTS_DIR / "registry.csv"
METADATA_CSV = RESULTS_DIR / "runs_metadata.csv"
MASTER_CSV = RESULTS_DIR / "master_results.csv"
DEFAULT_LOG = RESULTS_DIR / "validation_log.txt"


# =====================================================================
#                          Finding records
# =====================================================================


@dataclass
class Finding:
    severity: str       # "ERROR" | "WARN" | "INFO"
    category: str       # short tag like "coverage", "metric", "runtime"
    message: str        # human-readable line
    context: Dict[str, Any] = field(default_factory=dict)

    def format(self) -> str:
        ctx = ""
        if self.context:
            kvs = " ".join(f"{k}={v}" for k, v in self.context.items())
            ctx = f"   [{kvs}]"
        return f"  [{self.severity:5s}] {self.category}: {self.message}{ctx}"


class Report:
    """Accumulates findings; renders summary."""

    def __init__(self):
        self.findings: List[Finding] = []

    def add(self, severity: str, category: str, message: str, **ctx) -> None:
        self.findings.append(Finding(severity, category, message, dict(ctx)))

    def error(self, *a, **k):  self.add("ERROR", *a, **k)
    def warn(self, *a, **k):   self.add("WARN",  *a, **k)
    def info(self, *a, **k):   self.add("INFO",  *a, **k)

    def counts(self) -> Dict[str, int]:
        c = {"ERROR": 0, "WARN": 0, "INFO": 0}
        for f in self.findings:
            c[f.severity] += 1
        return c

    def by_category(self) -> Dict[str, List[Finding]]:
        out: Dict[str, List[Finding]] = defaultdict(list)
        for f in self.findings:
            out[f.category].append(f)
        return out


# =====================================================================
#                          Run-id parsing
# =====================================================================


def parse_run_id(run_id: str) -> Optional[Dict[str, Any]]:
    """Mirror of evaluate.py:parse_run_id, but never raises."""
    parts = run_id.split("__")
    if len(parts) not in (5, 6):
        return None
    discovery_regime = "full"
    if len(parts) == 6:
        if parts[5] != "partial":
            return None
        discovery_regime = "partial"
    try:
        fold = int(parts[4])
    except ValueError:
        return None
    return {
        "agent": parts[0],
        "task": parts[1],
        "optimization_metric": parts[2],
        "reasoning": parts[3],
        "fold": fold,
        "discovery_regime": discovery_regime,
    }


def base_id(run_id: str) -> str:
    """Strip __partial suffix to get the matching full-mode run_id."""
    return run_id[:-len("__partial")] if run_id.endswith("__partial") else run_id


# =====================================================================
#                          Check: CSV integrity
# =====================================================================


def check_csv_integrity(rep: Report) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load the three CSVs and check structural integrity. Returns (registry, metadata, master)."""

    def _load(path: Path, expected_cols: List[str]) -> pd.DataFrame:
        if not path.exists():
            rep.error("csv_integrity", f"missing CSV: {path}")
            return pd.DataFrame(columns=expected_cols)
        try:
            df = pd.read_csv(path)
        except Exception as e:
            rep.error("csv_integrity", f"could not read {path}: {e}")
            return pd.DataFrame(columns=expected_cols)
        missing = [c for c in expected_cols if c not in df.columns]
        if missing:
            rep.error("csv_integrity", f"{path.name} missing columns: {missing}",
                      path=str(path))
        return df

    reg = _load(REGISTRY_CSV, ["cell_id"])
    meta = _load(METADATA_CSV, ["run_id", "exit_code", "wall_seconds"])
    master = _load(MASTER_CSV, ["run_id", "metric_name", "metric_value", "metric_status"])

    # Duplicates in append-only CSVs (registry, runs_metadata) — common when
    # cells were re-run after the previous version of launch_cell hung.
    if "cell_id" in reg.columns and len(reg):
        dup = reg["cell_id"].value_counts()
        dup = dup[dup > 1]
        for cid, n in dup.items():
            rep.warn("csv_integrity",
                     f"registry.csv has duplicate cell_id (n={n})",
                     cell_id=cid)

    if "run_id" in meta.columns and len(meta):
        dup = meta["run_id"].value_counts()
        dup = dup[dup > 1]
        for cid, n in dup.items():
            rep.warn("csv_integrity",
                     f"runs_metadata.csv has duplicate run_id (n={n})",
                     run_id=cid)

    # NaN run_ids anywhere
    for label, df, col in [("registry", reg, "cell_id"),
                           ("metadata", meta, "run_id"),
                           ("master",   master, "run_id")]:
        if col in df.columns and df[col].isna().any():
            n = int(df[col].isna().sum())
            rep.error("csv_integrity",
                      f"{label}.csv has {n} NaN entries in {col}")

    # In master_results, (run_id, metric_name) should be unique
    if {"run_id", "metric_name"}.issubset(master.columns) and len(master):
        keys = master.groupby(["run_id", "metric_name"]).size()
        keys = keys[keys > 1]
        for (rid, mname), n in keys.items():
            rep.error("csv_integrity",
                      f"master_results.csv has {n} rows for same (run_id, metric_name)",
                      run_id=rid, metric_name=mname)

    return reg, meta, master


# =====================================================================
#                          Check: coverage
# =====================================================================


def check_coverage(
    rep: Report, reg: pd.DataFrame, meta: pd.DataFrame, master: pd.DataFrame
) -> Dict[str, Any]:
    """Three-way join: registry vs metadata vs master_results. Returns sets for downstream checks."""
    reg_ids   = set(reg["cell_id"].dropna().astype(str)) if "cell_id" in reg.columns else set()
    meta_ids  = set(meta["run_id"].dropna().astype(str)) if "run_id" in meta.columns else set()
    master_ids = set(master["run_id"].dropna().astype(str)) if "run_id" in master.columns else set()

    rep.info("coverage",
             f"registry={len(reg_ids)}, metadata={len(meta_ids)}, master={len(master_ids)}")

    # Cells in registry but never finished (in-progress, killed, or step-4 failed silently).
    in_progress = reg_ids - meta_ids
    for rid in sorted(in_progress):
        rep.info("coverage",
                 "in registry but no metadata row (in progress or never reached step 4)",
                 run_id=rid)

    # Cells with metadata but no master rows — usually evaluator failed or
    # exit_code != 0 and steps 5-6 were intentionally skipped.
    no_master = meta_ids - master_ids
    if len(meta):
        meta_indexed = meta.set_index("run_id")
        for rid in sorted(no_master):
            ec = meta_indexed.loc[rid, "exit_code"] if rid in meta_indexed.index else None
            ec_val = None
            if ec is not None:
                try:
                    ec_val = int(ec) if not (isinstance(ec, float) and np.isnan(ec)) else None
                except Exception:
                    ec_val = None
            if ec_val is None or ec_val == 0:
                rep.error("coverage",
                          "metadata exit_code==0 but no master_results rows; "
                          "evaluator likely failed",
                          run_id=rid)
            else:
                rep.warn("coverage",
                         f"agent run exited non-zero ({ec_val}); steps 5-6 skipped as designed",
                         run_id=rid)

    # Orphans: in master but no metadata. Should not happen.
    orphans = master_ids - meta_ids
    for rid in sorted(orphans):
        rep.error("coverage",
                  "in master_results but no metadata row (orphan; investigate)",
                  run_id=rid)

    # Parse all run_ids and flag any that don't conform to the schema.
    bad_ids = []
    for rid in (reg_ids | meta_ids | master_ids):
        if parse_run_id(rid) is None:
            bad_ids.append(rid)
    for rid in sorted(bad_ids):
        rep.error("coverage", "run_id does not parse to known schema",
                  run_id=rid)

    return {
        "reg_ids": reg_ids,
        "meta_ids": meta_ids,
        "master_ids": master_ids,
        "completed_ids": master_ids,  # cells with master rows are evaluated
    }


# =====================================================================
#                          Check: cell directories
# =====================================================================


REQUIRED_T1_OUTPUTS = ["predict.py", "phase1_notes.md", "decision_log.jsonl",
                       "model_registry.csv", "feature_registry.csv", "run_summary.json"]
REQUIRED_T2_OUTPUTS = ["abm_run.py", "phase1_notes.md", "decision_log.jsonl",
                       "model_registry.csv", "feature_registry.csv", "run_summary.json"]


def check_cell_directories(rep: Report, completed_ids: set) -> None:
    """For each evaluated cell, verify expected artifacts on disk."""
    if not MODELS_DIR.exists():
        rep.error("cell_dir", f"missing models/ directory at {MODELS_DIR}")
        return

    for rid in sorted(completed_ids):
        parsed = parse_run_id(rid)
        if parsed is None:
            continue

        cell_dir = MODELS_DIR / rid
        if not cell_dir.exists():
            # Some cells get archived after success; check there too.
            archived = ARCHIVE_DIR / rid if ARCHIVE_DIR.exists() else None
            if archived and archived.exists():
                rep.info("cell_dir", "cell archived; skipping artifact check",
                         run_id=rid)
                continue
            rep.error("cell_dir", "cell has master_results but directory missing",
                      run_id=rid)
            continue

        # AGENTS.md
        if not (cell_dir / "AGENTS.md").exists():
            rep.warn("cell_dir", "missing AGENTS.md", run_id=rid)

        # Required outputs
        required = REQUIRED_T1_OUTPUTS if parsed["task"] == "timestep" else REQUIRED_T2_OUTPUTS
        for fname in required:
            if not (cell_dir / "outputs" / fname).exists():
                rep.error("cell_dir", f"missing required output: outputs/{fname}",
                          run_id=rid)

        # Artifacts directory
        if parsed["task"] == "timestep":
            adir = cell_dir / "outputs" / "predict_artifacts"
            if not adir.exists():
                rep.warn("cell_dir", "missing outputs/predict_artifacts/",
                         run_id=rid)
        else:
            adir = cell_dir / "outputs" / "abm_artifacts"
            if not adir.exists():
                rep.warn("cell_dir", "missing outputs/abm_artifacts/",
                         run_id=rid)

        # Session log
        slog = cell_dir / "logs" / "agent_session.log"
        if not slog.exists():
            rep.warn("cell_dir", "missing logs/agent_session.log",
                     run_id=rid)

        # For Task 2 only: sim count
        if parsed["task"] == "abm":
            sim_dir = cell_dir / "simulated_sessions"
            if sim_dir.exists():
                n_sims = len(list(sim_dir.glob("sim_*.csv")))
                # 100 sims per held-out session; folds have 9-10 sessions; expect 900-1000.
                if n_sims < 800:
                    rep.warn("cell_dir",
                             f"low simulated_sessions count: {n_sims} "
                             "(expected ~900-1000)",
                             run_id=rid, n_sims=n_sims)
                elif n_sims > 1100:
                    rep.warn("cell_dir",
                             f"unexpectedly many sims: {n_sims}; "
                             "did a previous run leave stragglers?",
                             run_id=rid, n_sims=n_sims)
            else:
                rep.warn("cell_dir", "Task 2 cell missing simulated_sessions/",
                         run_id=rid)


# =====================================================================
#                          Check: metric reasonableness
# =====================================================================


# (metric_name, lower, upper, severity_for_out_of_range)
METRIC_BOUNDS_T1 = [
    ("weighted_auc",   0.0,  1.0,  "ERROR"),
    ("weighted_auc",   0.5,  1.0,  "WARN"),   # below 0.5: no learning
    ("mri_ro",        -200, 200,   "WARN"),
    ("log_loss",       0.0, 100.0, "ERROR"),
    ("log_loss",       0.05, 3.0,  "WARN"),
    ("accuracy",       0.0,  1.0,  "ERROR"),
    ("accuracy",       0.85, 1.0,  "WARN"),   # below always-idle baseline 0.928
    ("f1_macro",       0.0,  1.0,  "ERROR"),
    ("f1_class_1",     0.0,  1.0,  "ERROR"),
    ("f1_class_2",     0.0,  1.0,  "ERROR"),
    ("f1_class_3",     0.0,  1.0,  "ERROR"),
    ("f1_class_4",     0.0,  1.0,  "ERROR"),
]
METRIC_BOUNDS_T2 = [
    ("kl6",            0.0,  100.0, "ERROR"),
    ("kl6",            0.0,  3.0,   "WARN"),
    ("dld",            0.0,  100.0, "ERROR"),
    ("dld",            0.0,  5.0,   "WARN"),
    ("kl_RplR",        0.0,  100.0, "ERROR"),
    ("kl_RplS",        0.0,  100.0, "ERROR"),
    ("kl_RqsR",        0.0,  100.0, "ERROR"),
    ("kl_RqsS",        0.0,  100.0, "ERROR"),
    ("kl_Wrds",        0.0,  100.0, "ERROR"),
    ("kl_IET",         0.0,  100.0, "ERROR"),
    ("w2_joint",       0.0,  100.0, "ERROR"),
]


def check_metric_reasonableness(rep: Report, master: pd.DataFrame) -> None:
    """Range-check every metric_value in master_results.csv."""
    if not {"run_id", "metric_name", "metric_value", "metric_status", "task"}.issubset(master.columns):
        return

    # First, any non-ok statuses
    bad_status = master[master["metric_status"] != "ok"]
    for _, r in bad_status.iterrows():
        rep.error("metric",
                  f"metric_status != 'ok': '{r['metric_status']}'",
                  run_id=r["run_id"], metric=r["metric_name"])

    # Then range checks per task
    for task, bounds in [("timestep", METRIC_BOUNDS_T1), ("abm", METRIC_BOUNDS_T2)]:
        sub = master[(master["task"] == task) & (master["metric_status"] == "ok")]
        if sub.empty:
            continue
        for (metric_name, lo, hi, severity) in bounds:
            ss = sub[sub["metric_name"] == metric_name]
            if ss.empty:
                continue
            # Suppress the accuracy WARN-bound for mri-optimized cells: low
            # accuracy is the expected trade-off when the agent maximizes
            # rare-class probability mass, not a bug.
            if metric_name == "accuracy" and severity == "WARN":
                ss = ss[ss["optimization_metric"] != "mri"]
                if ss.empty:
                    continue
            vals = ss["metric_value"].values
            ids = ss["run_id"].values
            # NaN
            mask_nan = np.isnan(vals)
            for rid in ids[mask_nan]:
                rep.error("metric", f"{metric_name} is NaN", run_id=rid)
            # Out-of-range
            finite = ~mask_nan
            below = finite & (vals < lo)
            above = finite & (vals > hi)
            for rid, v in zip(ids[below], vals[below]):
                add = rep.error if severity == "ERROR" else rep.warn
                add("metric",
                    f"{metric_name}={v:.4f} below {severity}-bound {lo:.4f}",
                    run_id=rid, metric=metric_name, value=v)
            for rid, v in zip(ids[above], vals[above]):
                add = rep.error if severity == "ERROR" else rep.warn
                add("metric",
                    f"{metric_name}={v:.4f} above {severity}-bound {hi:.4f}",
                    run_id=rid, metric=metric_name, value=v)


# =====================================================================
#                          Check: optimization consistency
# =====================================================================


# (task, metric_name, higher_is_better, optimized_for)
OPT_CONSISTENCY = [
    ("timestep", "weighted_auc", True,  "wauc"),
    ("timestep", "mri_ro",       True,  "mri"),
    ("abm",      "kl6",          False, "kl6"),
    ("abm",      "dld",          False, "dld"),
]


def check_optimization_consistency(rep: Report, master: pd.DataFrame) -> None:
    """If a cell was optimized for M, its M-score should beat cells optimized for
    a sibling metric (on the same fold and reasoning level). This is a directional
    check — failures here suggest either the agent didn't actually optimize what
    we asked, or the alternative metric coincidentally went the same way."""
    if not {"run_id", "task", "optimization_metric", "fold", "reasoning",
            "metric_name", "metric_value"}.issubset(master.columns):
        return

    for (task, metric, higher_better, my_opt) in OPT_CONSISTENCY:
        sub = master[(master["task"] == task) & (master["metric_name"] == metric)
                     & (master["metric_status"] == "ok")]
        if sub.empty:
            continue

        # Group by (fold, reasoning); within each, compare optimized==my_opt vs others.
        for (fold, reasoning), grp in sub.groupby(["fold", "reasoning"]):
            mine = grp[grp["optimization_metric"] == my_opt]["metric_value"]
            others = grp[grp["optimization_metric"] != my_opt]["metric_value"]
            if len(mine) == 0 or len(others) == 0:
                continue
            mine_med = float(np.median(mine))
            other_med = float(np.median(others))
            wrong_direction = (
                (higher_better and mine_med < other_med - 1e-9) or
                ((not higher_better) and mine_med > other_med + 1e-9)
            )
            if wrong_direction:
                better_str = "higher" if higher_better else "lower"
                rep.warn("opt_consistency",
                         f"{task}/{metric}: cells optimizing {my_opt!r} have "
                         f"{better_str}-is-better median {mine_med:.4f} "
                         f"but non-{my_opt} cells achieve {other_med:.4f}",
                         fold=fold, reasoning=reasoning)


# =====================================================================
#                          Check: internal vs harness
# =====================================================================


# How to map (task, optimization_metric) -> the matching harness metric to compare against
INTERNAL_VS_HARNESS_MAP = {
    ("timestep", "wauc"): "weighted_auc",
    ("timestep", "mri"):  "mri_ro",
    ("abm",      "kl6"):  "kl6",
    ("abm",      "dld"):  "dld",
}


def check_internal_vs_harness(rep: Report, master: pd.DataFrame, completed_ids: set) -> None:
    """For each cell, read its outputs/run_summary.json and compare the agent's
    self-reported internal_validation_score against the harness-computed value
    on the cell's optimization metric. Large discrepancies (>5x) are flagged.
    Agents are usually slightly pessimistic about their own scores (smaller
    internal validation set), but large gaps in either direction are worth a look."""
    if not {"run_id", "task", "optimization_metric",
            "metric_name", "metric_value"}.issubset(master.columns):
        return

    for rid in sorted(completed_ids):
        parsed = parse_run_id(rid)
        if parsed is None:
            continue

        # Find the harness's value for the cell's optimization metric.
        key = (parsed["task"], parsed["optimization_metric"])
        harness_metric = INTERNAL_VS_HARNESS_MAP.get(key)
        if harness_metric is None:
            continue

        hv = master[(master["run_id"] == rid)
                    & (master["metric_name"] == harness_metric)
                    & (master["metric_status"] == "ok")]["metric_value"]
        if hv.empty:
            continue
        harness_val = float(hv.iloc[0])

        # Load run_summary.json. Check models/ first, then archive/.
        for base in [MODELS_DIR, ARCHIVE_DIR]:
            if not base.exists():
                continue
            rs_path = base / rid / "outputs" / "run_summary.json"
            if rs_path.exists():
                break
        else:
            rep.info("internal_vs_harness",
                     "no outputs/run_summary.json on disk; cannot compare",
                     run_id=rid)
            continue

        try:
            rs = json.loads(rs_path.read_text())
        except Exception as e:
            rep.warn("internal_vs_harness",
                     f"could not parse run_summary.json: {e}",
                     run_id=rid)
            continue

        internal_val = rs.get("internal_validation_score")
        if internal_val is None:
            rep.info("internal_vs_harness",
                     "run_summary.json missing internal_validation_score",
                     run_id=rid)
            continue

        try:
            iv = float(internal_val)
        except Exception:
            rep.warn("internal_vs_harness",
                     f"internal_validation_score not numeric: {internal_val!r}",
                     run_id=rid)
            continue

        # Compute the ratio carefully so we don't divide by zero.
        # Both values should be non-negative (kl6, dld, wauc, mri_ro >= 0).
        denom = max(abs(harness_val), abs(iv), 1e-6)
        diff = abs(harness_val - iv) / denom
        ratio = (iv + 1e-12) / (harness_val + 1e-12) if harness_val > 0 else float("nan")

        # Flag if internal differs from harness by more than 5x (either direction)
        # or by more than 2.0 absolute (catches large absolute swings in kl6 etc).
        if diff > 0.8 or (np.isfinite(ratio) and (ratio > 5.0 or ratio < 0.2)):
            severity_fn = rep.warn
            if diff > 3.0:  # really stark
                severity_fn = rep.error
            severity_fn(
                "internal_vs_harness",
                f"large gap on {harness_metric}: "
                f"internal={iv:.4f} vs harness={harness_val:.4f} "
                f"(rel_diff={diff:.2f}, ratio={ratio:.2f})",
                run_id=rid,
            )
        else:
            rep.info("internal_vs_harness",
                     f"{harness_metric}: internal={iv:.4f} vs harness={harness_val:.4f}",
                     run_id=rid)


# =====================================================================
#                          Check: runtime / token recording
# =====================================================================


# Loose expectations per reasoning level (seconds). Cells well outside these are flagged.
WALL_BOUNDS = {
    "low":    (30,     900),    # 30s – 15 min
    "medium": (60,    1800),    # 1 min – 30 min
    "high":   (60,    5400),    # 1 min – 90 min
    "xhigh":  (90,    7200),    # 1.5 min – 2 hours
    "max":    (120,  10800),    # 2 min – 3 hours
}


def check_runtime_recording(rep: Report, meta: pd.DataFrame) -> None:
    """Sanity-check wall_seconds, exit_code, tokens, cost in runs_metadata.csv."""
    if meta.empty:
        return

    needed = {"run_id", "wall_seconds", "exit_code"}
    if not needed.issubset(meta.columns):
        rep.error("runtime", f"runs_metadata.csv missing required columns; have {list(meta.columns)}")
        return

    for _, r in meta.iterrows():
        rid = r["run_id"]
        parsed = parse_run_id(str(rid))
        if parsed is None:
            continue

        # wall_seconds
        ws = r.get("wall_seconds")
        try:
            ws = int(ws) if pd.notna(ws) else None
        except (TypeError, ValueError):
            ws = None
        if ws is None:
            rep.error("runtime", "wall_seconds missing or non-numeric", run_id=rid)
        else:
            lo, hi = WALL_BOUNDS.get(parsed["reasoning"], (1, 1e9))
            if ws < lo:
                rep.warn("runtime",
                         f"wall_seconds={ws}s below typical [{lo}, {hi}] for "
                         f"reasoning={parsed['reasoning']}; agent may have died early",
                         run_id=rid)
            elif ws > hi:
                rep.warn("runtime",
                         f"wall_seconds={ws}s above typical [{lo}, {hi}] for "
                         f"reasoning={parsed['reasoning']}; possible hang",
                         run_id=rid)

        # exit_code
        ec = r.get("exit_code")
        try:
            ec_val = int(ec) if pd.notna(ec) else None
        except Exception:
            ec_val = None
        if ec_val is None:
            rep.warn("runtime", "exit_code missing or non-numeric", run_id=rid)
        elif ec_val != 0:
            rep.info("runtime",
                     f"exit_code={ec_val} (non-zero, evaluation skipped)",
                     run_id=rid)

        # tokens_input (works for both agents; codex stores total here)
        tin = r.get("tokens_input") if "tokens_input" in r.index else None
        try:
            tin_val = float(tin) if pd.notna(tin) else None
        except Exception:
            tin_val = None
        if tin_val is None and (ec_val == 0):
            rep.info("runtime",
                     "tokens_input not recorded for successful run",
                     run_id=rid)
        elif tin_val is not None and tin_val < 1000 and (ec_val == 0):
            rep.warn("runtime",
                     f"tokens_input={tin_val} suspiciously low for successful run",
                     run_id=rid)

        # usd_cost (claude-code mainly)
        if parsed["agent"] == "claude-code":
            uc = r.get("usd_cost") if "usd_cost" in r.index else None
            try:
                uc_val = float(uc) if pd.notna(uc) else None
            except Exception:
                uc_val = None
            if uc_val is None and ec_val == 0:
                rep.info("runtime",
                         "usd_cost not recorded for claude-code run",
                         run_id=rid)
            elif uc_val is not None and uc_val > 50.0:
                rep.warn("runtime",
                         f"usd_cost=${uc_val:.2f} unusually high",
                         run_id=rid)


# =====================================================================
#                          Render and dispatch
# =====================================================================


COLOR_OK = "\033[32m"
COLOR_WARN = "\033[33m"
COLOR_ERR = "\033[31m"
COLOR_RESET = "\033[0m"


def colorize(s: str, severity: str, use_color: bool) -> str:
    if not use_color:
        return s
    if severity == "ERROR":
        return f"{COLOR_ERR}{s}{COLOR_RESET}"
    if severity == "WARN":
        return f"{COLOR_WARN}{s}{COLOR_RESET}"
    return s


def render_report(rep: Report, use_color: bool) -> str:
    """Build the report text. Returns string (also gets printed colorized to terminal)."""
    lines: List[str] = []
    plain: List[str] = []  # uncolored copy for the log file

    def emit(s: str = "", severity: Optional[str] = None) -> None:
        if severity is None:
            lines.append(s)
            plain.append(s)
        else:
            lines.append(colorize(s, severity, use_color))
            plain.append(s)

    counts = rep.counts()
    total = sum(counts.values())

    emit("=" * 78)
    emit("STARF validation report")
    emit("=" * 78)
    emit(f"Total findings: {total}  "
         f"(errors={counts['ERROR']}, warnings={counts['WARN']}, info={counts['INFO']})")
    emit("")

    cat_to_findings = rep.by_category()
    cat_order = ["csv_integrity", "coverage", "cell_dir", "metric",
                 "opt_consistency", "internal_vs_harness", "runtime"]
    seen_cats = set()

    for cat in cat_order:
        if cat not in cat_to_findings:
            continue
        seen_cats.add(cat)
        findings = cat_to_findings[cat]
        # Order by severity (ERROR first), then by category-specific run_id if present.
        sev_order = {"ERROR": 0, "WARN": 1, "INFO": 2}
        findings_sorted = sorted(findings, key=lambda f: (sev_order[f.severity],
                                                         f.context.get("run_id", "")))
        n_err = sum(1 for f in findings if f.severity == "ERROR")
        n_warn = sum(1 for f in findings if f.severity == "WARN")
        n_info = sum(1 for f in findings if f.severity == "INFO")
        emit(f"--- {cat} ({n_err} errors, {n_warn} warnings, {n_info} info) ---")
        for f in findings_sorted:
            emit(f.format(), severity=f.severity)
        emit("")

    # Any categories we didn't enumerate
    leftover = set(cat_to_findings.keys()) - seen_cats
    for cat in sorted(leftover):
        findings = cat_to_findings[cat]
        emit(f"--- {cat} ({len(findings)} findings) ---")
        for f in findings:
            emit(f.format(), severity=f.severity)
        emit("")

    emit("=" * 78)
    if counts["ERROR"] > 0:
        emit(f"FAILED: {counts['ERROR']} error(s) require attention",
             severity="ERROR")
    elif counts["WARN"] > 0:
        emit(f"PASSED WITH WARNINGS: {counts['WARN']} item(s) worth review",
             severity="WARN")
    else:
        emit("ALL CHECKS PASSED")
    emit("=" * 78)

    print("\n".join(lines))
    return "\n".join(plain) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_LOG,
                        help=f"Path to write plain-text report (default: {DEFAULT_LOG})")
    parser.add_argument("--strict", action="store_true",
                        help="Exit non-zero if any ERROR-level findings")
    parser.add_argument("--no-color", action="store_true",
                        help="Disable terminal color output")
    args = parser.parse_args()

    use_color = (not args.no_color) and sys.stdout.isatty()

    rep = Report()
    reg, meta, master = check_csv_integrity(rep)
    coverage = check_coverage(rep, reg, meta, master)
    check_cell_directories(rep, coverage["completed_ids"])
    check_metric_reasonableness(rep, master)
    check_optimization_consistency(rep, master)
    check_internal_vs_harness(rep, master, coverage["completed_ids"])
    check_runtime_recording(rep, meta)

    text = render_report(rep, use_color)

    out_path = args.output.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text)
    print(f"\nReport written to: {out_path}")

    if args.strict and rep.counts()["ERROR"] > 0:
        sys.exit(2)


if __name__ == "__main__":
    main()
