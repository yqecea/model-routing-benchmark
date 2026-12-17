import { createShipment, createShipmentLabel, pickCarrier } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

export interface Fulfilment {
  shipment: Shipment;
  label: string;
}

/** Ships a paid order: picks the carrier, books it with createShipment and prints the label. */
export async function fulfilOrder(order: Order): Promise<Fulfilment> {
  const carrier = pickCarrier(order);
  const shipment = await createShipment(order.id, carrier);
  return { shipment, label: createShipmentLabel(shipment) };
}
