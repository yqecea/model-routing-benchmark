# semverlite - written against the README spec
import re


def _check_number(s, what):
    if s == "":
        raise ValueError("empty " + what)
    if not s.isdigit():
        raise ValueError("bad " + what + ": " + s)
    if len(s) > 1 and s[0] == "0":
        raise ValueError("leading zero in " + what + ": " + s)
    return int(s)


def parse(text):
    if not isinstance(text, str) or text == "":
        raise ValueError("empty version")
    s = text
    if s[0] == "v":
        s = s[1:]
    # cut off build metadata
    build = None
    if "+" in s:
        s, build = s.split("+", 1)
        if build == "" or not all(re.fullmatch(r"[0-9A-Za-z-]+", b) for b in build.split(".")):
            raise ValueError("bad build metadata: " + text)
    # cut off prerelease
    pre = ()
    if "-" in s:
        s, pre_text = s.split("-", 1)
        pre_list = []
        for ident in pre_text.split("."):
            if ident == "":
                raise ValueError("empty prerelease identifier: " + text)
            if not re.fullmatch(r"[0-9A-Za-z-]+", ident):
                raise ValueError("bad prerelease identifier: " + text)
            if ident.isdigit():
                pre_list.append(_check_number(ident, "prerelease identifier"))
            else:
                pre_list.append(ident)
        pre = tuple(pre_list)
    nums = s.split(".")
    if len(nums) != 3:
        raise ValueError("need MAJOR.MINOR.PATCH: " + text)
    major = _check_number(nums[0], "major")
    minor = _check_number(nums[1], "minor")
    patch = _check_number(nums[2], "patch")
    return (major, minor, patch, pre)


def _compare_pre(pa, pb):
    if pa == () and pb == ():
        return 0
    if pa == ():
        return 1
    if pb == ():
        return -1
    i = 0
    while i < len(pa) and i < len(pb):
        a = pa[i]
        b = pb[i]
        if isinstance(a, int) and isinstance(b, int):
            if a != b:
                return -1 if a < b else 1
        elif isinstance(a, int):
            return -1
        elif isinstance(b, int):
            return 1
        else:
            if a != b:
                return -1 if a < b else 1
        i = i + 1
    if len(pa) == len(pb):
        return 0
    return -1 if len(pa) < len(pb) else 1


def _compare_parsed(va, vb):
    for i in range(3):
        if va[i] != vb[i]:
            return -1 if va[i] < vb[i] else 1
    return _compare_pre(va[3], vb[3])


def compare(a, b):
    return _compare_parsed(parse(a), parse(b))


def _comparators_for(token):
    if token == "*":
        return []
    if token.startswith("^"):
        v = parse(token[1:])
        if v[0] > 0:
            upper = (v[0] + 1, 0, 0, ())
        elif v[1] > 0:
            upper = (0, v[1] + 1, 0, ())
        else:
            upper = (0, 0, v[2] + 1, ())
        return [(">=", v), ("<", upper)]
    if token.startswith("~"):
        v = parse(token[1:])
        return [(">=", v), ("<", (v[0], v[1] + 1, 0, ()))]
    if token.startswith(">="):
        return [(">=", parse(token[2:]))]
    if token.startswith("<="):
        return [("<=", parse(token[2:]))]
    if token.startswith(">"):
        return [(">", parse(token[1:]))]
    if token.startswith("<"):
        return [("<", parse(token[1:]))]
    if token.startswith("="):
        return [("=", parse(token[1:]))]
    return [("=", parse(token))]


def _check(op, c):
    if op == ">=":
        return c >= 0
    if op == "<=":
        return c < 0
    if op == ">":
        return c > 0
    if op == "<":
        return c < 0
    if op == "=":
        return c == 0
    raise ValueError("unknown operator " + op)


def _parse_range(rng):
    result = []
    for part in rng.split("||"):
        tokens = part.split()
        if len(tokens) == 0:
            raise ValueError("empty set in range: " + rng)
        comps = []
        for t in tokens:
            comps.extend(_comparators_for(t))
        result.append(comps)
    return result


def _matches_set(v, comps):
    for op, bound in comps:
        if not _check(op, _compare_parsed(v, bound)):
            return False
    if v[3] != ():
        found = False
        for op, bound in comps:
            if bound[3] != () and bound[0:3] == v[0:3]:
                found = True
        if not found:
            return False
    return True


def satisfies(version, rng):
    v = parse(version)
    for comps in _parse_range(rng):
        if _matches_set(v, comps):
            return True
    return False


def max_satisfying(versions, rng):
    sets = _parse_range(rng)
    best = None
    best_text = None
    for text in versions:
        try:
            v = parse(text)
        except ValueError:
            continue
        ok = False
        for comps in sets:
            if _matches_set(v, comps):
                ok = True
        if ok:
            if best is None or _compare_parsed(v, best) > 0:
                best = v
                best_text = text
    return best_text
