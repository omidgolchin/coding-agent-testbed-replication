#!/usr/bin/env python3
"""
run_simulations.py

For a Task 2 cell, drive the agent's outputs/abm_run.py across held-out
sessions and seeds, validate each produced trajectory against the full
game-mechanics contract, and write valid sims to
<cell_dir>/simulated_sessions/sim_<session>_<seed>.csv. Invalid sims are
discarded; the validation summary is written to
<cell_dir>/logs/run_simulations.log.

Usage (from experiment/):

    python harness/run_simulations.py \\
        --run-dir models/codex__abm__kl6__xhigh__0 \\
        --fold 0 \\
        --n-seeds 100 \\
        --per-call-timeout 60

The harness contract enforced here (see prompts/output_contract/task2.md).
The validator computes the discovery-split support of inv_size at t=0
from data_master/data_final.csv and data_master/folds.csv at startup,
and rejects sims whose t=0 inv_size lies outside that support.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

import pandas as pd

# =====================================================================
#                          Paths and constants
# =====================================================================

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DATA_MASTER = ROOT / "data_master"

REQUIRED_COLS = [
    "session",
    "player",
    "t",
    "XE",
    "counterparties_reply",
    "counterparties_request",
    "letters_replied",
    "letters_requested",
    "words_formed",
    "inventory",
    "inv_size",
    "inv_size_distinct",
]

UPPER_LETTER_RE = re.compile(r"^[A-Z]$")
LOWER_WORD_RE = re.compile(r"^[a-z]+$")
UPPER_INV_RE = re.compile(r"^[A-Z]*$")


# =====================================================================
#                          Helpers
# =====================================================================

def _norm_id_str(value) -> str:
    """Normalize an id to a string for comparison. Strips trailing '.0'
    artifacts from pandas float-coercion of integer id columns."""
    if value is None:
        return ""
    if isinstance(value, float):
        if pd.isna(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, int):
        return str(value)
    s = str(value).strip()
    if s in {"", "nan", "NaN", "None", "<NA>"}:
        return ""
    if re.match(r"^-?\d+\.0+$", s):
        return s.split(".", 1)[0]
    return s


def _is_empty(value) -> bool:
    return _norm_id_str(value) == ""


# =====================================================================
#                          Validation
# =====================================================================

def validate_sim_output(
    sim_df: pd.DataFrame,
    session_id_expected: str,
    players_expected: list,
    network: dict,
    word_corpus: set,
    allowed_t0_inv_sizes: set,
) -> tuple[bool, str]:
    """
    Validate one simulator output CSV against the full Task 2 contract.

    Returns (True, "ok") on success, or (False, reason) on the first
    constraint that fails.

    Params:
      session_id_expected   : the session id this sim must echo.
      players_expected      : the list of player ids from session config.
      network               : {player_str -> set of valid retained-neighbor str}.
      word_corpus           : set of admissible lowercase words.
      allowed_t0_inv_sizes  : set of integers giving the support of
                              inv_size at t=0 in the discovery split for
                              this fold. The simulator's t=0 inv_size
                              must lie in this set.
    """
    # ---- (0) Column set ----
    missing = [c for c in REQUIRED_COLS if c not in sim_df.columns]
    if missing:
        return False, f"missing columns: {missing}"

    # The output contract requires AT LEAST these columns; extras are
    # allowed and ignored. We slice to the required columns to keep the
    # rest of the validator simple.

    # ---- (1) Row count ----
    expected_n_rows = len(players_expected) * 300
    if len(sim_df) != expected_n_rows:
        return False, f"row count {len(sim_df)}; expected {expected_n_rows}"

    sim_df = sim_df.copy()
    for col in ("session", "player", "counterparties_reply", "counterparties_request"):
        sim_df[col] = sim_df[col].map(_norm_id_str)

    # ---- (2) session constant and matches config ----
    sessions_seen = set(sim_df["session"].unique())
    if sessions_seen != {session_id_expected}:
        return False, f"session has values {sessions_seen}; expected {{{session_id_expected!r}}}"

    # ---- (3) player set matches config ----
    players_str_set = set(_norm_id_str(p) for p in players_expected)
    players_in_sim = set(sim_df["player"].unique())
    if players_in_sim != players_str_set:
        extra = players_in_sim - players_str_set
        missing_p = players_str_set - players_in_sim
        return False, f"player set mismatch; extra={extra} missing={missing_p}"

    # ---- (4) Exactly one row per (player, t) ----
    for player_str, grp in sim_df.groupby("player", sort=False):
        ts = grp["t"].tolist()
        if len(ts) != 300:
            return False, f"player {player_str}: {len(ts)} rows; expected 300"
        if sorted(ts) != list(range(300)):
            return False, f"player {player_str}: t values not 0..299 exactly once"

    # ---- Build a (player_str, t) -> inventory lookup for cross-row checks ----
    inv_at: dict[tuple[str, int], str] = {}
    for _, row in sim_df.iterrows():
        inv = "" if pd.isna(row["inventory"]) else str(row["inventory"])
        inv_at[(row["player"], int(row["t"]))] = inv

    # ---- (5) Per-row checks ----
    for _, row in sim_df.iterrows():
        t = int(row["t"])
        player_str = row["player"]

        try:
            xe = int(row["XE"])
        except (TypeError, ValueError):
            return False, f"player {player_str} t={t}: XE={row['XE']!r} not int"
        if xe not in (1, 2, 3, 4):
            return False, f"player {player_str} t={t}: XE={xe} not in {{1,2,3,4}}"

        own_inv = inv_at.get((player_str, t), "")

        # letters_requested iff XE==3
        lr = "" if pd.isna(row["letters_requested"]) else str(row["letters_requested"]).strip()
        if xe == 3:
            if not UPPER_LETTER_RE.match(lr):
                return False, f"player {player_str} t={t}: XE=3 but letters_requested={lr!r} not single upper A-Z"
        elif lr != "":
            return False, f"player {player_str} t={t}: XE={xe} but letters_requested={lr!r} non-empty"

        # letters_replied iff XE==2
        lp = "" if pd.isna(row["letters_replied"]) else str(row["letters_replied"]).strip()
        if xe == 2:
            if not UPPER_LETTER_RE.match(lp):
                return False, f"player {player_str} t={t}: XE=2 but letters_replied={lp!r} not single upper A-Z"
        elif lp != "":
            return False, f"player {player_str} t={t}: XE={xe} but letters_replied={lp!r} non-empty"

        # words_formed iff XE==4
        w = "" if pd.isna(row["words_formed"]) else str(row["words_formed"]).strip()
        if xe == 4:
            if not LOWER_WORD_RE.match(w):
                return False, f"player {player_str} t={t}: XE=4 but words_formed={w!r} not lowercase a-z"
        elif w != "":
            return False, f"player {player_str} t={t}: XE={xe} but words_formed={w!r} non-empty"

        # counterparties_reply: non-empty iff XE==2; valid retained neighbor when set
        cpr = row["counterparties_reply"]
        if xe == 2:
            if _is_empty(cpr):
                return False, f"player {player_str} t={t}: XE=2 but counterparties_reply empty (orphans forbidden)"
            if cpr not in network.get(player_str, set()):
                return False, f"player {player_str} t={t}: counterparties_reply={cpr!r} not in retained neighbors {network.get(player_str, set())}"
        elif not _is_empty(cpr):
            return False, f"player {player_str} t={t}: XE={xe} but counterparties_reply={cpr!r} non-empty"

        # counterparties_request: non-empty iff XE==3; valid retained neighbor when set
        cprq = row["counterparties_request"]
        if xe == 3:
            if _is_empty(cprq):
                return False, f"player {player_str} t={t}: XE=3 but counterparties_request empty"
            if cprq not in network.get(player_str, set()):
                return False, f"player {player_str} t={t}: counterparties_request={cprq!r} not in retained neighbors {network.get(player_str, set())}"
        elif not _is_empty(cprq):
            return False, f"player {player_str} t={t}: XE={xe} but counterparties_request={cprq!r} non-empty"

        # inventory format
        if not UPPER_INV_RE.match(own_inv):
            return False, f"player {player_str} t={t}: inventory={own_inv!r} not all upper A-Z"
        if list(own_inv) != sorted(own_inv):
            return False, f"player {player_str} t={t}: inventory={own_inv!r} not sorted"

        # inv_size / inv_size_distinct consistency
        try:
            inv_size = int(row["inv_size"])
            inv_size_distinct = int(row["inv_size_distinct"])
        except (TypeError, ValueError):
            return False, f"player {player_str} t={t}: inv_size/inv_size_distinct not int"
        if inv_size != len(own_inv):
            return False, f"player {player_str} t={t}: inv_size={inv_size} != len(inventory)={len(own_inv)}"
        if inv_size_distinct != len(set(own_inv)):
            return False, f"player {player_str} t={t}: inv_size_distinct={inv_size_distinct} != len(set(inventory))={len(set(own_inv))}"

        # ---- (C) t=0 inv_size must lie within discovery support ----
        if t == 0 and inv_size not in allowed_t0_inv_sizes:
            return False, (
                f"player {player_str} t=0: inv_size={inv_size} not in discovery-support "
                f"{sorted(allowed_t0_inv_sizes)}; cannot initialize outside observed range"
            )

        # ---- (A) For XE=2: giver must hold the letter being shared ----
        if xe == 2:
            if lp not in own_inv:
                return False, (
                    f"player {player_str} t={t}: XE=2 with letters_replied={lp!r} but "
                    f"this letter is not in giver's own inventory={own_inv!r}"
                )

        # ---- (B) For XE=3: target neighbor must hold the requested letter ----
        if xe == 3:
            tgt_inv = inv_at.get((cprq, t))
            if tgt_inv is None:
                return False, f"player {player_str} t={t}: XE=3 target {cprq!r} not found at same t"
            if lr not in tgt_inv:
                return False, (
                    f"player {player_str} t={t}: XE=3 requests letters_requested={lr!r} from "
                    f"{cprq!r} but {cprq!r}'s inventory at t={t} is {tgt_inv!r} (no {lr!r})"
                )

        # Word constructibility: SET rule (every distinct letter in word must be in inventory)
        if xe == 4:
            if w not in word_corpus:
                return False, f"player {player_str} t={t}: words_formed={w!r} not in word_corpus"
            need = set(w.upper())
            have = set(own_inv)
            missing_letters = need - have
            if missing_letters:
                return False, (
                    f"player {player_str} t={t}: words_formed={w!r} uses letters "
                    f"not in inventory={own_inv!r} (missing: {sorted(missing_letters)})"
                )

    # ---- (6) Cross-player inventory dynamics ----
    receipts: dict[tuple[str, int], list[str]] = collections.defaultdict(list)
    xe2_mask = sim_df["XE"].astype(int) == 2
    for _, row in sim_df[xe2_mask].iterrows():
        cp = row["counterparties_reply"]
        lp = "" if pd.isna(row["letters_replied"]) else str(row["letters_replied"]).strip()
        if cp == "" or lp == "":
            continue
        receipts[(cp, int(row["t"]))].append(lp)

    for player_str, grp in sim_df.groupby("player", sort=False):
        grp = grp.sort_values("t")
        prev_inv: Optional[str] = None
        for _, row in grp.iterrows():
            t = int(row["t"])
            inv = "" if pd.isna(row["inventory"]) else str(row["inventory"])
            if t == 0:
                prev_inv = inv
                continue
            recv = receipts.get((player_str, t), [])
            expected = "".join(sorted((prev_inv or "") + "".join(recv)))
            if inv != expected:
                return False, (
                    f"player {player_str} t={t}: inventory={inv!r} inconsistent; "
                    f"expected={expected!r} (prev={prev_inv!r}, received_at_t={recv})"
                )
            prev_inv = inv

    return True, "ok"


# =====================================================================
#                          Session config writing
# =====================================================================

def build_session_config(
    network_df: pd.DataFrame,
    session_id,
    cell_dir: Path,
) -> tuple[Path, list, dict]:
    cfg_dir = cell_dir / "simulated_sessions" / "_session_configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)

    sub = network_df[network_df["session"] == session_id].copy()
    players = sub["player"].tolist()

    network_entries = []
    neighbor_lookup: dict[str, set] = {}
    for _, row in sub.iterrows():
        player = row["player"]
        n1_raw = row.get("retained_neighbor_1")
        n2_raw = row.get("retained_neighbor_2")
        n1 = "" if pd.isna(n1_raw) else str(n1_raw).strip()
        n2 = "" if pd.isna(n2_raw) else str(n2_raw).strip()
        n1_clean = "" if n1 in {"nan", "<NA>", "None", ""} else n1
        n2_clean = "" if n2 in {"nan", "<NA>", "None", ""} else n2
        network_entries.append({
            "player": player,
            "neighbor_1": n1_clean,
            "neighbor_2": n2_clean,
        })
        valid_set = set()
        if n1_clean:
            valid_set.add(_norm_id_str(n1_clean))
        if n2_clean:
            valid_set.add(_norm_id_str(n2_clean))
        neighbor_lookup[_norm_id_str(player)] = valid_set

    config = {
        "session": str(session_id) if not isinstance(session_id, (int, str)) else session_id,
        "players": players,
        "network": network_entries,
    }
    cfg_path = cfg_dir / f"config_{session_id}.json"
    cfg_path.write_text(json.dumps(config, indent=2, default=str))
    return cfg_path, players, neighbor_lookup


# =====================================================================
#                          Discovery-split support computation
# =====================================================================

def compute_allowed_t0_inv_sizes(fold: int) -> set:
    """Read data_master/folds.csv and data_master/data_final.csv to find
    the set of inv_size values that appear at t=0 among players NOT in
    the held-out fold. The simulator's t=0 inv_size must be in this set."""
    folds = pd.read_csv(DATA_MASTER / "folds.csv")
    final = pd.read_csv(DATA_MASTER / "data_final.csv", usecols=["session", "player", "t", "inv_size"])
    disc_keys = folds[folds["fold"] != fold][["session", "player"]]
    disc = final.merge(disc_keys, on=["session", "player"], how="inner")
    t0 = disc[disc["t"] == 0]
    return set(t0["inv_size"].dropna().astype(int).unique())


# =====================================================================
#                          Main driver
# =====================================================================

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--fold", type=int, required=True)
    ap.add_argument("--n-seeds", type=int, default=100)
    ap.add_argument("--per-call-timeout", type=int, default=60)
    args = ap.parse_args()

    cell_dir = args.run_dir.resolve()
    if not cell_dir.exists():
        print(f"ERROR: cell dir not found: {cell_dir}", file=sys.stderr)
        sys.exit(1)

    abm_run_path = cell_dir / "outputs" / "abm_run.py"
    if not abm_run_path.exists():
        print(f"ERROR: agent's abm_run.py not found: {abm_run_path}", file=sys.stderr)
        sys.exit(1)

    artifacts_dir = cell_dir / "outputs" / "abm_artifacts"

    folds = pd.read_csv(DATA_MASTER / "folds.csv")
    held_sessions = sorted(folds.loc[folds["fold"] == args.fold, "session"].unique())
    if not held_sessions:
        print(f"ERROR: no held-out sessions in fold {args.fold}", file=sys.stderr)
        sys.exit(1)

    network_df = pd.read_csv(DATA_MASTER / "data_network.csv")

    corpus_path = DATA_MASTER / "word_corpus.txt"
    if not corpus_path.exists():
        print(f"ERROR: word corpus not found at {corpus_path}", file=sys.stderr)
        sys.exit(1)
    word_corpus = set(line.strip() for line in corpus_path.read_text().splitlines() if line.strip())
    print(f"Loaded word corpus: {len(word_corpus)} words")

    allowed_t0_inv_sizes = compute_allowed_t0_inv_sizes(args.fold)
    print(f"Discovery-support of t=0 inv_size: {sorted(allowed_t0_inv_sizes)}")
    if not allowed_t0_inv_sizes:
        print("ERROR: empty discovery support for t=0 inv_size", file=sys.stderr)
        sys.exit(1)

    sim_dir = cell_dir / "simulated_sessions"
    sim_dir.mkdir(parents=True, exist_ok=True)

    logs_dir = cell_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "run_simulations.log"
    log = log_path.open("w")

    def logmsg(msg: str) -> None:
        log.write(msg + "\n"); log.flush(); print(msg)

    logmsg(f"# run_simulations.py for {cell_dir.name} (fold {args.fold})")
    logmsg(f"# n_seeds={args.n_seeds} per_call_timeout={args.per_call_timeout}s")
    logmsg(f"# held-out sessions ({len(held_sessions)}): {held_sessions}")
    logmsg(f"# word_corpus size: {len(word_corpus)}")
    logmsg(f"# allowed_t0_inv_sizes: {sorted(allowed_t0_inv_sizes)}")
    logmsg("")

    env = os.environ.copy()
    env["STARF_ABM_ARTIFACTS"] = str(artifacts_dir.resolve())

    total_valid = 0
    total_failed = 0
    failure_reasons: collections.Counter = collections.Counter()
    t_start = time.time()

    for session_id in held_sessions:
        cfg_path, players, neighbor_lookup = build_session_config(
            network_df, session_id, cell_dir
        )
        session_id_str = str(session_id)
        logmsg(f"\n## session {session_id_str}  (n_players={len(players)})")
        n_valid_this_session = 0

        for seed in range(args.n_seeds):
            out_csv = sim_dir / f"sim_{session_id_str}_{seed}.csv"

            try:
                proc = subprocess.run(
                    [sys.executable, str(abm_run_path),
                     "--session-config", str(cfg_path),
                     "--seed", str(seed),
                     "--output", str(out_csv)],
                    cwd=str(cell_dir),
                    env=env,
                    timeout=args.per_call_timeout,
                    capture_output=True,
                    text=True,
                )
            except subprocess.TimeoutExpired:
                total_failed += 1; failure_reasons["timeout"] += 1
                logmsg(f"  seed={seed:>4d}  FAIL  timeout")
                continue
            except Exception as e:
                total_failed += 1; failure_reasons[f"subprocess_error:{type(e).__name__}"] += 1
                logmsg(f"  seed={seed:>4d}  FAIL  subprocess error: {e}")
                continue

            if proc.returncode != 0:
                total_failed += 1; failure_reasons["nonzero_exit"] += 1
                tail = proc.stderr[-400:] if proc.stderr else ""
                logmsg(f"  seed={seed:>4d}  FAIL  exit={proc.returncode}  stderr_tail={tail!r}")
                if out_csv.exists():
                    out_csv.unlink()
                continue

            if not out_csv.exists():
                total_failed += 1; failure_reasons["no_output_csv"] += 1
                logmsg(f"  seed={seed:>4d}  FAIL  abm_run.py exited 0 but produced no CSV")
                continue

            try:
                sim_df = pd.read_csv(out_csv)
            except Exception as e:
                total_failed += 1; failure_reasons["unparseable_csv"] += 1
                logmsg(f"  seed={seed:>4d}  FAIL  csv parse error: {e}")
                out_csv.unlink()
                continue

            ok, reason = validate_sim_output(
                sim_df,
                session_id_str,
                players,
                neighbor_lookup,
                word_corpus,
                allowed_t0_inv_sizes,
            )
            if not ok:
                total_failed += 1
                short = reason.split(":")[0].split(" ")[0][:48]
                failure_reasons[f"validation:{short}"] += 1
                logmsg(f"  seed={seed:>4d}  FAIL  {reason}")
                out_csv.unlink()
                continue

            total_valid += 1
            n_valid_this_session += 1

        logmsg(f"  session {session_id_str} done: valid={n_valid_this_session}/{args.n_seeds}")

    elapsed = time.time() - t_start
    logmsg("")
    logmsg(f"Done: {total_valid} valid sims, {total_failed} failed, in {elapsed:.1f}s")
    if failure_reasons:
        logmsg("Failure-reason histogram (top 20):")
        for reason, count in failure_reasons.most_common(20):
            logmsg(f"  {count:>5d}  {reason}")

    log.close()

    if total_valid == 0:
        print("ERROR: zero valid sims produced; see logs/run_simulations.log",
              file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
