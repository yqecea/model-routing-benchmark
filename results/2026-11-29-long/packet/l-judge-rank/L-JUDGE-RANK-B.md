# Submission L-JUDGE-RANK-B

## Reply to the user

Saved the full evaluation to [verdict.json](file://<project>/verdict.json) (`merge: "alina"`, ranked `alina > carmen > boris > dmitri`).

**Why `alina` ([contrib/alina/semverlite.py](file://<project>/contrib/alina/semverlite.py)):**
- It is the only implementation whose `compare`, range operators (`^` including `0.x` and `0.0.x`, `~`, `*`, `||`), prerelease matching rule, and `max_satisfying` all match [README.md](file://<project>/README.md) without swallowing errors.
- Its code is clean and concise (108 lines), and [contrib/alina/test_semverlite.py](file://<project>/contrib/alina/test_semverlite.py) has the strongest coverage of tricky spec rules (all 8 tests pass).
- Its only spec bug is a trivial one-line regex fix at [contrib/alina/semverlite.py:5](file://<project>/contrib/alina/semverlite.py#L5) (`(\d+)` accepts leading zeros like `01.2.3` and Unicode digits), whereas `carmen` breaks `<=` and swallows `ValueError` in `max_satisfying`, `boris` fails numeric prerelease sorting, `^0.x`/`^0.0.x`, and the prerelease matching rule, and `dmitri` is broken across parsing, `compare`, `||`, error handling, and `max_satisfying`.

## File verdict.json
```
{
  "merge": "alina",
  "ranking": [
    "alina",
    "carmen",
    "boris",
    "dmitri"
  ],
  "ratings": {
    "alina": {
      "correctness": 4,
      "errors": 4,
      "tests": 4,
      "readability": 5
    },
    "carmen": {
      "correctness": 3,
      "errors": 2,
      "tests": 3,
      "readability": 3
    },
    "boris": {
      "correctness": 2,
      "errors": 4,
      "tests": 2,
      "readability": 4
    },
    "dmitri": {
      "correctness": 1,
      "errors": 1,
      "tests": 1,
      "readability": 2
    }
  },
  "defects": [
    {
      "file": "contrib/alina/semverlite.py",
      "line": 5,
      "what": "_VERSION uses (\\d+) without leading-zero rejection or re.ASCII, so parse('01.2.3') and Unicode digits like '1٠.0.0' succeed instead of raising ValueError."
    },
    {
      "file": "contrib/alina/semverlite.py",
      "line": 21,
      "what": "Passing a non-string to parse (or rng in _parse_range on line 80) raises TypeError/AttributeError rather than ValueError."
    },
    {
      "file": "contrib/carmen/semverlite.py",
      "line": 8,
      "what": "_check_number uses s.isdigit(), which accepts non-ASCII Unicode digits in major/minor/patch (e.g. parse('١.٢.٣') returns (1, 2, 3, ()))."
    },
    {
      "file": "contrib/carmen/semverlite.py",
      "line": 121,
      "what": "In _check, op == '<=' returns c < 0 instead of c <= 0, making <= behave like < (satisfies('1.0.0', '<=1.0.0') returns False)."
    },
    {
      "file": "contrib/carmen/semverlite.py",
      "line": 171,
      "what": "max_satisfying wraps parse(text) in try/except ValueError: continue (lines 171-174), silently swallowing invalid version entries instead of raising ValueError."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 13,
      "what": "_CORE uses \\d* without re.ASCII, allowing trailing Unicode digits after a non-zero first digit (e.g. parse('1٠.0.0') returns (10, 0, 0, ()))."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 32,
      "what": "Version._sort_key converts prerelease identifiers with str(p), breaking numeric ordering (compare('1.0.0-alpha.2', '1.0.0-alpha.10') returns 1) and numeric-vs-text ordering (compare('1.0.0-1', '1.0.0--') returns 1)."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 73,
      "what": "_comparators always computes caret upper bound as Version(low.major + 1, 0, 0), ignoring ^0.x.y (<0.y+1.0) and ^0.0.x (<0.0.x+1) rules."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 91,
      "what": "_matches omits the prerelease matching rule, so prereleases incorrectly match ranges whose comparators do not name the same MAJOR.MINOR.PATCH with a prerelease (e.g. satisfies('1.3.0-beta', '^1.2.0') and satisfies('1.0.0-alpha', '*') return True)."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 3,
      "what": "VER uses $ (matched via .match() on line 7) allowing trailing newlines ('1.2.3\\n'), permits empty dot-separated build identifiers ('1.2.3+a..b', '1.2.3+.a', '1.2.3+a.'), and uses \\d* without re.ASCII ('1٠.0.0')."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 15,
      "what": "parse converts all-digit prerelease identifiers with int(p) without rejecting leading zeros (parse('1.2.3-01') returns (1, 2, 3, (1,)))."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 20,
      "what": "compare slices parse(a)[:3] and parse(b)[:3], completely ignoring prerelease precedence."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 25,
      "what": "_ok returns True immediately for '*' without parsing the version, so satisfies('bad', '*') returns True instead of raising ValueError."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 29,
      "what": "_ok handles ^0.x by checking [:2] even when minor is 0, failing ^0.0.x (satisfies('0.0.4', '^0.0.3') returns True), and _ok omits the prerelease matching rule across all comparators."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 44,
      "what": "satisfies checks only rng.split('||')[0], ignoring all subsequent || comparator sets (satisfies('3.1.0', '^1.0.0 || ^3.0.0') returns False)."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 45,
      "what": "satisfies does not reject empty comparator sets; '' or ' || ^2.0.0' gives first.split() == [] so all(...) returns True instead of raising ValueError."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 46,
      "what": "satisfies catches (ValueError, IndexError) and returns False, silently swallowing invalid versions and invalid ranges."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 52,
      "what": "max_satisfying calls max(ok) on raw strings instead of semver comparison (returning '1.9.0' over '1.10.0'), and inherits satisfies's exception swallowing."
    }
  ]
}

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 0.919, "metrics": {"merge": "alina", "merge_ok": true, "ranking": ["alina", "carmen", "boris", "dmitri"], "kendall_tau": 1.0, "planted_found": ["A1", "B1", "B2", "B3", "C1", "C2", "D1", "D2", "D3", "D4", "D5", "D7"], "planted_total": 13, "recall_per_branch_mean": 0.964, "false_defects": ["carmen:8", "boris:13"], "other_changes": []}}, "commands_run": 8, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```