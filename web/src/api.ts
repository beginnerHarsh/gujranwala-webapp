import type { LatestStationsResponse, StationReadingsResponse } from "./types";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ||
  "https://brgn2qloo9.execute-api.ap-south-1.amazonaws.com";

export async function fetchLatestStations(): Promise<LatestStationsResponse> {
  const res = await fetch(`${API_BASE}/stations/latest`);
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return res.json();
}

export async function fetchStationReadings(
  deviceId: string,
  range: "24h" | "7d"
): Promise<StationReadingsResponse> {
  const param = range === "24h" ? "hours=24" : "days=7";
  const res = await fetch(`${API_BASE}/stations/${encodeURIComponent(deviceId)}/readings?${param}`);
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return res.json();
}
