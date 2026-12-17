import type { CarrierClient } from "./client.ts";
import type { CarrierCode } from "../types.ts";

const clients = new Map<CarrierCode, CarrierClient>();

export function setClient(carrier: CarrierCode, client: CarrierClient): void {
  clients.set(carrier, client);
}

export function clientFor(carrier: CarrierCode): CarrierClient {
  const client = clients.get(carrier);
  if (!client) throw new Error(`no carrier client for ${carrier}`);
  return client;
}
