import type { CarrierCode } from "./types.ts";

export const CARRIER_URLS: Record<CarrierCode, string> = {
  dhl: "https://api.dhl.example",
  ups: "https://onlinetools.ups.example",
  cdek: "https://api.cdek.example",
  kazpost: "https://api.post.kz.example",
};

export const INSURE_ABOVE = 500;
