# Carrier integrations

Each carrier is a `CarrierClient` (`src/carriers/client.ts`). The method names mirror the carriers' own REST APIs,
so `CarrierClient.createShipment(payload)` is a POST to the carrier's `/v1/createShipment` and the carrier later
confirms it with a `createShipment` webhook.

Our own `createShipment` (in `src/shipments/create.ts`) validates the order, opens a
`shipments.createShipment` trace span and then calls `clientFor(carrier).createShipment(...)`.

To add a carrier: implement `CarrierClient`, register it with `setClient`, and add its base URL to `config.ts`.
In tests use `MockCarrierClient`; `MockCarrierClient.createShipment` records every call.
