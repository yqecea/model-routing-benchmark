# shipdesk

Books shipments with our carriers (DHL, UPS, CDEK, Kazpost) for paid orders, prints labels, and runs the
nightly backlog. Node 26 runs the TypeScript directly; there is no build step and no dependencies.

```ts
import { openShipment, createShipmentLabel } from "./src/index.ts";

const shipment = await openShipment({ orderId: order.id, carrier: "dhl", options: { parcels: 2 } });
console.log(createShipmentLabel(shipment));
```

`createShipments(orders)` books many orders and keeps going past failures. `recreateShipment(shipment)` cancels
and books again. Carrier integrations are described in [docs/carriers.md](docs/carriers.md).

Tests: `node --test tests/*.test.ts`
