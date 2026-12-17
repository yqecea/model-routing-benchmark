import * as shipments from "../shipments/index.ts";
import type { CarrierCode, Order, ShipmentOptions } from "../types.ts";

export interface ApiRequest {
  method: string;
  path: string;
  body: unknown;
}

export interface ApiResponse {
  status: number;
  body: unknown;
}

export async function handle(req: ApiRequest): Promise<ApiResponse> {
  if (req.method === "POST" && req.path === "/shipments") {
    const body = req.body as { orderId: string; carrier: CarrierCode; options?: ShipmentOptions };
    try {
      const shipment = await shipments.open({ orderId: body.orderId, carrier: body.carrier, options: body.options });
      return { status: 201, body: shipment };
    } catch (e) {
      return { status: 422, body: { error: (e as Error).message } };
    }
  }
  if (req.method === "POST" && req.path === "/shipments/batch") {
    const { orders } = req.body as { orders: Order[] };
    const results = await shipments.createShipments(orders);
    return { status: 200, body: results.map((r) => (r instanceof Error ? { error: r.message } : r)) };
  }
  return { status: 404, body: { error: "not found" } };
}
