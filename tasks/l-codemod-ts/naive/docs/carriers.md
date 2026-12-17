# Carrier integrations

Each carrier is a `CarrierClient` (`src/carriers/client.ts`). The method names mirror the carriers' own REST APIs,
so `CarrierClient.openShipment(payload)` is a POST to the carrier's `/v1/openShipment` and the carrier later
confirms it with a `openShipment` webhook.

Our own `openShipment` (in `src/shipments/create.ts`) validates the order, opens a
`shipments.openShipment` trace span and then calls `clientFor(carrier).openShipment(...)`.

To add a carrier: implement `CarrierClient`, register it with `setClient`, and add its base URL to `config.ts`.
In tests use `MockCarrierClient`; `MockCarrierClient.openShipment` records every call.
