# Optimization target: six-component KL divergence ($\mathrm{KL}_6$)

Your simulator is judged by how closely the *joint distribution of six per-player summary statistics* in your simulated sessions matches that of held-out experimental sessions.

For each player $v$ in a session, define the six-vector:

| Component | Symbol | Definition |
|-----------|--------|------------|
| Replies received  | $\mathrm{RplR}_v$ | Number of `XE = 2` events on other players' rows that targeted $v$ via `counterparties_reply`. (I.e., the number of letters shared *to* $v$ via approved requests.) |
| Replies sent      | $\mathrm{RplS}_v$ | Number of $v$'s own `XE = 2` rows. (I.e., the number of times $v$ approved a request and shared a letter.) |
| Requests received | $\mathrm{RqsR}_v$ | Number of `XE = 3` events on other players' rows that targeted $v$ via `counterparties_request`. |
| Requests sent     | $\mathrm{RqsS}_v$ | Number of $v$'s own `XE = 3` rows. |
| Words formed      | $\mathrm{Wrds}_v$ | Number of $v$'s own `XE = 4` rows. |
| Mean IET          | $\overline{\mathrm{IET}}_v$ | Mean inter-event time between consecutive non-idle actions on $v$'s row. The sentinel value 301 is used when $v$ has fewer than two non-idle actions. |

For each component, bin its empirical distribution into fixed bins (derived from the discovery split, so they are shared across real held-out and simulated). The harness then computes a per-component KL divergence

$$\mathrm{kl}_c = \sum_b P_{\mathrm{real},c}(b) \log \frac{P_{\mathrm{real},c}(b) + \varepsilon}{P_{\mathrm{sim},c}(b) + \varepsilon},$$

with additive smoothing $\varepsilon > 0$, and reports the *mean* across the six components:

$$\mathrm{KL}_6 = \frac{1}{6} \sum_{c \in \{\mathrm{RplR}, \mathrm{RplS}, \mathrm{RqsR}, \mathrm{RqsS}, \mathrm{Wrds}, \mathrm{IET}\}} \mathrm{kl}_c.$$

**Lower is better.** Zero is achieved only when each of the six pooled simulated distributions exactly matches the corresponding real one.

## What this means for your modeling choices

- The metric is invariant to *which* player produced which counts, *when* non-idle events happened within the 300 seconds, and the joint shape of the six components — only each one-dimensional marginal matters. This is a deliberate weakness of the marginal-by-marginal formulation; the auxiliary `w2_joint` metric (computed but not optimized) captures joint structure.
- Event volumes are what kl6 sees. Producing exactly the right number of replies, requests, and word-formations *per player* is the dominant signal. Producing those events in mechanically valid configurations is enforced separately (see below).
- The IET component rewards realistic burstiness in the timing of non-idle actions per player; a simulator that places events uniformly across 300 seconds will mis-fit this component.

## Computed only on mechanics-valid simulator outputs

This metric is computed *only* on simulator outputs that pass the full Task 2 mechanics validation in the harness (correct cross-player inventory dynamics, valid neighbor targeting, words constructible from inventory under the set rule, words drawn from `word_corpus.txt`). Outputs that fail validation are discarded. If too few mechanics-valid sims pass for a fold, the cell scores NaN on kl6 for that fold. Optimizing kl6 by producing the right marginal counts of events but invalid mechanics will not work — your output must be a plausible game trace first, then a good distributional match second.
