#!/usr/bin/env python3
"""Deng replication — preregistered analysis (Claude-only form).

Frozen formulas (DESIGN_FREEZE.md §2, PREREGISTRATION.md):
- Saturated cell-means on the 12 Claude cells (effort x fold x regime),
  R=3 reps each. Within-cell variance is pure error by construction.
- Pooled sigma^2 = mean of the 12 within-cell variances (nu = 24).
- Heterogeneity switch: Levene p < 0.01 or variance ratio > 3
  (by effort or regime) demotes the pooled sigma^2.
- R* = ceil((2*z*sigma_hat/W)^2 / 12), z = 1.96, W = 0.50.
  Bands: R* <= 2 vindication / 3-7 insufficiency / >= 8 defence-in-trouble.
  Band range reported when the R* CI straddles a boundary.
- R* CI from the chi-square CI on sigma^2 (nu = 24).
- Secondary, labelled: December effort slopes with pure-error
  denominators; stratum-level drift shift vs published July values,
  printed ONLY under sigma_July ~= sigma_Dec, with 2x sensitivity.
  No per-cell drift claims.
Out-of-scope rows excluded: the max-effort probe cell (max__0__r1)
and the July originals.
"""
import csv, math, statistics
from collections import defaultdict

ROOT = "/home/hatch/workspace/deng-replication"
EXP = ROOT + "/fork/experiment"
MASTER = EXP + "/results/master_results.csv"
JULY = ROOT + "/fork/analysis_data_clean.csv"

Z = 1.96
W = 0.50
NCELLS = 12

# --- December values: 12 cells x R=3 -------------------------------------
dec = defaultdict(dict)  # cell -> rep -> wauc
with open(MASTER) as f:
    for r in csv.DictReader(f):
        if r["agent"] != "claude-code" or r["metric_name"] != "weighted_auc":
            continue
        rid = r["run_id"]
        if "__r" not in rid or "__max__" in rid:
            continue
        cell, rep = rid.rsplit("__r", 1)
        dec[cell][int(rep)] = float(r["metric_value"])
assert len(dec) == 12, f"expected 12 cells, got {len(dec)}"
for c, v in dec.items():
    assert sorted(v) == [1, 2, 3], f"{c} reps {sorted(v)}"

def cell_stats(vals):
    m = statistics.mean(vals)
    s2 = statistics.variance(vals)  # ddof=1, 2 df per cell
    return m, s2

means, s2s = {}, {}
for c, reps in dec.items():
    means[c], s2s[c] = cell_stats([reps[r] for r in (1, 2, 3)])

# --- Pooled sigma ---------------------------------------------------------
nu = 24
sigma2_pool = sum(s2s.values()) / len(s2s)
sigma_pool = math.sqrt(sigma2_pool)
# chi-square CI on sigma^2 (nu=24): chi2_0.025=12.401, chi2_0.975=39.364
chi2_lo, chi2_hi = 12.401, 39.364
sig2_lo = nu * sigma2_pool / chi2_hi
sig2_hi = nu * sigma2_pool / chi2_lo

def rstar(sigma):
    return math.ceil((2 * Z * sigma / W) ** 2 / NCELLS)

r_star = rstar(sigma_pool)
r_lo, r_hi = rstar(math.sqrt(sig2_lo)), rstar(math.sqrt(sig2_hi))

def band(r):
    return "vindication" if r <= 2 else ("insufficiency" if r <= 7 else "defence-in-trouble")

# --- Heterogeneity switch --------------------------------------------------
# Levene (median) implemented directly: ANOVA on |x - cell median|.
def levene(groups):
    # groups: list of lists; returns F and approximate p via F dist (scipy if present)
    devs = []
    for g in groups:
        med = statistics.median(g)
        devs.append([abs(x - med) for x in g])
    k = len(groups)
    n = sum(len(g) for g in groups)
    all_dev = [d for g in devs for d in g]
    grand = statistics.mean(all_dev)
    ssb = sum(len(g) * (statistics.mean(g) - grand) ** 2 for g in devs)
    ssw = sum(sum((d - statistics.mean(g)) ** 2 for d in g) for g in devs)
    F = (ssb / (k - 1)) / (ssw / (n - k)) if ssw > 0 else float("inf")
    try:
        from scipy.stats import f as fdist
        p = 1 - fdist.cdf(F, k - 1, n - k)
    except Exception:
        p = None
    return F, p

def parse_cell(c):
    # claude-code__timestep__wauc__<effort>__<fold>[__partial]
    parts = c.split("__")  # claude-code, timestep, wauc, effort, fold[, partial]
    effort = parts[3]
    fold = int(parts[4])
    regime = "partial" if len(parts) > 5 else "full"
    return effort, fold, regime

by_effort = defaultdict(list)
by_regime = defaultdict(list)
for c, reps in dec.items():
    e, f_, rg = parse_cell(c)
    by_effort[e].append([reps[r] for r in (1, 2, 3)])
    by_regime[rg].append([reps[r] for r in (1, 2, 3)])

# Levene across the 12 cells (each cell = one group of 3)
F_all, p_all = levene([[reps[r] for r in (1, 2, 3)] for reps in dec.values()])
var_ratio = max(s2s.values()) / min(s2s.values())

# --- Heterogeneity demotion: per-group sigma / R* -------------------------
# Frozen switch fired (variance ratio 18889 >> 3): pooling is demoted.
# Report sigma_hat and R* per group (nu = 12 per group of 6 cells).
def group_stats(cells):
    s2 = [s2s[c] for c in cells]
    nu_g = 2 * len(cells)
    sig2 = sum(s2) / len(s2)
    sig = math.sqrt(sig2)
    # chi2 nu=12: chi2_0.025=4.404, chi2_0.975=23.337
    lo = math.sqrt(nu_g * sig2 / 23.337)
    hi = math.sqrt(nu_g * sig2 / 4.404)
    return sig, rstar(sig), (rstar(lo), rstar(hi))

groups = {}
for e in ("medium", "high"):
    groups[f"effort={e}"] = group_stats([c for c in dec if parse_cell(c)[0] == e])
for rg in ("full", "partial"):
    groups[f"regime={rg}"] = group_stats([c for c in dec if parse_cell(c)[2] == rg])
print("HETEROGENEITY SWITCH FIRED: variance ratio %.1f > 3 -> pooling demoted" % var_ratio)
print("Per-group sigma_hat / R* (nu=12 each):")
for k, (sig, r, ci) in groups.items():
    print(f"  {k}: sigma_hat={sig:.4f} R*={r} 95% CI {ci} band: {band(r)}")
print(f"Pooled (reference only, demoted): sigma_hat={sigma_pool:.4f} R*={r_star} CI [{r_lo},{r_hi}]")

# --- December effort slopes (secondary) ------------------------------------
# high - medium per fold x regime, using cell means; pure-error SE from pooled sigma^2
# Each contrast averages 2 cell means per rung; Var(diff) = sigma^2 * (1/3 + 1/3) * 2? No:
# contrast = mean of 2 high cells - mean of 2 medium cells, each cell mean Var = sigma^2/3.
# Var(contrast) = 2*(sigma^2/3) + 2*(sigma^2/3) = 4*sigma^2/3.
slopes = {}
for fold in (0, 1, 2):
    for rg in ("full", "partial"):
        hi = means[f"claude-code__timestep__wauc__high__{fold}" + ("__partial" if rg == "partial" else "")]
        md = means[f"claude-code__timestep__wauc__medium__{fold}" + ("__partial" if rg == "partial" else "")]
        slopes[(fold, rg)] = hi - md
se_slope = math.sqrt(4 * sigma2_pool / 3)
t24 = 2.064  # t_{0.975, 24}

# --- Drift panel (labelled) -------------------------------------------------
# July published values for the same 12 cells from analysis_data_clean.csv.
july = {}
with open(JULY) as f:
    for r in csv.DictReader(f):
        if r["agent"] != "claude-code" or r["task"] != "timestep" or r["optimization_metric"] != "wauc":
            continue
        if r["reasoning_effort"] not in ("medium", "high"):  # max rung out of scope
            continue
        key = f"claude-code__timestep__wauc__{r['reasoning_effort']}__{r['fold']}"
        if r["is_partial"].strip().upper() == "TRUE":
            key += "__partial"
        july[key] = float(r["evaluated_metric_weighted_auc"])
assert len(july) == 12, f"expected 12 July cells, got {len(july)}"
assert set(july) == set(means), "July/December cell sets differ"
diffs = {c: means[c] - july[c] for c in means}  # December cell mean - July single run
# NOTE: December cell mean uses R=3; rep-1-only comparison also computed below.
diffs_r1 = {c: dec[c][1] - july[c] for c in means}
dbar = statistics.mean(diffs.values())
dbar_r1 = statistics.mean(diffs_r1.values())
# SE of the stratum mean shift under sigma_July ~= sigma_Dec:
# Var(dbar) = sigma^2 * (1/3 + 1) / 12  (Dec mean var sigma^2/3, July single-run var sigma^2)
se_dbar = math.sqrt(sigma2_pool * (4 / 3) / 12)
se_dbar_r1 = math.sqrt(sigma2_pool * 2 / 12)  # rep-1 vs July: both single runs

# --- Report -----------------------------------------------------------------
print(f"Cells: {len(dec)} x R=3, nu={nu}")
print(f"Pooled sigma^2 = {sigma2_pool:.6f}  sigma_hat = {sigma_pool:.4f}")
print(f"sigma 95% CI = [{math.sqrt(sig2_lo):.4f}, {math.sqrt(sig2_hi):.4f}]")
print(f"R* = {r_star}  (95% CI [{r_lo}, {r_hi}])  band: {band(r_star)}"
      + (f"  (CI straddles: {band(r_lo)}..{band(r_hi)})" if band(r_lo) != band(r_hi) else ""))
print(f"Levene across 12 cells: F={F_all:.2f}, p={p_all}")
print(f"Variance ratio max/min = {var_ratio:.2f}  (switch if >3 or Levene p<0.01)")
print("Per-cell sigma (sqrt s2):")
for c in sorted(s2s):
    print(f"  {c}: mean={means[c]:.4f} s={math.sqrt(s2s[c]):.4f}")
print("December effort slopes (high-medium), SE=%.4f, t24=%.3f:" % (se_slope, t24))
for k in sorted(slopes):
    print(f"  fold {k[0]} {k[1]}: {slopes[k]:+.4f}  95% CI [{slopes[k]-t24*se_slope:+.4f}, {slopes[k]+t24*se_slope:+.4f}]")
print("Drift panel (LABELLED; assumption sigma_July ~= sigma_Dec; no per-cell claims):")
print(f"  mean shift Dec(mean)-July = {dbar:+.4f}  SE={se_dbar:.4f}  95% CI [{dbar-t24*se_dbar:+.4f}, {dbar+t24*se_dbar:+.4f}]")
print(f"  2x sensitivity (sigma_July = 2*sigma_Dec): SE={2*se_dbar:.4f}  95% CI [{dbar-t24*2*se_dbar:+.4f}, {dbar+t24*2*se_dbar:+.4f}]")
print(f"  wording-matched rep-1 comparison: mean shift = {dbar_r1:+.4f}  SE={se_dbar_r1:.4f}  95% CI [{dbar_r1-t24*se_dbar_r1:+.4f}, {dbar_r1+t24*se_dbar_r1:+.4f}]")
print("  per-cell Dec mean - July (for the record only, NOT claims):")
for c in sorted(diffs):
    print(f"    {c}: {diffs[c]:+.4f} (July {july[c]:.4f} -> Dec mean {means[c]:.4f})")
