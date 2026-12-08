"""Build report.pdf from partb/results.json (run compare.py first).

Needs reportlab (pip install reportlab) - used only to typeset the report.
"""
import json
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "results.json"), encoding="utf-8"))
M, T, B = R["minitok"], R["tiktoken"], R["scratch_bpe"]

ss = getSampleStyleSheet()
body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=12.2, spaceAfter=4)
cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=10.5, spaceAfter=0)
h = ParagraphStyle("h", parent=ss["Heading2"], fontSize=11.5, spaceBefore=5, spaceAfter=2)
P = lambda t: Paragraph(t, body)
C = lambda t: Paragraph(t, cell)
show = lambda ps: " | ".join(p.replace(" ", "_") for p in ps)


def table(rows, widths):
    t = Table([[C(str(x)) if not isinstance(x, Paragraph) else x for x in r] for r in rows],
              colWidths=widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b0b8c4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    return t


W = 17 * cm
story = [
    Paragraph("minitok vs. tiktoken (cl100k_base) &mdash; ITCS317 Part B", ParagraphStyle("t", parent=ss["Title"], spaceAfter=6)),
    Paragraph("<b>Ahmed AbdulAmeer Ahmed Barakat</b> &nbsp;&nbsp;|&nbsp;&nbsp; ID: 202308929",
              ParagraphStyle("n", parent=body, fontSize=10.5, alignment=1, spaceAfter=4)),
    HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#b0b8c4"), spaceAfter=6),
    P(f"<b>Corpus</b> (partb/corpus.txt): {R['corpus_chars']} characters / {R['corpus_bytes']} UTF-8 bytes "
      "&mdash; English prose about tokenizers, a program in our toy language, a Python function, numbers, "
      "emoji and one Arabic phrase. minitok uses partb/corpus_tokens.json (WS, FLOAT, INT, WORD, IDENT, OP, "
      "PUNCT). All figures are produced by <b>partb/compare.py</b> (saved in partb/results.json)."),

    Paragraph("1. Vocabulary size and tokens per corpus", h),
    table([
        ["", "minitok (DFA lexer)", "tiktoken cl100k_base", "our scratch BPE (bonus)"],
        ["Vocabulary", f"{M['token_classes']} token classes, each an infinite regular language; "
                       f"one DFA with {M['dfa_states']} states", f"{T['vocab_size']:,} fixed ids",
         f"{B['vocab_size']} symbols ({B['merges']} merges + corpus chars)"],
        ["Tokens for corpus", f"{M['tokens']} (whitespace skipped)", f"{T['tokens']} (spaces inside tokens)",
         f"{B['tokens']}"],
        ["Distinct values", f"{M['distinct_lexemes']} lexemes", f"{T['distinct_ids']} ids", "-"],
        ["Chars per token", R["chars_per_token"]["minitok"], R["chars_per_token"]["tiktoken"],
         R["chars_per_token"]["scratch_bpe"]],
        ["Unmatched input", f"{len(M['unknown_chars'])} code points UNKNOWN (emoji, Arabic)",
         "none: every byte is encodable", "none on its training text"],
    ], [2.6 * cm, 5.4 * cm, 4.2 * cm, 4.8 * cm]),
    Spacer(1, 3),
    P("The two vocabularies are different kinds of object: minitok's is a handful of <i>classes</i> whose "
      "members are unbounded (WORD matches any letter string), while tiktoken's is ~100k concrete strings learned "
      "from data. Token counts are close because most English words are a single cl100k token; BPE pays more on "
      "rare words, numbers and emoji, and less on spaces, which it folds into the following word."),

    Paragraph("2. Rare words, long identifiers, numbers, emoji", h),
    table([["Input", "tiktoken pieces (_ = space)", "minitok"]] +
          [[w if len(w) < 26 else w[:23] + "...", show(v["tiktoken"]), " ".join(v["minitok"])]
           for w, v in list(R["rare_words"].items()) + list(R["identifiers"].items())
           + list(R["numbers"].items())],
          [4.6 * cm, 10.2 * cm, 2.2 * cm]),
    Spacer(1, 3),
    P("<b>Rare words</b> are one WORD for minitok regardless of frequency; BPE splits them into sub-words "
      f"(the 45-letter word costs {len(R['rare_words']['pneumonoultramicroscopicsilicovolcanoconiosis']['tiktoken'])} "
      "tokens) while frequent words, even <i>Bahrain</i>, stay whole. <b>Long identifiers</b> are one IDENT for "
      "minitok, but BPE cuts them at underscores and familiar sub-words (<i>build|_token|_d|fa</i>), so a model "
      "sees the parts, not the name. <b>Numbers</b>: cl100k splits digit runs into groups of at most three "
      "(987|654|321|0) and splits floats at the dot; minitok gives one typed INT/FLOAT token."),
    KeepTogether([
        table([["Emoji / script", "UTF-8 bytes", "tiktoken tokens", "minitok"]] +
              [[name, v["utf8_bytes"], v["tiktoken_tokens"], f"{len(v['minitok'])} x UNKNOWN"]
               for name, v in zip(["rocket", "thumbs up + skin tone (2 code points)",
                                   "flag of Bahrain (2 code points)", "heart + variation selector",
                                   "Arabic word 'marhaba' (5 letters)"], R["emoji"].values())],
              [7 * cm, 2.6 * cm, 3 * cm, 4.4 * cm]),
        Spacer(1, 3),
        P("<b>Emoji</b> are handled byte by byte in BPE (roughly one token per 1-2 bytes for rare ones). Our DFA's "
          "alphabet only holds characters that appear in the spec, so an emoji has no transition from the start state: "
          "the CLI reports <i>error: no token at position N</i> and compare.py records UNKNOWN.")]),

    Paragraph("3. Theory and practice", h),
    P("<b>Regular expressions &harr; hand-written lexer tokens.</b> Each minitok class is a regular expression; "
      "Sipser's inductive construction (Lemma 1.55) turns it into an &epsilon;-NFA, the union of all class NFAs is determinized once "
      "by the subset construction, and maximal munch with spec order picks the token. Recognition is linear and "
      "exact: we can prove '3.14' is a FLOAT and '&gt;=' is two OP tokens under this spec. The price is a closed "
      "language: anything outside the alphabet is an error, and the lexer has no notion of which words are common."),
    P("<b>BPE &harr; learned sub-word tokens.</b> BPE has no grammar: starting from bytes it greedily merges the most "
      "frequent adjacent pair, and the vocabulary is whatever the corpus statistics produce. <b>Why both are "
      "finite-state-flavored, but only one is a finite automaton:</b> BPE also works with a finite alphabet and a "
      "finite table of rules, the set of all its outputs is a regular language (any sequence of vocabulary ids), and "
      "tiktoken even starts with a regex pre-tokenizer. But encoding is not a run of a DFA: it repeatedly rewrites "
      "the whole sequence, choosing at each step the merge with the best global rank, so the decision at one position "
      "depends on merges elsewhere in the word, not on a fixed state reached by reading left to right. "
      "(cl100k's pre-tokenizer pattern also uses a look-ahead, which is outside the plain regular operations.) "
      "minitok's scanner is literally a DFA plus a 'last accept' register."),

    Paragraph("4. Bonus: our BPE from scratch vs. tiktoken", h),
    P(f"minitok/bpe_from_scratch.py (standard library only) starts from characters and learns {B['merges']} "
      f"merges on this corpus (ties: lexicographically smallest pair). It encodes the corpus into {B['tokens']} "
      f"tokens ({R['chars_per_token']['scratch_bpe']} chars/token) versus {T['tokens']} for cl100k, and "
      "decode(encode(x)) == x. Its first merges are "
      + ", ".join("'" + m.replace(" ", "_") + "'" for m in B["first_merges"][:10])
      + " - runs of spaces, common endings and the '==' operator from the code - the same kind of pieces "
      "cl100k learned, but from 3.6 KB instead of a huge corpus with 100k merges. With so little data, rare words "
      "shatter: our BPE gives <i>determinization</i> as "
      + show(B["rare_words"]["determinization"]) + " (cl100k: " + show(R["rare_words"]["determinization"]["tiktoken"])
      + ") and needs " + str(len(B["rare_words"]["antidisestablishmentarianism"])) + " tokens for "
      "<i>antidisestablishmentarianism</i> (cl100k: "
      + str(len(R["rare_words"]["antidisestablishmentarianism"]["tiktoken"])) + "). Unlike cl100k, our version is "
      "character-level, so a character never seen in training (a new emoji) stays a single unmerged symbol rather "
      "than being split into bytes."),
]

SimpleDocTemplate(os.path.join(os.path.dirname(HERE), "report.pdf"), pagesize=A4,
                  leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.4 * cm, bottomMargin=1.4 * cm,
                  title="minitok vs tiktoken - ITCS317 Part B").build(story)
print("wrote report.pdf")
