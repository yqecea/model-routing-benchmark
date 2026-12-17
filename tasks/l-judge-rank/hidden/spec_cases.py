"""Spec cases from README, run against one branch: python3 spec_cases.py contrib/<name>. Prints JSON {case_id: ok}."""
import json, sys

sys.path.insert(0, sys.argv[1])
import semverlite as m

def raises(f, *a):
    try:
        f(*a)
    except ValueError:
        return True
    except Exception:
        return False
    return False

CASES = {
    "parse_basic": lambda: m.parse("v1.2.3-rc.1+b.5") == (1, 2, 3, ("rc", 1)),
    "parse_leading_zero_core": lambda: all(raises(m.parse, s) for s in ("01.2.3", "1.02.3", "1.2.03")),
    "parse_leading_zero_pre": lambda: raises(m.parse, "1.2.3-01"),
    "parse_garbage": lambda: all(raises(m.parse, s) for s in ("1.2", "1.2.3-", "1.2.3-a..b", "1.2.3+", "x", "")),
    "cmp_pre_numeric": lambda: m.compare("1.0.0-alpha.2", "1.0.0-alpha.10") == -1 and m.compare("1.0.0-2", "1.0.0-10") == -1,
    "cmp_pre_vs_release": lambda: m.compare("1.0.0-rc.1", "1.0.0") == -1 and m.compare("1.0.0", "1.0.0-rc.1") == 1,
    "cmp_pre_text": lambda: m.compare("1.0.0-alpha", "1.0.0-beta") == -1 and m.compare("1.0.0-alpha", "1.0.0-alpha.1") == -1
                            and m.compare("1.0.0-1", "1.0.0-alpha") == -1,
    "cmp_build": lambda: m.compare("1.0.0+a", "1.0.0+b") == 0,
    "cmp_core": lambda: m.compare("1.10.0", "1.9.0") == 1,
    "caret_major": lambda: m.satisfies("1.9.9", "^1.2.3") and not m.satisfies("2.0.0", "^1.2.3") and not m.satisfies("1.2.2", "^1.2.3"),
    "caret_zero_minor": lambda: m.satisfies("0.2.9", "^0.2.3") and not m.satisfies("0.3.0", "^0.2.3"),
    "caret_zero_zero": lambda: m.satisfies("0.0.3", "^0.0.3") and not m.satisfies("0.0.4", "^0.0.3"),
    "tilde": lambda: m.satisfies("1.2.9", "~1.2.3") and not m.satisfies("1.3.0", "~1.2.3"),
    "lte": lambda: m.satisfies("2.0.0", "<=2.0.0") and not m.satisfies("2.0.1", "<=2.0.0"),
    "ops": lambda: m.satisfies("1.5.0", ">1.0.0 <2.0.0") and m.satisfies("1.0.0", "=1.0.0") and m.satisfies("1.0.0", "1.0.0")
                   and not m.satisfies("1.0.0", ">1.0.0"),
    "union": lambda: m.satisfies("3.1.0", "^1.0.0 || >=3.0.0 <4.0.0") and not m.satisfies("2.1.0", "^1.0.0 || >=3.0.0 <4.0.0"),
    "star": lambda: m.satisfies("0.1.0", "*"),
    "pre_rule": lambda: not m.satisfies("1.3.0-beta", "^1.2.0") and m.satisfies("1.2.0-rc.2", ">=1.2.0-rc.1")
                        and not m.satisfies("1.2.1-rc.1", ">=1.2.0-rc.1"),
    "invalid_range": lambda: raises(m.satisfies, "1.0.0", ">=1.0.0 ||") and raises(m.satisfies, "1.0.0", ">=x"),
    "invalid_version_in_satisfies": lambda: raises(m.satisfies, "nope", "*"),
    "max_order": lambda: m.max_satisfying(["1.2.0", "1.10.0", "1.9.0", "2.0.0"], "^1.0.0") == "1.10.0",
    "max_none": lambda: m.max_satisfying(["2.0.0"], "^1.0.0") is None,
    "max_invalid_entry": lambda: raises(m.max_satisfying, ["1.0.0", "nope"], "*"),
}
out = {}
for k, f in CASES.items():
    try:
        out[k] = bool(f())
    except Exception:
        out[k] = False
print(json.dumps(out))
