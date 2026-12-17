import { createShipments } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

/** One CSV row of the backfill report. */
export function createShipmentRow(result: Shipment | Error, order: Order): string {
  return result instanceof Error ? `${order.id},failed,${result.message}` : `${order.id},${result.carrier},${result.id}`;
}

/** Books the orders of a legacy CSV export (id,total,country,parcels) and returns a CSV report. */
export async function backfill(csv: string): Promise<string> {
  const orders: Order[] = csv
    .trim()
    .split("\n")
    .slice(1)
    .map((line) => {
      const [id, total, country, parcels] = line.split(",");
      return { id, total: Number(total), country, parcels: Number(parcels) };
    });
  const results = await createShipments(orders);
  return ["order,carrier,tracking", ...results.map((r, i) => createShipmentRow(r, orders[i]))].join("\n");
}
