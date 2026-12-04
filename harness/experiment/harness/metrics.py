"""
metrics.py

Implementations of all evaluation metrics for the STARF main experiment.
Each function takes appropriately-shaped inputs and returns a scalar (or a
small dict of scalars). No I/O; pure computation.

Conventions
-----------
- Action codes: 1=idle, 2=reply, 3=request, 4=form
- Probability arrays: shape (N, 4), columns indexed by (action - 1)

Schema for data_final.csv-style trajectories
-------------------------------------------
Required columns for Task 2 metrics:
    session, player, t, XE, counterparties_reply, counterparties_request,
    words_formed

Where:
    counterparties_reply: neighbor receiving the reply (when XE=2),
                          empty/NaN otherwise
    counterparties_request: neighbor being asked (when XE=3),
                            empty/NaN otherwise
    words_formed: word string (when XE=4), empty/NaN otherwise

Both real data_final.csv and simulated outputs from the agent's abm_run.py
must conform to this schema.

Task 2 metric naming
--------------------
Primary (named in the factorial design):
    kl6  : six-component KL divergence, averaged. Lower is better.
    dld  : pooled-Levenshtein Wasserstein-1 distance. Lower is better.

Per-component KLs (returned for post-hoc inspection):
    kl_RplR, kl_RplS, kl_RqsR, kl_RqsS, kl_Wrds, kl_IET

Auxiliary cross-check:
    w2_joint : joint Wasserstein-2 over standardized 6-vectors. Captures
               joint structure that the marginal-by-marginal kl6 misses
               by construction. Lower is better.

Replicate handling (Task 2)
---------------------------
A held-out fold contains N_p held-out players observed once each (real
data). The simulator typically produces R replicates per held-out session.
Each replicate uses the same (session, player) keys as the real held-out
data; replicate identity is encoded only by file index, not by an in-row
column.

Per-replicate summary vectors must therefore be computed BEFORE pooling
across replicates. Pooling first via pd.concat collapses all R replicates
of a given (session, player) into a single mega-player whose action counts
are summed across replicates, which biases summary statistics by a factor
of R and pushes every sim value into the histogram overflow bin. The
task2_full_metrics implementation here iterates sim_dfs and stacks per-
replicate vectors instead.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from sklearn.metrics import (
    roc_auc_score,
    f1_score,
    accuracy_score,
    log_loss,
)
import ot
import Levenshtein


# =====================================================================
#                          Task 2 KL settings
# =====================================================================

# Additive smoothing constant for the per-component KL divergences.
# Methodology specifies eps > 0 but not a value; 0.5 is a standard
# Bayesian-style prior on bin counts.
KL_EPS = 0.5

# Fixed bin edges for IET (mean inter-event time, in seconds). The
# sentinel value 301.0 for players with < 2 non-idle actions falls into
# the [240, 301.5) bin. The +inf upper edge is a safety overflow.
IET_BIN_EDGES = np.array(
    [0.0, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0, 240.0, 301.5, np.inf]
)


# =====================================================================
#                          Task 1: Timestep
# =====================================================================


def weighted_auc(y_true: np.ndarray, y_proba: np.ndarray) -> float:
    """One-vs-rest AUC weighted by class frequency in y_true."""
    classes = np.array([1, 2, 3, 4])
    counts = np.array([(y_true == c).sum() for c in classes])
    n = len(y_true)
    weights = counts / n

    aucs = np.full(4, np.nan)
    for k, c in enumerate(classes):
        y_binary = (y_true == c).astype(int)
        if y_binary.sum() == 0 or y_binary.sum() == n:
            continue
        aucs[k] = roc_auc_score(y_binary, y_proba[:, k])

    valid = ~np.isnan(aucs)
    if not valid.any():
        return float("nan")
    w = weights[valid]
    w = w / w.sum()
    return float(np.sum(w * aucs[valid]))


def marginal_class_probabilities(actions: np.ndarray) -> np.ndarray:
    """
    Estimate marginal class probabilities P(a = c) for c in {1, 2, 3, 4}.
    Returns a length-4 array indexed by (class - 1).
    """
    counts = np.bincount(actions.astype(int), minlength=5)[1:5]
    total = counts.sum()
    if total == 0:
        return np.full(4, np.nan)
    return counts / total


def mri_ro(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    e_marginal: np.ndarray,
) -> float:
    """
    Mean Relative Improvement for Rare Observations, marginal-baseline form.

    For each held-out transition where the true next-action is non-idle
    (j in {2, 3, 4}), compute the relative improvement of the model's
    predicted probability for the true class over the marginal class
    frequency from the discovery split.
    """
    rare_mask = np.isin(y_true, [2, 3, 4])
    if rare_mask.sum() == 0:
        return float("nan")

    deltas = []
    for j, p_row in zip(y_true[rare_mask], y_proba[rare_mask]):
        j0 = int(j) - 1
        e_j = e_marginal[j0]
        if e_j <= 0:
            continue
        deltas.append((p_row[j0] - e_j) / e_j)

    if len(deltas) == 0:
        return float("nan")
    return float(np.mean(deltas))


def task1_full_metrics(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    e_marginal: np.ndarray,
) -> Dict[str, float]:
    """Compute every Task 1 metric for a single fold."""
    out: Dict[str, float] = {}

    out["weighted_auc"] = weighted_auc(y_true, y_proba)
    out["mri_ro"] = mri_ro(y_true, y_proba, e_marginal)

    y_pred = y_proba.argmax(axis=1) + 1
    out["accuracy"] = float(accuracy_score(y_true, y_pred))
    out["f1_macro"] = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    for c in [1, 2, 3, 4]:
        y_bin = (y_true == c).astype(int)
        y_pred_bin = (y_pred == c).astype(int)
        out[f"f1_class_{c}"] = float(f1_score(y_bin, y_pred_bin, zero_division=0))

    try:
        out["log_loss"] = float(log_loss(y_true, y_proba, labels=[1, 2, 3, 4]))
    except ValueError:
        out["log_loss"] = float("nan")

    return out


# =====================================================================
#                          Task 2: ABM-level
# =====================================================================


# Column names in data_final.csv-style trajectories
COL_REPLY_TARGET = "counterparties_reply"
COL_REQUEST_TARGET = "counterparties_request"
COL_WORD = "words_formed"

DIM_NAMES = ("RplR", "RplS", "RqsR", "RqsS", "Wrds", "IET")


def compute_summary_vectors(df: pd.DataFrame) -> Tuple[np.ndarray, pd.DataFrame]:
    """
    Compute the 6-dimensional emergent summary vector for every player in
    one trajectory dataset (a single observation per (session, player)).

    Required columns: session, player, t, XE, counterparties_reply,
    counterparties_request, words_formed.

    Reciprocal counts (RplR, RqsR) are derived from counterparty columns:
    a reply sent by A targeting B (counterparties_reply == B) when XE==2
    is a reply received by B in the same session.

    Returns
    -------
    vectors : np.ndarray, shape (n_players, 6)
        Columns: [RplR, RplS, RqsR, RqsS, Wrds, mean_IET].
        IET = 301 sentinel if fewer than 2 non-idle actions.
    index_df : pd.DataFrame
        Columns (session, player), one row per row of vectors.

    Note: this function assumes its input is a single observation per
    (session, player). To summarize multiple replicates of the same
    session, call this function once per replicate and stack the
    resulting arrays. See task2_full_metrics for the canonical pattern.
    """
    required_cols = {
        "session", "player", "t", "XE",
        COL_REPLY_TARGET, COL_REQUEST_TARGET, COL_WORD,
    }
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(
            f"compute_summary_vectors missing columns: {missing}. "
            f"Got: {sorted(df.columns)}"
        )

    # Replies sent: rows where XE=2 and counterparties_reply is non-empty
    replies_sent = df[
        (df["XE"] == 2) & df[COL_REPLY_TARGET].notna() & (df[COL_REPLY_TARGET] != "")
    ]
    requests_sent = df[
        (df["XE"] == 3) & df[COL_REQUEST_TARGET].notna() & (df[COL_REQUEST_TARGET] != "")
    ]

    # Aggregate received counts at the session level via counterparty mapping
    rpl_recv = (
        replies_sent.groupby(["session", COL_REPLY_TARGET])
        .size()
        .reset_index(name="RplR")
        .rename(columns={COL_REPLY_TARGET: "player"})
    )
    rqs_recv = (
        requests_sent.groupby(["session", COL_REQUEST_TARGET])
        .size()
        .reset_index(name="RqsR")
        .rename(columns={COL_REQUEST_TARGET: "player"})
    )

    pairs = (
        df[["session", "player"]]
        .drop_duplicates()
        .sort_values(["session", "player"])
        .reset_index(drop=True)
    )

    # Build per-(session, player) lookup tables for fast access
    rpl_recv_lookup = rpl_recv.set_index(["session", "player"])["RplR"].to_dict()
    rqs_recv_lookup = rqs_recv.set_index(["session", "player"])["RqsR"].to_dict()

    vectors = np.full((len(pairs), 6), np.nan)
    df_grouped = df.groupby(["session", "player"])

    for idx, row in pairs.iterrows():
        s, p = row["session"], row["player"]
        try:
            sub = df_grouped.get_group((s, p)).sort_values("t")
        except KeyError:
            continue

        actions = sub["XE"].values
        rpl_sent = int((actions == 2).sum())
        rqs_sent = int((actions == 3).sum())
        wrds = int((actions == 4).sum())
        rplR = int(rpl_recv_lookup.get((s, p), 0))
        rqsR = int(rqs_recv_lookup.get((s, p), 0))

        non_idle_t = sub.loc[actions != 1, "t"].values
        if len(non_idle_t) >= 2:
            iet = float(np.mean(np.diff(non_idle_t)))
        else:
            iet = 301.0

        vectors[idx] = [rplR, rpl_sent, rqsR, rqs_sent, wrds, iet]

    return vectors, pairs


# ---- KL-6 helpers ----

def _count_bin_edges_from_max(max_val: int) -> np.ndarray:
    """
    Bin edges for an integer-valued count variable, derived from the
    maximum observed value on the bin-source data. Each integer
    0, 1, ..., max_val gets its own bin via half-integer cutpoints.
    A final overflow bin [max_val + 0.5, +inf) catches held-out or
    simulated values beyond the bin-source range.
    """
    max_val = max(0, int(max_val))
    edges = list(np.arange(-0.5, max_val + 1.0, 1.0))  # -0.5, 0.5, ..., max+0.5
    edges.append(np.inf)
    return np.array(edges, dtype=float)


def build_kl_bins(bin_source_vectors: Optional[np.ndarray]) -> Dict[str, np.ndarray]:
    """
    Return a dict mapping each of the six dimension names to a fixed
    array of bin edges. Bins are derived once from `bin_source_vectors`
    (typically discovery-split summary vectors) and then applied
    unchanged to both real held-out and simulated distributions.

    If `bin_source_vectors` is None, falls back to safe defaults: count
    bins of width 1 from 0 to 50, plus overflow.
    """
    bins: Dict[str, np.ndarray] = {}
    for k, name in enumerate(DIM_NAMES):
        if name == "IET":
            bins[name] = IET_BIN_EDGES
            continue
        if bin_source_vectors is None or len(bin_source_vectors) == 0:
            max_val = 50  # safe default for count variables
        else:
            col = bin_source_vectors[:, k]
            col = col[~np.isnan(col)]
            max_val = int(np.max(col)) if len(col) > 0 else 0
        bins[name] = _count_bin_edges_from_max(max_val)
    return bins


def component_kl(
    real_col: np.ndarray,
    sim_col: np.ndarray,
    bins: np.ndarray,
    eps: float = KL_EPS,
) -> float:
    """
    KL(P_real || Q_sim) over the given fixed bin edges, with additive
    smoothing eps applied to both empirical histograms. Returns NaN if
    either input is empty after dropping NaNs.
    """
    real_col = real_col[~np.isnan(real_col)]
    sim_col = sim_col[~np.isnan(sim_col)]
    if len(real_col) == 0 or len(sim_col) == 0:
        return float("nan")

    real_counts, _ = np.histogram(real_col, bins=bins)
    sim_counts, _ = np.histogram(sim_col, bins=bins)
    n_bins = len(bins) - 1
    if n_bins <= 0:
        return float("nan")

    p = (real_counts + eps) / (real_counts.sum() + eps * n_bins)
    q = (sim_counts + eps) / (sim_counts.sum() + eps * n_bins)
    # eps > 0 guarantees q > 0 everywhere, so log(p/q) is finite.
    return float(np.sum(p * np.log(p / q)))


# ---- Auxiliary: joint Wasserstein-2 ----

def joint_wasserstein_2(
    real_vectors: np.ndarray,
    sim_vectors: np.ndarray,
    standardize_with: Optional[np.ndarray] = None,
) -> float:
    """
    Wasserstein-2 distance between two empirical distributions of summary
    vectors, with per-dimension standardization. Retained as a post-hoc
    auxiliary metric: captures joint structure that the marginal kl6
    misses by construction.
    """
    if standardize_with is None:
        standardize_with = real_vectors

    mu = np.nanmean(standardize_with, axis=0)
    sigma = np.nanstd(standardize_with, axis=0)
    sigma = np.where(sigma > 0, sigma, 1.0)

    real_z = (real_vectors - mu) / sigma
    sim_z = (sim_vectors - mu) / sigma

    real_z = real_z[~np.isnan(real_z).any(axis=1)]
    sim_z = sim_z[~np.isnan(sim_z).any(axis=1)]

    if len(real_z) == 0 or len(sim_z) == 0:
        return float("nan")

    M = ot.dist(real_z, sim_z, metric="sqeuclidean")
    a = np.ones(len(real_z)) / len(real_z)
    b = np.ones(len(sim_z)) / len(sim_z)

    cost_sq = ot.emd2(a, b, M)
    return float(np.sqrt(cost_sq))


# ---- D_LD: pooled-Levenshtein Wasserstein-1 ----

def extract_word_seqs(df: pd.DataFrame) -> List[List[str]]:
    """Per-player time-ordered sequences of formed words, length >= 2.

    Operates on ONE trajectory dataset (a single observation per
    (session, player)). For pooling across replicates, call this once
    per replicate and concatenate the resulting lists. See
    task2_full_metrics for the canonical pattern.
    """
    seqs: List[List[str]] = []
    if COL_WORD not in df.columns:
        return seqs
    forms = df[df["XE"] == 4]
    for (_, _), grp in forms.groupby(["session", "player"]):
        seq = grp.sort_values("t")[COL_WORD].dropna().tolist()
        seq = [w for w in seq if w != ""]
        if len(seq) >= 2:
            seqs.append(seq)
    return seqs


def ld_distribution_w1(
    real_word_seqs: List[List[str]],
    sim_word_seqs: List[List[str]],
) -> float:
    """Wasserstein-1 distance between pooled consecutive-pair Levenshtein
    distance distributions."""
    def pool_lds(seqs):
        lds = []
        for seq in seqs:
            for i in range(len(seq) - 1):
                lds.append(Levenshtein.distance(seq[i], seq[i + 1]))
        return np.array(lds, dtype=float)

    real_lds = pool_lds(real_word_seqs)
    sim_lds = pool_lds(sim_word_seqs)

    if len(real_lds) == 0 or len(sim_lds) == 0:
        return float("nan")

    return float(ot.wasserstein_1d(real_lds, sim_lds, p=1))


# ---- Top-level Task 2 metric ----

def task2_full_metrics(
    real_df: pd.DataFrame,
    sim_dfs: List[pd.DataFrame],
    discovery_df: Optional[pd.DataFrame] = None,
) -> Dict[str, float]:
    """
    Compute every Task 2 metric for a single fold.

    Returns dict with keys:
        kl6, kl_RplR, kl_RplS, kl_RqsR, kl_RqsS, kl_Wrds, kl_IET,
        dld, w2_joint

    sim_dfs is a list of per-replicate trajectory frames. Each
    replicate is treated as an independent draw from the model: per-
    replicate summary vectors are computed first and then stacked, so
    sim_vectors has shape (N_replicates * N_players_per_replicate, 6).
    Likewise for the word sequences feeding dld. Pooling across
    replicates before per-player summarization would collapse all
    replicates of "player A in session S" into one (session, player)
    group and sum their action counts, inflating sim values by a
    factor of R and driving every sim observation into the histogram
    overflow bin regardless of model. This function deliberately
    avoids that.
    """
    out: Dict[str, float] = {}

    real_vectors, _ = compute_summary_vectors(real_df)

    if not sim_dfs:
        for name in DIM_NAMES:
            out[f"kl_{name}"] = float("nan")
        out["kl6"] = float("nan")
        out["dld"] = float("nan")
        out["w2_joint"] = float("nan")
        return out

    # Per-replicate summary vectors, stacked.
    sim_vectors_list: List[np.ndarray] = []
    for sim_df in sim_dfs:
        v, _ = compute_summary_vectors(sim_df)
        if v.size > 0:
            sim_vectors_list.append(v)
    if sim_vectors_list:
        sim_vectors = np.vstack(sim_vectors_list)
    else:
        sim_vectors = np.zeros((0, 6))

    if discovery_df is not None:
        disc_vectors, _ = compute_summary_vectors(discovery_df)
    else:
        disc_vectors = None

    # ---- KL_6 (primary) and per-component KLs ----
    bin_source = disc_vectors if disc_vectors is not None else real_vectors
    bins_by_dim = build_kl_bins(bin_source)

    kl_components = []
    for k, name in enumerate(DIM_NAMES):
        kl = component_kl(
            real_vectors[:, k],
            sim_vectors[:, k] if sim_vectors.size > 0 else np.array([]),
            bins_by_dim[name],
            eps=KL_EPS,
        )
        out[f"kl_{name}"] = kl
        if not np.isnan(kl):
            kl_components.append(kl)

    out["kl6"] = (
        float(np.mean(kl_components)) if len(kl_components) == len(DIM_NAMES)
        else float("nan")
    )

    # ---- D_LD (primary) ----
    # Per-replicate word sequences, concatenated. Each (session, player)
    # in each replicate becomes its own length->=2 chain. Pooling sim_dfs
    # before extract_word_seqs would join the same (session, player)'s
    # words across all replicates into a single chain, mixing across
    # replicates the consecutive-pair Levenshtein distances that dld is
    # supposed to measure within a single trajectory.
    real_word_seqs = extract_word_seqs(real_df)
    sim_word_seqs: List[List[str]] = []
    for sim_df in sim_dfs:
        sim_word_seqs.extend(extract_word_seqs(sim_df))
    out["dld"] = ld_distribution_w1(real_word_seqs, sim_word_seqs)

    # ---- w2_joint (auxiliary) ----
    out["w2_joint"] = joint_wasserstein_2(real_vectors, sim_vectors, disc_vectors)

    return out


# =====================================================================
#                          Self-test
# =====================================================================


def _smoke_test_task1():
    rng = np.random.default_rng(0)
    N = 1000
    y_true = rng.choice([1, 2, 3, 4], size=N, p=[0.93, 0.012, 0.015, 0.043])
    y_proba = rng.dirichlet(alpha=[93, 1.2, 1.5, 4.3], size=N)

    disc_actions = rng.choice([1, 2, 3, 4], size=50000, p=[0.93, 0.012, 0.015, 0.043])
    e_marginal = marginal_class_probabilities(disc_actions)
    print(f"Discovery-split marginals: {e_marginal}")

    metrics = task1_full_metrics(y_true, y_proba, e_marginal)
    print("\nTask 1 smoke test:")
    for k, v in metrics.items():
        print(f"  {k}: {'NaN' if np.isnan(v) else f'{v:.4f}'}")

    perfect_marginal = np.tile(e_marginal, (N, 1))
    mri_baseline = mri_ro(y_true, perfect_marginal, e_marginal)
    print(f"\nMRI-RO of marginal prediction (should be ~0): {mri_baseline:.6f}")


def _smoke_test_task2():
    """
    Synthetic Task 2 sanity check: build a trivial 'real' dataset and a
    'sim' dataset drawn from the same distribution; kl6 / dld should be
    small. Then perturb sim and check that the metrics grow.
    """
    rng = np.random.default_rng(0)

    def synth(seed, session, n_players=10, T=300, p_idle=0.93):
        r = np.random.default_rng(seed)
        rows = []
        for p in range(1, n_players + 1):
            for t in range(T):
                u = r.random()
                if u < p_idle:
                    xe = 1
                    rpl_to, rqs_to, w = "", "", ""
                elif u < p_idle + 0.012:
                    xe = 2
                    nbr = (p % n_players) + 1
                    rpl_to, rqs_to, w = nbr, "", ""
                elif u < p_idle + 0.012 + 0.015:
                    xe = 3
                    nbr = (p % n_players) + 1
                    rpl_to, rqs_to, w = "", nbr, ""
                else:
                    xe = 4
                    rpl_to, rqs_to, w = "", "", r.choice(["cat", "bat", "rat", "hat"])
                rows.append({
                    "session": session, "player": p, "t": t, "XE": xe,
                    COL_REPLY_TARGET: rpl_to,
                    COL_REQUEST_TARGET: rqs_to,
                    COL_WORD: w,
                })
        return pd.DataFrame(rows)

    real_df = synth(seed=1, session=101)
    sim_close = [synth(seed=k, session=101) for k in range(2, 12)]
    sim_far = [synth(seed=k, session=101, p_idle=0.5) for k in range(12, 22)]
    disc_df = synth(seed=99, session=202)

    out_close = task2_full_metrics(real_df, sim_close, disc_df)
    out_far = task2_full_metrics(real_df, sim_far, disc_df)

    print("\nTask 2 smoke test (close vs far sims):")
    for k in ("kl6", "dld", "w2_joint"):
        c, f = out_close[k], out_far[k]
        print(f"  {k:8s}  close={c:.4f}  far={f:.4f}  "
              f"{'OK' if (np.isnan(c) or np.isnan(f) or f > c) else 'WARN: far <= close'}")

    # Also test that two different 'close' draws give different kl6 values
    # (regression check: an earlier revision produced identical kl6 for every sim batch).
    sim_close_b = [synth(seed=k, session=101) for k in range(22, 32)]
    out_close_b = task2_full_metrics(real_df, sim_close_b, disc_df)
    print(f"\nIndependence check (different close sims should give different kl6):")
    print(f"  out_close.kl6 = {out_close['kl6']:.6f}")
    print(f"  out_close_b.kl6 = {out_close_b['kl6']:.6f}")
    print(f"  {'OK (differ)' if abs(out_close['kl6'] - out_close_b['kl6']) > 1e-9 else 'WARN: identical'}")


if __name__ == "__main__":
    _smoke_test_task1()
    _smoke_test_task2()
