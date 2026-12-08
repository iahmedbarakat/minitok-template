r"""Part A1 — Token specification loader and validator.

A token specification is a JSON object:

{
  "tokens": [
    {"name": "WS",    "regex": "( |\t|\n)*",        "skip": true},
    {"name": "FLOAT", "regex": "<digit>*.<digit>*", "skip": false},
    {"name": "INT",   "regex": "<digit>*",          "skip": false},
    {"name": "IDENT", "regex": "<letter>(<letter>|<digit>|_)*", "skip": false},
    {"name": "OP",    "regex": "==|=|\+|-|\*|/|<|>", "skip": false}
  ]
}

Regex syntax (a small extension of Sipser §1.3):
  literals          letters, digits, and the operator characters + - * / < > =
                    when they are NOT acting as operators (use \\ to escape
                    operator chars: \\* means literal asterisk)
  <letter>          shorthand class: a-z A-Z
  <digit>           shorthand class: 0-9
  a|b               union
  ab                concatenation
  a*                Kleene star (in this spec: ONE or more repetitions, i.e.
                    the regular operation a(a)*  — "plus" — because a token
                    must be non-empty; see README §A2)
  ( ... )           grouping
  Precedence: * > concatenation > |

`skip: true` token classes (typically whitespace/comments) are recognized
and discarded by the scanner instead of being emitted.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .automata import eps_closure
from .regex_compiler import RegexSyntaxError, compile_regex


class SpecError(ValueError):
    """Raised when a token specification is invalid."""


@dataclass
class TokenClass:
    name: str
    regex: str
    skip: bool = False


@dataclass
class TokenSpec:
    tokens: list[TokenClass] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        return [t.name for t in self.tokens]


def _read_source(source: str | Path) -> str:
    """A Path, or a string not starting with '{', is a file path; else JSON text."""
    if isinstance(source, str) and source.lstrip().startswith(("{", "[")):
        return source
    try:
        return Path(source).read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"cannot read spec file {source}: {exc.strerror}") from None


_JSON_ESCAPES = set('"\\/bfnrtu')


def _parse_json(text: str):
    """json.loads, but tolerant of regex escapes such as \\+ or \\- written
    with a single backslash (invalid in strict JSON). Strict parsing is tried
    first; on failure, every backslash that does not start a valid JSON
    escape is doubled, so "\\+" reaches the regex compiler as the escape \\+."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        out, i = [], 0
        while i < len(text):
            if text[i] == "\\":
                nxt = text[i + 1] if i + 1 < len(text) else ""
                out.append("\\" + nxt if nxt in _JSON_ESCAPES and nxt else "\\\\")
                i += 2 if nxt in _JSON_ESCAPES and nxt else 1
            else:
                out.append(text[i])
                i += 1
        return json.loads("".join(out))   # still invalid -> JSONDecodeError


def load_spec(source: str | Path) -> TokenSpec:
    """Load and validate a token specification from a JSON file path or a
    JSON string.

    Must raise SpecError (with a helpful message) for:
      - malformed JSON
      - missing/empty "tokens" list
      - duplicate token names
      - empty regex strings
      - regexes that can match the empty string (tokens must be non-empty)
      - unknown shorthand classes or unbalanced parentheses

    Returns a TokenSpec preserving the declared order (order defines
    priority for maximal-munch tie-breaking: earlier = higher priority).
    """
    try:
        data = _parse_json(_read_source(source))
    except json.JSONDecodeError as exc:
        raise SpecError(f"malformed JSON: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("tokens"), list):
        raise SpecError('spec must be a JSON object with a "tokens" list')
    if not data["tokens"]:
        raise SpecError('"tokens" list is empty')

    spec, seen = TokenSpec(), set()
    for i, entry in enumerate(data["tokens"]):
        where = f"tokens[{i}]"
        if not isinstance(entry, dict):
            raise SpecError(f"{where}: each token must be a JSON object")
        name, regex, skip = entry.get("name"), entry.get("regex"), entry.get("skip", False)
        if not isinstance(name, str) or not name:
            raise SpecError(f'{where}: missing or empty "name"')
        where += f" ({name})"
        if name in seen:
            raise SpecError(f"{where}: duplicate token name {name!r}")
        seen.add(name)
        if not isinstance(regex, str):
            raise SpecError(f'{where}: missing "regex" string')
        if not regex:
            raise SpecError(f"{where}: empty regex")
        if not isinstance(skip, bool):
            raise SpecError(f'{where}: "skip" must be true or false')
        try:
            nfa = compile_regex(regex)      # catches unbalanced (), <unknown>, ...
        except RegexSyntaxError as exc:
            raise SpecError(f"{where}: {exc}") from None
        if eps_closure(nfa, {nfa.start}) & nfa.accepts:
            raise SpecError(f"{where}: regex {regex!r} can match the empty string")
        spec.tokens.append(TokenClass(name, regex, skip))
    return spec
