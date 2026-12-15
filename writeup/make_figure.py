"""Figure 1 for results.pdf: required replicates R* against target interval width W.
R* = ceil((2 * 1.96 * sigma / W)^2 / 12), the frozen formula (12 = sum of squared
linear effort codes over the 18 runs of one stratum)."""
import math, numpy as np, matplotlib, matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

S2 = 0.001341  # pooled within-configuration variance, 24 df (ANALYSIS.txt)
sig = math.sqrt(S2)
lo = math.sqrt(24 * S2 / stats.chi2.ppf(.975, 24))
hi = math.sqrt(24 * S2 / stats.chi2.ppf(.025, 24))
rs = lambda s, W: math.ceil((2 * 1.96 * s / W) ** 2 / 12)

W = np.geomspace(0.01, 0.5, 600)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
fig, ax = plt.subplots(figsize=(6.4, 3.3), dpi=200)
ax.fill_between(W, [rs(lo, w) for w in W], [rs(hi, w) for w in W], step="mid",
                color="#9db7d5", alpha=.45, lw=0, label="95% CI for sigma")
ax.step(W, [rs(sig, w) for w in W], where="mid", color="#1f4e79", lw=1.6,
        label="sigma = 0.0366 (pooled)")
ax.axvline(0.032, color="#555", ls="--", lw=.8)
ax.text(0.032 * 0.95, 34, "W = 0.032\nJuly single-run\nslope interval,\nClaude stratum", fontsize=7.5, va="top", ha="right", color="#333")
ax.axvline(0.50, color="#555", ls="--", lw=.8)
ax.text(0.50 * 0.94, 34, "W = 0.50\npreregistered", fontsize=7.5, va="top", ha="right", color="#333")
ax.axvline(0.0414, color="#b5651d", ls=":", lw=1)
ax.text(0.0414 * 1.06, 34, "one run stops being\nenough below W = 0.041", fontsize=7.5, color="#b5651d", va="top")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlim(0.01, 0.5); ax.set_ylim(0.8, 40)
ax.set_xticks([0.01, 0.02, 0.05, 0.1, 0.2, 0.5]); ax.set_xticklabels(["0.01", "0.02", "0.05", "0.10", "0.20", "0.50"])
ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter()); ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
ax.set_yticks([1, 2, 4, 10, 20, 40]); ax.set_yticklabels(["1", "2", "4", "10", "20", "40"])
ax.set_xlabel("Target full width W of the 95% interval for the linear effort slope (raw wAUC)")
ax.set_ylabel("Replicates per configuration, R*")
ax.spines[["top", "right"]].set_visible(False)
ax.legend(loc="center right", bbox_to_anchor=(0.99, 0.5), frameon=False, fontsize=7.5)
fig.tight_layout()
import os; fig.savefig(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fig_rstar.png"))
print(rs(sig, .032), rs(lo, .032), rs(hi, .032), rs(sig, .5))
