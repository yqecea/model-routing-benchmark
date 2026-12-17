/**
 * Carrier webhooks. The event types are the carriers' names: "openShipment" confirms a booking made through
 * CarrierClient.openShipment, "openShipment.failed" reports that the carrier dropped it later.
 */
export type WebhookEvent = {
  type: "openShipment" | "openShipment.failed" | "delivered";
  trackingId: string;
};

export function describe(ev: WebhookEvent): string {
  switch (ev.type) {
    case "openShipment":
      return `booked ${ev.trackingId}`;
    case "openShipment.failed":
      return `booking failed ${ev.trackingId}`;
    case "delivered":
      return `delivered ${ev.trackingId}`;
  }
}
