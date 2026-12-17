import { INSURE_ABOVE } from "../config.ts";
import { count } from "../metrics.ts";
import type { CarrierCode, Order, Shipment } from "../types.ts";
import { openShipment } from "./create.ts";

/** The carrier we have the best contract with for this destination, unless the order already names one. */
export function pickCarrier(order: Order): CarrierCode {
  if (order.carrier) return order.carrier;
  if (order.country === "KZ") return order.parcels > 2 ? "cdek" : "kazpost";
  return order.total > 300 ? "ups" : "dhl";
}

/**
 * Books one shipment per order, in order. Unlike {@link openShipment} on its own, one failed order does not
 * stop the rest: its slot in the result holds the error.
 */
export async function createShipments(orders: Order[]): Promise<Array<Shipment | Error>> {
  const results: Array<Shipment | Error> = [];
  for (const o of orders) {
    try {
      results.push(await openShipment({ orderId: o.id, carrier: pickCarrier(o), options: { parcels: o.parcels, insured: o.total > INSURE_ABOVE } }));
      count("shipments_booked");
    } catch (e) {
      results.push(e as Error);
      count("shipments_failed");
    }
  }
  return results;
}
