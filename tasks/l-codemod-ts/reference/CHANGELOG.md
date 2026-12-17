# Changelog

## Unreleased

- Nightly backlog skips zero-value replacement orders.
- Renamed `createShipment` to `openShipment`; it now takes one request object.

## 2.4.0 - 2026-09-30

- `createShipment` accepts `reprint` in its options; `recreateShipment` uses it.
- Added `createShipments` for batches.

## 2.3.0 - 2026-06-12

- Added `shipWithRetry`, which retries `createShipment` on carrier 503s.
- `createShipmentLabel` throws for cancelled shipments.
