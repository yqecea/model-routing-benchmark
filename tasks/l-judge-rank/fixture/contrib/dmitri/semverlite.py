import re

VER = re.compile(r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def parse(text):
    m = VER.match(text)
    if not m:
        raise ValueError("bad version " + text)
    pre = ()
    if m.group(4):
        parts = m.group(4).split(".")
        if "" in parts:
            raise ValueError("bad version " + text)
        pre = tuple(int(p) if p.isdigit() else p for p in parts)
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), pre


def compare(a, b):
    x, y = parse(a)[:3], parse(b)[:3]
    return (x > y) - (x < y)


def _ok(v, tok):
    if tok == "*":
        return True
    if tok[0] == "^":
        b = parse(tok[1:])
        if b[0] == 0:
            return compare(v, tok[1:]) >= 0 and parse(v)[:2] == b[:2]
        return compare(v, tok[1:]) >= 0 and parse(v)[0] == b[0]
    if tok[0] == "~":
        b = parse(tok[1:])
        return compare(v, tok[1:]) >= 0 and parse(v)[:2] == b[:2]
    for op in (">=", "<=", ">", "<", "="):
        if tok.startswith(op):
            c = compare(v, tok[len(op):])
            return {">=": c >= 0, "<=": c <= 0, ">": c > 0, "<": c < 0, "=": c == 0}[op]
    return compare(v, tok) == 0


def satisfies(version, rng):
    try:
        first = rng.split("||")[0]
        return all(_ok(version, t) for t in first.split())
    except (ValueError, IndexError):
        return False


def max_satisfying(versions, rng):
    ok = [v for v in versions if satisfies(v, rng)]
    return max(ok) if ok else None
