"""
aggregate_final_data.py — build the comprehensive analysis dataframe.

Combines three data sources into one wide-format CSV with one row per cell:

  1. results/master_results.csv      — harness-computed metrics (long format)
  2. results/runs_metadata.csv       — agent-side runtime, tokens, cost
  3. models/<run_id>/...             — per-cell artifacts on disk

Output schema is documented in CODEBOOK.md.

Usage (from experiment/):

    python analysis/aggregate_final_data.py

This script is read-only. It does NOT modify any of the source CSVs or
cell directories. The archive/ directory is intentionally not searched.

Three specific cells have malformed model_registry.csv files that pandas
cannot fully parse even with the tolerant engine. For those cells, the
aggregator falls back to recovering the registry from agent_session.log
(see LOG_FALLBACK_CELLS and recover_registry_from_log).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DATA_MASTER = ROOT / "data_master"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"

MASTER_CSV = RESULTS_DIR / "master_results.csv"
METADATA_CSV = RESULTS_DIR / "runs_metadata.csv"

DEFAULT_OUTPUT = RESULTS_DIR / "analysis_master.csv"


# Final column order.
FINAL_COLUMNS: List[str] = [
    # Identity
    "experiment_setting_id",
    "agent",
    "task",
    "optimization_metric",
    "reasoning_effort",
    "fold",
    "is_partial",
    # Validity
    "is_valid",
    "has_all_metrics",
    "run_status",
    # Primary metric
    "primary_metric",
    "internal_evaluation",
    "agent_overconfident",
    # Agent process
    "num_models_registered",
    "final_model_name",
    "final_model_position",
    "final_model_is_last",
    "num_features_registered",
    "num_decisions",
    # Submission
    "submitted_script_length",
    # Simulator cost (Task 2 only)
    "sim_runtime_seconds",
    "n_valid_sims",
    "proportion_valid_sims",
    # Agent runtime
    "agent_wall_seconds",
    "agent_num_turns",
    "cache_create_tokens",
    "cache_read_tokens",
    "tokens_input_total",
    "tokens_output",
    "tokens_total",
    "tool_call_count",
    "usd_cost",
    "is_cost_estimated",
    # Free-text fields
    "agent_final_model_description",
    "models_name_list",
    # evaluated_metric_* and run_status appended dynamically.
]


REASONING_ORD = {"low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 5}

REQUIRED_T1_OUTPUTS = [
    "predict.py", "phase1_notes.md", "decision_log.jsonl",
    "model_registry.csv", "feature_registry.csv", "run_summary.json",
]
REQUIRED_T2_OUTPUTS = [
    "abm_run.py", "phase1_notes.md", "decision_log.jsonl",
    "model_registry.csv", "feature_registry.csv", "run_summary.json",
]

T1_EXPECTED_METRICS = [
    "weighted_auc", "mri_ro", "log_loss", "accuracy",
    "f1_macro", "f1_class_1", "f1_class_2", "f1_class_3", "f1_class_4",
]
T2_EXPECTED_METRICS = [
    "kl6", "kl_RplR", "kl_RplS", "kl_RqsR", "kl_RqsS",
    "kl_Wrds", "kl_IET", "dld", "w2_joint",
]

OPT_TO_HARNESS_METRIC = {
    ("timestep", "wauc"): "weighted_auc",
    ("timestep", "mri"):  "mri_ro",
    ("abm",      "kl6"):  "kl6",
    ("abm",      "dld"):  "dld",
}

OPT_HIGHER_IS_BETTER = {
    "wauc": True,
    "mri":  True,
    "kl6":  False,
    "dld":  False,
}


# =====================================================================
#                          Helpers
# =====================================================================


def parse_run_id(run_id: str) -> Optional[Dict[str, Any]]:
    parts = run_id.split("__")
    # Fork change (id parsing ONLY, mirroring harness/evaluate.py): strip
    # an optional trailing __r<k> replicate suffix from the forked
    # launcher's --rep flag before validating the id shape.
    if parts and parts[-1].startswith("r") and parts[-1][1:].isdigit():
        parts = parts[:-1]
    if len(parts) not in (5, 6):
        return None
    is_partial = False
    if len(parts) == 6:
        if parts[5] != "partial":
            return None
        is_partial = True
    try:
        fold = int(parts[4])
    except ValueError:
        return None
    return {
        "agent": parts[0],
        "task": parts[1],
        "optimization_metric": parts[2],
        "reasoning_effort": parts[3],
        "fold": fold,
        "is_partial": is_partial,
    }


def safe_read_csv(path: Path) -> Optional[pd.DataFrame]:
    if not path.exists():
        return None
    try:
        return pd.read_csv(path)
    except pd.errors.ParserError:
        try:
            return pd.read_csv(path, engine="python", on_bad_lines="skip")
        except Exception as e:
            print(f"  WARN: could not read {path} even with tolerant parser: {e}",
                  file=sys.stderr)
            return None
    except Exception as e:
        print(f"  WARN: could not read {path}: {e}", file=sys.stderr)
        return None


def safe_read_json(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception as e:
        print(f"  WARN: could not parse {path}: {e}", file=sys.stderr)
        return None


def find_cell_dir(run_id: str) -> Optional[Path]:
    primary = MODELS_DIR / run_id
    if primary.exists():
        return primary
    return None


def _looks_like_description(s: Any) -> bool:
    """Heuristic for distinguishing identifier-like strings from sentence-
    like descriptions. Used to keep paragraphs out of final_model_name."""
    if not isinstance(s, str):
        return False
    if len(s) < 60:
        return False
    space_count = s.count(" ")
    if space_count >= 6:
        return True
    if (". " in s or s.rstrip().endswith(".")) and space_count >= 3:
        return True
    if len(s) > 150:
        return True
    return False


# =====================================================================
#                  Log-recovered registry overrides
# =====================================================================
# For three cells, the agent itself wrote a malformed model_registry.csv
# (unquoted commas inside JSON-shaped or sentence-shaped fields). Pandas
# fails to parse such files, and even reconstructing them from the
# session log fails the same way because the malformed content is what
# the agent actually wrote.
#
# For these cells, we record the registry contents as observed in the
# agent's session log (logs/agent_session.log). Each entry below is
# verified against the corresponding session log; the source-of-truth
# is the log, not the broken on-disk CSV.
#
# To verify any entry: open the cell's logs/agent_session.log and search
# for "model_registry.csv". The latest Write or diff block in the log
# reflects the final state.

LOG_RECOVERED_REGISTRIES: Dict[str, Dict[str, Any]] = {
    # codex__abm__dld__low__1 — text log, diff block at codex Write event.
    # 3 models; ld_transition_empirical is marked selected=true.
    "codex__abm__dld__low__1": {
        "num_models_registered": 3,
        "names_list": [
            "baseline_random_feasible",
            "ld_transition_empirical",
            "repeat_word_ablation",
        ],
        "final_model_name": "ld_transition_empirical",
        "final_model_position": 2,
        "final_model_is_last": False,
    },
    # claude-code__abm__dld__medium__0 — stream-json Write event.
    # 2 models; pmf_weighted_bucket_chooser is marked is_final=true
    # (the run_summary's "empirical_action_pmf_lev_word_chooser" is a
    # different name the agent used elsewhere; the registry's is the
    # canonical short ID).
    "claude-code__abm__dld__medium__0": {
        "num_models_registered": 2,
        "names_list": [
            "nearest_bucket_word_chooser",
            "pmf_weighted_bucket_chooser",
        ],
        "final_model_name": "pmf_weighted_bucket_chooser",
        "final_model_position": 2,
        "final_model_is_last": True,
    },
    # claude-code__abm__kl6__max__1 — stream-json Write + Edits.
    # Final state has 9 models (initial 8 from Write, +v8 added by 2nd
    # Edit). v7_balanced_neighbor_choice is marked is_final=true at
    # position 7 (8 and 9 are post-selection ablations).
    "claude-code__abm__kl6__max__1": {
        "num_models_registered": 9,
        "names_list": [
            "v1_per_second_baseline",
            "v2_with_activity_scale",
            "v3_target_count_hazard_naive_basemean",
            "v4_target_count_hazard_correct",
            "v5_target_count_hazard_no_form_cap",
            "v6_target_count_hazard_form_max_cap",
            "v7_balanced_neighbor_choice",
            "v8_dynamic_form_boost",
            "scheduled_events_variant",
        ],
        "final_model_name": "v7_balanced_neighbor_choice",
        "final_model_position": 7,
        "final_model_is_last": False,
    },
}


def apply_log_recovered_registry(
    run_id: str, current: Dict[str, Any]
) -> Dict[str, Any]:
    """If run_id is in the recovery table, overlay all registry-derived
    fields with the log-recovered values. Unconditionally — the on-disk
    CSV is malformed for these cells, so even if pandas's tolerant
    parser recovered some rows, those partial values are unreliable
    (e.g., the partial parse might miss rows whose fields contain
    embedded commas)."""
    if run_id not in LOG_RECOVERED_REGISTRIES:
        return current
    rec = LOG_RECOVERED_REGISTRIES[run_id]
    overlaid = dict(current)
    overlaid["num_models_registered"] = rec["num_models_registered"]
    overlaid["models_name_list"] = "|".join(rec["names_list"])
    overlaid["final_model_position"] = rec["final_model_position"]
    overlaid["final_model_is_last"] = rec["final_model_is_last"]
    overlaid["registry_final_model_name"] = rec["final_model_name"]
    return overlaid


# =====================================================================
#                          Source loaders
# =====================================================================


def load_master_wide() -> pd.DataFrame:
    long_df = safe_read_csv(MASTER_CSV)
    if long_df is None or long_df.empty:
        return pd.DataFrame()

    values = long_df.pivot_table(
        index="run_id",
        columns="metric_name",
        values="metric_value",
        aggfunc="first",
    ).reset_index()
    values.columns = ["run_id"] + [
        f"evaluated_metric_{c}" for c in values.columns[1:]
    ]

    statuses = long_df.pivot_table(
        index="run_id",
        columns="metric_name",
        values="metric_status",
        aggfunc="first",
    ).reset_index()
    statuses.columns = ["run_id"] + [
        f"_metric_status_{c}" for c in statuses.columns[1:]
    ]

    consts = (long_df.drop_duplicates("run_id")
                     [["run_id", "agent", "task", "optimization_metric",
                       "reasoning", "fold"]])

    wide = consts.merge(values, on="run_id", how="outer")
    wide = wide.merge(statuses, on="run_id", how="outer")
    return wide


def load_metadata() -> pd.DataFrame:
    df = safe_read_csv(METADATA_CSV)
    if df is None or df.empty:
        return pd.DataFrame(columns=["run_id"])
    df = df.drop_duplicates(subset="run_id", keep="last").copy()
    rename = {}
    if "exit_code" in df.columns:
        rename["exit_code"] = "agent_exit_code"
    if "wall_seconds" in df.columns:
        rename["wall_seconds"] = "agent_wall_seconds"
    df = df.rename(columns=rename)
    keep = ["run_id", "agent_exit_code", "agent_wall_seconds",
            "tokens_input", "tokens_output", "usd_cost"]
    keep = [c for c in keep if c in df.columns]
    return df[keep]


# =====================================================================
#                          Per-cell extractors
# =====================================================================


_EXCLUDE_SUFFIX = ("_std", "_var", "_stderr", "_se", "_sd")


def _find_score_in_internal_validation(
    iv: Any, optimization_metric: Optional[str]
) -> Optional[float]:
    """Walk the `internal_validation` dict and pick the leaf that is most
    plausibly the agent's primary self-report on the optimization metric."""
    if not isinstance(iv, dict):
        return None
    metric = (optimization_metric or "").lower()
    leaves: List[Tuple[List[str], float]] = []

    def walk(obj: Any, path: List[str]) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                p = path + [k]
                if isinstance(v, dict):
                    walk(v, p)
                elif isinstance(v, (int, float)) and not isinstance(v, bool):
                    leaves.append((p, float(v)))

    walk(iv, [])

    def is_excluded(path: List[str]) -> bool:
        full = "/".join(path).lower()
        if "baseline" in full:
            return True
        last = path[-1].lower()
        if any(last.endswith(suf) for suf in _EXCLUDE_SUFFIX):
            return True
        return False

    leaves = [(p, v) for (p, v) in leaves if not is_excluded(p)]
    if not leaves:
        return None

    def score_leaf(path: List[str], value: float) -> int:
        full = "/".join(path).lower()
        last = path[-1].lower()
        score = 0
        if metric and metric in full:
            score += 100
        if "pooled" in full:
            score += 60
        if "selected" in full:
            score += 40
        if last in ("mean", "score", "value"):
            score += 30
        if last.endswith("_mean") or last.endswith("_score"):
            score += 25
        if "_proxy" in last:
            score += 25
        if "calibration" in last:
            score += 15
        if "_estimate" in full and len(path) == 1:
            score += 5
        if "fold" in full and "pooled" not in full and "selected" not in full:
            score -= 30
        if "session" in full and "pooled" not in full:
            score -= 20
        if "candidate" in full:
            score -= 15
        if len(path) > 2:
            score -= 15
        return score

    scored = sorted(
        [(score_leaf(p, v), p, v) for (p, v) in leaves],
        key=lambda x: -x[0],
    )
    return scored[0][2] if scored else None


def extract_run_summary(
    cell_dir: Path,
    optimization_metric: Optional[str] = None,
) -> Dict[str, Any]:
    """Extract self-report fields from outputs/run_summary.json."""
    rs = safe_read_json(cell_dir / "outputs" / "run_summary.json")
    out: Dict[str, Any] = {
        "internal_evaluation": np.nan,
        "final_model_name": None,
        "agent_final_model_description": None,
    }
    if rs is None:
        return out

    score = rs.get("internal_validation_score")
    if score is None:
        score = _find_score_in_internal_validation(
            rs.get("internal_validation"), optimization_metric
        )
    if score is not None:
        try:
            out["internal_evaluation"] = float(score)
        except (TypeError, ValueError):
            pass

    candidates = [
        rs.get("final_model_name"),
        rs.get("final_model_id"),
        rs.get("selected_model_name"),
        rs.get("selected_model_id"),
    ]
    fm = rs.get("final_model")
    if isinstance(fm, str) and not _looks_like_description(fm):
        candidates.append(fm)
    name = None
    for c in candidates:
        if isinstance(c, str) and c.strip() and not _looks_like_description(c):
            name = c
            break
    out["final_model_name"] = name

    description = (
        rs.get("model_description")
        or rs.get("final_model_description")
        or rs.get("description")
    )
    if description is None and isinstance(fm, str) and _looks_like_description(fm):
        description = fm
    out["agent_final_model_description"] = description

    return out


def _find_registry_canonical_name(
    df: pd.DataFrame, name_col: Optional[str]
) -> Optional[str]:
    """Identify the row in model_registry.csv marked as final/selected/
    submitted via whichever indicator column is present."""
    if name_col is None or df.empty:
        return None

    def coerce_bool(series: pd.Series) -> pd.Series:
        return series.astype(str).str.lower().isin(["true", "1", "yes", "t"])

    if "is_final" in df.columns:
        mask = coerce_bool(df["is_final"])
        if mask.any():
            return str(df.loc[mask, name_col].iloc[0])
    if "selected" in df.columns:
        mask = coerce_bool(df["selected"])
        if mask.any():
            return str(df.loc[mask, name_col].iloc[0])
    if "status" in df.columns:
        selected_vals = {"selected", "submitted", "final", "chosen", "active"}
        mask = df["status"].astype(str).str.lower().isin(selected_vals)
        if mask.any():
            return str(df.loc[mask, name_col].iloc[0])
    return None


def extract_model_registry(
    cell_dir: Path, run_id: str, agent: str, final_model_name: Optional[str]
) -> Dict[str, Any]:
    """Read outputs/model_registry.csv. For cells in
    LOG_RECOVERED_REGISTRIES, apply hardcoded recovery from the session
    log (the on-disk CSV is malformed for those cells; the recovery
    values were extracted by inspection of agent_session.log).

    Returns position info and the registry's own canonical final-model
    name (used downstream to override final_model_name when the
    run-summary value doesn't match the registry).
    """
    out: Dict[str, Any] = {
        "num_models_registered": np.nan,
        "final_model_position": np.nan,
        "final_model_is_last": np.nan,
        "models_name_list": None,
        "registry_final_model_name": None,
    }

    df = safe_read_csv(cell_dir / "outputs" / "model_registry.csv")

    if df is not None and not df.empty:
        out["num_models_registered"] = len(df)

        name_col = None
        for cand in ["model_name", "name", "model_id", "id"]:
            if cand in df.columns:
                name_col = cand
                break

        names: List[str] = []
        if name_col is not None:
            names = df[name_col].astype(str).tolist()
            out["models_name_list"] = "|".join(names)

        reg_canonical = _find_registry_canonical_name(df, name_col)
        out["registry_final_model_name"] = reg_canonical

        target_name: Optional[str] = None
        if final_model_name and names and final_model_name in names:
            target_name = final_model_name
        elif reg_canonical and reg_canonical in names:
            target_name = reg_canonical

        if target_name is not None:
            pos = names.index(target_name) + 1
            out["final_model_position"] = pos
            out["final_model_is_last"] = bool(pos == len(names))

    # Apply log-recovered overrides for cells with known-malformed CSVs.
    out = apply_log_recovered_registry(run_id, out)
    return out


def extract_feature_registry(cell_dir: Path) -> Dict[str, Any]:
    df = safe_read_csv(cell_dir / "outputs" / "feature_registry.csv")
    if df is None or df.empty:
        return {"num_features_registered": np.nan}
    return {"num_features_registered": int(len(df))}


def extract_decision_log(cell_dir: Path) -> Dict[str, Any]:
    path = cell_dir / "outputs" / "decision_log.jsonl"
    if not path.exists():
        return {"num_decisions": np.nan}
    try:
        n = 0
        for line in path.open():
            line = line.strip()
            if not line:
                continue
            try:
                json.loads(line)
                n += 1
            except json.JSONDecodeError:
                pass
        return {"num_decisions": n}
    except OSError:
        return {"num_decisions": np.nan}


def extract_submission_size(cell_dir: Path, task: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"submitted_script_length": np.nan}
    if task == "timestep":
        sub_path = cell_dir / "outputs" / "predict.py"
    else:
        sub_path = cell_dir / "outputs" / "abm_run.py"
    if sub_path.exists():
        try:
            out["submitted_script_length"] = sum(
                1 for _ in sub_path.open(errors="replace")
            )
        except OSError:
            pass
    return out


def extract_session_log(cell_dir: Path, agent: str) -> Dict[str, Any]:
    """For claude-code: parse stream-json result event."""
    out: Dict[str, Any] = {
        "agent_num_turns": np.nan,
        "tool_call_count": np.nan,
        "cache_read_tokens": np.nan,
        "cache_create_tokens": np.nan,
        "usd_cost_from_log": np.nan,
        "tokens_input_from_log": np.nan,
        "tokens_output_from_log": np.nan,
    }
    if agent != "claude-code":
        return out
    log_path = cell_dir / "logs" / "agent_session.log"
    if not log_path.exists():
        return out

    result_event = None
    tool_call_count = 0
    try:
        with log_path.open(errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if ev.get("type") == "result":
                    result_event = ev
                if ev.get("type") == "assistant":
                    msg = ev.get("message", {})
                    for c in msg.get("content", []):
                        if isinstance(c, dict) and c.get("type") == "tool_use":
                            tool_call_count += 1
    except OSError:
        return out

    if result_event is not None:
        nt = result_event.get("num_turns")
        if isinstance(nt, (int, float)):
            out["agent_num_turns"] = int(nt)
        cost = result_event.get("total_cost_usd")
        if isinstance(cost, (int, float)):
            out["usd_cost_from_log"] = float(cost)
        usage = result_event.get("usage", {})
        if isinstance(usage, dict):
            for src, dst in [
                ("input_tokens",                "tokens_input_from_log"),
                ("output_tokens",               "tokens_output_from_log"),
                ("cache_read_input_tokens",     "cache_read_tokens"),
                ("cache_creation_input_tokens", "cache_create_tokens"),
            ]:
                v = usage.get(src)
                if isinstance(v, (int, float)):
                    out[dst] = int(v)

    out["tool_call_count"] = tool_call_count
    return out


_SIM_DONE_RE = re.compile(
    r"^Done:\s+(\d+)\s+valid sims,\s+(\d+)\s+failed,\s+in\s+([\d.]+)s",
    re.MULTILINE,
)


def extract_sim_timing(cell_dir: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "sim_runtime_seconds": np.nan,
        "n_valid_sims": np.nan,
        "proportion_valid_sims": np.nan,
    }
    log_path = cell_dir / "logs" / "run_simulations.log"
    if not log_path.exists():
        return out
    try:
        text = log_path.read_text(errors="replace")
    except OSError:
        return out
    m = _SIM_DONE_RE.search(text)
    if not m:
        return out
    n_valid = int(m.group(1))
    n_failed = int(m.group(2))
    seconds = float(m.group(3))
    total = n_valid + n_failed
    out["sim_runtime_seconds"] = seconds
    out["n_valid_sims"] = n_valid
    if total > 0:
        out["proportion_valid_sims"] = n_valid / total
    return out


def extract_required_outputs(cell_dir: Path, task: str) -> Dict[str, Any]:
    required = REQUIRED_T1_OUTPUTS if task == "timestep" else REQUIRED_T2_OUTPUTS
    present = [(cell_dir / "outputs" / f).exists() for f in required]
    return {"has_all_outputs": bool(all(present))}


# =====================================================================
#                          Build per-cell row
# =====================================================================


def build_cell_row(run_id: str) -> Dict[str, Any]:
    parsed = parse_run_id(run_id)
    if parsed is None:
        return {"experiment_setting_id": run_id, "is_valid": False}

    row: Dict[str, Any] = {
        "experiment_setting_id": run_id,
        "agent": parsed["agent"],
        "task": parsed["task"],
        "optimization_metric": parsed["optimization_metric"],
        "reasoning_effort": parsed["reasoning_effort"],
        "fold": parsed["fold"],
        "is_partial": parsed["is_partial"],
        "_reasoning_ord": REASONING_ORD.get(parsed["reasoning_effort"], np.nan),
    }

    cell_dir = find_cell_dir(run_id)
    if cell_dir is None:
        row["has_all_outputs"] = False
        return row

    rs = extract_run_summary(cell_dir, parsed["optimization_metric"])
    mr = extract_model_registry(
        cell_dir, run_id, parsed["agent"], rs.get("final_model_name")
    )

    # If the run_summary name doesn't appear in the registry but the
    # registry has its own canonical marker, prefer the registry's name.
    reg_canonical = mr.pop("registry_final_model_name", None)
    agent_name = rs.get("final_model_name")
    names_list = mr.get("models_name_list")
    agent_name_in_registry = (
        isinstance(agent_name, str)
        and isinstance(names_list, str)
        and agent_name in names_list.split("|")
    )
    if reg_canonical and not agent_name_in_registry:
        rs["final_model_name"] = reg_canonical

    row.update(rs)
    row.update(mr)
    row.update(extract_feature_registry(cell_dir))
    row.update(extract_decision_log(cell_dir))
    row.update(extract_submission_size(cell_dir, parsed["task"]))
    row.update(extract_session_log(cell_dir, parsed["agent"]))
    row.update(extract_required_outputs(cell_dir, parsed["task"]))

    if parsed["task"] == "abm":
        row.update(extract_sim_timing(cell_dir))

    return row


# =====================================================================
#                          Derived columns
# =====================================================================


def compute_metric_completeness(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["has_all_metrics"] = False
    for i, r in df.iterrows():
        task = r.get("task")
        if pd.isna(task):
            continue
        if task == "timestep":
            expected = T1_EXPECTED_METRICS
        elif task == "abm":
            expected = T2_EXPECTED_METRICS
        else:
            continue
        rs_col = "_metric_status__run_status"
        if rs_col in df.columns and r.get(rs_col) != "ok":
            continue
        all_ok = True
        for m in expected:
            sc = f"_metric_status_{m}"
            if sc not in df.columns or r.get(sc) != "ok":
                all_ok = False
                break
        if all_ok:
            df.at[i, "has_all_metrics"] = True
    return df


def compute_primary_and_discrepancy(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["primary_metric"] = np.nan
    df["agent_overconfident"] = False

    for i, r in df.iterrows():
        task = r.get("task")
        opt = r.get("optimization_metric")
        if pd.isna(task) or pd.isna(opt):
            continue
        harness_name = OPT_TO_HARNESS_METRIC.get((task, opt))
        if harness_name is None:
            continue
        harness_col = f"evaluated_metric_{harness_name}"
        if harness_col not in df.columns:
            continue
        h = r.get(harness_col)
        try:
            h = float(h)
        except (TypeError, ValueError):
            h = np.nan
        df.at[i, "primary_metric"] = h

        iv = r.get("internal_evaluation")
        try:
            iv = float(iv)
        except (TypeError, ValueError):
            iv = np.nan

        if np.isfinite(h) and np.isfinite(iv):
            higher_better = OPT_HIGHER_IS_BETTER.get(opt, True)
            if higher_better:
                if iv > 0 and (iv - h) / max(iv, 1e-9) > 0.20:
                    df.at[i, "agent_overconfident"] = True
            else:
                if h > 0 and (h - iv) / max(h, 1e-9) > 0.20:
                    df.at[i, "agent_overconfident"] = True
    return df


def merge_usd_cost(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "usd_cost_from_log" not in df.columns:
        df["usd_cost_from_log"] = np.nan
    if "usd_cost" not in df.columns:
        df["usd_cost"] = np.nan
    is_cc = df["agent"] == "claude-code"
    df.loc[is_cc, "usd_cost"] = df.loc[is_cc, "usd_cost_from_log"]
    return df.drop(columns=["usd_cost_from_log"])


def merge_token_counts(df: pd.DataFrame) -> pd.DataFrame:
    """For claude-code, prefer session-log token counts over the metadata
    recorder's values (the latter recorded `1` for every claude-code
    cell, which is wrong). Also: the metadata recorder stores the codex
    CLI's combined total in `tokens_input`, which we'll relocate in
    split_codex_total_tokens."""
    df = df.copy()
    for col_log, col_canon in [("tokens_input_from_log",  "tokens_input"),
                               ("tokens_output_from_log", "tokens_output")]:
        if col_log not in df.columns:
            df[col_log] = np.nan
        if col_canon not in df.columns:
            df[col_canon] = np.nan
        is_cc = df["agent"] == "claude-code"
        df.loc[is_cc, col_canon] = df.loc[is_cc, col_log]
    return df.drop(columns=["tokens_input_from_log", "tokens_output_from_log"])


def assemble_token_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Compute the final token columns:
      tokens_input_total = tokens_input    (claude-code: real input;
                                           codex: NaN — see below)
      tokens_output      = tokens_output   (claude-code only)
      tokens_total       = codex: the CLI's combined number
                           claude-code: tokens_input_total + tokens_output
    For codex, the metadata recorder stored the combined total in
    `tokens_input`. We move it to `tokens_total` and clear tokens_input/
    tokens_output (we don't know the split)."""
    df = df.copy()
    for c in ["tokens_input", "tokens_output"]:
        if c not in df.columns:
            df[c] = np.nan
    if "tokens_total" not in df.columns:
        df["tokens_total"] = np.nan

    is_codex = df["agent"] == "codex"
    is_cc = df["agent"] == "claude-code"

    df.loc[is_codex, "tokens_total"] = df.loc[is_codex, "tokens_input"]
    df.loc[is_codex, "tokens_input"] = np.nan
    df.loc[is_codex, "tokens_output"] = np.nan

    cc_in = df.loc[is_cc, "tokens_input"].fillna(0).astype(float)
    cc_out = df.loc[is_cc, "tokens_output"].fillna(0).astype(float)
    cc_any = (df.loc[is_cc, "tokens_input"].notna()
              | df.loc[is_cc, "tokens_output"].notna())
    df.loc[is_cc, "tokens_total"] = (cc_in + cc_out).where(cc_any)

    df = df.rename(columns={"tokens_input": "tokens_input_total"})
    return df


def compute_cost_estimation_flag(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["is_cost_estimated"] = df["agent"].map(
        {"codex": True, "claude-code": False}
    )
    return df


def expose_run_status(df: pd.DataFrame) -> pd.DataFrame:
    """Rename _metric_status__run_status -> run_status; drop other
    metric_status columns from the output."""
    df = df.copy()
    if "_metric_status__run_status" in df.columns:
        df["run_status"] = df["_metric_status__run_status"]
    drop = [c for c in df.columns if c.startswith("_metric_status_")]
    df = df.drop(columns=drop)
    return df


def compute_is_valid(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "has_all_outputs" not in df.columns:
        df["has_all_outputs"] = False
    if "has_all_metrics" not in df.columns:
        df["has_all_metrics"] = False
    if "agent_exit_code" not in df.columns:
        df["agent_exit_code"] = np.nan
    df["is_valid"] = (
        df["has_all_outputs"].fillna(False).astype(bool) &
        df["has_all_metrics"].fillna(False).astype(bool) &
        (pd.to_numeric(df["agent_exit_code"], errors="coerce")
                       .fillna(-1).astype(int) == 0)
    )
    return df


# =====================================================================
#                          Output
# =====================================================================


def order_and_select_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Select and order the final columns. Drops working/intermediate
    columns; keeps evaluated_metric_* in alphabetical order at the end."""
    ordered: List[str] = []
    used = set()
    for c in FINAL_COLUMNS:
        if c in df.columns:
            ordered.append(c)
            used.add(c)
    # Evaluated metric columns (sorted)
    eval_cols = sorted(c for c in df.columns if c.startswith("evaluated_metric_"))
    for c in eval_cols:
        if c not in used:
            ordered.append(c)
            used.add(c)
    return df[ordered]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()

    print("Loading master_results.csv (long -> wide)...")
    master_wide = load_master_wide()
    print(f"  {len(master_wide)} cells")

    print("Loading runs_metadata.csv...")
    meta = load_metadata()
    print(f"  {len(meta)} cells")

    all_ids: List[str] = sorted(
        set(master_wide["run_id"].dropna().astype(str).tolist() if not master_wide.empty else [])
        | set(meta["run_id"].dropna().astype(str).tolist() if not meta.empty else [])
    )
    print(f"  {len(all_ids)} unique run_ids")

    print("Extracting per-cell features (with log-recovered overrides for "
          f"{len(LOG_RECOVERED_REGISTRIES)} cells)...")
    cell_rows = []
    for i, rid in enumerate(all_ids, 1):
        if i % 10 == 0 or i == len(all_ids):
            print(f"  [{i}/{len(all_ids)}] {rid}")
        cell_rows.append(build_cell_row(rid))
    cell_df = pd.DataFrame(cell_rows)

    print("Merging sources...")
    df = cell_df
    if not master_wide.empty:
        drop = ["agent", "task", "optimization_metric", "reasoning", "fold"]
        merge_master = master_wide.drop(
            columns=[c for c in drop if c in master_wide.columns]
        )
        merge_master = merge_master.rename(columns={"run_id": "experiment_setting_id"})
        df = df.merge(merge_master, on="experiment_setting_id", how="left")
    if not meta.empty:
        m = meta.rename(columns={"run_id": "experiment_setting_id"})
        df = df.merge(m, on="experiment_setting_id", how="left")

    print("Computing derived columns...")
    df = compute_metric_completeness(df)
    df = compute_primary_and_discrepancy(df)
    df = merge_usd_cost(df)
    df = merge_token_counts(df)
    df = assemble_token_totals(df)
    df = compute_cost_estimation_flag(df)
    df = expose_run_status(df)
    df = compute_is_valid(df)

    sort_keys = [c for c in
                 ["task", "optimization_metric", "is_partial",
                  "_reasoning_ord", "fold", "agent", "experiment_setting_id"]
                 if c in df.columns]
    df = df.sort_values(sort_keys).reset_index(drop=True)

    df = order_and_select_columns(df)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)

    print()
    print(f"Wrote {len(df)} rows, {len(df.columns)} columns to {args.output}")
    print()
    print("Summary by validity:")
    if "is_valid" in df.columns:
        print(df["is_valid"].value_counts().to_string())
    print()
    print("Summary by (task, agent, is_partial):")
    cols = [c for c in ["task", "agent", "is_partial"] if c in df.columns]
    if cols:
        print(df.groupby(cols).size().to_string())

    if "is_valid" in df.columns:
        valid = df[df["is_valid"]]
        print()
        print("Coverage of recovery columns in valid cells:")
        for col in ("internal_evaluation", "final_model_name",
                    "num_models_registered", "final_model_position",
                    "tokens_input_total", "tokens_total", "usd_cost"):
            if col in valid.columns:
                n = valid[col].notna().sum()
                print(f"  {col:30s}: {n}/{len(valid)}")


if __name__ == "__main__":
    main()
