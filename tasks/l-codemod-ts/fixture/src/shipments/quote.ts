import type { CarrierCode, Order } from "../types.ts";

const BASE: Record<CarrierCode, number> = { dhl: 14, ups: 16, cdek: 9, kazpost: 6 };

/** Prices a shipment without booking anything; {@link createShipment} is what books. */
export function quoteShipment(order: Order, carrier: CarrierCode): number {
  const perParcel = order.country === "KZ" ? 2 : 4;
  return BASE[carrier] + perParcel * Math.max(1, order.parcels);
}
