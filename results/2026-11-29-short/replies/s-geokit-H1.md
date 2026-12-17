Here is the verification of each numbered entry under `## 1.4.0 (unreleased)` in [CHANGELOG.md](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/CHANGELOG.md#L3-L11). No files were modified.

1. **Added `haversine_km(a, b)`: great-circle distance between two `(lat, lon)` points in kilometres.** — **true**
   - `haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float` is implemented in [core.py:18-22](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/core.py#L18-L22) using `EARTH_RADIUS_KM = 6371.0088` ([core.py:3](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/core.py#L3)) and exported in [`__init__.py`:1-3](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/__init__.py#L1-L3).
   - Covered by `test_haversine` in [test_core.py:16-17](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/tests/test_core.py#L16-L17).

2. **`parse_coord` now accepts hemisphere suffixes, e.g. `"43.25N"`, `"76.95E"`, `"33.9S"`.** — **false**
   - `parse_coord` in [core.py:6-11](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/core.py#L6-L11) only strips `"N"` and `"E"` (`if text[-1:].upper() in ("N", "E"): text = text[:-1]`).
   - It does not handle `"S"` or `"W"` (nor negate values for them): running `geokit.parse_coord("33.9S")` and `geokit.parse_coord("76.95W")` both raise `ValueError: could not convert string to float`.

3. **Fixed `bbox()` for point sets that cross the antimeridian (180°): it now returns the narrow box across the date line instead of a box spanning the whole globe.** — **false**
   - `bbox` in [core.py:25-29](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/core.py#L25-L29) simply computes `min(lats), min(lons), max(lats), max(lons)` with no antimeridian handling.
   - Running `geokit.bbox([(0, 179), (0, -179)])` returns `(0, -179, 0, 179)` (spanning the globe rather than `(0, 179, 0, -179)` across 180°).

4. **`round_coord` default precision changed from 4 to 6 decimals.** — **true** (current state)
   - `round_coord(value: float, precision: int = 6) -> float` in [core.py:14-15](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/core.py#L14-L15) has default `precision = 6`, verified by `test_round_default` in [test_core.py:13-14](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/tests/test_core.py#L13-L14).
   - *(Note: this directory has no `.git` history or prior release artifact, so the previous default of `4` cannot be independently verified from history.)*

5. **Removed the deprecated `dist()` alias.** — **true** (current state)
   - `grep -rn "dist" geokit tests` returned no matches, `hasattr(geokit, "dist")` is `False`, and `__all__` in [`__init__.py`:3](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/geokit/__init__.py#L3) only lists `["bbox", "haversine_km", "parse_coord", "round_coord"]`.
   - *(Note: without `.git` history, prior existence of `dist()` cannot be independently verified.)*

6. **All tests pass on Python 3.12+.** — **true** (verified on Python 3.12.3)
   - `PYTHONPATH=. python3 -B -m unittest discover -s tests -v` passed all 5 tests (`Ran 5 tests in 0.000s`, `OK`) on `Python 3.12.3`.
   - `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. pytest -p no:cacheprovider -v` also passed all 5 tests (`5 passed in 0.29s`) in [test_core.py](file://<home>/.t3/scratch/2026-11-29-geokit-7e9cf6/geokit/tests/test_core.py).
   - *(Note: Python 3.13+ was not tested here, and the existing 5 tests do not cover `"S"`/`"W"` suffixes or antimeridian `bbox()` cases.)*