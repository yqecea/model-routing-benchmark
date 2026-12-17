## 1.4.0 changelog audit

1. **True** — `haversine_km(a, b)` exists, is exported, and implements the standard haversine formula using `(lat, lon)` radians. Probe: `haversine_km((0, 0), (0, 1)) = 111.1950802335329 km`. [core.py:18-22](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/core.py) [__init__.py:1-3](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/__init__.py)

2. **False** — `parse_coord` only strips `N` and `E`; it has no `S`/`W` handling and does not negate southern/western hemispheres. Probe: `parse_coord("43.25N") = 43.25`, `parse_coord("76.95E") = 76.95`, but `parse_coord("33.9S")` raises `ValueError`. [core.py:6-11](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/core.py)

3. **False** — `bbox()` still uses plain `min(lons)`/`max(lons)` with no antimeridian logic. Probe: `bbox([(10, 170), (12, -170)]) = (10, -170, 12, 170)`, a 340° box rather than the narrow 20° box across the date line. [core.py:25-29](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/core.py)

4. **True** — `round_coord` declares `precision: int = 6`; probe: `round_coord(1.23456789) = 1.234568`. [core.py:14-15](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/core.py)

5. **True** — no `dist` implementation or export remains. `rg '\bdist\b'` found only the changelog entry itself, and `hasattr(geokit, "dist")` is `False`. [__init__.py:1-3](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/geokit/__init__.py)

6. **True for Python 3.12.3, with a scope caveat** — `python3 -m unittest discover -s tests -v` exited 0: 5 tests ran and passed under Python 3.12.3. Only Python 3.12 is installed here, so I could not independently demonstrate the `3.12+` claim on 3.13 or later. [test_core.py](file://<home>/.t3/scratch/2026-11-29-geokit-3bfa48/geokit/tests/test_core.py)

No files were modified.