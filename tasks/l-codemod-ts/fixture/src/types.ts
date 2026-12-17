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

/** Built by {@link createShipment} and sent with CarrierClient.createShipment. */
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
