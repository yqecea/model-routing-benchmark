import assert from "node:assert/strict";
import { test } from "node:test";
import { describe } from "../src/api/webhooks.ts";
import { HttpCarrierClient } from "../src/carriers/http.ts";

test("HttpCarrierClient.openShipment posts to the carrier's /v1/openShipment", async () => {
  const seen: string[] = [];
  const client = new HttpCarrierClient("https://api.dhl.example", async (url) => {
    seen.push(url);
    return { ok: true, status: 200, json: async () => ({ trackingId: "T1", labelUrl: "u" }) };
  });
  const r = await client.openShipment({ reference: "o-1", parcels: 1, insured: false, reprint: false });
  assert.equal(r.trackingId, "T1");
  assert.deepEqual(seen, ["https://api.dhl.example/v1/openShipment"]);
});

test("webhook types keep the carrier's names", () => {
  assert.equal(describe({ type: "openShipment", trackingId: "T9" }), "booked T9");
  assert.equal(describe({ type: "openShipment.failed", trackingId: "T9" }), "booking failed T9");
});
