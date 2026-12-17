import { clientFor } from "../carriers/registry.ts";
import { withSpan } from "../tracing.ts";
import type { CarrierCode, Shipment, ShipmentOptions } from "../types.ts";

const DEFAULTS = { parcels: 1, insured: false, reprint: false };

/**
 * Books a shipment for an order with the given carrier and resolves once the carrier confirms it.
 * Print the label with {@link createShipmentLabel} afterwards.
 */
export async function createShipment(
  orderId: string,
  carrier: CarrierCode,
  options: ShipmentOptions = {},
): Promise<Shipment> {
  if (!orderId) throw new Error("createShipment: orderId is required");
  if (!carrier) throw new Error("createShipment: carrier is required");
  const opts = { ...DEFAULTS, ...options };
  return withSpan("shipments.createShipment", async () => {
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
