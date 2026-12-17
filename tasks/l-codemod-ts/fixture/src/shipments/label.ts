import type { Shipment } from "../types.ts";

/** The printable label for a booked shipment. Call it after {@link createShipment} resolves. */
export function createShipmentLabel(shipment: Shipment): string {
  if (shipment.status !== "booked") throw new Error(`shipment ${shipment.id} is ${shipment.status}`);
  return `https://labels.example/${shipment.carrier}/${shipment.id}.pdf`;
}
