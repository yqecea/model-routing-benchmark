# fulfil

Order fulfilment helpers used by the shop backend: price quotes, pick and pack plans, dispatch
(labels, customer notifications, webhook retries) and refunds. Pure Python, standard library only.

The backend calls only the functions in `fulfil/api.py`. Each takes the raw config dict (loaded from
`fulfil.yaml`, see `config.example.json` for every key) and the process environment, where
`FULFIL_<SECTION>__<KEY>=value` overrides a key (`FULFIL_PRICING__CURRENCY=CHF`). Values from the
environment are strings, so every reader has to accept `"40"` for 40 and `"yes"`/`"no"` for booleans.

## Configuration code

Config used to be read with dotted-key lookups (`cfg_get(cfg, "warehouse.max_batch", 25, int)` in
`legacy_config.py`). We started moving to typed settings (`settings.py`: frozen dataclasses parsed once
by `load_settings`); `shipping.py` and `picking.py` already use them, the rest still use `cfg_get`.

Tests: `python3 -m unittest discover -s tests`
