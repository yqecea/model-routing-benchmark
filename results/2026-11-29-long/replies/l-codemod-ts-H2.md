Renamed `createShipment` to `openShipment` and updated its signature to accept a single `{ orderId, carrier, options? }` request object across `<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk`.

### Changes
- **Definition & exports**
  - [create.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/create.ts): Renamed `createShipment` to `openShipment` taking `{ orderId, carrier, options = {} }`, updated validation errors to `openShipment: orderId is required` and `openShipment: carrier is required`, and updated the span name to `shipments.openShipment` (leaving `clientFor(carrier).createShipment(...)` untouched).
  - [index.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/index.ts): Updated export to `export { openShipment, openShipment as open } from "./create.ts";`.
  - [index.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/index.ts): Replaced `createShipment` with `openShipment` in place.
- **Call sites & type references**
  - [batch.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/batch.ts), [recreate.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/recreate.ts), [routes.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/api/routes.ts) (`shipments.open(...)`), [cli.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/cli.ts), [nightly.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/jobs/nightly.ts) (`typeof openShipment`, default param, and `ship(...)` call), [fulfil.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/orders/fulfil.ts), [split.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/orders/split.ts), and [retry.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/orders/retry.ts) (kept local alias `ship`).
- **Comments, docs, and changelog**
  - [types.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/types.ts), [label.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/label.ts), [quote.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/quote.ts), [README.md](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/README.md), and [carriers.md](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/docs/carriers.md).
  - [CHANGELOG.md](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/CHANGELOG.md): Added `- Renamed \`createShipment\` to \`openShipment\`; it now takes one request object.` as the last bullet under `## Unreleased`, leaving released sections unchanged.
- **Tests**
  - [create.test.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/tests/create.test.ts) and [orders.test.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/tests/orders.test.ts): Updated `openShipment` calls, `shipments.openShipment` span assertion, and `openShipment:` error message assertions.

### Left untouched (per rules)
- `createShipments`, `createShipmentLabel`, `createShipmentRow`, `recreateShipment`
- `CarrierClient.createShipment`, `HttpCarrierClient.createShipment`, `MockCarrierClient.createShipment`, `/v1/createShipment`, and webhook types `createShipment` / `createShipment.failed`
- Released sections of `CHANGELOG.md`

### Verification & Notes
- Ran `node --test tests/*.test.ts` after the final edits: 11 passed, 0 failed (`exit code 0`).
- **Uncertainties / assumptions**:
  - Kept the filenames [src/shipments/create.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/src/shipments/create.ts) and [tests/create.test.ts](file://<home>/.t3/scratch/2026-11-29-shipdesk-43344a/shipdesk/tests/create.test.ts) unchanged (matching the existing `src/shipments/create.ts` reference in `docs/carriers.md` and "in place" import/export rules).
  - Typed the `openShipment` parameter inline rather than adding a new exported request interface.
  - Note: No separate TypeScript compiler (`tsc`) check was requested or run; Node executed the `.ts` files directly during `node --test`.