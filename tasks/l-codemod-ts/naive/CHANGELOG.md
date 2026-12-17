# Changelog

## Unreleased

- Nightly backlog skips zero-value replacement orders.

## 2.4.0 - 2026-09-30

- `openShipment` accepts `reprint` in its options; `recreateShipment` uses it.
- Added `createShipments` for batches.

## 2.3.0 - 2026-06-12

- Added `shipWithRetry`, which retries `openShipment` on carrier 503s.
- `createShipmentLabel` throws for cancelled shipments.
