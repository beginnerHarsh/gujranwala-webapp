import type { MapMetric, StationReading } from "./types";

export function getTemperatureColor(temp?: number): string {
  if (temp === undefined || temp === null) return "#64748b";
  if (temp <= 8) return "#2563eb";
  if (temp <= 14) return "#0891b2";
  if (temp <= 22) return "#10b981";
  if (temp <= 30) return "#f59e0b";
  if (temp <= 38) return "#ea580c";
  return "#dc2626";
}

export function getHumidityColor(hum?: number): string {
  if (hum === undefined || hum === null) return "#64748b";
  if (hum < 35) return "#d97706";
  if (hum < 60) return "#10b981";
  if (hum < 80) return "#0284c7";
  return "#4f46e5";
}

export function getRainColor(category?: string): string {
  const cat = (category || "No Rain").toLowerCase();
  if (cat === "no rain" || cat === "" || cat === "none") return "#10b981";
  if (cat.includes("light")) return "#38bdf8";
  if (cat.includes("moderate")) return "#2563eb";
  return "#7c3aed";
}

export function getPinColor(station: StationReading, metric: MapMetric): string {
  if (station.status === "offline") return "#64748b";
  if (metric === "temperature") return getTemperatureColor(station.Temperature);
  if (metric === "humidity") return getHumidityColor(station.Humidity);
  return getRainColor(station.RainIntensityCategory);
}

export function getPinLabel(station: StationReading, metric: MapMetric): string {
  if (station.status === "offline" && station.Temperature === undefined) return "--";
  if (metric === "temperature") {
    return station.Temperature !== undefined ? `${station.Temperature.toFixed(1)}°` : "--";
  }
  if (metric === "humidity") {
    return station.Humidity !== undefined ? `${Math.round(station.Humidity)}%` : "--";
  }
  const rain = station.RainfallDaily ?? 0;
  return `${rain.toFixed(1)}`;
}

export function formatAge(ageMinutes?: number | null): string {
  if (ageMinutes === undefined || ageMinutes === null) return "No data";
  if (ageMinutes < 2) return "Just now";
  if (ageMinutes < 60) return `${ageMinutes}m ago`;
  const hrs = Math.floor(ageMinutes / 60);
  if (hrs < 24) return `${hrs}h ${ageMinutes % 60}m ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

export function formatShortTime(ts: string, showDate: boolean): string {
  if (!ts || ts.length < 16) return ts;
  if (showDate) {
    return `${ts.slice(8, 10)}/${ts.slice(5, 7)} ${ts.slice(11, 16)}`;
  }
  return ts.slice(11, 16);
}

export function downloadReadingsCsv(deviceId: string, readings: StationReading[]): void {
  if (!readings.length) return;
  const cols = [
    "DeviceId",
    "TimeStamp",
    "Temperature",
    "FeelsLike",
    "Humidity",
    "AtmPressure",
    "DewPoint",
    "WindSpeed",
    "WindDirection",
    "CompassDirection",
    "RainfallHourly",
    "RainfallDaily",
    "RainIntensityCategory",
    "SolarInsolationMJ",
    "BatteryVoltage",
    "SignalStrength",
  ] as const;

  const lines = [cols.join(",")];
  for (const r of readings) {
    const row = cols.map((c) => {
      const val = r[c];
      return val === undefined || val === null ? "" : String(val);
    });
    lines.push(row.join(","));
  }

  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `haryana_station_${deviceId}_readings.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
