Done.

### What changed

- Expanded [fulfil/settings.py:53](<home>/.t3/scratch/2026-11-29-fulfil-eedf4c/fulfil/fulfil/settings.py:53) into typed frozen dataclasses for every section: pricing, tax, discounts, shipping, carriers, packing, inventory, labels, notify, retry, returns, and warehouse.
- `load_settings` now merges `FULFIL_*` overrides and coerces strings, booleans, numbers, comma-separated lists, nested mappings, and carrier sections once at the boundary: [fulfil/settings.py:154](<home>/.t3/scratch/2026-11-29-fulfil-eedf4c/fulfil/fulfil/settings.py:154).
- Every business module now consumes `Settings` instead of raw config mappings. The public backend signatures in [fulfil/api.py:24](<home>/.t3/scratch/2026-11-29-fulfil-eedf4c/fulfil/fulfil/api.py:24) remain unchanged.
- `fulfil/legacy_config.py` is deleted; there is no remaining `cfg_get` compatibility wrapper.
- Updated the stale migration note in [README.md:11](<home>/.t3/scratch/2026-11-29-fulfil-eedf4c/fulfil/README.md:11).
- Added regression coverage for environment-string overrides across all sections, conditional webhook configuration, typed defaults, and rounding in [tests/test_api.py:105](<home>/.t3/scratch/2026-11-29-fulfil-eedf4c/fulfil/tests/test_api.py:105).

### Verification

All commands exited `0`:

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests` — 12 tests passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 /tmp/compare_fulfil_oracle.py` — 20 targeted behavior scenarios identical to the pre-migration implementation.
- `python3 /tmp/fuzz_compare_fulfil.py` — 75 deterministic randomized valid configurations, zero differences from the old implementation.
- `config.example.json` loads successfully into typed settings.

### Tricky parts found

- The partially migrated `PricingSettings` had `rounding="half_even"`, while the live legacy behavior defaulted to `"half_up"`. I preserved the real behavior and added a regression test.
- `notify.webhook_url` is only required when notifications are enabled. It therefore cannot be an unconditionally required typed field; the check remains at notification creation.
- Existing environment merging lowercases every path segment. Consequently, dynamic uppercase keys such as tax-rate countries or discount codes cannot effectively be introduced through `FULFIL_TAX__RATES__AT` or similar variables, because lookups expect uppercase keys. I preserved that pre-existing behavior rather than silently changing compatibility.
- Operation-specific validation such as invalid rounding modes and invalid restocking percentages remains at the point of use; malformed typed values are otherwise rejected when settings are parsed at the boundary.