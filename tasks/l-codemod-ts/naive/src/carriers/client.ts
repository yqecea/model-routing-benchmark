import type { CarrierPayload, CarrierReceipt } from "../types.ts";

/** What every carrier integration implements. The method names follow the carriers' own APIs. */
export interface CarrierClient {
  openShipment(payload: CarrierPayload): Promise<CarrierReceipt>;
  cancel(trackingId: string): Promise<void>;
}
