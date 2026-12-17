import assert from "node:assert/strict";
import { test } from "node:test";
import { describe } from "../src/api/webhooks.ts";
import { HttpCarrierClient } from "../src/carriers/http.ts";

test("HttpCarrierClient.createShipment posts to the carrier's /v1/createShipment", async () => {
  const seen: string[] = [];
  const client = new HttpCarrierClient("https://api.dhl.example", async (url) => {
    seen.push(url);
    return { ok: true, status: 200, json: async () => ({ trackingId: "T1", labelUrl: "u" }) };
  });
  const r = await client.createShipment({ reference: "o-1", parcels: 1, insured: false, reprint: false });
  assert.equal(r.trackingId, "T1");
  assert.deepEqual(seen, ["https://api.dhl.example/v1/createShipment"]);
});

test("webhook types keep the carrier's names", () => {
  assert.equal(describe({ type: "createShipment", trackingId: "T9" }), "booked T9");
  assert.equal(describe({ type: "createShipment.failed", trackingId: "T9" }), "booking failed T9");
});
