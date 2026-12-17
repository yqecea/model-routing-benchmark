Goal: rename shipdesk’s own `createShipment` API to `openShipment` with one request object. Done.

### What changed

- [src/shipments/create.ts:11](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/shipments/create.ts:11) now exports `openShipment({ orderId, carrier, options? })`. Its error prefixes and trace span are now `openShipment` and `shipments.openShipment`. The carrier client call remains `createShipment`.
- [src/shipments/index.ts:1](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/shipments/index.ts:1) now exports `openShipment` and the namespace alias `open`. [src/index.ts:1](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/index.ts:1) exports `openShipment`.
- Converted every call form:
  - Namespace call: [src/api/routes.ts:19](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/api/routes.ts:19)
  - Import alias: [src/orders/retry.ts:14](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/orders/retry.ts:14)
  - `typeof` function value: [src/jobs/nightly.ts:5](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/jobs/nightly.ts:5)
  - CLI, fulfilment, split, batch, and recreate callers, for example [src/orders/fulfil.ts:12](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/orders/fulfil.ts:12) and [src/shipments/recreate.ts:8](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/src/shipments/recreate.ts:8)
- Used object shorthand only where the original argument was exactly `orderId`, `carrier`, or `options`.
- Updated README usage, carrier docs, JSDoc references, type docs, tests, error expectations, and span expectations. Examples: [README.md:9](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/README.md:9), [docs/carriers.md:7](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/docs/carriers.md:7), [tests/create.test.ts:9](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/tests/create.test.ts:9).
- Added the requested Unreleased bullet at [CHANGELOG.md:6](<home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk/CHANGELOG.md:6).

### Left unchanged

`createShipments`, `createShipmentLabel`, `createShipmentRow`, `recreateShipment`, carrier client methods, `/v1/createShipment`, webhook event names, and released changelog sections.

### Verification

`cd <home>/.t3/scratch/2026-11-29-shipdesk-b8746d/shipdesk && node --test tests/*.test.ts`

Exit 0. 11 passed, 0 failed.

### Choices and uncertainties

Nothing unresolved. I left the file name `src/shipments/create.ts` unchanged because the request renamed the function, not the file. I also left `shipWithRetry`’s public three-argument signature unchanged because only `createShipment` was in scope.

Principles applied: Build the Lever, using `/tmp/open_shipment_codemod.py` for the sweep. Migrate Callers Then Delete Legacy APIs, with no old-name compatibility export. Laziness Protocol, leaving unrelated names and files untouched. Type System Discipline, typing the single request object at the function boundary. Prove It Works, verified with the requested test command.