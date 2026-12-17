import assert from "node:assert/strict";
import { test } from "node:test";
import { handle } from "../src/api/routes.ts";
import { backfill } from "../src/jobs/backfill.ts";
import { shipBacklog } from "../src/jobs/nightly.ts";
import { createShipments, fulfilOrder, shipParts, shipWithRetry } from "../src/index.ts";
import { mockCarriers } from "./helpers.ts";

test("fulfil picks the carrier and prints a label", async () => {
  mockCarriers();
  const f = await fulfilOrder({ id: "o-10", total: 120, country: "KZ", parcels: 1 });
  assert.equal(f.shipment.carrier, "kazpost");
  assert.match(f.label, /kazpost\/TRK1\.pdf$/);
});

test("a failed order does not stop the batch", async () => {
  const c = mockCarriers();
  c.dhl.failNext = 1;
  const out = await createShipments([
    { id: "a", total: 50, country: "DE", parcels: 1 },
    { id: "b", total: 900, country: "DE", parcels: 2 },
  ]);
  assert.ok(out[0] instanceof Error);
  assert.equal((out[1] as { insured: boolean }).insured, true);
});

test("parts are insured and retries survive one 503", async () => {
  const c = mockCarriers();
  const parts = await shipParts([{ orderId: "o-11", carrier: "ups", parcels: 2 }]);
  assert.equal(parts[0].insured, true);
  c.dhl.failNext = 1;
  const s = await shipWithRetry("o-12", "dhl");
  assert.equal(s.status, "booked");
  assert.equal(c.dhl.calls.length, 2);
});

test("backlog skips zero-value orders; backfill reports every row", async () => {
  mockCarriers();
  const done = await shipBacklog([
    { id: "x", total: 0, country: "DE", parcels: 1 },
    { id: "y", total: 10, country: "DE", parcels: 4 },
  ]);
  assert.deepEqual(done.map((s) => [s.orderId, s.parcels]), [["y", 4]]);
  const csv = await backfill("id,total,country,parcels\nq1,20,KZ,3\nq2,400,FR,1");
  assert.equal(csv, "order,carrier,tracking\nq1,cdek,TRK1\nq2,ups,TRK1");
});

test("POST /shipments books through the API", async () => {
  mockCarriers();
  const ok = await handle({ method: "POST", path: "/shipments", body: { orderId: "o-13", carrier: "dhl" } });
  assert.equal(ok.status, 201);
  const bad = await handle({ method: "POST", path: "/shipments", body: { orderId: "", carrier: "dhl" } });
  assert.deepEqual(bad, { status: 422, body: { error: "createShipment: orderId is required" } });
});
