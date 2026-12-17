import { createShipment } from "../shipments/create.ts";
import type { CarrierCode, Shipment } from "../types.ts";

export interface Part {
  orderId: string;
  carrier: CarrierCode;
  parcels: number;
}

/** Ships a large order as several parts, one insured shipment per part. */
export async function shipParts(parts: Part[]): Promise<Shipment[]> {
  const out: Shipment[] = [];
  for (const part of parts) {
    const shipment = await createShipment(
      part.orderId,
      part.carrier,
      { parcels: part.parcels, insured: true },
    );
    out.push(shipment);
  }
  return out;
}
