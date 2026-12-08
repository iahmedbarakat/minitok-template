"""Parts A3/A4 — Finite automata models, determinization, and the scanner.

Data model (plain Python, no external deps):

  - An NFA is a set of states with transitions
        nfa.transitions[state][symbol] -> set of states
    symbol is a single character, or EPS (epsilon).
  - A DFA has a total transition function
        dfa.transitions[state][symbol] -> state
  - Accepting states of a tokenizer DFA are *labeled* with the token-class
    name they recognize (dfa.accepts[state] == "IDENT"), because one DFA
    serves the whole token specification.

The scanner performs MAXIMAL MUNCH (longest match wins) with PRIORITY
tie-breaking: among equally-long matches at the same position, the token
class declared earliest in the spec wins.

Dead-state choice (see determinize): as in Sipser Theorem 1.39 the empty set
of NFA states is a real DFA state (dfa.dead). It is never accepting and loops
to itself on every symbol, so transitions are total over the alphabet.
A character that is not in the alphabet at all is rejected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

EPS = ""  # epsilon-transition marker


class ScanError(ValueError):
    """Raised when no token class matches at the current input position.

    `position` is the 0-based character offset of the failure."""

    def __init__(self, message: str, position: int):
        super().__init__(message)
        self.position = position


@dataclass
class NFA:
    states: set[int] = field(default_factory=set)
    alphabet: set[str] = field(default_factory=set)  # excludes EPS
    transitions: dict[int, dict[str, set[int]]] = field(default_factory=dict)
    start: int = 0
    accepts: set[int] = field(default_factory=set)

    def simulate(self, s: str) -> bool:
        """True iff this NFA accepts string s (on-the-fly subset simulation
        with epsilon closures). Must handle epsilon cycles."""
        current = eps_closure(self, {self.start})
        for ch in s:
            current = eps_closure(self, move(self, current, ch))
            if not current:              # every path died: reject early
                return False
        return bool(current & self.accepts)


@dataclass
class DFA:
    states: set[int] = field(default_factory=set)
    alphabet: set[str] = field(default_factory=set)
    transitions: dict[int, dict[str, int]] = field(default_factory=dict)
    start: int = 0
    # tokenizer DFAs label accepting states with token-class names:
    accepts: dict[int, str] = field(default_factory=dict)
    dead: int | None = None  # the state for the empty subset (Sipser's {} state)

    def step(self, state: int, ch: str) -> int | None:
        """Next state; None if ch is outside the alphabet or we reach the dead
        state (no accepting state is reachable from there any more)."""
        nxt = self.transitions.get(state, {}).get(ch)
        return None if nxt is None or nxt == self.dead else nxt

    def simulate(self, s: str) -> str | None:
        """Return the accepting label for s, or None if rejected/incomplete."""
        state = self.start
        for ch in s:
            state = self.step(state, ch)
            if state is None:
                return None
        return self.accepts.get(state)


@dataclass
class Token:
    type: str
    lexeme: str
    position: int  # 0-based offset of the first character of the lexeme


def eps_closure(nfa: NFA, states: set[int]) -> set[int]:
    """Epsilon closure of a set of NFA states."""
    closure, stack = set(states), list(states)
    while stack:                                   # DFS; the `seen` check
        s = stack.pop()                            # makes eps-cycles terminate
        for t in nfa.transitions.get(s, {}).get(EPS, ()):
            if t not in closure:
                closure.add(t)
                stack.append(t)
    return closure


def move(nfa: NFA, states: set[int], ch: str) -> set[int]:
    """States reachable from `states` by exactly one edge labeled `ch`."""
    out: set[int] = set()
    for s in states:
        out |= nfa.transitions.get(s, {}).get(ch, set())
    return out


def determinize(nfa: NFA, label_of: dict[int, str], priority: list[str]) -> DFA:
    """Subset construction (Sipser §1.2) producing a tokenizer DFA.

    label_of: NFA accept state -> token-class name.
    priority: token-class names from highest to lowest priority; when a
    DFA state contains several labeled NFA accept states, keep the label
    with the highest priority (this implements tie-breaking).
    Transitions must be total over `nfa.alphabet` (use a dead state -1 or
    omit transitions to it consistently and document your choice).

    Construction (Sipser Theorem 1.39, with epsilon arrows):
      start      = E({q0})
      delta(R,a) = E( union of delta_N(r, a) for r in R )
      R accepts  iff R contains an NFA accept state (here: labeled by class)
    Only subsets reachable from the start are built (Sipser Example 1.41 notes
    that unreachable states can be removed; building all 2^|Q| is impossible
    for a combined spec). The empty subset is kept as an explicit dead state.
    """
    rank = {name: i for i, name in enumerate(priority)}
    alphabet = sorted(nfa.alphabet)
    dfa = DFA(alphabet=set(nfa.alphabet))
    start = frozenset(eps_closure(nfa, {nfa.start}))
    index = {start: 0}                  # subset of NFA states -> DFA state id
    work = [start]
    while work:
        subset = work.pop()
        d = index[subset]
        dfa.states.add(d)
        dfa.transitions[d] = {}
        labels = [label_of[s] for s in subset if s in label_of]
        if labels:                      # highest priority = smallest rank
            dfa.accepts[d] = min(labels, key=lambda n: rank.get(n, len(rank)))
        for ch in alphabet:
            target = frozenset(eps_closure(nfa, move(nfa, subset, ch)))
            if target not in index:     # new subset (possibly the empty one)
                index[target] = len(index)
                work.append(target)
            dfa.transitions[d][ch] = index[target]
    dfa.dead = index.get(frozenset())   # None if the DFA never gets stuck
    return dfa


def build_token_dfa(spec: "TokenSpec") -> DFA:
    """Compile every token class of the spec into one combined DFA.

    Steps: compile each class regex to an NFA (regex_compiler), union the
    NFAs with a new start state and epsilon edges, then determinize with
    per-class labels and spec-order priority.
    """
    from .regex_compiler import compile_regex   # local import: avoids a cycle

    big = NFA(start=0, states={0}, transitions={0: {EPS: set()}})
    label_of: dict[int, str] = {}
    offset = 1                                   # state 0 is the new start
    for tc in spec.tokens:
        part = compile_regex(tc.regex)
        # copy the class NFA into `big`, renumbering every state by `offset`
        for s in part.states:
            big.states.add(s + offset)
            big.transitions[s + offset] = {
                sym: {t + offset for t in targets}
                for sym, targets in part.transitions.get(s, {}).items()}
        big.alphabet |= part.alphabet
        big.transitions[0][EPS].add(part.start + offset)
        for a in part.accepts:
            label_of[a + offset] = tc.name
            big.accepts.add(a + offset)
        offset += max(part.states) + 1
    return determinize(big, label_of, spec.names)


def _is_word(ch: str) -> bool:
    return ch.isascii() and (ch.isalnum() or ch == "_")


def scan(dfa: DFA, spec: "TokenSpec", text: str) -> list[Token]:
    """Tokenize `text` by repeated maximal munch from the DFA start state.

    At each position: walk the DFA as far as possible, remember the last
    accepting label seen and its length; emit that Token (longest match);
    if the class has skip=true, discard instead. On no match, raise
    ScanError with the failing position. Must handle end-of-input while
    inside a token (e.g. text ending in an identifier).
    """
    skip = {tc.name for tc in spec.tokens if tc.skip}
    tokens: list[Token] = []
    pos, n = 0, len(text)
    while pos < n:
        state, i = dfa.start, pos
        last_label, last_end = None, pos
        while i < n:
            state = dfa.step(state, text[i])
            if state is None:
                break                        # DFA died: cannot extend further
            i += 1
            if state in dfa.accepts:         # remember the longest match so far
                last_label, last_end = dfa.accepts[state], i
        if last_label is None:
            raise ScanError(f"no token at position {pos}", pos)
        # Word-boundary rule: a token ending in a word character may not run
        # straight into another word character ("9lives" is a malformed
        # number, not INT "9" + IDENT "lives"). Report where the glued part starts.
        if (last_end < n and _is_word(text[last_end - 1])
                and _is_word(text[last_end])):
            raise ScanError(f"no token at position {last_end}", last_end)
        if last_label not in skip:
            tokens.append(Token(last_label, text[pos:last_end], pos))
        pos = last_end                       # > pos, because tokens are non-empty
    return tokens
