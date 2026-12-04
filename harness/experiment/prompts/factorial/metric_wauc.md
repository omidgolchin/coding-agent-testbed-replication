# Optimization target: weighted AUC

Your model is judged by the **prevalence-weighted one-vs-rest AUC** on held-out data.

For each class $j \in \{1, 2, 3, 4\}$, the one-vs-rest AUC is the empirical Mann–Whitney rank statistic: the probability that a randomly chosen row with true class $j$ receives a higher $\hat p_{j}$ than a randomly chosen row whose true class is not $j$.

The weighted AUC averages the four per-class AUCs, weighting each by that class's frequency in the held-out fold:

$$\mathrm{wAUC} = \sum_{j=1}^{4} \frac{n_j}{n} \cdot \mathrm{AUC}_j.$$

Higher is better. A random ranker scores 0.5; a perfect ranker scores 1.0.

## What this means for your modeling choices

- wAUC depends only on the *ranking* of predicted probabilities within each class, not on their absolute magnitudes. Calibration is not directly rewarded; discriminative power is.
- Because the weight comes from class prevalence, the idle class (~93%) dominates the weighted average. Doing well on idle vs. non-idle ranking matters a great deal numerically. But the rare-class AUCs ($j \in \{2, 3, 4\}$) are also estimated and contribute their (small) share, so completely ignoring rare-class ranking can still cost you.
- AUC handles imbalance gracefully on its own — you do not need to oversample, reweight, or threshold-tune for AUC's sake. You may still find such techniques useful for other reasons (e.g., they sometimes improve the underlying model's ranking), but they are means, not ends.
