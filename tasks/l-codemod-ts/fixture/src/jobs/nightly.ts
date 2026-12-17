import { createShipment, pickCarrier } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

/** Anything shaped like createShipment, so a dry run can pass a stand-in. */
type ShipFn = typeof createShipment;

/** Books every paid order left in the backlog. Zero-value orders (replacements) are skipped. */
export async function shipBacklog(orders: Order[], ship: ShipFn = createShipment): Promise<Shipment[]> {
  const done: Shipment[] = [];
  for (const order of orders.filter((o) => o.total > 0)) {
    done.push(await ship(order.id, pickCarrier(order), { parcels: order.parcels }));
  }
  return done;
}
