"""semverlite: semantic versions and ranges.

Versions are parsed into an ordered ``Version`` value, so precedence is plain ``<``/``==``
and ranges are lists of predicates over it.
"""
from __future__ import annotations

import operator
import re
from dataclasses import dataclass, field
from functools import total_ordering

_CORE = r"(0|[1-9]\d*)"
_IDENT = r"[0-9A-Za-z-]+"
_RE = re.compile(rf"v?{_CORE}\.{_CORE}\.{_CORE}(?:-({_IDENT}(?:\.{_IDENT})*))?(?:\+{_IDENT}(?:\.{_IDENT})*)?")


@total_ordering
@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    pre: tuple = field(default=())

    @property
    def core(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def _sort_key(self):
        # No prerelease sorts last within the same core version.
        return (self.core, not self.pre, tuple(str(p) for p in self.pre))

    def __lt__(self, other: Version) -> bool:
        return self._sort_key() < other._sort_key()


def _version(text: str) -> Version:
    m = _RE.fullmatch(text)
    if m is None:
        raise ValueError(f"invalid version: {text!r}")
    major, minor, patch, pre = m.groups()
    idents = []
    for part in pre.split(".") if pre else []:
        if part.isdigit():
            if part != "0" and part.startswith("0"):
                raise ValueError(f"invalid prerelease identifier: {part!r}")
            idents.append(int(part))
        else:
            idents.append(part)
    return Version(int(major), int(minor), int(patch), tuple(idents))


def parse(text: str):
    v = _version(text)
    return v.major, v.minor, v.patch, v.pre


def compare(a: str, b: str) -> int:
    va, vb = _version(a), _version(b)
    return (va > vb) - (va < vb)


_OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "=": operator.eq}


def _comparators(token: str):
    if token == "*":
        return []
    if token[0] in "^~":
        low = _version(token[1:])
        if token[0] == "^":
            high = Version(low.major + 1, 0, 0)
        else:
            high = Version(low.major, low.minor + 1, 0)
        return [(operator.ge, low), (operator.lt, high)]
    for sym in (">=", "<=", ">", "<", "="):
        if token.startswith(sym):
            return [(_OPS[sym], _version(token[len(sym):]))]
    return [(operator.eq, _version(token))]


def _compile(rng: str):
    sets = [part.split() for part in rng.split("||")]
    if any(not tokens for tokens in sets):
        raise ValueError(f"invalid range: {rng!r}")
    return [[c for t in tokens for c in _comparators(t)] for tokens in sets]


def _matches(v: Version, sets) -> bool:
    return any(all(op(v, bound) for op, bound in comps) for comps in sets)


def satisfies(version: str, rng: str) -> bool:
    return _matches(_version(version), _compile(rng))


def max_satisfying(versions: list[str], rng: str) -> str | None:
    sets = _compile(rng)
    parsed = [(_version(t), t) for t in versions]
    hits = [(v, t) for v, t in parsed if _matches(v, sets)]
    return max(hits)[1] if hits else None
