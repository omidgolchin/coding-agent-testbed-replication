#!/usr/bin/env python3
"""Corrections to analysis.py, added 2026-12-04 (see CORRECTIONS.md).

analysis.py and ANALYSIS.txt are kept unchanged as the preregistered run.
This script recomputes, from the files in this repository, every value that
CORRECTIONS.md changes or adds. Run from the repository root:

    python3 analysis_corrections.py

Needs numpy and scipy.
"""
import csv, math, os
from collections import defaultdict
import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER = os.path.join(HERE, "harness/experiment/results/master_results.csv")
JULY = os.path.join(HERE, "harness/analysis_data_clean.csv")
LEDGER = os.path.join(HERE, "COST_LEDGER.csv")
T24 = stats.t.ppf(0.975, 24)

def key(e, f, p):
    return f"claude-code__timestep__wauc__{e}__{f}" + ("__partial" if p == "partial" else "")

CELLS = [(e, f, p) for e in ("medium", "high") for f in (0, 1, 2) for p in ("full", "partial")]

# December replicates, design cells only (max-effort probe excluded)
dec = defaultdict(dict)
for r in csv.DictReader(open(MASTER)):
    rid = r["run_id"]
    if r["agent"] != "claude-code" or r["metric_name"] != "weighted_auc" or "__r" not in rid or "__max__" in rid:
        continue
    c, rep = rid.rsplit("__r", 1)
    dec[c][int(rep)] = float(r["metric_value"])
vals = {c: np.array([dec[key(*c)][i] for i in (1, 2, 3)]) for c in CELLS}
mean = {c: v.mean() for c, v in vals.items()}
s2 = {c: v.var(ddof=1) for c, v in vals.items()}
sig2 = np.mean(list(s2.values())); sig = math.sqrt(sig2)

print("== 1. Heterogeneity switch")
grp = lambda pred: np.mean([s2[c] for c in CELLS if pred(c)])
r_eff = grp(lambda c: c[0] == "high") / grp(lambda c: c[0] == "medium")
r_reg = grp(lambda c: c[2] == "partial") / grp(lambda c: c[2] == "full")
print(f"variance ratio high/medium = {r_eff:.2f}, partial/full = {r_reg:.2f} (rule: > 3 fires)")
lev = stats.levene(*vals.values(), center="median")
print(f"Levene across 12 configurations: p = {lev.pvalue:.2f} (rule: < 0.01 fires)")
print("=> switch as written in PREREGISTRATION.md does not fire; pooled sigma is primary")
ratio = max(s2.values()) / min(s2.values())
rng = np.random.default_rng(20261204)
sim = rng.chisquare(2, size=(200_000, 12))
simr = sim.max(1) / sim.min(1)
print(f"max/min across 12 configurations = {ratio:,.0f}; under equal variances "
      f"P(ratio > 3) = {(simr > 3).mean():.4f}, P(ratio >= {ratio:,.0f}) = {(simr >= ratio).mean():.4f} (simulated, 2 df each)")

print("\n== 2. Effort differences (high - medium), one configuration of 3 runs per side")
se = math.sqrt(2 * sig2 / 3)
print(f"SE = sqrt(2 sigma^2 / 3) = {se:.4f} (analysis.py used sqrt(4 sigma^2 / 3) = {math.sqrt(4*sig2/3):.4f})")
for f in (0, 1, 2):
    for p in ("full", "partial"):
        d = mean[("high", f, p)] - mean[("medium", f, p)]
        pv = 2 * stats.t.sf(abs(d) / se, 24)
        w = stats.ttest_ind(vals[("high", f, p)], vals[("medium", f, p)], equal_var=False).pvalue
        print(f"fold {f} {p:7}: {d:+.3f}  95% CI [{d-T24*se:+.3f}, {d+T24*se:+.3f}]  p = {pv:.3f}  "
              f"Bonferroni x6 = {min(1, 6*pv):.2f}  Welch p = {w:.3f}")
d_all = np.mean([mean[("high", f, p)] - mean[("medium", f, p)] for f in (0, 1, 2) for p in ("full", "partial")])
se_all = math.sqrt(sig2 * 2 / 18)
print(f"average of the six: {d_all:+.3f}  95% CI [{d_all-T24*se_all:+.3f}, {d_all+T24*se_all:+.3f}]")

print("\n== 3. Drift, 2x sensitivity")
july = {}
for r in csv.DictReader(open(JULY)):
    if r["agent"] == "claude-code" and r["task"] == "timestep" and r["optimization_metric"] == "wauc" \
            and r["reasoning_effort"] in ("medium", "high"):
        p = "partial" if r["is_partial"].strip().upper() == "TRUE" else "full"
        july[(r["reasoning_effort"], int(r["fold"]), p)] = float(r["evaluated_metric_weighted_auc"])
db = np.mean([mean[c] - july[c] for c in CELLS])
se1 = math.sqrt(sig2 * (1/3 + 1) / 12)
se2 = math.sqrt(sig2 * (1/3 + 4) / 12)
print(f"mean shift {db:+.4f}; sigma_July = sigma_Dec: [{db-T24*se1:+.4f}, {db+T24*se1:+.4f}]")
print(f"sigma_July = 2 sigma_Dec: SE {se2:.4f}, [{db-T24*se2:+.4f}, {db+T24*se2:+.4f}] "
      f"(analysis.py doubled the whole SE: [{db-2*T24*se1:+.4f}, {db+2*T24*se1:+.4f}])")

print("\n== 4. R* threshold and the scale of W")
print(f"R* > 1 once sigma > {math.sqrt(12)*0.5/(2*1.96):.3f}; R* > 2 once sigma > {math.sqrt(24)*0.5/(2*1.96):.3f}")
rows = [r for r in csv.DictReader(open(JULY)) if r["task"] == "timestep" and r["optimization_metric"] == "wauc"]
def fit(rs, agent_term):
    order = ["low", "medium", "high", "xhigh", "max"]
    lv = {}
    for a in set(r["agent"] for r in rs):
        efs = sorted(set(r["reasoning_effort"] for r in rs if r["agent"] == a), key=order.index)
        lv[a] = {e: i - 1 for i, e in enumerate(efs)}
    X, y = [], []
    for r in rs:
        xl = lv[r["agent"]][r["reasoning_effort"]]; f = int(r["fold"])
        row = [1, xl, [1, -2, 1][xl + 1], 1 if r["is_partial"].strip().upper() == "TRUE" else 0, f == 1, f == 2]
        if agent_term: row.append(r["agent"] == "claude-code")
        X.append(row); y.append(float(r["evaluated_metric_weighted_auc"]))
    X = np.array(X, float); y = np.array(y)
    b = np.linalg.lstsq(X, y, rcond=None)[0]; df = len(y) - X.shape[1]
    e = y - X @ b; s2_ = e @ e / df; seb = math.sqrt(s2_ * np.linalg.inv(X.T @ X)[1, 1])
    return b[1], 2 * stats.t.sf(abs(b[1] / seb), df), 2 * stats.t.ppf(.975, df) * seb, math.sqrt(s2_), y
bL, pL, wL, _, _ = fit(rows, True)
print(f"paper's pooled t-wAUC model, raw wAUC: effort slope {bL:+.4f}, p = {pL:.3f}, CI full width {wL:.4f}")
bC, pC, wC, sC, yC = fit([r for r in rows if r["agent"] == "claude-code"], False)
print(f"same model, 18 Claude Code runs only: resid SD {sC:.4f}, slope CI full width {wC:.4f}; "
      f"SD of the 18 scores {np.std(yC, ddof=1):.4f}")
print(f"sigma_run in stratum SDs: {sig/np.std(yC, ddof=1):.2f}")
rs = lambda s, W: math.ceil((2 * 1.96 * s / W) ** 2 / 12)
W = round(wC, 3)
print(f"width a single run gives at sigma_run: {2*1.96*sig/math.sqrt(12):.4f}")
for name, cs in [("pooled", CELLS), ("medium", [c for c in CELLS if c[0] == "medium"]),
                 ("high", [c for c in CELLS if c[0] == "high"]), ("full", [c for c in CELLS if c[2] == "full"]),
                 ("partial", [c for c in CELLS if c[2] == "partial"])]:
    v = np.mean([s2[c] for c in cs]); nu = 2 * len(cs)
    lo = math.sqrt(nu * v / stats.chi2.ppf(.975, nu)); hi = math.sqrt(nu * v / stats.chi2.ppf(.025, nu))
    print(f"R* at W = {W}: {name:8} {rs(math.sqrt(v), W)}  95% CI {rs(lo, W)} to {rs(hi, W)}")

print("\n== 5. Cost per scored design run")
cost = {}
for line in csv.reader(l for l in open(LEDGER) if not l.startswith("#")):
    if len(line) < 9 or "weighted_auc=" not in ",".join(line[9:]):
        continue
    try: c = float(line[7])
    except ValueError: continue
    name, note = line[2], ",".join(line[9:])
    if "sentinel" in name.lower(): name = key("medium", 0, "full") + "__r1"
    if "probe HIGH" in name: name = key("high", 0, "full") + "__r1"
    if name.startswith("claude-code__") and "__max__" not in name and "__r" in name:
        cost[name] = c
v = np.array(list(cost.values()))
print(f"n = {len(v)}, total ${v.sum():.2f}, mean ${v.mean():.2f}, median ${np.median(v):.2f}, "
      f"range ${v.min():.2f} to ${v.max():.2f}")
