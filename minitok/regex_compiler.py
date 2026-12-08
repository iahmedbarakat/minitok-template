"""Part A2 — Regular-expression compiler: regex -> NFA (Thompson's construction).

Grammar you must support (see spec.py for the surface syntax):

    union   := concat ('|' concat)*
    concat  := star+
    star    := atom '*'*
    atom    := LITERAL | CLASS | '(' union ')'
    CLASS   := '<letter>' | '<digit>'
    LITERAL := alnum | escaped operator char | space | '_' | '.' etc.

Design guidance:
  - Parse to an AST (or postfix) with correct precedence (* > concat > |).
  - Compile each AST node to an NFA fragment following Sipser's inductive
    construction (§1.3): one start state, one accept state per fragment.
    (We follow Lemma 1.55 / Theorems 1.45, 1.47, 1.49 literally, where a
    fragment may have several accept states, and merge them at the end.)
  - Remember: postfix '*' in THIS spec means "one or more" (a+), so
    `a*` compiles as concat(a, closure(a)). Empty matches must be impossible.

Implementation notes:
  - `\\x` is always the literal x. `<` starts a class only when followed by
    letters and `>` (so `<|>` is the literals < and >); `<word>` is an error.
  - Parsing is recursive descent: one method per grammar rule, so the call
    nesting (union -> concat -> star -> atom) gives the precedence.
"""

from __future__ import annotations

import string
from dataclasses import dataclass

from .automata import EPS, NFA


class RegexSyntaxError(ValueError):
    """Raised for malformed regular expressions."""


CLASSES = {"letter": string.ascii_letters, "digit": string.digits}


@dataclass
class _Node:
    """Suggested AST node. You may use your own representation."""

    kind: str  # 'literal' | 'class' | 'union' | 'concat' | 'plus' | 'star'
    value: str = ""
    children: list["_Node"] | None = None


class _Parser:
    def __init__(self, text: str):
        self.text, self.i = text, 0

    def error(self, msg: str):
        raise RegexSyntaxError(f"{msg} at position {self.i} in regex {self.text!r}")

    def peek(self) -> str | None:
        return self.text[self.i] if self.i < len(self.text) else None

    def parse(self) -> _Node:
        if not self.text:
            self.error("empty regex")
        node = self.union()
        if self.peek() == ")":
            self.error("unbalanced ')'")
        return node

    def union(self) -> _Node:                     # union := concat ('|' concat)*
        parts = [self.concat()]
        while self.peek() == "|":
            self.i += 1
            parts.append(self.concat())
        return parts[0] if len(parts) == 1 else _Node("union", children=parts)

    def concat(self) -> _Node:                    # concat := star+
        if self.peek() in (None, "|", ")"):       # nothing to match here
            self.error("dangling '|' or empty group")
        parts = [self.star()]
        while self.peek() not in (None, "|", ")"):
            parts.append(self.star())
        return parts[0] if len(parts) == 1 else _Node("concat", children=parts)

    def star(self) -> _Node:                      # star := atom '*'*
        is_group = self.peek() == "("
        node = self.atom()
        while self.peek() == "*":
            self.i += 1
            # x*  (single char/class) = ONE or more          (tests: ab* rejects "a")
            # (..)* inside a larger regex = ZERO or more      (tests: (a|bb)*c accepts "c",
            #                                                  IDENT accepts "x")
            node = _Node("star" if is_group else "plus", children=[node])
        return node

    def atom(self) -> _Node:
        c = self.peek()
        if c == "*":
            self.error("'*' has nothing to repeat")
        if c == "(":
            self.i += 1
            node = self.union()
            if self.peek() != ")":
                self.error("unbalanced '(' (missing ')')")
            self.i += 1
            return node
        if c == "\\":
            if self.i + 1 >= len(self.text):
                self.error("trailing backslash")
            self.i += 2
            return _Node("literal", self.text[self.i - 1])
        if c == "<":
            end = self.text.find(">", self.i)
            name = self.text[self.i + 1:end] if end != -1 else ""
            if name.isalpha():                    # looks like <name>
                if name not in CLASSES:
                    self.error(f"unknown shorthand class <{name}>")
                self.i = end + 1
                return _Node("class", name)
        self.i += 1                               # any other char is a literal
        return _Node("literal", c)


def parse(regex: str) -> _Node:
    """Parse a regex string into an AST. Raise RegexSyntaxError on bad input.

    A token is never empty, so when the WHOLE regex is a starred group such
    as "( |\\t)*", that star is one-or-more ('plus') rather than zero-or-more.
    """
    node = _Parser(regex).parse()
    while node.kind == "star":            # "(x)*" as the entire regex
        node = _Node("plus", children=node.children)
    return node


class _Builder:
    """Sipser's inductive construction (Lemma 1.55). Every fragment is a pair
    (start, set_of_accept_states), exactly like the NFAs N1, N2 in the book."""

    def __init__(self):
        self.nfa = NFA()

    def state(self) -> int:
        s = len(self.nfa.states)
        self.nfa.states.add(s)
        self.nfa.transitions[s] = {}
        return s

    def edge(self, a: int, sym: str, b: int):
        self.nfa.transitions[a].setdefault(sym, set()).add(b)
        if sym != EPS:
            self.nfa.alphabet.add(sym)

    def build(self, node: _Node) -> tuple[int, set[int]]:
        if node.kind in ("literal", "class"):
            # Lemma 1.55 case 1 (R = a):  q1 --a--> q2, F = {q2}.
            # A class like <digit> is the union 0|1|...|9, drawn as one arrow per symbol.
            q1, q2 = self.state(), self.state()
            for ch in (node.value if node.kind == "literal" else CLASSES[node.value]):
                self.edge(q1, ch, q2)
            return q1, {q2}
        if node.kind == "union":
            # Theorem 1.45: new start q0 with eps-arrows to every q_i; F = F1 U F2 U ...
            q0, accepts = self.state(), set()
            for child in node.children:
                qi, fi = self.build(child)
                self.edge(q0, EPS, qi)
                accepts |= fi
            return q0, accepts
        if node.kind == "concat":
            # Theorem 1.47: start of N1; eps-arrows from every accept of N1 to the
            # start of N2; F = F2. Applied left to right for longer concatenations.
            q1, f1 = self.build(node.children[0])
            for child in node.children[1:]:
                q2, f2 = self.build(child)
                for f in f1:
                    self.edge(f, EPS, q2)
                f1 = f2
            return q1, f1
        if node.kind == "star":
            # Theorem 1.49: new start q0 that is also ACCEPTING (gives epsilon),
            # eps q0 -> q1, eps from every accept of N1 back to q1; F = {q0} U F1.
            q1, f1 = self.build(node.children[0])
            q0 = self.state()
            self.edge(q0, EPS, q1)
            for f in f1:
                self.edge(f, EPS, q1)
            return q0, {q0} | f1
        if node.kind == "plus":
            # This spec's a* = one or more = a(a)*: concatenation (Thm 1.47) of
            # N with the star (Thm 1.49) of a fresh copy of N (module docstring).
            return self.build(_Node("concat", children=[
                node.children[0], _Node("star", children=node.children)]))
        raise ValueError(f"unknown node kind {node.kind!r}")


def compile_regex(regex: str) -> NFA:
    """Compile a regex string to an NFA (see automata.NFA for the model).

    The returned NFA must accept exactly the (non-empty) language of the
    regex, have exactly one start state and one accept state, and use
    epsilon transitions as needed (automata.EPS).

    Sipser's constructions can leave several accept states, so as a last step
    we add ONE new accept state reached by eps-arrows from all of them
    (the standard single-accept-state form, Sipser Exercise 1.11).
    """
    b = _Builder()
    start, accepts = b.build(parse(regex))
    final = b.state()
    for f in accepts:
        b.edge(f, EPS, final)
    b.nfa.start, b.nfa.accepts = start, {final}
    return b.nfa
