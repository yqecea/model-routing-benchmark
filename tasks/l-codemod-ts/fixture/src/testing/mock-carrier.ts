import type { CarrierClient } from "../carriers/client.ts";
import type { CarrierPayload, CarrierReceipt } from "../types.ts";

/** In-memory carrier for tests. MockCarrierClient.createShipment records each call so tests can assert on it. */
export class MockCarrierClient implements CarrierClient {
  calls: Array<{ method: string; payload?: CarrierPayload; trackingId?: string }> = [];
  failNext = 0;
  seq = 0;

  async createShipment(payload: CarrierPayload): Promise<CarrierReceipt> {
    this.calls.push({ method: "createShipment", payload });
    if (this.failNext > 0) {
      this.failNext--;
      throw new Error("carrier said 503");
    }
    const trackingId = `TRK${++this.seq}`;
    return { trackingId, labelUrl: `https://labels.example/${trackingId}.pdf` };
  }

  async cancel(trackingId: string): Promise<void> {
    this.calls.push({ method: "cancel", trackingId });
  }
}
