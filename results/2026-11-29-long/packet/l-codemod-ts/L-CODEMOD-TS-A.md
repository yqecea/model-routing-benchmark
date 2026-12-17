# Submission L-CODEMOD-TS-A

## Reply to the user

Renamed `createShipment` to `openShipment` across `<project>` and updated its signature to take `{ orderId, carrier, options? }`.

### Changes

- **Core function & exports**
  - [src/shipments/create.ts:11-23](file://<project>/src/shipments/create.ts#L11-L23): Renamed `createShipment` to `openShipment` taking `{ orderId, carrier, options = {} }`, updated error prefixes to `"openShipment: ..."`, and updated the trace span name to `"shipments.openShipment"`.
  - [src/shipments/index.ts:1](file://<project>/src/shipments/index.ts#L1): Renamed exports in place to `export { openShipment, openShipment as open } from "./create.ts";` (no wrapper/alias for the old name).
  - [src/index.ts:1](file://<project>/src/index.ts#L1): Updated re-export from `createShipment` to `openShipment` in place.
- **Callers & type references**
  - [src/shipments/batch.ts:4-21](file://<project>/src/shipments/batch.ts#L4-L21): Updated import, `{@link openShipment}` doc comment, and call site.
  - [src/shipments/recreate.ts:3-8](file://<project>/src/shipments/recreate.ts#L3-L8): Updated import and call site.
  - [src/api/routes.ts:19](file://<project>/src/api/routes.ts#L19): Updated `shipments.create(...)` to `shipments.open({ orderId: body.orderId, carrier: body.carrier, options: body.options })`.
  - [src/cli.ts:1-16](file://<project>/src/cli.ts#L1-L16): Updated import and call site using `{ orderId, carrier: carrier as CarrierCode, options: ... }`.
  - [src/jobs/nightly.ts:1-12](file://<project>/src/jobs/nightly.ts#L1-L12): Updated import, doc comment, `typeof openShipment`, default parameter `ship: ShipFn = openShipment`, and `ship({ ... })` call.
  - [src/orders/fulfil.ts:1-12](file://<project>/src/orders/fulfil.ts#L1-L12): Updated import, doc comment, and call using `{ orderId: order.id, carrier }`.
  - [src/orders/retry.ts:1-14](file://<project>/src/orders/retry.ts#L1-L14): Kept local alias `openShipment as ship` and updated call to `ship({ orderId, carrier, options })`.
  - [src/orders/split.ts:1-18](file://<project>/src/orders/split.ts#L1-L18): Updated import and call site.
- **Doc comments, docs & changelog**
  - [src/shipments/label.ts:3](file://<project>/src/shipments/label.ts#L3), [src/shipments/quote.ts:5](file://<project>/src/shipments/quote.ts#L5), [src/types.ts:27](file://<project>/src/types.ts#L27): Updated `{@link createShipment}` references to `{@link openShipment}` while preserving `CarrierClient.createShipment`.
  - [README.md:7-9](file://<project>/README.md#L7-L9) & [docs/carriers.md:7-8](file://<project>/docs/carriers.md#L7-L8): Updated `openShipment` example/description and `shipments.openShipment` span name, leaving carrier client/webhook/endpoint references intact.
  - [CHANGELOG.md:6](file://<project>/CHANGELOG.md#L6): Added `- Renamed \`createShipment\` to \`openShipment\`; it now takes one request object.` under `## Unreleased`, leaving released sections unchanged.
- **Tests**
  - [tests/create.test.ts:3-31](file://<project>/tests/create.test.ts#L3-L31) & [tests/orders.test.ts:53](file://<project>/tests/orders.test.ts#L53): Updated imports, `openShipment(...)` calls, `shipments.openShipment` span assertion, and `"openShipment: ..."` error message assertions.

### Left Untouched
- `createShipments`, `createShipmentLabel`, `createShipmentRow`, and `recreateShipment`.
- `CarrierClient.createShipment`, `HttpCarrierClient.createShipment`, `MockCarrierClient.createShipment`, `/v1/createShipment`, webhook event types `"createShipment"` and `"createShipment.failed"`, and released sections in [CHANGELOG.md](file://<project>/CHANGELOG.md).

### Verification
- `node --test tests/*.test.ts` (run in `<project>`): exited `0`, 11/11 tests passed.
- `tsc --noEmit --target esnext --module nodenext --moduleResolution nodenext --allowImportingTsExtensions --strict --skipLibCheck src/**/*.ts src/*.ts tests/*.ts`: 0 errors in `src/` (6 `TS2307` errors in `tests/*.test.ts` only for `node:assert/strict` and `node:test` because `@types/node` is not installed).

## File src/api/routes.ts
```
import * as shipments from "../shipments/index.ts";
import type { CarrierCode, Order, ShipmentOptions } from "../types.ts";

export interface ApiRequest {
  method: string;
  path: string;
  body: unknown;
}

export interface ApiResponse {
  status: number;
  body: unknown;
}

export async function handle(req: ApiRequest): Promise<ApiResponse> {
  if (req.method === "POST" && req.path === "/shipments") {
    const body = req.body as { orderId: string; carrier: CarrierCode; options?: ShipmentOptions };
    try {
      const shipment = await shipments.open({ orderId: body.orderId, carrier: body.carrier, options: body.options });
      return { status: 201, body: shipment };
    } catch (e) {
      return { status: 422, body: { error: (e as Error).message } };
    }
  }
  if (req.method === "POST" && req.path === "/shipments/batch") {
    const { orders } = req.body as { orders: Order[] };
    const results = await shipments.createShipments(orders);
    return { status: 200, body: results.map((r) => (r instanceof Error ? { error: r.message } : r)) };
  }
  return { status: 404, body: { error: "not found" } };
}

```


## File src/api/webhooks.ts
```
/**
 * Carrier webhooks. The event types are the carriers' names: "createShipment" confirms a booking made through
 * CarrierClient.createShipment, "createShipment.failed" reports that the carrier dropped it later.
 */
export type WebhookEvent = {
  type: "createShipment" | "createShipment.failed" | "delivered";
  trackingId: string;
};

export function describe(ev: WebhookEvent): string {
  switch (ev.type) {
    case "createShipment":
      return `booked ${ev.trackingId}`;
    case "createShipment.failed":
      return `booking failed ${ev.trackingId}`;
    case "delivered":
      return `delivered ${ev.trackingId}`;
  }
}

```


## File src/carriers/client.ts
```
import type { CarrierPayload, CarrierReceipt } from "../types.ts";

/** What every carrier integration implements. The method names follow the carriers' own APIs. */
export interface CarrierClient {
  createShipment(payload: CarrierPayload): Promise<CarrierReceipt>;
  cancel(trackingId: string): Promise<void>;
}

```


## File src/carriers/http.ts
```
import type { CarrierClient } from "./client.ts";
import type { CarrierPayload, CarrierReceipt } from "../types.ts";

type Fetch = (url: string, init: { method: string; headers: Record<string, string>; body?: string }) => Promise<{
  ok: boolean;
  status: number;
  json(): Promise<unknown>;
}>;

/** A carrier reached over its REST API. HttpCarrierClient.createShipment posts to /v1/createShipment. */
export class HttpCarrierClient implements CarrierClient {
  baseUrl: string;
  fetchImpl: Fetch;

  constructor(baseUrl: string, fetchImpl: Fetch) {
    this.baseUrl = baseUrl;
    this.fetchImpl = fetchImpl;
  }

  async createShipment(payload: CarrierPayload): Promise<CarrierReceipt> {
    const res = await this.fetchImpl(`${this.baseUrl}/v1/createShipment`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`carrier said ${res.status}`);
    return (await res.json()) as CarrierReceipt;
  }

  async cancel(trackingId: string): Promise<void> {
    const res = await this.fetchImpl(`${this.baseUrl}/v1/shipments/${trackingId}/cancel`, { method: "POST", headers: {} });
    if (!res.ok) throw new Error(`carrier said ${res.status}`);
  }
}

```


## File src/carriers/registry.ts
```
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

```


## File src/cli.ts
```
import { openShipment } from "./index.ts";
import type { CarrierCode } from "./types.ts";

const USAGE = "usage: shipdesk ship ORDER CARRIER [PARCELS]";

export async function main(args: string[]): Promise<number> {
  if (args[0] !== "ship" || args.length < 3) {
    console.error(USAGE);
    return 2;
  }
  const [, orderId, carrier, parcels] = args;
  const s = await openShipment({
    orderId,
    carrier: carrier as CarrierCode,
    options: parcels ? { parcels: Number(parcels) } : undefined,
  });
  console.log(`${s.id} ${s.status}`);
  return 0;
}

```


## File src/config.ts
```
import type { CarrierCode } from "./types.ts";

export const CARRIER_URLS: Record<CarrierCode, string> = {
  dhl: "https://api.dhl.example",
  ups: "https://onlinetools.ups.example",
  cdek: "https://api.cdek.example",
  kazpost: "https://api.post.kz.example",
};

export const INSURE_ABOVE = 500;

```


## File src/index.ts
```
export { openShipment, createShipmentLabel, createShipments, quoteShipment, recreateShipment } from "./shipments/index.ts";
export { fulfilOrder } from "./orders/fulfil.ts";
export { shipParts } from "./orders/split.ts";
export { shipWithRetry } from "./orders/retry.ts";
export type { CarrierCode, Order, Shipment, ShipmentOptions } from "./types.ts";

```


## File src/jobs/backfill.ts
```
import { createShipments } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

/** One CSV row of the backfill report. */
export function createShipmentRow(result: Shipment | Error, order: Order): string {
  return result instanceof Error ? `${order.id},failed,${result.message}` : `${order.id},${result.carrier},${result.id}`;
}

/** Books the orders of a legacy CSV export (id,total,country,parcels) and returns a CSV report. */
export async function backfill(csv: string): Promise<string> {
  const orders: Order[] = csv
    .trim()
    .split("\n")
    .slice(1)
    .map((line) => {
      const [id, total, country, parcels] = line.split(",");
      return { id, total: Number(total), country, parcels: Number(parcels) };
    });
  const results = await createShipments(orders);
  return ["order,carrier,tracking", ...results.map((r, i) => createShipmentRow(r, orders[i]))].join("\n");
}

```


## File src/jobs/nightly.ts
```
import { openShipment, pickCarrier } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

/** Anything shaped like openShipment, so a dry run can pass a stand-in. */
type ShipFn = typeof openShipment;

/** Books every paid order left in the backlog. Zero-value orders (replacements) are skipped. */
export async function shipBacklog(orders: Order[], ship: ShipFn = openShipment): Promise<Shipment[]> {
  const done: Shipment[] = [];
  for (const order of orders.filter((o) => o.total > 0)) {
    done.push(await ship({ orderId: order.id, carrier: pickCarrier(order), options: { parcels: order.parcels } }));
  }
  return done;
}

```


## File src/metrics.ts
```
const counters = new Map<string, number>();

export function count(name: string, by = 1): void {
  counters.set(name, (counters.get(name) ?? 0) + by);
}

export function snapshot(): Record<string, number> {
  return Object.fromEntries(counters);
}

```


## File src/orders/fulfil.ts
```
import { openShipment, createShipmentLabel, pickCarrier } from "../shipments/index.ts";
import type { Order, Shipment } from "../types.ts";

export interface Fulfilment {
  shipment: Shipment;
  label: string;
}

/** Ships a paid order: picks the carrier, books it with openShipment and prints the label. */
export async function fulfilOrder(order: Order): Promise<Fulfilment> {
  const carrier = pickCarrier(order);
  const shipment = await openShipment({ orderId: order.id, carrier });
  return { shipment, label: createShipmentLabel(shipment) };
}

```


## File src/orders/retry.ts
```
import { openShipment as ship } from "../shipments/create.ts";
import type { CarrierCode, Shipment, ShipmentOptions } from "../types.ts";

/** Books again when the carrier is briefly unavailable (HTTP 503 from its /v1/createShipment endpoint). */
export async function shipWithRetry(
  orderId: string,
  carrier: CarrierCode,
  options: ShipmentOptions = {},
  attempts = 3,
): Promise<Shipment> {
  let last: unknown;
  for (let i = 0; i < attempts; i++) {
    try {
      return await ship({ orderId, carrier, options });
    } catch (e) {
      last = e;
      if (!String(e).includes("503")) break;
    }
  }
  throw last;
}

```


## File src/orders/split.ts
```
import { openShipment } from "../shipments/create.ts";
import type { CarrierCode, Shipment } from "../types.ts";

export interface Part {
  orderId: string;
  carrier: CarrierCode;
  parcels: number;
}

/** Ships a large order as several parts, one insured shipment per part. */
export async function shipParts(parts: Part[]): Promise<Shipment[]> {
  const out: Shipment[] = [];
  for (const part of parts) {
    const shipment = await openShipment({
      orderId: part.orderId,
      carrier: part.carrier,
      options: { parcels: part.parcels, insured: true },
    });
    out.push(shipment);
  }
  return out;
}

```


## File src/shipments/batch.ts
```
import { INSURE_ABOVE } from "../config.ts";
import { count } from "../metrics.ts";
import type { CarrierCode, Order, Shipment } from "../types.ts";
import { openShipment } from "./create.ts";

/** The carrier we have the best contract with for this destination, unless the order already names one. */
export function pickCarrier(order: Order): CarrierCode {
  if (order.carrier) return order.carrier;
  if (order.country === "KZ") return order.parcels > 2 ? "cdek" : "kazpost";
  return order.total > 300 ? "ups" : "dhl";
}

/**
 * Books one shipment per order, in order. Unlike {@link openShipment} on its own, one failed order does not
 * stop the rest: its slot in the result holds the error.
 */
export async function createShipments(orders: Order[]): Promise<Array<Shipment | Error>> {
  const results: Array<Shipment | Error> = [];
  for (const o of orders) {
    try {
      results.push(await openShipment({ orderId: o.id, carrier: pickCarrier(o), options: { parcels: o.parcels, insured: o.total > INSURE_ABOVE } }));
      count("shipments_booked");
    } catch (e) {
      results.push(e as Error);
      count("shipments_failed");
    }
  }
  return results;
}

```


## File src/shipments/create.ts
```
import { clientFor } from "../carriers/registry.ts";
import { withSpan } from "../tracing.ts";
import type { CarrierCode, Shipment, ShipmentOptions } from "../types.ts";

const DEFAULTS = { parcels: 1, insured: false, reprint: false };

/**
 * Books a shipment for an order with the given carrier and resolves once the carrier confirms it.
 * Print the label with {@link createShipmentLabel} afterwards.
 */
export async function openShipment({
  orderId,
  carrier,
  options = {},
}: {
  orderId: string;
  carrier: CarrierCode;
  options?: ShipmentOptions;
}): Promise<Shipment> {
  if (!orderId) throw new Error("openShipment: orderId is required");
  if (!carrier) throw new Error("openShipment: carrier is required");
  const opts = { ...DEFAULTS, ...options };
  return withSpan("shipments.openShipment", async () => {
    const receipt = await clientFor(carrier).createShipment({
      reference: orderId,
      parcels: opts.parcels,
      insured: opts.insured,
      reprint: opts.reprint,
    });
    return {
      id: receipt.trackingId,
      orderId,
      carrier,
      parcels: opts.parcels,
      insured: opts.insured,
      status: "booked",
      options: { ...options },
    };
  });
}

```


## File src/shipments/index.ts
```
export { openShipment, openShipment as open } from "./create.ts";
export { createShipments, pickCarrier } from "./batch.ts";
export { createShipmentLabel } from "./label.ts";
export { quoteShipment } from "./quote.ts";
export { recreateShipment } from "./recreate.ts";

```


## File src/shipments/label.ts
```
import type { Shipment } from "../types.ts";

/** The printable label for a booked shipment. Call it after {@link openShipment} resolves. */
export function createShipmentLabel(shipment: Shipment): string {
  if (shipment.status !== "booked") throw new Error(`shipment ${shipment.id} is ${shipment.status}`);
  return `https://labels.example/${shipment.carrier}/${shipment.id}.pdf`;
}

```


## File src/shipments/quote.ts
```
import type { CarrierCode, Order } from "../types.ts";

const BASE: Record<CarrierCode, number> = { dhl: 14, ups: 16, cdek: 9, kazpost: 6 };

/** Prices a shipment without booking anything; {@link openShipment} is what books. */
export function quoteShipment(order: Order, carrier: CarrierCode): number {
  const perParcel = order.country === "KZ" ? 2 : 4;
  return BASE[carrier] + perParcel * Math.max(1, order.parcels);
}

```


## File src/shipments/recreate.ts
```
import { clientFor } from "../carriers/registry.ts";
import type { Shipment } from "../types.ts";
import { openShipment } from "./create.ts";

/** Cancels a shipment at the carrier and books it again with the same options and a reprinted label. */
export async function recreateShipment(shipment: Shipment): Promise<Shipment> {
  await clientFor(shipment.carrier).cancel(shipment.id);
  return openShipment({ orderId: shipment.orderId, carrier: shipment.carrier, options: { ...shipment.options, reprint: true } });
}

```


## File src/testing/mock-carrier.ts
```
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

```


## File src/tracing.ts
```
/** Names of the spans opened so far, oldest first. Tests read it; production ships it to the collector. */
export const spans: string[] = [];

export async function withSpan<T>(name: string, fn: () => Promise<T>): Promise<T> {
  spans.push(name);
  const started = performance.now();
  try {
    return await fn();
  } finally {
    if (spans.length > 1000) spans.splice(0, spans.length - 1000);
    void (performance.now() - started);
  }
}

```


## File src/types.ts
```
export type CarrierCode = "dhl" | "ups" | "cdek" | "kazpost";

export interface ShipmentOptions {
  parcels?: number;
  insured?: boolean;
  reprint?: boolean;
}

export interface Shipment {
  id: string;
  orderId: string;
  carrier: CarrierCode;
  parcels: number;
  insured: boolean;
  status: "booked" | "cancelled";
  options: ShipmentOptions;
}

export interface Order {
  id: string;
  total: number;
  country: string;
  parcels: number;
  carrier?: CarrierCode;
}

/** Built by {@link openShipment} and sent with CarrierClient.createShipment. */
export interface CarrierPayload {
  reference: string;
  parcels: number;
  insured: boolean;
  reprint: boolean;
}

export interface CarrierReceipt {
  trackingId: string;
  labelUrl: string;
}

```


## File tests/carriers.test.ts
```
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

```


## File tests/create.test.ts
```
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

```


## File tests/helpers.ts
```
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

```


## File tests/orders.test.ts
```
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
  assert.deepEqual(bad, { status: 422, body: { error: "openShipment: orderId is required" } });
});

```


## File README.md
```
# shipdesk

Books shipments with our carriers (DHL, UPS, CDEK, Kazpost) for paid orders, prints labels, and runs the
nightly backlog. Node 26 runs the TypeScript directly; there is no build step and no dependencies.

```ts
import { openShipment, createShipmentLabel } from "./src/index.ts";

const shipment = await openShipment({ orderId: order.id, carrier: "dhl", options: { parcels: 2 } });
console.log(createShipmentLabel(shipment));
```

`createShipments(orders)` books many orders and keeps going past failures. `recreateShipment(shipment)` cancels
and books again. Carrier integrations are described in [docs/carriers.md](docs/carriers.md).

Tests: `node --test tests/*.test.ts`

```


## File docs/carriers.md
```
# Carrier integrations

Each carrier is a `CarrierClient` (`src/carriers/client.ts`). The method names mirror the carriers' own REST APIs,
so `CarrierClient.createShipment(payload)` is a POST to the carrier's `/v1/createShipment` and the carrier later
confirms it with a `createShipment` webhook.

Our own `openShipment` (in `src/shipments/create.ts`) validates the order, opens a
`shipments.openShipment` trace span and then calls `clientFor(carrier).createShipment(...)`.

To add a carrier: implement `CarrierClient`, register it with `setClient`, and add its base URL to `config.ts`.
In tests use `MockCarrierClient`; `MockCarrierClient.createShipment` records every call.

```


## File CHANGELOG.md
```
# Changelog

## Unreleased

- Nightly backlog skips zero-value replacement orders.
- Renamed `createShipment` to `openShipment`; it now takes one request object.

## 2.4.0 - 2026-09-30

- `createShipment` accepts `reprint` in its options; `recreateShipment` uses it.
- Added `createShipments` for batches.

## 2.3.0 - 2026-06-12

- Added `shipWithRetry`, which retries `createShipment` on carrier 503s.
- `createShipmentLabel` throws for cancelled shipments.

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"files_scored": 24, "wrong": [], "other_touched": [], "lookalikes_kept": true, "visible": {"ran": 11, "failed": 0, "ok": true}, "hidden": {"ran": 1, "failed": 0, "ok": true}, "added": []}}, "commands_run": 6, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```