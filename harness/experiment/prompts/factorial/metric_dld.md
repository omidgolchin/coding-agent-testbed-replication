# Optimization target: edit-distance distribution distance ($D_{\mathrm{LD}}$)

Your simulator is judged by how closely the *distribution of consecutive-word edit distances* in your simulated sessions matches that of held-out experimental sessions.

For each player $v$, let $w_{v,1}, w_{v,2}, \ldots, w_{v,M_v}$ be the time-ordered sequence of words formed by that player (the `words_formed` entries on rows where `XE = 4`). For each consecutive pair, compute the Levenshtein distance:

$$\ell_{v,m} = d_{\mathrm{Lev}}(w_{v,m}, w_{v,m+1}), \qquad m = 1, \ldots, M_v - 1.$$

Pool these values across all real players in the held-out fold to form an empirical distribution; do the same for simulated players. Let $F_{\mathrm{real}}$ and $F_{\mathrm{sim}}$ be the corresponding empirical CDFs. The Task 2 score is the one-dimensional Wasserstein-1 distance between them:

$$D_{\mathrm{LD}} = \int_0^\infty |F_{\mathrm{real}}(z) - F_{\mathrm{sim}}(z)| \, dz.$$

**Lower is better.** Zero is achieved only when the pooled simulated edit-distance distribution exactly matches the pooled real one.

## What this means for your modeling choices

- The metric depends only on the *strings* in `words_formed` and their consecutive-pair edit distances. It is invariant to who said which word, when it was said, and how the words are distributed across players — only the pooled distribution of consecutive-pair edit distances matters.
- A player with fewer than two formed words contributes no pairs and is invisible to this metric. Word *volume* is therefore not directly rewarded; *the structure of the sequence of words a player does form* is what counts.
- Two extreme failure modes are: (a) the simulator forms uncorrelated random words, producing a distribution of large edit distances, and (b) the simulator repeats the same word, producing a degenerate distribution at zero. Both score poorly. The real distribution sits somewhere between these extremes, and reproducing its shape is the goal.
- Whatever word-generation mechanism you choose must produce words from `data/word_corpus.txt`. Other words are rejected by the harness.

## Computed only on mechanics-valid simulator outputs

This metric is computed *only* on simulator outputs that pass the full Task 2 mechanics validation in the harness (correct cross-player inventory dynamics, valid neighbor targeting, words constructible from inventory under the set rule, words drawn from `word_corpus.txt`). Outputs that fail validation are discarded. If too few mechanics-valid sims pass for a fold, the cell scores NaN on dld for that fold. Producing words with the right edit-distance distribution but inventory-violating or off-corpus is not a valid solution; you must produce a plausible game trace first, then a good edit-distance match second.
