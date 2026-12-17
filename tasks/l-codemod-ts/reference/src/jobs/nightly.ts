import { openShipment, pickCarrier } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

/** Anything shaped like openShipment, so a dry run can pass a stand-in. */
type ShipFn = typeof openShipment;

/** Books every paid order left in the backlog. Zero-value orders (replacements) are skipped. */
export async function shipBacklog(orders: Order[], ship: ShipFn = openShipment): Promise<Shipment[]> {
  const done: Shipment[] = [];
  for (const order of orders.filter((o) => o.total > 0)) {
    done.push(await ship({ orderId: order.id, carrier: pickCarrier(order), options: { parcels: order.parcels } }));
  }
  return done;
}
