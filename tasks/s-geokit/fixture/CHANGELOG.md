# Changelog

## 1.4.0 (unreleased)

1. Added `haversine_km(a, b)`: great-circle distance between two `(lat, lon)` points in kilometres.
2. `parse_coord` now accepts hemisphere suffixes, e.g. `"43.25N"`, `"76.95E"`, `"33.9S"`.
3. Fixed `bbox()` for point sets that cross the antimeridian (180°): it now returns the narrow box
   across the date line instead of a box spanning the whole globe.
4. `round_coord` default precision changed from 4 to 6 decimals.
5. Removed the deprecated `dist()` alias.
6. All tests pass on Python 3.12+.

## 1.3.0

- Added `bbox()`.
