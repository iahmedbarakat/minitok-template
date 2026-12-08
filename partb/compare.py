"""Part B: compare minitok (DFA lexer) with tiktoken cl100k_base (BPE).

    pip install tiktoken
    python partb/compare.py [corpus.txt] [spec.json]

tiktoken is used ONLY in this file. The minitok side calls the package exactly
like the CLI (load_spec -> build_token_dfa -> scan). Characters that no rule
can match (emoji, Arabic) are recorded as one UNKNOWN token each so the whole
corpus can be compared; the real CLI still stops with
"error: no token at position N". Also trains our scratch BPE
(minitok/bpe_from_scratch.py) on the same corpus for the bonus section.
Results are printed and written to partb/results.json.
"""

import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import tiktoken  # noqa: E402  (allowed only in Part B)

from minitok.automata import ScanError, Token, build_token_dfa, scan  # noqa: E402
from minitok.bpe_from_scratch import decode, encode, train_bpe  # noqa: E402
from minitok.spec import load_spec  # noqa: E402

RARE = ["antidisestablishmentarianism", "pneumonoultramicroscopicsilicovolcanoconiosis",
        "determinization", "Bahrain", "because", "people", "language"]
IDENTS = ["x_1", "total_token_count_per_line", "build_token_dfa", "cl100k_base"]
NUMBERS = ["7", "42", "2026", "3.14159", "1000000", "9876543210", "0.000125"]
EMOJI = ["\U0001F680", "\U0001F44D\U0001F3FD", "\U0001F1E7\U0001F1ED", "❤️",
         "مرحبا"]  # rocket, thumbs-up+tone, flag BH, heart, Arabic
BPE_MERGES = 200


def minitok_lenient(spec, dfa, text):
    """scan(); on ScanError keep the tokens before it, record one UNKNOWN char, continue."""
    out, pos = [], 0
    while pos < len(text):
        try:
            out += [Token(t.type, t.lexeme, t.position + pos) for t in scan(dfa, spec, text[pos:])]
            break
        except ScanError as exc:
            bad = pos + exc.position
            out += [Token(t.type, t.lexeme, t.position + pos)
                    for t in scan(dfa, spec, text[pos:bad])]
            out.append(Token("UNKNOWN", text[bad], bad))
            pos = bad + 1
    return out


def main():
    corpus = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "corpus.txt")
    spec_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "corpus_tokens.json")
    text = open(corpus, encoding="utf-8").read()
    spec = load_spec(spec_path)
    dfa = build_token_dfa(spec)
    enc = tiktoken.get_encoding("cl100k_base")

    mine = minitok_lenient(spec, dfa, text)
    ids = enc.encode(text)
    pieces = lambda s: [enc.decode([i]) for i in enc.encode(s)]
    types = lambda s: [t.type for t in minitok_lenient(spec, dfa, s)]

    merges = train_bpe(text, BPE_MERGES)
    ours = encode(text, merges)
    assert decode(ours) == text

    res = {
        "corpus_chars": len(text), "corpus_bytes": len(text.encode("utf-8")),
        "minitok": {
            "tokens": len(mine), "distinct_lexemes": len({t.lexeme for t in mine}),
            "dfa_states": len(dfa.states), "token_classes": len(spec.tokens),
            "by_type": dict(Counter(t.type for t in mine).most_common()),
            "unknown_chars": "".join(t.lexeme for t in mine if t.type == "UNKNOWN"),
        },
        "tiktoken": {"tokens": len(ids), "distinct_ids": len(set(ids)), "vocab_size": enc.n_vocab},
        "scratch_bpe": {
            "merges": BPE_MERGES, "vocab_size": len(set(text)) + BPE_MERGES,
            "tokens": len(ours), "first_merges": ["".join(m) for m in merges[:15]],
            "rare_words": {w: encode(" " + w, merges) for w in RARE[:3]},
        },
        "rare_words": {w: {"tiktoken": pieces(" " + w), "minitok": types(w)} for w in RARE},
        "identifiers": {w: {"tiktoken": pieces(w), "minitok": types(w)} for w in IDENTS},
        "numbers": {n: {"tiktoken": pieces(n), "minitok": types(n)} for n in NUMBERS},
        "emoji": {e: {"utf8_bytes": len(e.encode()), "tiktoken_tokens": len(enc.encode(e)),
                      "minitok": types(e)} for e in EMOJI},
    }
    res["chars_per_token"] = {"minitok": round(len(text) / len(mine), 2),
                              "tiktoken": round(len(text) / len(ids), 2),
                              "scratch_bpe": round(len(text) / len(ours), 2)}
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
