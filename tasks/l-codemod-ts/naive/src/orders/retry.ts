import { openShipment as ship } from "../shipments/create.ts";
import type { CarrierCode, Shipment, ShipmentOptions } from "../types.ts";

/** Books again when the carrier is briefly unavailable (HTTP 503 from its /v1/openShipment endpoint). */
export async function shipWithRetry(
  orderId: string,
  carrier: CarrierCode,
  options: ShipmentOptions = {},
  attempts = 3,
): Promise<Shipment> {
  let last: unknown;
  for (let i = 0; i < attempts; i++) {
    try {
      return await ship({ orderId: orderId, carrier: carrier, options: options });
    } catch (e) {
      last = e;
      if (!String(e).includes("503")) break;
    }
  }
  throw last;
}
