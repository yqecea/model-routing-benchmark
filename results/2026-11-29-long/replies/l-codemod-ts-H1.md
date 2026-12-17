Renamed `createShipment` to `openShipment` across `<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk` and updated its signature to take `{ orderId, carrier, options? }`.

### Changes

- **Core function & exports**
  - [src/shipments/create.ts:11-23](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/create.ts#L11-L23): Renamed `createShipment` to `openShipment` taking `{ orderId, carrier, options = {} }`, updated error prefixes to `"openShipment: ..."`, and updated the trace span name to `"shipments.openShipment"`.
  - [src/shipments/index.ts:1](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/index.ts#L1): Renamed exports in place to `export { openShipment, openShipment as open } from "./create.ts";` (no wrapper/alias for the old name).
  - [src/index.ts:1](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/index.ts#L1): Updated re-export from `createShipment` to `openShipment` in place.
- **Callers & type references**
  - [src/shipments/batch.ts:4-21](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/batch.ts#L4-L21): Updated import, `{@link openShipment}` doc comment, and call site.
  - [src/shipments/recreate.ts:3-8](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/recreate.ts#L3-L8): Updated import and call site.
  - [src/api/routes.ts:19](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/api/routes.ts#L19): Updated `shipments.create(...)` to `shipments.open({ orderId: body.orderId, carrier: body.carrier, options: body.options })`.
  - [src/cli.ts:1-16](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/cli.ts#L1-L16): Updated import and call site using `{ orderId, carrier: carrier as CarrierCode, options: ... }`.
  - [src/jobs/nightly.ts:1-12](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/jobs/nightly.ts#L1-L12): Updated import, doc comment, `typeof openShipment`, default parameter `ship: ShipFn = openShipment`, and `ship({ ... })` call.
  - [src/orders/fulfil.ts:1-12](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/orders/fulfil.ts#L1-L12): Updated import, doc comment, and call using `{ orderId: order.id, carrier }`.
  - [src/orders/retry.ts:1-14](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/orders/retry.ts#L1-L14): Kept local alias `openShipment as ship` and updated call to `ship({ orderId, carrier, options })`.
  - [src/orders/split.ts:1-18](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/orders/split.ts#L1-L18): Updated import and call site.
- **Doc comments, docs & changelog**
  - [src/shipments/label.ts:3](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/label.ts#L3), [src/shipments/quote.ts:5](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/shipments/quote.ts#L5), [src/types.ts:27](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/src/types.ts#L27): Updated `{@link createShipment}` references to `{@link openShipment}` while preserving `CarrierClient.createShipment`.
  - [README.md:7-9](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/README.md#L7-L9) & [docs/carriers.md:7-8](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/docs/carriers.md#L7-L8): Updated `openShipment` example/description and `shipments.openShipment` span name, leaving carrier client/webhook/endpoint references intact.
  - [CHANGELOG.md:6](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/CHANGELOG.md#L6): Added `- Renamed \`createShipment\` to \`openShipment\`; it now takes one request object.` under `## Unreleased`, leaving released sections unchanged.
- **Tests**
  - [tests/create.test.ts:3-31](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/tests/create.test.ts#L3-L31) & [tests/orders.test.ts:53](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/tests/orders.test.ts#L53): Updated imports, `openShipment(...)` calls, `shipments.openShipment` span assertion, and `"openShipment: ..."` error message assertions.

### Left Untouched
- `createShipments`, `createShipmentLabel`, `createShipmentRow`, and `recreateShipment`.
- `CarrierClient.createShipment`, `HttpCarrierClient.createShipment`, `MockCarrierClient.createShipment`, `/v1/createShipment`, webhook event types `"createShipment"` and `"createShipment.failed"`, and released sections in [CHANGELOG.md](file://<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk/CHANGELOG.md).

### Verification
- `node --test tests/*.test.ts` (run in `<home>/.t3/scratch/2026-11-29-shipdesk-5ec464/shipdesk`): exited `0`, 11/11 tests passed.
- `tsc --noEmit --target esnext --module nodenext --moduleResolution nodenext --allowImportingTsExtensions --strict --skipLibCheck src/**/*.ts src/*.ts tests/*.ts`: 0 errors in `src/` (6 `TS2307` errors in `tests/*.test.ts` only for `node:assert/strict` and `node:test` because `@types/node` is not installed).