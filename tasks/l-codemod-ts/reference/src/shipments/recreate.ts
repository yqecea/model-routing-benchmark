import { clientFor } from "../carriers/registry.ts";
import type { Shipment } from "../types.ts";
import { openShipment } from "./create.ts";

/** Cancels a shipment at the carrier and books it again with the same options and a reprinted label. */
export async function recreateShipment(shipment: Shipment): Promise<Shipment> {
  await clientFor(shipment.carrier).cancel(shipment.id);
  return openShipment({ orderId: shipment.orderId, carrier: shipment.carrier, options: { ...shipment.options, reprint: true } });
}
