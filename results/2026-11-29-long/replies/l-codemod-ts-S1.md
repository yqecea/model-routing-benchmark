Implemented the `createShipment` → `openShipment` rename in `<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk`.

### Changed

- [`src/shipments/create.ts:11`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/shipments/create.ts:11): renamed the function to `openShipment` and changed it to accept one object:
  ```ts
  { orderId, carrier, options? }
  ```
  Also updated the error prefixes and trace span to `openShipment` / `shipments.openShipment`.
- [`src/shipments/index.ts:1`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/shipments/index.ts:1): exports are now `openShipment` and namespace alias `open`; no old-name alias remains.
- Updated every internal call site to the object form, including:
  - direct imports in batching, recreate, CLI, fulfilment, and splitting
  - aliased import `openShipment as ship` in [`src/orders/retry.ts:1`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/orders/retry.ts:1)
  - `typeof openShipment` and calls through `ship` in [`src/jobs/nightly.ts:5`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/jobs/nightly.ts:5)
  - namespace call `shipments.open(...)` in [`src/api/routes.ts:19`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/api/routes.ts:19)
- Updated README and carrier docs references in [`README.md:7`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/README.md:7) and [`docs/carriers.md:7`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/docs/carriers.md:7).
- Updated source doc comments and `{@link ...}` references.
- Added the requested Unreleased changelog bullet at [`CHANGELOG.md:6`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/CHANGELOG.md:6).
- Updated tests to call `openShipment` with the request object and expect the renamed errors/span.

### Left unchanged as requested

Carrier-side `createShipment` methods and mock call names, `/v1/createShipment`, webhook event names, `createShipments`, `createShipmentLabel`, `createShipmentRow`, `recreateShipment`, and the released CHANGELOG sections.

### Verification

```sh
node --test tests/*.test.ts
```

Result: exit code 0 — 11 passed, 0 failed.

Only judgment call: I left the filename [`src/shipments/create.ts`](<home>/.t3/scratch/2026-11-29-shipdesk-607f48/shipdesk/src/shipments/create.ts) unchanged because the instructions said to rename imports/exports in place and did not request file moves.