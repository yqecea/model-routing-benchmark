"""Semver parsing, precedence and ranges, per the README spec."""
import re

_VERSION = re.compile(
    r"v?(\d+)\.(\d+)\.(\d+)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_COMPARATOR = re.compile(r"(\^|~|>=|<=|>|<|=)?(.+)")


def _identifier(part):
    if part.isdigit():
        if len(part) > 1 and part[0] == "0":
            raise ValueError(f"leading zero in prerelease identifier {part!r}")
        return int(part)
    return part


def parse(text):
    m = _VERSION.fullmatch(text)
    if not m:
        raise ValueError(f"not a version: {text!r}")
    major, minor, patch, pre = m.groups()
    pre = tuple(_identifier(p) for p in pre.split(".")) if pre else ()
    return int(major), int(minor), int(patch), pre


def _pre_key(pre):
    # Numeric identifiers sort before text ones; tuples handle the prefix rule.
    return tuple((0, p, "") if isinstance(p, int) else (1, 0, p) for p in pre)


def _key(v):
    major, minor, patch, pre = v
    # A release sorts after all of its prereleases.
    return (major, minor, patch, 0 if pre else 1, _pre_key(pre))


def _cmp(a, b):
    ka, kb = _key(a), _key(b)
    return (ka > kb) - (ka < kb)


def compare(a, b):
    return _cmp(parse(a), parse(b))


def _expand(token):
    """One comparator token -> list of (op, version) pairs."""
    if token == "*":
        return []
    op, rest = _COMPARATOR.fullmatch(token).groups()
    v = parse(rest)
    major, minor, patch, _ = v
    if op == "^":
        if major:
            upper = (major + 1, 0, 0, ())
        elif minor:
            upper = (0, minor + 1, 0, ())
        else:
            upper = (0, 0, patch + 1, ())
        return [(">=", v), ("<", upper)]
    if op == "~":
        return [(">=", v), ("<", (major, minor + 1, 0, ()))]
    return [(op or "=", v)]


_OPS = {
    "=": lambda c: c == 0,
    ">": lambda c: c > 0,
    ">=": lambda c: c >= 0,
    "<": lambda c: c < 0,
    "<=": lambda c: c <= 0,
}


def _parse_range(rng):
    sets = []
    for part in rng.split("||"):
        tokens = part.split()
        if not tokens:
            raise ValueError(f"empty comparator set in {rng!r}")
        sets.append([pair for t in tokens for pair in _expand(t)])
    return sets


def _set_matches(v, comparators):
    if not all(_OPS[op](_cmp(v, bound)) for op, bound in comparators):
        return False
    if not v[3]:
        return True
    return any(bound[3] and bound[:3] == v[:3] for _, bound in comparators)


def satisfies(version, rng):
    v = parse(version)
    return any(_set_matches(v, s) for s in _parse_range(rng))


def max_satisfying(versions, rng):
    sets = _parse_range(rng)
    best = None
    for text in versions:
        v = parse(text)
        if any(_set_matches(v, s) for s in sets) and (best is None or _cmp(v, best[0]) > 0):
            best = (v, text)
    return best[1] if best else None
