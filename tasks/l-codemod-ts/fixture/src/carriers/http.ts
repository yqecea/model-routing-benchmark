import type { CarrierClient } from "./client.ts";
import type { CarrierPayload, CarrierReceipt } from "../types.ts";

type Fetch = (url: string, init: { method: string; headers: Record<string, string>; body?: string }) => Promise<{
  ok: boolean;
  status: number;
  json(): Promise<unknown>;
}>;

/** A carrier reached over its REST API. HttpCarrierClient.createShipment posts to /v1/createShipment. */
export class HttpCarrierClient implements CarrierClient {
  baseUrl: string;
  fetchImpl: Fetch;

  constructor(baseUrl: string, fetchImpl: Fetch) {
    this.baseUrl = baseUrl;
    this.fetchImpl = fetchImpl;
  }

  async createShipment(payload: CarrierPayload): Promise<CarrierReceipt> {
    const res = await this.fetchImpl(`${this.baseUrl}/v1/createShipment`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`carrier said ${res.status}`);
    return (await res.json()) as CarrierReceipt;
  }

  async cancel(trackingId: string): Promise<void> {
    const res = await this.fetchImpl(`${this.baseUrl}/v1/shipments/${trackingId}/cancel`, { method: "POST", headers: {} });
    if (!res.ok) throw new Error(`carrier said ${res.status}`);
  }
}
