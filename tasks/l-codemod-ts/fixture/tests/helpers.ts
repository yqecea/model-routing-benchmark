import { setClient } from "../src/carriers/registry.ts";
import { MockCarrierClient } from "../src/testing/mock-carrier.ts";
import { spans } from "../src/tracing.ts";
import type { CarrierCode } from "../src/types.ts";

export function mockCarriers(): Record<CarrierCode, MockCarrierClient> {
  spans.length = 0;
  const all = { dhl: new MockCarrierClient(), ups: new MockCarrierClient(), cdek: new MockCarrierClient(), kazpost: new MockCarrierClient() };
  for (const [code, client] of Object.entries(all)) setClient(code as CarrierCode, client);
  return all;
}
