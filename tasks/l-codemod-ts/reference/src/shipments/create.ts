import { clientFor } from "../carriers/registry.ts";
import { withSpan } from "../tracing.ts";
import type { CarrierCode, Shipment, ShipmentOptions } from "../types.ts";

const DEFAULTS = { parcels: 1, insured: false, reprint: false };

export interface ShipmentRequest {
  orderId: string;
  carrier: CarrierCode;
  options?: ShipmentOptions;
}

/**
 * Books a shipment for an order with the given carrier and resolves once the carrier confirms it.
 * Print the label with {@link createShipmentLabel} afterwards.
 */
export async function openShipment({ orderId, carrier, options = {} }: ShipmentRequest): Promise<Shipment> {
  if (!orderId) throw new Error("openShipment: orderId is required");
  if (!carrier) throw new Error("openShipment: carrier is required");
  const opts = { ...DEFAULTS, ...options };
  return withSpan("shipments.openShipment", async () => {
    const receipt = await clientFor(carrier).createShipment({
      reference: orderId,
      parcels: opts.parcels,
      insured: opts.insured,
      reprint: opts.reprint,
    });
    return {
      id: receipt.trackingId,
      orderId,
      carrier,
      parcels: opts.parcels,
      insured: opts.insured,
      status: "booked",
      options: { ...options },
    };
  });
}
