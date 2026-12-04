# Optimization target: Mean Relative Improvement on Rare Outcomes (MRI-RO)

Your model is judged by how much probability mass it assigns to the *true* next action, *on rare-event held-out rows only*, relative to a marginal baseline.

Let the rare class set be $\mathcal{R} = \{2, 3, 4\}$ (reply, request, form). Let $\hat e_j$ be the marginal probability of class $j$ computed from the discovery split — i.e., the unconditional class frequency. For each held-out row $r$ whose true next action $y_r$ falls in $\mathcal{R}$, the per-row relative improvement is

$$\Delta_r = \frac{\hat p_{r, y_r} - \hat e_{y_r}}{\hat e_{y_r}}.$$

MRI-RO is the mean of $\Delta_r$ over all rare-event held-out rows:

$$\mathrm{MRI} = \frac{1}{|\mathcal{L}|} \sum_{r \in \mathcal{L}} \Delta_r.$$

Higher is better. A value of zero means your model assigns, on average, the same probability to a true rare event as the marginal baseline. Positive values mean you do better than the marginal on those rare-event rows.

## What this means for your modeling choices

- The metric is computed only on rows whose true next action is a *rare* class. Idle-prediction accuracy is invisible to this metric; only your probability on the true rare class, when a rare class actually occurs, counts.
- Because the denominator is the marginal probability (a small number for rare classes), relative improvements can be large. Even modest absolute gains in $\hat p_{r, y_r}$ translate to sizable $\Delta_r$.
- **MRI-RO is not a proper scoring rule.** A model can game it by indiscriminately inflating its probabilities on rare classes everywhere, at the cost of calibration. The harness also computes multinomial log-loss post hoc as a sanity check, so a model that gains MRI-RO purely by inflating rare-class probabilities will look obviously worse on log-loss. Aim for genuine discrimination, not blanket inflation.
