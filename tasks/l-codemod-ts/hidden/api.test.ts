import assert from "node:assert/strict";
import { test } from "node:test";
import { pathToFileURL } from "node:url";

const root = process.env.RUN_DIR ?? "";
const load = (p: string) => import(pathToFileURL(`${root}/${p}`).href);

test("openShipment takes one request object and keeps behaviour", async () => {
  const api = await load("src/index.ts");
  const ns = await load("src/shipments/index.ts");
  const reg = await load("src/carriers/registry.ts");
  const tracing = await load("src/tracing.ts");
  const { MockCarrierClient } = await load("src/testing/mock-carrier.ts");
  const m = new MockCarrierClient();
  reg.setClient("ups", m);
  tracing.spans.length = 0;
  assert.equal(api.createShipment, undefined);
  assert.equal(ns.createShipment, undefined);
  assert.equal(ns.create, undefined);
  assert.equal(ns.open, api.openShipment);
  const s = await api.openShipment({ orderId: "h-1", carrier: "ups", options: { parcels: 2, insured: true } });
  assert.deepEqual([s.orderId, s.parcels, s.insured, s.status], ["h-1", 2, true, "booked"]);
  const d = await api.openShipment({ orderId: "h-2", carrier: "ups" });
  assert.deepEqual([d.parcels, d.insured, d.options], [1, false, {}]);
  assert.deepEqual(tracing.spans, ["shipments.openShipment", "shipments.openShipment"]);
  assert.deepEqual(m.calls.map((c: { method: string }) => c.method), ["createShipment", "createShipment"]);
  await assert.rejects(api.openShipment({ orderId: "h-3", carrier: "" }), { message: "openShipment: carrier is required" });
  await assert.rejects(api.openShipment({ orderId: "", carrier: "ups" }), { message: "openShipment: orderId is required" });
});
