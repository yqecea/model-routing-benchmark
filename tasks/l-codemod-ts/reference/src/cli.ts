import { openShipment } from "./index.ts";
import type { CarrierCode } from "./types.ts";

const USAGE = "usage: shipdesk ship ORDER CARRIER [PARCELS]";

export async function main(args: string[]): Promise<number> {
  if (args[0] !== "ship" || args.length < 3) {
    console.error(USAGE);
    return 2;
  }
  const [, orderId, carrier, parcels] = args;
  const s = await openShipment({ orderId, carrier: carrier as CarrierCode, options: parcels ? { parcels: Number(parcels) } : undefined });
  console.log(`${s.id} ${s.status}`);
  return 0;
}
