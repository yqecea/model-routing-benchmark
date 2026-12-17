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
