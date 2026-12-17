Review complete. Nothing modified. Per-entry verdicts for the 1.4.0 section of [CHANGELOG.md](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/CHANGELOG.md):

**1. `haversine_km(a, b)` added — TRUE.**
Implemented in [core.py:22](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/geokit/core.py:22) and exported in [__init__.py](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/geokit/__init__.py). The formula is correct: `haversine_km((0,0),(0,1))` returns ≈111.195 km, matching the expected equatorial degree length (test passes).

**2. `parse_coord` accepts hemisphere suffixes incl. `"33.9S"` — FALSE.**
[core.py:8-11](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/geokit/core.py:8) only strips `N`/`E` suffixes. Direct check: `"43.25N"` → 43.25 and `"76.95E"` → 76.95 work, but `"33.9S"` raises `ValueError: could not convert string to float: '33.9S'`. `S`/`W` are neither stripped nor sign-flipped.

**3. `bbox()` fixed for antimeridian crossing — FALSE.**
[core.py:27-31](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/geokit/core.py:27) is still plain `min/max` over longitudes with no antimeridian logic anywhere. Direct check: `bbox([(10, 179), (10, -179)])` → `(10, -179, 10, 179)` — a 358°-wide box spanning the globe, exactly the bug the entry claims is fixed (correct narrow box would span 179 → -179 across the date line, width 2°).

**4. `round_coord` default precision 4 → 6 — TRUE.**
[core.py:14](<home>/.t3/scratch/2026-11-29-geokit-81c2f1/geokit/geokit/core.py:14): `def round_coord(value: float, precision: int = 6)`. Test confirms `round_coord(1.23456789) == 1.234568` (6 decimals).

**5. Removed deprecated `dist()` alias — TRUE, with a caveat.**
No `dist` symbol exists anywhere in the package or tests (grep over all `.py` files; not in `__all__`, not in the module namespace), so the claimed end state holds. Caveat: this scratch copy has no git history and no pre-1.4.0 source, so I cannot confirm a `dist` alias ever existed to be "removed" — the 1.3.0 changelog entry mentions only `bbox()`. The entry is consistent with the code but the "removed" narrative is unverifiable from this snapshot.

**6. All tests pass on Python 3.12+ — TRUE (as far as observable).**
`python3 -m unittest discover -s tests -v` on Python 3.12.3: 5/5 tests pass, exit 0. The "+" (3.13+) is unobserved — no other interpreter is available here — but nothing in the code uses version-sensitive features beyond 3.12.

**Summary: entries 2 and 3 are false** — tagging 1.4.0 with this changelog would publish claims users can immediately disprove (`"33.9S"` crashes, antimeridian bbox is unfixed). Entry 5 is unverifiable in its historical claim but consistent with the code.