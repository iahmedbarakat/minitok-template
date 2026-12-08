"""BONUS — Byte-Pair Encoding from scratch (+2% course-total bonus).

Standard library ONLY in this module (tiktoken is for Part B comparisons,
not here). Implement:

  train_bpe(corpus: str, num_merges: int) -> list[tuple[str, str]]
      Learn `num_merges` merge rules from the corpus. Start from the
      character-level vocabulary; repeatedly merge the most frequent
      adjacent pair; record rules in order. Ties: deterministic (e.g.,
      lexicographically smallest pair first).

  encode(text: str, merges: list[tuple[str, str]]) -> list[str]
      Apply merge rules in training order to `text` (start from its
      character sequence) and return the final token list.

  decode(tokens: list[str]) -> str
      Inverse of encode (concatenation).

Autograded by tests/test_bpe_bonus.py. Keep the exact signatures above.

Implementation notes: the whole corpus (spaces included) is one symbol
sequence. Training stops early only if no adjacent pair is left.
"""

from __future__ import annotations

from collections import Counter


def _apply(symbols: list[str], pair: tuple[str, str]) -> list[str]:
    """Replace every non-overlapping occurrence of `pair`, left to right."""
    a, b = pair
    out, i = [], 0
    while i < len(symbols):
        if i + 1 < len(symbols) and symbols[i] == a and symbols[i + 1] == b:
            out.append(a + b)
            i += 2
        else:
            out.append(symbols[i])
            i += 1
    return out


def train_bpe(corpus: str, num_merges: int) -> list[tuple[str, str]]:
    symbols = list(corpus)                    # character-level start
    merges: list[tuple[str, str]] = []
    for _ in range(num_merges):
        counts = Counter(zip(symbols, symbols[1:]))
        if not counts:
            break
        # most frequent first; ties -> lexicographically smallest pair
        best = min(counts, key=lambda p: (-counts[p], p))
        merges.append(best)
        symbols = _apply(symbols, best)
    return merges


def encode(text: str, merges: list[tuple[str, str]]) -> list[str]:
    symbols = list(text)
    for pair in merges:                       # same order as training
        symbols = _apply(symbols, pair)
    return symbols


def decode(tokens: list[str]) -> str:
    return "".join(tokens)
