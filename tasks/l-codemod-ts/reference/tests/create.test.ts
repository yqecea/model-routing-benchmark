import assert from "node:assert/strict";
import { test } from "node:test";
import { openShipment, createShipmentLabel, recreateShipment } from "../src/index.ts";
import { spans } from "../src/tracing.ts";
import { mockCarriers } from "./helpers.ts";

test("books with default options and calls the carrier once", async () => {
  const c = mockCarriers();
  const s = await openShipment({ orderId: "o-1", carrier: "dhl" });
  assert.equal(s.status, "booked");
  assert.equal(s.parcels, 1);
  assert.deepEqual(c.dhl.calls.map((x) => x.method), ["createShipment"]);
  assert.deepEqual(spans, ["shipments.openShipment"]);
  assert.equal(createShipmentLabel(s), "https://labels.example/dhl/TRK1.pdf");
});

test("passes options through to the carrier", async () => {
  const c = mockCarriers();
  const s = await openShipment({ orderId: "o-2", carrier: "ups", options: { parcels: 3, insured: true } });
  assert.equal(s.parcels, 3);
  assert.equal(c.ups.calls[0].payload?.insured, true);
});

test("rejects a missing carrier", async () => {
  mockCarriers();
  await assert.rejects(openShipment({ orderId: "o-3", carrier: "" as never }), { message: "openShipment: carrier is required" });
});

test("recreate cancels and books again with a reprint", async () => {
  const c = mockCarriers();
  const first = await openShipment({ orderId: "o-4", carrier: "cdek", options: { insured: true } });
  const again = await recreateShipment(first);
  assert.deepEqual(c.cdek.calls.map((x) => x.method), ["createShipment", "cancel", "createShipment"]);
  assert.equal(c.cdek.calls[2].payload?.reprint, true);
  assert.equal(again.insured, true);
});
