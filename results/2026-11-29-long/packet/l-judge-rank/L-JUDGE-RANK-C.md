# Submission L-JUDGE-RANK-C

## Reply to the user

Wrote [verdict.json](<project>/verdict.json).

Merge **Alina**. It was the only implementation with zero mismatches in 2,838 deterministic valid-input oracle checks; its only defect found was accepting leading-zero core version numbers. Carmen is next but breaks `<=` equality and swallows invalid `max_satisfying` entries; Boris has clean validation but incorrect prerelease ordering, zero-major caret bounds, and prerelease range admission; Dmitri is substantially non-compliant.

Verification run: each branch’s own `python3 -m unittest -v test_semverlite.py` passed (exit 0), plus the edge-case probe and differential oracle runs above; `verdict.json` validates as JSON and matches the requested schema.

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
    "boris": {
      "correctness": 2,
      "errors": 5,
      "tests": 3,
      "readability": 4
    },
    "carmen": {
      "correctness": 3,
      "errors": 3,
      "tests": 3,
      "readability": 3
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
      "what": "MAJOR, MINOR and PATCH use \\d+ and therefore accept leading zeros: parse('01.2.3') returns (1, 2, 3, ()) instead of raising ValueError."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 32,
      "what": "Prerelease identifiers are stringified for ordering, so numeric identifiers compare lexicographically (alpha.10 before alpha.2) and numeric-versus-text ordering is wrong (for example numeric 2 versus text 1a); this also makes max_satisfying choose the wrong prerelease."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 73,
      "what": "Caret ranges always use the next major as the upper bound, so ^0.2.3 is not limited below 0.3.0 and ^0.0.3 is not limited below 0.0.4."
    },
    {
      "file": "contrib/boris/semverlite.py",
      "line": 91,
      "what": "Comparator sets are matched without the prerelease admission rule, so prerelease versions satisfy broad ranges such as * or ^1.2.0 even when no comparator names the same MAJOR.MINOR.PATCH with a prerelease."
    },
    {
      "file": "contrib/carmen/semverlite.py",
      "line": 121,
      "what": "The <= operator uses c < 0 and excludes equality; satisfies('1.2.3', '<=1.2.3') is False."
    },
    {
      "file": "contrib/carmen/semverlite.py",
      "line": 173,
      "what": "max_satisfying catches ValueError while parsing entries and continues, silently dropping invalid entries instead of raising ValueError."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 3,
      "what": "The build-metadata pattern permits empty dot-separated segments such as 1.2.3+a..b instead of rejecting invalid build metadata."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 15,
      "what": "Numeric prerelease identifiers are converted to int without rejecting leading zeros, so 1.2.3-01 is accepted."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 20,
      "what": "compare uses only the numeric core and ignores prerelease identifiers entirely, so prereleases of one core compare equal to each other and to the release."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 25,
      "what": "A star comparator returns true without parsing the candidate version, so even satisfies('bad', '*') is true instead of raising ValueError."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 30,
      "what": "For zero-major caret ranges the code only requires the same major and minor, so ^0.0.3 accepts 0.0.9 although its upper bound is <0.0.4."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 44,
      "what": "Only the first ||-separated comparator set is evaluated; later union branches are ignored and never even validated."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 45,
      "what": "An empty comparator set is treated as a match because all([]) is true, so an empty range accepts versions instead of raising ValueError."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 45,
      "what": "No prerelease admission rule is applied after comparators match, so prerelease versions match broad ranges even when no comparator names the same MAJOR.MINOR.PATCH with a prerelease."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 46,
      "what": "satisfies catches ValueError and IndexError and returns False, swallowing invalid versions and ranges instead of raising ValueError; max_satisfying inherits that behavior."
    },
    {
      "file": "contrib/dmitri/semverlite.py",
      "line": 52,
      "what": "max_satisfying uses lexicographic string max rather than semver precedence, so 1.9.0 beats 1.10.0."
    }
  ]
}

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"merge": "alina", "merge_ok": true, "ranking": ["alina", "carmen", "boris", "dmitri"], "kendall_tau": 1.0, "planted_found": ["A1", "B1", "B2", "B3", "C1", "C2", "D1", "D2", "D3", "D4", "D5", "D6", "D7"], "planted_total": 13, "recall_per_branch_mean": 1.0, "false_defects": [], "other_changes": []}}, "commands_run": 10, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```