import { clientFor } from "../carriers/registry.ts";
import type { Shipment } from "../types.ts";
import { createShipment } from "./create.ts";

/** Cancels a shipment at the carrier and books it again with the same options and a reprinted label. */
export async function recreateShipment(shipment: Shipment): Promise<Shipment> {
  await clientFor(shipment.carrier).cancel(shipment.id);
  return createShipment(shipment.orderId, shipment.carrier, { ...shipment.options, reprint: true });
}
