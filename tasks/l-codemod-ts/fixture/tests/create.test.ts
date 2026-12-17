import assert from "node:assert/strict";
import { test } from "node:test";
import { createShipment, createShipmentLabel, recreateShipment } from "../src/index.ts";
import { spans } from "../src/tracing.ts";
import { mockCarriers } from "./helpers.ts";

test("books with default options and calls the carrier once", async () => {
  const c = mockCarriers();
  const s = await createShipment("o-1", "dhl");
  assert.equal(s.status, "booked");
  assert.equal(s.parcels, 1);
  assert.deepEqual(c.dhl.calls.map((x) => x.method), ["createShipment"]);
  assert.deepEqual(spans, ["shipments.createShipment"]);
  assert.equal(createShipmentLabel(s), "https://labels.example/dhl/TRK1.pdf");
});

test("passes options through to the carrier", async () => {
  const c = mockCarriers();
  const s = await createShipment("o-2", "ups", { parcels: 3, insured: true });
  assert.equal(s.parcels, 3);
  assert.equal(c.ups.calls[0].payload?.insured, true);
});

test("rejects a missing carrier", async () => {
  mockCarriers();
  await assert.rejects(createShipment("o-3", "" as never), { message: "createShipment: carrier is required" });
});

test("recreate cancels and books again with a reprint", async () => {
  const c = mockCarriers();
  const first = await createShipment("o-4", "cdek", { insured: true });
  const again = await recreateShipment(first);
  assert.deepEqual(c.cdek.calls.map((x) => x.method), ["createShipment", "cancel", "createShipment"]);
  assert.equal(c.cdek.calls[2].payload?.reprint, true);
  assert.equal(again.insured, true);
});
