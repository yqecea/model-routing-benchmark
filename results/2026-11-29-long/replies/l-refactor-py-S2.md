Finished the typed-settings migration in `<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil`. The public API signatures are unchanged, every module now consumes typed settings, and [legacy_config.py](<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil/fulfil/legacy_config.py) is deleted with no compatibility wrapper.

### What changed

- [settings.py](<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil/fulfil/settings.py) now owns the full configuration boundary. It merges `FULFIL_*` overrides, parses every section into frozen dataclasses, coerces environment strings, handles comma-separated lists, parses discount/tax maps, and supports arbitrary carriers.
- [api.py](<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil/fulfil/api.py) loads settings once per public call. `refund` now reuses that one parse instead of parsing through `quote` and again for returns.
- Each module receives only the section it uses. For example `packing` gets `PackingSettings`, `inventory` gets `InventorySettings`, and monetary helpers receive `PricingSettings`.
- Removed one-caller config wrappers such as `pricing.currency`, `tax.prices_include_vat`, and `packing.box_sizes`.
- [README.md](<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil/README.md) now describes the finished design.
- [test_api.py](<home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil/tests/test_api.py) grew from 9 to 18 tests, mostly public API characterization tests.

I considered passing the whole `Settings` object into every module. I chose section objects instead because each function’s dependencies are explicit and modules cannot accidentally couple to unrelated configuration.

### Tricky compatibility points

- The unfinished typed settings had `pricing.rounding` defaulting to `half_even`, but the live legacy behavior was `half_up`. I kept `half_up`; the new half-cent test catches this.
- `notify.webhook_url` is required only when notifications are enabled. Disabled notifications without a webhook still work, and enabled notifications without one still raise `ConfigError("missing config key notify.webhook_url")`.
- Environment merging lowercases the whole key path. Consequently `FULFIL_DISCOUNTS__CODES__WELCOME10` and `FULFIL_TAX__RATES__AT` create lowercase map keys that the uppercase lookups never use. I preserved that existing behavior. Carrier overrides such as `FULFIL_CARRIERS__DHL__SURCHARGE` do work because carrier names are not uppercased.
- Typed parse-once configuration is necessarily stricter than dotted lazy lookups for malformed data in unused sections. Schema-shaped configs behave identically. Malformed section shapes or invalid unused values can now fail at the configuration boundary instead of remaining unread.

### Verification

- `cd <home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests`  
  Exit 0. 18 tests passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 /tmp/fulfil_equivalence.py /tmp/fulfil-baseline-c6ed36 <home>/.t3/scratch/2026-11-29-fulfil-c6ed36/fulfil`  
  Exit 0. Compared 146 cases with 0 mismatches. Those 146 comprise 48 config/order/API matrix cases, 16 all-environment-string cases, 2 conditional-webhook cases, 20 deterministic valid-config cases, and 60 deterministic string/environment combinations.
- Direct smoke run against `config.example.json` exited 0 and exercised all four public APIs. It produced the expected quote total `58.55`, successful plan, one dispatch message, and refund amount `9.90`.
- A direct import probe confirmed `fulfil.legacy_config` no longer imports.

Principles applied. Model the Domain and Foundational Thinking shaped the section dataclasses. Boundary Discipline and Type System Discipline put parsing in `load_settings`. Migrate Callers Then Delete Legacy APIs drove the same-wave removal. Test Behavior Not Implementation and Prove It Works shaped the public API pin and equivalence harness. Laziness Protocol and Minimize Reader Load led to removing the pass-through wrappers.
