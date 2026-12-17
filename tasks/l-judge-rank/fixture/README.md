# semverlite

We need a small version-range helper for the plugin loader (no third-party packages on the
target hosts). Four of us wrote it from the spec below, each in `contrib/<name>/`. We merge one
of them into `semverlite.py` at the root and drop the rest.

## Spec

`parse(text) -> (major, minor, patch, pre)`
- `MAJOR.MINOR.PATCH`, optionally `-PRERELEASE` and `+BUILD`; a leading `v` is allowed.
- MAJOR, MINOR, PATCH are non-negative integers without leading zeros (`0` is fine, `01` is not).
- PRERELEASE is dot-separated identifiers of `[0-9A-Za-z-]`, none empty; all-digit identifiers
  become ints and must not have leading zeros. `pre` is a tuple, `()` when there is none.
- BUILD is dropped. Anything else raises `ValueError`.

`compare(a, b) -> -1 | 0 | 1` for two version strings, by semver precedence:
- major, minor, patch numerically;
- a version with a prerelease is lower than the same version without one (`1.0.0-rc.1 < 1.0.0`);
- prerelease identifiers left to right: numeric ones compare as numbers, others as ASCII text,
  numeric is lower than text, and a shorter list that is a prefix of the other is lower
  (`alpha < alpha.1 < alpha.2 < alpha.10 < beta`);
- BUILD is ignored (`1.0.0+a == 1.0.0+b`).

`satisfies(version, range) -> bool`
- a range is one or more comparator sets joined by `||`; it matches when any set matches;
- a set is comparators separated by spaces, all of which must match;
- comparators: `>V`, `>=V`, `<V`, `<=V`, `=V` or a bare `V` (equal), `*` (anything), and
  - `^V`: `>=V` and below the next change of the left-most non-zero part:
    `^1.2.3` = `<2.0.0`, `^0.2.3` = `<0.3.0`, `^0.0.3` = `<0.0.4`;
  - `~V`: `>=V <MAJOR.(MINOR+1).0`;
- a version with a prerelease matches a set only if some comparator in that set names the same
  MAJOR.MINOR.PATCH with a prerelease (`1.3.0-beta` does not match `^1.2.0`; `1.2.0-rc.2`
  matches `>=1.2.0-rc.1`);
- an invalid version or range raises `ValueError`.

`max_satisfying(versions, range) -> str | None`: the highest version (by `compare`) in the list
that satisfies the range, returned as given; `None` if none does. An invalid entry raises `ValueError`.

## What we look at before merging

1. correctness against the spec above;
2. error handling: invalid input raises `ValueError`, nothing is silently accepted or swallowed;
3. tests: the branch's own tests exercise the spec, not only the happy path;
4. readability: someone else can maintain it.
