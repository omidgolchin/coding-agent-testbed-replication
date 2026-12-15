"""Draw writeup/fig_runs.png: each configuration's three December runs next to its
single published (July) run, from the run-level files in this repository.

No numbers are recomputed beyond reading the scores. Run from the repository root:
    python3 writeup/make_runs_figure.py
"""
import csv, os
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MASTER = os.path.join(ROOT, "harness/experiment/results/master_results.csv")
JULY = os.path.join(ROOT, "harness/analysis_data_clean.csv")

CELLS = [(e, f, p) for e in ("medium", "high") for f in (0, 1, 2) for p in ("full", "partial")]
key = lambda e, f, p: f"claude-code__timestep__wauc__{e}__{f}" + ("__partial" if p == "partial" else "")

dec = defaultdict(dict)
for r in csv.DictReader(open(MASTER)):
    rid = r["run_id"]
    if r["agent"] != "claude-code" or r["metric_name"] != "weighted_auc" or "__r" not in rid or "__max__" in rid:
        continue
    c, rep = rid.rsplit("__r", 1)
    dec[c][int(rep)] = float(r["metric_value"])

july = {}
for r in csv.DictReader(open(JULY)):
    if r["agent"] == "claude-code" and r["task"] == "timestep" and r["optimization_metric"] == "wauc" \
            and r["reasoning_effort"] in ("medium", "high"):
        p = "partial" if r["is_partial"].strip().upper() == "TRUE" else "full"
        july[(r["reasoning_effort"], int(r["fold"]), p)] = float(r["evaluated_metric_weighted_auc"])

BLUE, ORANGE, INK, MUTED = "#2a78d6", "#c9542f", "#2b2a27", "#52514e"
plt.rcParams.update({"font.size": 9.5, "font.family": "DejaVu Sans",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False})
fig, ax = plt.subplots(figsize=(9.2, 4.6))
for i, c in enumerate(CELLS):
    runs = [dec[key(*c)][k] for k in (1, 2, 3)]
    ax.plot([min(runs), max(runs)], [i, i], color="#b9c9de", lw=3, solid_capstyle="round", zorder=1)
    ax.scatter(runs, [i] * 3, s=34, color=BLUE, zorder=3, label="December run (3 per configuration)" if i == 0 else None)
    ax.scatter([july[c]], [i], s=46, marker="D", facecolor="white", edgecolor=ORANGE, lw=1.6, zorder=4,
               label="Published run (1 per configuration)" if i == 0 else None)
labels = [f"{e} effort · fold {f} · {p}" for e, f, p in CELLS]
ax.set_yticks(range(len(CELLS)), labels)
ax.invert_yaxis()
ax.tick_params(axis="y", length=0, colors=INK)
ax.set_xlabel("Weighted AUC of the model the agent built (higher is better)", color=MUTED)
ax.grid(axis="x", color="#ecebe6", lw=0.8)
ax.set_axisbelow(True)
ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=8.5)
fig.suptitle("The same configuration, run again, can land far from its one published score",
             x=0.01, ha="left", fontsize=10.5, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93))
out = os.path.join(HERE, "fig_runs.png")
fig.savefig(out, dpi=180, facecolor="white")
print("wrote", os.path.relpath(out, ROOT))
