#!/usr/bin/env python3
"""
extract_word_corpus.py

One-shot processor that turns data_master/TeamWords.csv into
data_master/word_corpus.txt: a sorted, deduplicated, lowercase list of
every word the game's logger ever accepted as a valid formed word.

This corpus is the universe of admissible word strings for Task 2
simulators. The discovery subset of these words (those actually formed
in the retained sessions) is a strict subset; agents should be able to
use any word in the full corpus, not just the discovery subset.

Usage (from experiment/):
    python harness/extract_word_corpus.py \\
        --in  data_master/TeamWords.csv \\
        --out data_master/word_corpus.txt

Output format: one word per line, sorted alphabetically, no header.
Loading in Python:
    corpus = set(open('data_master/word_corpus.txt').read().splitlines())
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


WORD_RE = re.compile(r"^[a-z]+$")


def extract_corpus(in_path: Path) -> list[str]:
    df = pd.read_csv(in_path)
    if "word" not in df.columns:
        raise ValueError(
            f"Expected a 'word' column in {in_path}; got {list(df.columns)}"
        )
    words = (
        df["word"]
        .dropna()
        .astype(str)
        .str.strip()
        .str.lower()
    )
    # Drop anything containing non-alphabetic characters (digits, hyphens, etc.)
    keep = words[words.str.match(WORD_RE)]
    return sorted(keep.unique())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="in_path", type=Path,
                    default=Path("data_master/TeamWords.csv"))
    ap.add_argument("--out", dest="out_path", type=Path,
                    default=Path("data_master/word_corpus.txt"))
    args = ap.parse_args()

    if not args.in_path.exists():
        raise FileNotFoundError(f"Input not found: {args.in_path}")

    corpus = extract_corpus(args.in_path)

    args.out_path.parent.mkdir(parents=True, exist_ok=True)
    with args.out_path.open("w") as f:
        for w in corpus:
            f.write(w + "\n")

    length_dist = pd.Series([len(w) for w in corpus]).value_counts().sort_index()
    print(f"Wrote {args.out_path}")
    print(f"  unique words: {len(corpus)}")
    print(f"  length distribution: {length_dist.to_dict()}")
    print(f"  first 10: {corpus[:10]}")
    print(f"  last 10: {corpus[-10:]}")


if __name__ == "__main__":
    main()
